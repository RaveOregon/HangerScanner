"""Chunked scorer parity vs direct cKDTree(cloud).query(samples)."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.chunk_score import chunk_min_dist, score_chunked  # noqa: E402


def _direct(samples, cloud, tol=0.003):
    from scipy.spatial import cKDTree
    d, _ = cKDTree(cloud).query(samples)
    return float(np.mean(d <= tol)), float(np.mean(d <= 0.1))


def test_parity_random_cloud_any_chunk_size():
    rng = np.random.default_rng(1)
    cloud = rng.random((20_000, 3)) * 0.5
    samples = rng.random((3_000, 3)) * 0.5
    ref = _direct(samples, cloud)
    for size in (1, 777, 5_000, 100_000):
        r = score_chunked(samples, (cloud[i:i + size] for i in range(0, len(cloud), size)))
        assert (r["coverage_3mm"], r["coverage_100mm"]) == ref
        assert r["n_points"] == len(cloud)


def test_empty_and_far():
    s = np.zeros((4, 3))
    assert score_chunked(s, [])["coverage_100mm"] == 0.0
    assert score_chunked(s, [np.ones((5, 3))])["coverage_100mm"] == 0.0


def test_min_dist_exact_within_reach():
    s = np.array([[0.0, 0, 0]])
    d, _ = chunk_min_dist(s, [np.array([[0.05, 0, 0]]), np.array([[0.02, 0, 0]])])
    assert d[0] == pytest.approx(0.02)
