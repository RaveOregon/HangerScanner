import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
import pose_anchor as pa


def test_zero_noise_gives_zero_offset_and_full_coverage():
    rng = np.random.default_rng(0)
    true = pa.look_pose(2.0, 45)
    cloud = pa.capture_cloud(true, true, 0.005, rng)
    assert abs(cloud[:, 2].mean()) < 1e-4
    assert pa.coverage("tls", 10, 0.0, 2.0, 0.0, 45, 1, rng) > 0.95


def test_kabsch_recovers_pose():
    true = pa.look_pose(2.0, 30)
    loc = pa.smr_local()
    est = pa.kabsch(loc, loc @ true[:3, :3].T + true[:3, 3])
    assert np.allclose(est, true, atol=1e-9)


def _p95(m, lever, theta, d=20, n=150):
    o = pa.offsets_mm(m, d, 1.0, lever, theta, 45, n, np.random.default_rng(3))
    return np.percentile(np.abs(o), 95)


def test_tracker_grows_with_lever_tls_does_not():
    assert _p95("tracker", 4.0, 0.0) > 1.5 * _p95("tracker", 0.5, 0.0)
    assert abs(_p95("tls", 4.0, 0.0) - _p95("tls", 0.5, 0.0)) < 0.5 * _p95("tls", 0.5, 0.0)


def test_orientation_sensitivity_monotonic():
    assert _p95("tls", 2.0, 0.03) > _p95("tls", 2.0, 0.01)


def test_max_distance_stops_at_first_failure():
    rows = [{"dist_m": d, "p95_mm": p} for d, p in [(5, 1), (10, 2), (20, 1)]]
    assert pa.max_distance(rows, lambda r: r["p95_mm"] <= 1.5) == 5.0
