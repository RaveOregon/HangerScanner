"""Streaming point-cloud utilities: chunked PLY writing, voxel downsampling, merge.

Output format is identical to estimation.write_ply (binary little-endian PLY,
float32 xyz + uint16 sensor_id), so estimation.read_ply reads it back.

Memory model (all bounded by chunk size, except the downsampler's voxel set):
  * PlyChunkWriter: O(chunk) - the vertex count in the header is a fixed-width
    field patched on close, so the cloud is never held in RAM.
  * iter_ply_chunks / merge_chunks: O(chunk) per open source.
  * StreamingVoxelDownsampler: O(chunk + V) where V = number of occupied voxels
    (8 bytes each, sorted int64 keys). Output points are NOT held.

shortcut: the occupied-voxel set is an in-RAM sorted array and each chunk merge
is O(V); fine to ~1e7 voxels. Beyond that, move to a hash set or spatial tiles.
"""
import time
import tracemalloc
from pathlib import Path

import numpy as np

PLY_DTYPE = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("sensor_id", "<u2")])
_COUNT_WIDTH = 12  # zero-padded so the header size is fixed and patchable
_END = b"end_header\n"
DEFAULT_CHUNK = 262_144  # points; 262144 * 14 B = 3.5 MB of records


def _header(n):
    return (
        "ply\nformat binary_little_endian 1.0\n"
        f"element vertex {n:0{_COUNT_WIDTH}d}\n"
        "property float x\nproperty float y\nproperty float z\n"
        "property ushort sensor_id\nend_header\n"
    ).encode("ascii")


def _records(points, sensor_ids):
    points = np.asarray(points).reshape(-1, 3)
    ids = np.asarray(sensor_ids)
    if ids.ndim == 0:
        ids = np.full(len(points), ids)
    if len(ids) != len(points):
        raise ValueError("sensor_ids length must match points")
    if len(ids) and (ids.min() < 0 or ids.max() > 0xFFFF):
        raise ValueError("sensor_id must fit in uint16")
    rec = np.empty(len(points), dtype=PLY_DTYPE)
    rec["x"], rec["y"], rec["z"] = points[:, 0], points[:, 1], points[:, 2]
    rec["sensor_id"] = ids
    return rec


class PlyChunkWriter:
    """Append points in chunks to a binary PLY; header count patched on close."""

    def __init__(self, path):
        self.path = Path(path)
        self.count = 0
        self._f = open(self.path, "wb")
        self._f.write(_header(0))

    def write(self, points, sensor_ids):
        """sensor_ids: array per point, or a scalar applied to all points."""
        rec = _records(points, sensor_ids)
        self._f.write(rec.tobytes())
        self.count += len(rec)

    def close(self):
        if self._f is None:
            return
        self._f.seek(0)
        self._f.write(_header(self.count))
        self._f.close()
        self._f = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


def read_ply_header(path):
    """Return (vertex_count, data_offset); requires the write_ply layout."""
    with open(path, "rb") as f:
        head = f.read(1024)
    end = head.find(_END)
    if end < 0:
        raise ValueError("not a PLY written by write_ply (no end_header)")
    end += len(_END)
    lines = head[:end].decode("ascii").splitlines()
    if "format binary_little_endian 1.0" not in lines:
        raise ValueError("only binary_little_endian PLY is supported")
    n = int(next(l for l in lines if l.startswith("element vertex")).split()[2])
    return n, end


def iter_ply_chunks(path, chunk=DEFAULT_CHUNK):
    """Yield (points Nx3 float32, sensor_ids uint16) with at most `chunk` rows."""
    n, off = read_ply_header(path)
    with open(path, "rb") as f:
        f.seek(off)
        left = n
        while left > 0:
            rec = np.fromfile(f, dtype=PLY_DTYPE, count=min(chunk, left))
            if len(rec) == 0:
                raise ValueError("truncated PLY: fewer vertices than header says")
            left -= len(rec)
            yield np.stack([rec["x"], rec["y"], rec["z"]], axis=1), rec["sensor_id"].copy()


def merge_chunks(paths, chunk=DEFAULT_CHUNK, interleave=False):
    """Iterate over several PLY files as one stream without loading them.

    interleave=False: all of file 0, then file 1, ... (order preserved).
    interleave=True: round-robin one chunk per file until all are exhausted.
    """
    if not interleave:
        for p in paths:
            yield from iter_ply_chunks(p, chunk)
        return
    its = [iter_ply_chunks(p, chunk) for p in paths]
    while its:
        alive = []
        for it in its:
            c = next(it, None)
            if c is not None:
                yield c
                alive.append(it)
        its = alive


class StreamingVoxelDownsampler:
    """Keep the first point seen in each voxel (global across sensors/chunks).

    Voxel keys pack three 21-bit signed cell indices into one int64, so the
    usable extent is +/- 2**20 voxels per axis (e.g. +/-1048 m at 1 mm).
    """

    _BIAS = 1 << 20

    def __init__(self, voxel):
        if not voxel > 0:
            raise ValueError("voxel must be > 0")
        self.voxel = float(voxel)
        self._seen = np.empty(0, dtype=np.int64)  # sorted occupied voxel keys
        self.points_in = 0
        self.points_out = 0

    @property
    def voxels(self):
        return len(self._seen)

    def _keys(self, pts):
        cell = np.floor(np.asarray(pts, dtype=np.float64) / self.voxel).astype(np.int64) + self._BIAS
        if cell.size and (cell.min() < 0 or cell.max() >= (1 << 21)):
            raise ValueError("point outside supported voxel key range; use a larger voxel")
        return (cell[:, 0] << 42) | (cell[:, 1] << 21) | cell[:, 2]

    def add(self, points, sensor_ids):
        """Return (points, sensor_ids) of the chunk's new-voxel points, in input order."""
        pts = np.asarray(points).reshape(-1, 3)
        ids = np.asarray(sensor_ids)
        if ids.ndim == 0:
            ids = np.full(len(pts), ids)
        self.points_in += len(pts)
        if len(pts) == 0:
            return pts, ids
        keys = self._keys(pts)
        uniq, first = np.unique(keys, return_index=True)  # uniq sorted, first occurrence
        pos = np.searchsorted(self._seen, uniq)
        known = pos < len(self._seen)
        known[known] = self._seen[pos[known]] == uniq[known]
        new = ~known
        self._seen = np.insert(self._seen, pos[new], uniq[new])
        keep = np.sort(first[new])  # restore input order
        self.points_out += len(keep)
        return pts[keep], ids[keep]


def downsample_to_ply(chunks, out_path, voxel):
    """Stream (points, ids) chunks through a voxel filter into a PLY.

    Returns (points_in, points_out).
    """
    ds = StreamingVoxelDownsampler(voxel)
    with PlyChunkWriter(out_path) as w:
        for pts, ids in chunks:
            p, i = ds.add(pts, ids)
            if len(p):
                w.write(p, i)
    return ds.points_in, ds.points_out


def merge_to_ply(paths, out_path, chunk=DEFAULT_CHUNK, interleave=False, voxel=None):
    """Merge PLY files into one, optionally voxel-downsampling. Returns point count."""
    stream = merge_chunks(paths, chunk, interleave)
    if voxel is not None:
        return downsample_to_ply(stream, out_path, voxel)[1]
    with PlyChunkWriter(out_path) as w:
        for pts, ids in stream:
            w.write(pts, ids)
        return w.count


# ---------------------------------------------------------------- benchmark

def _synthetic(n, n_sensors, chunk, seed=0):
    """Yield chunks of points on a 0.5 m-radius sphere shell, sensor id round-robin by chunk."""
    rng = np.random.default_rng(seed)
    done = 0
    k = 0
    while done < n:
        m = min(chunk, n - done)
        v = rng.normal(size=(m, 3))
        v *= 0.5 / np.linalg.norm(v, axis=1, keepdims=True)
        v += rng.normal(scale=0.0005, size=(m, 3))
        yield v.astype(np.float32), np.full(m, k % n_sensors, dtype=np.uint16)
        done += m
        k += 1


def bench(n, outdir, voxel=0.002, n_sensors=4, chunk=DEFAULT_CHUNK):
    """Run write -> read-back -> downsample -> merge; return a metrics dict.

    Peak RAM is tracemalloc's peak (Python + numpy allocations) per phase.
    """
    from estimation import read_ply  # imported lazily: prototype/ must be on sys.path

    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    raw, ds_path, merged = outdir / "raw.ply", outdir / "ds.ply", outdir / "merged.ply"
    res = {"n": n, "voxel": voxel, "chunk": chunk}

    def phase(name, fn):
        tracemalloc.start()
        t = time.perf_counter()
        out = fn()
        res[name + "_s"] = time.perf_counter() - t
        res[name + "_peak_mb"] = tracemalloc.get_traced_memory()[1] / 2**20
        tracemalloc.stop()
        return out

    def _write():
        with PlyChunkWriter(raw) as w:
            for p, i in _synthetic(n, n_sensors, chunk):
                w.write(p, i)
            return w.count

    res["written"] = phase("write", _write)
    res["raw_bytes"] = raw.stat().st_size
    res["downsample_in"], res["downsample_out"] = phase(
        "downsample", lambda: downsample_to_ply(iter_ply_chunks(raw, chunk), ds_path, voxel))
    res["ds_bytes"] = ds_path.stat().st_size
    res["merged"] = phase("merge", lambda: merge_to_ply([raw, ds_path], merged, chunk))

    # verify with the project's reader (loads whole file: run outside the phases)
    pts, ids = read_ply(raw)
    assert len(pts) == n
    ref = list(_synthetic(n, n_sensors, chunk))
    assert np.array_equal(pts, np.concatenate([r[0] for r in ref]))
    assert np.array_equal(ids, np.concatenate([r[1] for r in ref]))
    dp, di = read_ply(ds_path)
    assert len(dp) == res["downsample_out"] and len(di) == len(dp)
    mp, _ = read_ply(merged)
    assert len(mp) == n + len(dp)
    res["verified"] = True
    return res


if __name__ == "__main__":
    import argparse
    import json
    import sys
    import tempfile

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=1_000_000)
    ap.add_argument("--voxel", type=float, default=0.002)
    ap.add_argument("--chunk", type=int, default=DEFAULT_CHUNK)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(bench(a.n, d, a.voxel, chunk=a.chunk), indent=1))
