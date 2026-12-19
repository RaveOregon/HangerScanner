import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from estimation import read_ply, write_ply
from streaming import (PlyChunkWriter, StreamingVoxelDownsampler, bench, downsample_to_ply,
                       iter_ply_chunks, merge_chunks, merge_to_ply)


def _cloud(n, seed=0, scale=1.0):
    rng = np.random.default_rng(seed)
    return (rng.random((n, 3)) * scale).astype(np.float32), rng.integers(0, 6, n).astype(np.uint16)


def test_chunked_writer_matches_read_ply_order(tmp_path):
    p, s = _cloud(1000)
    with PlyChunkWriter(tmp_path / "a.ply") as w:
        for i in range(0, 1000, 137):
            w.write(p[i:i + 137], s[i:i + 137])
    assert w.count == 1000
    rp, rs = read_ply(tmp_path / "a.ply")
    assert np.array_equal(rp, p) and np.array_equal(rs, s)


def test_writer_byte_identical_to_write_ply(tmp_path):
    p, s = _cloud(50)
    write_ply(tmp_path / "ref.ply", p, s)
    with PlyChunkWriter(tmp_path / "c.ply") as w:
        w.write(p, s)
    rp, rs = read_ply(tmp_path / "c.ply")
    ep, es = read_ply(tmp_path / "ref.ply")
    assert np.array_equal(rp, ep) and np.array_equal(rs, es)


def test_empty_and_scalar_sensor_id(tmp_path):
    with PlyChunkWriter(tmp_path / "e.ply"):
        pass
    assert len(read_ply(tmp_path / "e.ply")[0]) == 0
    with PlyChunkWriter(tmp_path / "s.ply") as w:
        w.write(np.zeros((3, 3)), 7)
    assert list(read_ply(tmp_path / "s.ply")[1]) == [7, 7, 7]


def test_bad_sensor_id_rejected(tmp_path):
    with PlyChunkWriter(tmp_path / "b.ply") as w:
        with pytest.raises(ValueError):
            w.write(np.zeros((1, 3)), 70000)
        with pytest.raises(ValueError):
            w.write(np.zeros((2, 3)), np.array([1]))


def test_iter_chunks_bounded_and_complete(tmp_path):
    p, s = _cloud(1000)
    write_ply(tmp_path / "a.ply", p, s)
    chunks = list(iter_ply_chunks(tmp_path / "a.ply", chunk=300))
    assert [len(c[0]) for c in chunks] == [300, 300, 300, 100]
    assert np.array_equal(np.concatenate([c[0] for c in chunks]), p)


def test_truncated_file_detected(tmp_path):
    p, s = _cloud(100)
    write_ply(tmp_path / "a.ply", p, s)
    data = (tmp_path / "a.ply").read_bytes()
    (tmp_path / "t.ply").write_bytes(data[:-140])
    with pytest.raises(ValueError):
        list(iter_ply_chunks(tmp_path / "t.ply", chunk=30))


def test_voxel_matches_bruteforce_across_chunks():
    p, s = _cloud(5000, scale=0.2)
    v = 0.02
    ds = StreamingVoxelDownsampler(v)
    out = [ds.add(p[i:i + 700], s[i:i + 700]) for i in range(0, 5000, 700)]
    op = np.concatenate([o[0] for o in out])
    cells = np.floor(p.astype(np.float64) / v).astype(np.int64)
    _, first = np.unique(cells, axis=0, return_index=True)
    assert np.array_equal(op, p[np.sort(first)])  # first-seen, input order kept
    assert ds.points_in == 5000 and ds.points_out == len(first) == ds.voxels


def test_voxel_negative_coords_and_range_guard():
    ds = StreamingVoxelDownsampler(0.1)
    p, _ = ds.add(np.array([[-0.05, -0.05, -0.05], [-0.06, -0.01, -0.09], [0.05, 0.05, 0.05]]), 1)
    assert len(p) == 2
    with pytest.raises(ValueError):
        ds.add(np.array([[1e6, 0, 0]]), 1)
    with pytest.raises(ValueError):
        StreamingVoxelDownsampler(0)


def test_merge_order_and_interleave(tmp_path):
    a, sa = _cloud(500, 1)
    b, sb = _cloud(250, 2)
    write_ply(tmp_path / "a.ply", a, sa)
    write_ply(tmp_path / "b.ply", b, sb)
    paths = [tmp_path / "a.ply", tmp_path / "b.ply"]
    seq = np.concatenate([c[0] for c in merge_chunks(paths, 100)])
    assert np.array_equal(seq, np.concatenate([a, b]))
    inter = list(merge_chunks(paths, 100, interleave=True))
    assert sum(len(c[0]) for c in inter) == 750
    assert np.array_equal(inter[0][0], a[:100]) and np.array_equal(inter[1][0], b[:100])
    n = merge_to_ply(paths, tmp_path / "m.ply", chunk=100)
    mp, ms = read_ply(tmp_path / "m.ply")
    assert n == 750 and np.array_equal(mp, np.concatenate([a, b]))
    assert np.array_equal(ms, np.concatenate([sa, sb]))


def test_merge_with_voxel_dedups_across_files(tmp_path):
    a, sa = _cloud(500, 1, 0.2)
    write_ply(tmp_path / "a.ply", a, sa)
    write_ply(tmp_path / "b.ply", a, sa + 1)  # same geometry, other sensor
    n = merge_to_ply([tmp_path / "a.ply", tmp_path / "b.ply"], tmp_path / "m.ply", 128, voxel=0.05)
    mp, ms = read_ply(tmp_path / "m.ply")
    assert len(mp) == n
    one = downsample_to_ply(iter_ply_chunks(tmp_path / "a.ply"), tmp_path / "d.ply", 0.05)[1]
    assert n == one
    assert np.array_equal(ms, read_ply(tmp_path / "d.ply")[1])  # first file's ids win


def test_bench_small_end_to_end(tmp_path):
    r = bench(20_000, tmp_path, voxel=0.01, chunk=4096)
    assert r["verified"] and 0 < r["downsample_out"] < 20_000
