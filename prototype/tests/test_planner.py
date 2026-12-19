import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype.planner import STANDOFFS, SmallPlanner, ViewPose, balance_units, unit_time  # noqa: E402

HANGAR = {"bounds_min": [0, 0, 0], "bounds_max": [40, 30, 12]}


def cap(points, pose=None, sid="tls0"):
    return {"sensor_id": sid, "points_sensor": np.asarray(points, float),
            "pose": np.eye(4) if pose is None else pose, "timestamp": 0.0,
            "sensor_type": "tls", "actual_pose": np.eye(4) * 99}


def synthetic_scene():
    rng = np.random.default_rng(0)
    g = np.meshgrid(np.arange(10, 20, 0.2), np.arange(10, 14, 0.2), np.arange(2, 5, 0.2))
    blob = np.stack([a.ravel() for a in g], axis=1)  # foreground box
    floor = np.c_[rng.uniform(0, 40, (300, 2)), np.zeros(300)]
    wall = np.c_[np.full(200, 39.95), rng.uniform(0, 30, 200), rng.uniform(0, 12, 200)]
    stray = rng.uniform([30, 3, 2], [30.1, 3.1, 2.1], (5, 3))  # too small
    return [cap(np.vstack([blob, floor, wall, stray]))]


def test_foreground_finds_box_only():
    r = SmallPlanner(HANGAR).extract_foreground(synthetic_scene())
    assert r.found
    assert np.all(r.bbox_min >= [9.9, 9.9, 1.9]) and np.all(r.bbox_max <= [20.1, 14.1, 5.1])
    assert len(r.points) == 50 * 20 * 15


def test_foreground_uses_estimated_pose_not_actual():
    pts = np.array([[0, 0, 0]] * 30, float) + np.random.default_rng(1).normal(0, 0.02, (30, 3))
    pose = np.eye(4)
    pose[:3, 3] = [15, 12, 3]
    c = cap(pts, pose)
    c["actual_pose"] = np.eye(4)  # would put it on the floor corner
    r = SmallPlanner(HANGAR).extract_foreground([c])
    assert np.allclose(r.centroid, [15, 12, 3], atol=0.1)


def test_empty_scene():
    r = SmallPlanner(HANGAR).extract_foreground([cap(np.zeros((10, 3)))])
    assert not r.found
    assert SmallPlanner(HANGAR).plan_views(r) == []


def test_canonical_layout():
    lay = SmallPlanner(HANGAR).canonical_layout()
    ids = [s["sensor_id"] for s in lay]
    assert len(lay) == 8 and len(set(ids)) == 8
    assert sum(s["kind"] == "tls" for s in lay) == 1
    assert sum(s["kind"] == "fine" and s["unit"] == "crane" for s in lay) == 2
    assert sum(s["kind"] == "fine" and s["unit"] == "ground" for s in lay) == 4
    assert sum(s["kind"] == "tracker" for s in lay) == 1


def test_view_poses_standoffs_and_geometry():
    p = SmallPlanner(HANGAR)
    r = p.extract_foreground(synthetic_scene())
    views = p.plan_views(r)
    assert {v.standoff for v in views} == set(STANDOFFS)
    assert {v.unit for v in views} == {"crane", "ground"}
    assert {v.sensor_id for v in views if v.unit == "ground"} == {f"ground{i}" for i in range(4)}
    for v in views:
        assert v.pose.shape == (4, 4)
        assert np.allclose(v.pose[:3, :3] @ v.pose[:3, :3].T, np.eye(3), atol=1e-9)
    top = [v for v in views if v.kind == "top" and v.standoff == 0.4]
    assert top and all(abs(v.pose[2, 3] - (r.bbox_max[2] + 0.4)) < 1e-9 for v in top)
    assert all(v.pose[2, 2] < -0.99 for v in top)  # looking down
    under = [v for v in views if v.kind == "underside"]
    assert under and all(v.pose[2, 2] > 0.99 for v in under)  # looking up
    assert all(abs(v.pose[2, 3] - (r.bbox_min[2] - v.standoff)) < 1e-9 for v in under)


def test_paths_continuous_vs_stop_and_go():
    p = SmallPlanner(HANGAR, travel_speed=1.0, dwell_s=3.0)
    views = [v for v in p.plan_views(p.extract_foreground(synthetic_scene()))
             if v.sensor_id == "crane0" and v.standoff == 2.0]
    assert len(views) >= 2
    cont = p.plan_path(views, "continuous")
    sng = p.plan_path(views, "stop_and_go")
    for path in (cont, sng):
        ts = [q.t for q in path]
        assert ts == sorted(ts) and ts[0] == 0.0
    assert len(cont) >= len(views)
    # stop-and-go adds a dwell per view, so it takes longer
    dwell_total = 3.0 * len(views)
    assert p.total_time(sng) == pytest.approx(p.total_time(cont) + dwell_total - 0.0, abs=1e-6)
    with pytest.raises(ValueError):
        p.plan_path(views, "bogus")


def _vp(unit, x, y=0.0, z=1.0):
    pose = np.eye(4)
    pose[:3, 3] = [x, y, z]
    return ViewPose(unit, 1.0, pose, f"{unit}0")


def test_per_unit_settle_crane_vs_ground():
    p = SmallPlanner(HANGAR, travel_speed=1.0, dwell_s=5.0, ground_dwell_s=0.6)
    for unit, dwell in (("crane", 5.0), ("ground", 0.6)):
        path = p.plan_path([_vp(unit, 0.0), _vp(unit, 10.0)], mode="stop_and_go")
        assert SmallPlanner.total_time(path) == pytest.approx(10.0 + 2 * dwell)
    assert SmallPlanner(HANGAR, dwell_s=3.0).dwell_for(_vp("ground", 0)) == 3.0  # None falls back


def test_balance_units_by_time_not_count():
    # 20 views clustered on x in [0, 2], 4 views spread far on x in [100, 400]: equal counts overload unit 1
    views = [_vp("ground", 0.1 * i) for i in range(20)] + [_vp("ground", 100.0 * k) for k in range(1, 5)]
    n = len(views)
    srt = sorted(views, key=lambda v: v.pose[0, 3])
    equal = [unit_time(srt[:12], 0.6, 0.5), unit_time(srt[12:], 0.6, 0.5)]
    out, times = balance_units(views, 2, "ground", 0.6, 0.5)
    assert len(out) == n and {v.sensor_id for v in out} == {"ground0", "ground1"}
    assert max(times) < max(equal)
    counts = [sum(v.sensor_id == f"ground{u}" for v in out) for u in range(2)]
    assert counts[0] != counts[1]  # balanced by time, so counts differ
    assert times == pytest.approx([unit_time([v for v in out if v.sensor_id == f"ground{u}"], 0.6, 0.5)
                                   for u in range(2)])
