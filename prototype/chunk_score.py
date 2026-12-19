"""Bounded-memory coverage scorer: stream cloud chunks, keep a running per-sample minimum distance.

Same definitions as integration.evaluate(): coverage = fraction of area-weighted surface samples whose nearest
cloud point is <= tol (3 mm default) / <= 100 mm. Exact (not approximate): each chunk gets a small cKDTree and the
fixed sample set is queried against it with distance_upper_bound=0.1, then min-merged. Memory is
O(samples + chunk), never O(cloud); no full-cloud tree is built.
shortcut: distances above 100 mm are stored as inf (so median error is not available); raise `reach` if needed.
"""
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

REACH = 0.1


def ply_chunks(path, chunk=1_000_000):
    """Yield float64 Nx3 chunks from a PLY written by estimation.write_ply (memory-mapped, no full read)."""
    from prototype.estimation import _PLY_DTYPE
    path = Path(path)
    with open(path, "rb") as f:
        head = f.read(4096)
    end = head.index(b"end_header\n") + len(b"end_header\n")
    n = int([l for l in head[:end].decode("ascii").splitlines() if l.startswith("element vertex")][0].split()[2])
    rec = np.memmap(path, dtype=_PLY_DTYPE, mode="r", offset=end, shape=(n,))
    for i in range(0, n, chunk):
        r = rec[i:i + chunk]
        yield np.stack([r["x"], r["y"], r["z"]], axis=1).astype(float)


def chunk_min_dist(samples, chunks, reach=REACH):
    """Per-sample min distance to the streamed cloud (inf beyond `reach`). Returns (dmin, n_points)."""
    samples = np.asarray(samples, float).reshape(-1, 3)
    dmin = np.full(len(samples), np.inf)
    n = 0
    for c in chunks:
        c = np.asarray(c, float).reshape(-1, 3)
        if not len(c):
            continue
        n += len(c)
        d, _ = cKDTree(c).query(samples, distance_upper_bound=reach)
        np.minimum(dmin, d, out=dmin)
    return dmin, n


def score_chunked(samples, chunks, tol=0.003, tol_coarse=REACH):
    """Coverage report; same keys as integration.evaluate() for coverage, plus sample->cloud RMS (<=100 mm)."""
    t0 = time.perf_counter()
    d, n = chunk_min_dist(samples, chunks, max(tol_coarse, tol))
    near = d <= tol_coarse
    return {"n_points": int(n), "n_samples": int(len(d)),
            "coverage_3mm": float(np.mean(d <= tol)) if len(d) else 0.0,
            "coverage_100mm": float(np.mean(near)) if len(d) else 0.0,
            "rms_sample_to_cloud_mm": float(np.sqrt(np.mean(d[near] ** 2)) * 1000) if near.any() else None,
            "seconds": round(time.perf_counter() - t0, 2)}
