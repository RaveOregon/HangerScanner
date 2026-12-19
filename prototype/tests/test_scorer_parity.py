"""Independent parity check of prototype.estimation.score_cloud against the published GMR sample score.

Published (docs/homework/requirements.md): 0.13% at 3 mm, 10.9% at 100 mm, 20 mm median spacing, RMS about 20 mm.
Uses data/official/scan.ply and b787_10.stl, ~500k area-weighted samples, fixed seed. Skipped if data is absent.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.estimation import read_ply, sample_surface, score_cloud  # noqa: E402

SCAN = ROOT / "data/official/scan.ply"
STL = ROOT / "data/official/b787_10.stl"
SMALL = ROOT / "prototype/outputs/small_full_stop/cloud.ply"
N_SAMPLES, SEED = 500_000, 0

pytestmark = pytest.mark.skipif(not (SCAN.exists() and STL.exists()), reason="official data not present")


def _read_scan(path):
    raw = path.read_bytes()
    end = raw.index(b"end_header\n") + len(b"end_header\n")
    n = int([l for l in raw[:end].decode("ascii").splitlines() if l.startswith("element vertex")][0].split()[2])
    rec = np.frombuffer(raw, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("s", "u1")], count=n, offset=end)
    return np.stack([rec["x"], rec["y"], rec["z"]], axis=1).astype(float)


@pytest.fixture(scope="module")
def world():
    import trimesh
    from scipy.spatial import cKDTree

    pts = _read_scan(SCAN)
    mesh = trimesh.load(str(STL), force="mesh")
    samples = sample_surface(mesh, N_SAMPLES, np.random.default_rng(SEED))
    return pts, mesh, samples, cKDTree(pts)


def test_scan_loads(world):
    assert len(world[0]) == 297_459


def test_coverage_matches_published(world):
    pts, mesh, _, _ = world
    r = score_cloud(pts, mesh, N_SAMPLES, rng=np.random.default_rng(SEED))
    assert r["n_samples"] == N_SAMPLES
    assert r["coverage_3mm"] == pytest.approx(0.0013, abs=0.0003)  # published 0.13%
    assert r["coverage_100mm"] == pytest.approx(0.109, abs=0.003)  # published 10.9%


def test_median_spacing(world):
    pts, _, _, tree = world
    nn = tree.query(pts, k=2)[0][:, 1]
    assert np.median(nn) == pytest.approx(0.020, abs=0.001)  # published 20 mm


def test_rms_definitions(world):
    """Point-to-mesh RMS is a few mm; the published ~20 mm is the sample-to-cloud RMS over matches <=100 mm."""
    import trimesh

    pts, mesh, samples, tree = world
    sub = pts[np.random.default_rng(SEED).choice(len(pts), 5000, replace=False)]
    d = trimesh.proximity.closest_point(mesh, sub)[1]
    p2m_rms = float(np.sqrt(np.mean(d**2)))
    assert 0.002 < p2m_rms < 0.005  # measured ~3.4 mm, nowhere near 20 mm
    ds = tree.query(samples)[0]
    near = ds[ds <= 0.1]
    assert float(np.sqrt(np.mean(near**2))) == pytest.approx(0.020, abs=0.002)


def test_small_full_stop_low_coverage(world):
    """Low coverage is footprint-limited, not a scorer bug: few points, small bounds, points on the surface."""
    import trimesh

    if not SMALL.exists():
        pytest.skip("small_full_stop cloud not present")
    _, mesh, samples, _ = world
    cloud = read_ply(SMALL)[0].astype(float)
    r = score_cloud(cloud, mesh, N_SAMPLES, rng=np.random.default_rng(SEED))
    assert r["coverage_3mm"] < 0.01 and r["coverage_100mm"] < 0.01
    assert np.ptp(cloud[:, 2]) < 3.0  # thin z slab, mesh is 17 m tall
    d = trimesh.proximity.closest_point(mesh, cloud[:: len(cloud) // 5000])[1]
    assert np.sqrt(np.mean(d**2)) < 0.003  # points that exist are accurate
    assert len(cloud) * 0.0022**2 < 0.01 * mesh.area  # point count x spacing^2 is under 1% of surface area
