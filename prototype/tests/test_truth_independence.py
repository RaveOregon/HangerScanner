"""Exercise the default runner's search-to-plan boundary on a small synthetic scene."""
from copy import deepcopy

import numpy as np
import pytest
import trimesh

from prototype import integration as I
from prototype.planner import SearchResult


CUBE = "small_cube_x1"
RAYS = 3000


@pytest.fixture
def scene(monkeypatch):
    # Inward-facing room with a floor at z=0. Nearby stations see the cube at low ray counts.
    room = trimesh.creation.box(extents=(12, 12, 8))
    room.apply_translation([0, 0, 4])
    room.invert()
    cfg = I.load_config()
    with monkeypatch.context() as m:
        m.setattr(trimesh, "load", lambda *a, **kw: room)
        sim = I.Simulator(cfg, CUBE)
    return sim, cfg


def _move_cube(sim, centre):
    cube = sim.object_mesh.copy()
    cube.apply_translation(np.asarray(centre) - cube.bounds.mean(axis=0))
    sim.object_mesh = cube
    sim.world = I.World(sim.hangar_mesh, cube)


def test_tls_station_choice_uses_only_the_map(scene):
    sim, cfg = scene

    def stations():
        log = []
        I.search(sim, cfg, np.random.default_rng(11), RAYS, log)
        return next(e["stations"] for e in log if e["event"] == "search_coarse")

    sim.world = sim._empty
    expected = stations()
    _move_cube(sim, expected[0])
    assert sim.world.clearance(expected[0]) < 1 <= sim._empty.clearance(expected[0])
    assert stations() == expected


@pytest.fixture
def replay(scene, monkeypatch):
    """Record both real searches once. Replay independent copies, including the occupancy grid."""
    sim, cfg = scene
    log = []
    found = I.search(sim, cfg, np.random.default_rng(11), RAYS, log)
    assert found.found
    stations = next(e["stations"] for e in log if e["event"] == "search_coarse")
    sweep_log = list(log)
    sweep = I.second_search_fn(sim, cfg, found, stations, 11, None, sweep_log, tls_rays=RAYS)
    assert sweep[1]["stats"]["sweep"]["rays_cast"] > 0

    def search(sim, cfg, rng, n_rays, log_out):
        log_out.extend(deepcopy(log))
        return deepcopy(found)

    def second_search(sim, cfg, found, stations, seed, ray_budget, log_out, tls_rays=RAYS):
        log_out.extend(deepcopy(sweep_log[len(log):]))
        return deepcopy(sweep)

    monkeypatch.setattr(I, "Simulator", lambda *a, **kw: sim)
    monkeypatch.setattr(I, "search", search)
    monkeypatch.setattr(I, "second_search_fn", second_search)
    return sim


def _snapshot(path, duration):
    # Copy values, including dwell/staging/parking, so a later in-place edit cannot pass.
    return {
        "views": list(path.view_idx),
        "routes": {k: np.asarray(v).tolist() for k, v in path.polylines.items()},
        "schedule": [(q.sensor_id, q.t, q.capturing, q.standoff, q.pose.tolist()) for q in path],
        "duration": duration,
    }


def _deny_truth(m, sim):
    def forbidden(*args, **kwargs):
        pytest.fail("simulator truth accessed before the plan was frozen")

    # The empty world and map_cable_clear remain available. Block the whole live world,
    # including its clearance, raycast and combined mesh, once sensor data is recorded.
    for name in ("world", "object_mesh"):
        m.setattr(type(sim), name, property(forbidden), raising=False)
    m.setattr(I, "object_mesh", forbidden)
    m.setattr(I, "_TruthOracle", forbidden, raising=False)
    m.setattr(I.safety_eval.TruthSafety, "__init__", forbidden)
    for cls in (I.sensors.Capture, SearchResult, type(sim)):
        m.setattr(cls, "actual_pose", property(forbidden), raising=False)


def _run_and_check_plan(sim, out, monkeypatch, guard=False):
    # Calling plan() directly would miss an oracle constructed by the driver.
    plan, capture = I.plan, sim.capture
    frozen, attempted = [], []
    with monkeypatch.context() as m, monkeypatch.context() as guards:
        if guard:
            _deny_truth(guards, sim)

        def record(*args, **kwargs):
            assert not frozen, "the runner replanned after seeing truth"
            path, duration = plan(*args, **kwargs)
            assert path.view_idx and path.polylines and duration > 0
            frozen.append((path, duration, _snapshot(path, duration)))
            guards.undo()  # simulator collision detection and scoring may use truth now
            return path, duration

        def observe_capture(sensor, nominal_pose, velocity, t, *args, **kwargs):
            attempted.append((sensor.sensor_id, t, nominal_pose.tolist()))
            return capture(sensor, nominal_pose, velocity, t, *args, **kwargs)

        m.setattr(I, "plan", record)
        m.setattr(sim, "capture", observe_capture)
        try:
            result = I.run(object_id=CUBE, mode="stop_and_go", output_dir=out, seed=11,
                           tls_rays=RAYS, max_rays=RAYS, score_samples=1000)
        except I.UnsafeRouteError:
            if not frozen:
                raise
            result = None

    (path, duration, before), = frozen
    assert _snapshot(path, duration) == before, "truth evaluation edited the frozen plan"
    # Small has one sensor per unit with identity offset. Detect filtering on a copy too.
    expected = [(uid, t, pose) for uid, t, active, _, pose in before["schedule"] if active]
    assert attempted == expected[:len(attempted)], "execution departed from the frozen schedule"
    if result is not None and len(attempted) < len(expected):
        assert result["mission_failed"] and result["failure_reasons"], "unreported early stop"
    return before


def test_same_observations_same_plan_after_object_moves(replay, tmp_path, monkeypatch):
    original = _run_and_check_plan(replay, tmp_path / "original", monkeypatch)
    # Force a truth collision at an accepted eye. A distant replacement can leave a
    # leaking oracle's decisions unchanged and give a false pass.
    first = original["views"][0]
    eye = np.asarray(original["schedule"][first][-1])[:3, 3]
    _move_cube(replay, eye)
    changed = _run_and_check_plan(replay, tmp_path / "moved", monkeypatch)
    assert changed == original


def test_planning_finishes_with_truth_forbidden(replay, tmp_path, monkeypatch):
    _run_and_check_plan(replay, tmp_path, monkeypatch, guard=True)
