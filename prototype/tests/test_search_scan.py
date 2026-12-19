import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "prototype"))
from simcore import World  # noqa: E402
import search_scan as ss  # noqa: E402

REPORT = ROOT / "prototype" / "experiments" / "results" / "search_scan_tests.json"
_log = {"tests": {}, "ray_counts": {}}


@pytest.fixture(autouse=True)
def _record(request):
    before = request.session.testsfailed
    yield
    if request.node.name != "test_zz_write_report":
        _log["tests"][request.node.name] = "failed" if request.session.testsfailed > before else "passed"


@pytest.fixture(scope="module")
def world():
    hangar = trimesh.creation.box(extents=(40, 40, 20))
    hangar.apply_translation((0, 0, 10))          # floor z=0, ceiling z=20
    cube = trimesh.creation.box(extents=(1, 1, 1))
    cube.apply_translation((0, 0, 0.5))           # top at z=1
    return World(hangar, cube)


def test_top_down_cube(world):
    xy = np.array([[0, 0], [0.4, -0.4], [3, 3]], float)
    o = np.column_stack([xy, np.full(3, 10.0)])
    r = ss.search_scan(world, o, [[0, 0, -1]], 30)
    assert not r.no_hit.any()
    assert np.allclose(r.points[:2, 2], 1.0) and np.isclose(r.points[2, 2], 0.0)
    assert np.allclose(r.distances[:2], 9.0)
    _log["ray_counts"]["top_down_cube"] = 3


def test_tilted_rays(world):
    ang = np.deg2rad(30)
    d = np.array([[np.sin(ang), 0, -np.cos(ang)]])
    o = np.array([[-5 * np.tan(ang) * 0 - (9 * np.tan(ang)), 0, 10.0]])  # hits (0,0,1)
    r = ss.search_scan(world, o, d, 30)
    assert np.allclose(r.points[0], [0, 0, 1], atol=1e-6)
    assert np.isclose(r.distances[0], 9 / np.cos(ang))
    _log["ray_counts"]["tilted"] = 1


def test_range_limit_and_no_hit(world):
    o = [[0, 0, 10]]
    far = ss.search_scan(world, o, [[0, 0, -1]], 5.0)   # cube at 9 m
    assert far.no_hit[0] and far.triangle_ids[0] == -1
    assert np.isclose(far.distances[0], 5.0) and np.allclose(far.points[0], [0, 0, 5])
    edge = ss.search_scan(world, o, [[0, 0, -1]], 9.01)
    assert not edge.no_hit[0]
    sky = ss.search_scan(world, [[10, 10, 19.9]], [[0, 0, 1]], 0.05)
    assert sky.no_hit[0]
    _log["ray_counts"]["range_and_no_hit"] = 3


def test_mixed_batch_alignment(world):
    o = np.array([[0, 0, 10], [0, 0, 10], [3, 3, 10]], float)
    d = np.array([[0, 0, -1], [0, 0, 1], [0, 0, -1]], float)
    r = ss.search_scan(world, o, d, 6.0)   # ray0: cube 9m>6 no hit; ray1 ceiling 10m>6; ray2 floor 10m
    assert r.no_hit.all()
    r = ss.search_scan(world, o, d, 10.5)
    assert list(r.no_hit) == [False, False, False]
    assert np.allclose(r.points[:, 2], [1, 20, 0])
    _log["ray_counts"]["mixed"] = 6


def test_deterministic_seed(world):
    o = np.tile([[0, 0, 10.0]], (50, 1))
    d = np.tile([[0, 0, -1.0]], (50, 1))
    a = ss.search_scan(world, o, d, 30, sigma=0.01, seed=7)
    b = ss.search_scan(world, o, d, 30, sigma=0.01, seed=7)
    c = ss.search_scan(world, o, d, 30, sigma=0.01, seed=8)
    assert np.array_equal(a.distances, b.distances)
    assert not np.array_equal(a.distances, c.distances)
    assert 0 < np.std(a.distances) < 0.03 and abs(a.distances.mean() - 9) < 0.01
    z = ss.search_scan(world, o, d, 30, sigma=0.0, seed=7)
    assert np.allclose(z.distances, 9.0)
    _log["ray_counts"]["seeds"] = 50 * 4


def test_noise_only_on_hits_and_clipped(world):
    o = np.array([[0, 0, 10], [10, 10, 10]], float)
    r = ss.search_scan(world, o, [[0, 0, 1]], 5.0, sigma=0.5, seed=1)
    assert r.no_hit.all() and np.allclose(r.distances, 5.0)
    _log["ray_counts"]["noise_nohit"] = 2


def test_pose_api_uses_estimated_poses_only(world):
    for fn in (ss.search_scan, ss.search_scan_poses):
        assert "actual_pose" not in inspect.signature(fn).parameters
    assert "actual_pose" not in Path(ss.__file__).read_text()
    T = np.eye(4)
    T[:3, 3] = [0, 0, 10]
    T[:3, :3] = np.diag([1, -1, -1])           # sensor z axis points down
    r = ss.search_scan_poses(world, [T, T], [[0, 0, 1], [0.0, 0.0, 1.0]], 30)
    assert len(r.points) == 4 and np.allclose(r.points[:, 2], 1.0)
    T2 = T.copy()
    T2[0, 3] = 3                                # estimate shifted: lands on floor, not cube
    r2 = ss.search_scan_poses(world, [T2], [[0, 0, 1]], 30)
    assert np.isclose(r2.points[0, 2], 0.0)
    _log["ray_counts"]["poses"] = 5


def test_bad_input(world):
    with pytest.raises(ValueError):
        ss.search_scan(world, [[0, 0, 0]], [[0, 0, 0]], 10)
    with pytest.raises(ValueError):
        ss.search_scan(world, [[0, 0, 0]], [[0, 0, 1]], 0)


def test_zz_write_report():
    # Runs last (file order). Records the real pass state of every test above.
    names = [n for n in globals() if n.startswith("test_") and n != "test_zz_write_report"]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({
        "module": "prototype/search_scan.py",
        "tests_run": names,
        "ray_counts": _log["ray_counts"],
        "total_rays": sum(_log["ray_counts"].values()),
        "note": "written by the last test of a pytest run",
        "results": _log["tests"],
        "all_passed": bool(_log["tests"]) and all(v == "passed" for v in _log["tests"].values()),
    }, indent=2))

