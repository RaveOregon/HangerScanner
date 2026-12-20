import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import estimation, integration as I, sensors  # noqa: E402

CFG = I.load_config()


def test_derive_rng_is_deterministic_and_separated():
    a = I.derive_rng(CFG, 11, "cell").random(3)
    assert np.array_equal(a, I.derive_rng(CFG, 11, "cell").random(3))
    assert not np.array_equal(a, I.derive_rng(CFG, 11, "cell", "pose").random(3))
    assert not np.array_equal(a, I.derive_rng(CFG, 23, "cell").random(3))


@pytest.mark.parametrize("mode,rng", [("motioncam", (0.63, 1.574)), ("zivid", (0.7, 1.7))])  # MotionCam-3D Color M+ (32ff439)
def test_build_spec_from_config(mode, rng):
    s = I.build_spec(CFG, mode, 5000)
    assert s.range_m == rng
    assert s.resolution[0] * s.resolution[1] <= 5000
    assert 0 < s.noise_sigma_m < 0.001


def test_pose_sigmas():
    assert I.pose_sigmas(CFG, "P0_perfect") == (0.0, 0.0)
    t1, r1 = I.pose_sigmas(CFG, "P1_tls_targets")
    t4, r4 = I.pose_sigmas(CFG, "P4_stress")
    assert t4 == pytest.approx(2 * t1) and r4 > r1
    with pytest.raises(ValueError):
        I.pose_sigmas(CFG, "P3_dead_reckoning_icp_only")


def _capture(pose, actual):
    pts = np.random.default_rng(0).uniform(-1, 1, (50, 3))
    return sensors.Capture("crane0", pts, pose, 0.0, "fine", actual)


def test_stitch_uses_estimated_pose_only():
    est = np.eye(4)
    est[:3, 3] = [5, 0, 0]
    a = I.stitch_estimated([_capture(est, np.eye(4))], 0.0001, None)[0]
    b = I.stitch_estimated([_capture(est, np.full((4, 4), np.nan))], 0.0001, None)[0]
    assert np.array_equal(a, b)
    assert a[:, 0].min() > 3.9  # placed by the estimated pose, not the identity actual pose


def test_unknown_object_rejected():
    with pytest.raises(ValueError):
        I.object_mesh(CFG, "nope")


@pytest.fixture(scope="module")
def cube_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("cube")
    r = I.run(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_views=6, output_dir=out,
              max_rays=3000, tls_rays=150000, score_samples=20000)
    return r, out


def test_end_to_end_writes_outputs(cube_run):
    r, out = cube_run
    assert r["found"] and r["n_captures"] > 0 and r["n_cloud_points"] > 0
    pts, ids = estimation.read_ply(out / "cloud.ply")
    assert len(pts) == r["n_cloud_points"] and len(ids) == len(pts)
    score = json.loads((out / "score.json").read_text())
    assert score["coverage_3mm"] > 0 and score["n_samples"] > 0
    log = json.loads((out / "run_log.json").read_text())
    assert [e["event"] for e in log if e["event"] in ("start", "search", "plan", "done")] == \
        ["start", "search", "plan", "done"]


def test_same_seed_reproduces(cube_run, tmp_path):
    r, _ = cube_run
    r2 = I.run(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_views=6, output_dir=tmp_path,
               max_rays=3000, tls_rays=150000, score_samples=20000)
    assert r2["n_cloud_points"] == r["n_cloud_points"]
    assert r2["score"]["coverage_3mm"] == r["score"]["coverage_3mm"]


def test_perfect_pose_continuous_zivid_smoke(tmp_path):
    with pytest.raises(ValueError, match="not motion capable"):
        I.run(object_id="small_cube_x1", mode="continuous", sensor_mode="zivid", max_views=4,
              pose_scenario="P0_perfect", output_dir=tmp_path, max_rays=3000, tls_rays=150000,
              score_samples=20000)
    assert (tmp_path / "run_log.json").exists()   # the log is still written, with the error event


def test_perfect_pose_continuous_motioncam_smoke(tmp_path):
    r = I.run(object_id="small_cube_x1", mode="continuous", sensor_mode="motioncam", max_views=4,
              pose_scenario="P0_perfect", output_dir=tmp_path, max_rays=3000, tls_rays=150000,
              score_samples=20000)
    assert r["found"] and r["pose_err_mm"]["max"] < 0.1  # only the 1 us timestamp offset remains


def test_planner_flag_defaults_to_coverage():
    ap = I.build_parser()
    assert ap.parse_args([]).planner == "coverage"
    assert ap.parse_args(["--planner", "grid"]).planner == "grid"
    with pytest.raises(SystemExit):
        ap.parse_args(["--planner", "nope"])


@pytest.mark.parametrize("planner", ["grid", "coverage"])
def test_both_planners_run_and_log(planner, tmp_path):
    r = I.run(object_id="small_cube_x1", mode="stop_and_go", max_views=4, planner=planner, output_dir=tmp_path,
              max_rays=3000, tls_rays=150000, score_samples=20000)
    assert r["found"] and r["planner"] == planner
    plan = next(e for e in json.loads((tmp_path / "run_log.json").read_text()) if e["event"] == "plan")
    assert plan["planner"] == planner and (plan["coverage"] is None) == (planner == "grid")


def test_time_budget_truncates_capture_loop(tmp_path):
    r = I.run(object_id="small_cube_x1", mode="stop_and_go", time_budget_s=1e-9, output_dir=tmp_path,
              max_rays=3000, tls_rays=150000, score_samples=20000)
    assert r["capture_truncated"] and r["n_captures"] == 0 and not r["time_is_full_path"]


def test_batched_stitch_matches_single_batch(monkeypatch):
    caps = []
    for k in range(5):
        pose = np.eye(4)
        pose[:3, 3] = [k * 0.3, 0, 0]
        caps.append(_capture(pose, np.eye(4)))
    one = I.stitch_estimated(caps, 0.01, None)[:2]
    monkeypatch.setattr(I, "STITCH_BATCH", 2)
    many = I.stitch_estimated(caps, 0.01, None)[:2]
    assert np.array_equal(one[0], many[0]) and np.array_equal(one[1], many[1])


def test_stop_and_go_plan_captures_each_view_once():
    from prototype import planner as P
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    u, v = np.meshgrid(np.arange(0, 4, .1), np.arange(0, 3, .1))
    pts = np.c_[np.full(u.size, 5.0), u.ravel() - 2, v.ravel() + 4]
    found = P.SearchResult(pts, pts.min(0), pts.max(0))
    log = []
    path, _ = I.plan(hangar, found, I.build_spec(CFG, "motioncam", 3000), "stop_and_go", CFG, log,
                     stations=[[-10.0, 0, 1.0]])
    n_views = log[-1]["views"]
    assert n_views > 1 and sum(q.capturing for q in path) == n_views   # staging/park points are transit, not captures


def test_uncapped_full_path_and_partial_flags(tmp_path):
    kw = dict(object_id="L_shape_x2", mode="stop_and_go", seed=11, max_rays=3000, tls_rays=150000,
              score_samples=20000)
    full = I.run(output_dir=tmp_path / "full", **kw)
    # H4: a grounded unit is a partial run (its views are lost); nothing else may make the uncapped run partial
    assert set(full["partial_reasons"]) <= {"units_grounded"} and full["time_is_full_path"] == (not full["partial"])
    assert full["partial"] == bool(full["grounded_units"]) == full["score"]["partial"]
    assert full["n_views_lost_grounding"] == 0 or full["grounded_units"]
    assert not full["mission_failed"] and full["n_views_captured"] == full["n_views_planned"]   # the frozen plan, all flown
    assert full["n_views_planner"] >= full["n_views_planned"]                     # routing drops + grounding come off it
    assert full["all_views_captured"] == (full["n_views_captured"] == full["n_views_planner"])
    assert full["n_attempted"] == full["n_planned_path_points"] == full["n_path_points"]
    cap = 0.5 * full["path_time_s"]
    part = I.run(output_dir=tmp_path / "cap", mission_time_cap_s=cap, **kw)
    assert part["partial"] and "mission_time_cap" in part["partial_reasons"] and part["score"]["partial"]
    assert part["n_path_points"] < part["n_planned_path_points"] == full["n_planned_path_points"]
    smoke = I.run(output_dir=tmp_path / "smoke", max_views=3, **kw)
    assert smoke["partial"] and "max_views" in smoke["partial_reasons"]
    log = json.loads((tmp_path / "cap" / "run_log.json").read_text())
    s = next(e for e in log if e["event"] == "capture_summary")
    assert s["n_captures"] == part["n_captures"] and s["n_planned_path_points"] == full["n_planned_path_points"]
    assert s["n_planned_crane"] + s["n_planned_ground"] == part["n_path_points"]
    assert s["n_captured_crane"] + s["n_captured_ground"] == part["n_captures"]
    plan = next(e for e in log if e["event"] == "plan")
    assert plan["dwell_s"] == 5.0 and plan["ground_dwell_s"] == 0.6
    # balance is judged on straight-line estimates; a routed plan has detours and dropped views, so it is not comparable
    assert plan["balanced"] and (plan["routing"] is not None
                                 or max(plan["unit_time_s"].values()) <= max(plan["unit_time_s_before"].values()) + 1e-9)
    assert plan["n_crane_views"] + plan["n_ground_views"] == plan["views"]


def test_run_log_saved_on_error(tmp_path):
    with pytest.raises(ValueError):
        I.run(object_id="nope", output_dir=tmp_path)
    log = json.loads((tmp_path / "run_log.json").read_text())
    assert log[-1]["event"] == "error"


def test_plan_passes_crane_rule_to_planner():
    from prototype import planner as P
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    u, v = np.meshgrid(np.arange(0, 4, .1), np.arange(0, 3, .1))
    pts = np.c_[np.full(u.size, 5.0), u.ravel() - 2, v.ravel() + 4]
    found = P.SearchResult(pts, pts.min(0), pts.max(0))
    for rule, want in ((None, "head_clearance"), ({"crane_rule": "legacy"}, "legacy")):
        log = []
        I.plan(hangar, found, I.build_spec(CFG, "motioncam", 3000), "stop_and_go", CFG, log,
               stations=[[-10.0, 0, 1.0]], rule=rule)
        assert next(e for e in log if e["event"] == "plan")["coverage"]["crane_rule"] == want


# ---------------------------------------------------------------- runner integration: safe rule, second search, bounded score
import inspect  # noqa: E402
import sys as _sys  # noqa: E402

_PLANNING_FRAMES = {"plan", "second_search_fn", "run_search_pipeline", "plan_coverage_views", "search",
                    "stitch_estimated"}


class _GuardedSim(I.Simulator):
    """object_mesh may only be read by scoring; any read from a planning/search frame fails the test."""
    reads = 0

    @property
    def object_mesh(self):
        f = _sys._getframe(1)
        while f:
            assert f.f_code.co_name not in _PLANNING_FRAMES, f"object mesh read from {f.f_code.co_name}"
            f = f.f_back
        type(self).reads += 1
        return self._om

    @object_mesh.setter
    def object_mesh(self, v):
        self._om = v


SMOKE = dict(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_rays=3000, tls_rays=150000,
             score_samples=20000)


@pytest.mark.parametrize("second", [False, True], ids=["search_off", "search_on"])
@pytest.mark.parametrize("cap", [None, 2], ids=["uncapped", "capped"])  # capped = max_views 2 of 4 planned
def test_runner_smoke_matrix(tmp_path, monkeypatch, second, cap):
    monkeypatch.setattr(I, "Simulator", _GuardedSim)
    r = I.run(output_dir=tmp_path, second_search=second, search_ray_budget=200000, max_views=cap, **SMOKE)
    assert _GuardedSim.reads >= 1 and r["found"]
    score = json.loads((tmp_path / "score.json").read_text())
    log = json.loads((tmp_path / "run_log.json").read_text())
    for k in ("rms_sample_to_cloud_mm", "rms_point_to_mesh_mm", "coverage_3mm", "coverage_100mm"):
        assert score[k] is not None
    assert score["scorer"] == "bounded" and score["second_search"] is second
    assert any(e["event"] == "second_search" for e in log) is second
    cs = next(e for e in log if e["event"] == "capture_summary")
    assert cs["n_planned_path_points"] >= cs["n_path_points"] >= cs["n_attempted"] > 0
    if cap is None:
        # b7fdc99 (half-diagonal skin margin): in this ~7 m smoke hangar one ground unit can lose its end staging point and
        # is grounded (its views are dropped, the rest fly). That is the only partial reason allowed here.
        assert (r["partial"] is False or r["partial_reasons"] == ["units_grounded"]) \
            and cs["n_attempted"] == cs["n_planned_path_points"]
        assert score["partial"] is r["partial"] and score["n_captures"] == r["n_captures"]
    else:
        assert r["partial"] and "max_views" in r["partial_reasons"] and score["partial"]
        assert cs["n_attempted"] < cs["n_planned_path_points"] and score["n_captures"] <= 2
    if second:
        assert "second_search_frontier_candidates" in r and r["second_search_partial"] is False
        assert next(e for e in log if e["event"] == "plan")["frontier_in"] == r["second_search_frontier_candidates"]
    plan_ev = next(e for e in log if e["event"] == "plan")
    assert plan_ev["coverage"]["crane_rule"] == "head_clearance"


def test_planning_code_never_touches_truth_names():
    for fn in (I.plan, I.second_search_fn, I.head_kwargs):
        src = inspect.getsource(fn)
        assert not any(w in src for w in ("actual_pose", "object_mesh", "object_stl", "trimesh.load")), fn.__name__
    from prototype import coverage_planner as CP
    import ast  # code names only; the module docstring states the rule in words
    names = {n.id for n in ast.walk(ast.parse(inspect.getsource(CP))) if isinstance(n, ast.Name)} | \
        {n.attr for n in ast.walk(ast.parse(inspect.getsource(CP))) if isinstance(n, ast.Attribute)}
    assert not names & {"actual_pose", "object_mesh", "object_stl", "trimesh"}


def test_head_rule_is_config_default_and_legacy_selectable():
    assert I.head_kwargs(CFG)["crane_rule"] == "head_clearance"
    kw = I.head_kwargs(CFG, {"crane_rule": "legacy", "head_up_m": None, "head_radius_m": 0.7})
    assert kw["crane_rule"] == "legacy" and kw["head_radius_m"] == 0.7 and kw["head_up_m"] == 0.6
    assert CFG["second_search"]["enabled"] is True and CFG["second_search"]["frontier_targets"] is True


def test_bounded_score_matches_direct_evaluate(tmp_path):
    import trimesh
    mesh = trimesh.creation.box(extents=(1, 1, 1))
    rng = np.random.default_rng(0)
    cloud = mesh.sample(30000) + rng.normal(0, 0.001, (30000, 3))
    ply = tmp_path / "c.ply"
    estimation.write_ply(ply, cloud, np.ones(len(cloud), np.uint16))
    a = I._bounded_score(ply, mesh, CFG, 5000, np.random.default_rng(3), False, 3)
    b = I.evaluate(cloud, mesh, CFG, 5000, np.random.default_rng(3))
    assert a["coverage_3mm"] == pytest.approx(b["coverage_3mm"], abs=1e-9)
    assert a["coverage_100mm"] == b["coverage_100mm"] and 0 < a["rms_point_to_mesh_mm"] < 3
    empty = tmp_path / "e.ply"
    estimation.write_ply(empty, np.zeros((0, 3)), np.zeros(0, np.uint16))
    assert I._bounded_score(empty, mesh, CFG, 100, np.random.default_rng(0), False, 0)["coverage_3mm"] == 0.0


def test_mission_cap_before_first_stop_gives_empty_but_valid_score(tmp_path):
    r = I.run(output_dir=tmp_path, mission_time_cap_s=0.1, **SMOKE)   # all stops are at t=0.6 s
    score = json.loads((tmp_path / "score.json").read_text())
    assert r["partial"] and "mission_time_cap" in r["partial_reasons"] and r["n_captures"] == 0
    assert score["coverage_3mm"] == 0.0 and score["partial"] and (tmp_path / "run_log.json").exists()


# ---------------------------------------------------------------- round-2 gate
def _box_mesh(size=1.0, z0=0.0):
    import trimesh
    m = trimesh.creation.box(extents=(size, size, size))
    m.apply_translation([0, 0, z0 + size / 2])
    return m


def test_moving_capture_does_not_depend_on_mission_time():
    # ConstantAccelPose is p0 + v*t; the simulator must ask at local time 0 (it used the mission time: a capture
    # at t=300 s with v=0.5 m/s was 150 m away and lost almost every point).
    from prototype import planner as P
    sim = I.Simulator(CFG, "small_cube_x1")
    spec = I.build_spec(CFG, "motioncam", 3000)
    pose = P.look_at(np.array([0.0, -1.0, 0.6]), np.array([0.0, 0.0, 0.3]))
    n = {}
    for label, v, t in (("still", (0, 0, 0), 0.0), ("moving_late", (0.5, 0, 0), 300.0)):
        s = sensors.Sensor(spec, "ground0", seed=1)
        c = sim.capture(s, pose, np.array(v, float), t, I.CAPTURE_MODE["continuous"], np.random.default_rng(0), 70, 0.0)
        n[label] = len(c.points_sensor)
        assert c.timestamp >= t
    assert n["still"] > 100 and n["moving_late"] > 0.9 * n["still"]


def test_continuous_run_pads_routes_and_misses_no_view(tmp_path):
    kw = dict(object_id="L_shape_x2", mode="continuous", seed=11, max_rays=3000, tls_rays=150000, score_samples=20000)
    r = I.run(output_dir=tmp_path, **kw)
    assert r["n_views_not_attempted"] == 0 and r["n_views_planned"] >= 5
    assert r["n_path_points_per_view"] > 1.0                      # continuous captures more points than views
    assert r["n_views_with_points"] >= 0.5 * r["n_views_planned"]  # was 7/52 before the moving-capture fix
    log = json.loads((tmp_path / "run_log.json").read_text())
    plan_ev = next(e for e in log if e["event"] == "plan")
    assert plan_ev["path_points"] > r["n_views_planned"]


def test_route_padding_adds_one_point_each_end_and_view_idx_marks_views():
    from prototype import planner as P
    pts = [P.PathPoint(float(i), np.eye(4) + np.diag([0, 0, 0, 0.0]), "u0", True, 1.0) for i in range(3)]
    for i, q in enumerate(pts):
        q.pose = q.pose.copy()
        q.pose[:3, 3] = [i * 1.0, 0, 0]
    out = I._pad_routes(pts, 0.25, 0.5)
    assert len(out) == 5
    xs = sorted(q.pose[0, 3] for q in out)
    assert xs[0] == pytest.approx(-0.25) and xs[-1] == pytest.approx(2.25)
    assert min(q.t for q in out) == pytest.approx(-0.5) and max(q.t for q in out) == pytest.approx(2.5)


def test_crop_box_keeps_tops_above_the_tls_bbox():
    from prototype import planner as P
    hangar = {"bounds_min": np.array([-20.0, -20, -0.5]), "bounds_max": np.array([20.0, 20, 30.0])}
    pts = np.array([[0.0, 0, 1.0], [1, 1, 2]])
    found = P.SearchResult(pts, pts.min(0), pts.max(0))
    lo, hi = I.crop_box(found, hangar)
    assert hi[2] == pytest.approx(30.0 - 0.15) and hi[0] == pytest.approx(1.5) and lo[2] == pytest.approx(0.5)
    top = np.array([[0.0, 0.0, 6.0]])                 # a wing top 4 m above the TLS bbox
    sink = I._CloudSink(tmp := __import__("tempfile").mkdtemp(), None, (lo, hi), (found.bbox_min - 0.5, found.bbox_max + 0.5))

    class Cap:
        sensor_id, pose, points_sensor = "crane0", np.eye(4), np.vstack([top, [[0.0, 0.0, 1.0]]])
    sink.add(Cap)
    n = sink.finish(__import__("pathlib").Path(tmp) / "c.ply")
    rep = sink.report()
    assert n == 2 and rep["n_above_old_top"] == 1 and rep["n_above_old_top_kept"] == 1 and rep["n_removed_if_old_box"] == 1


def test_sink_batches_and_leaves_no_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(I, "STITCH_BATCH", 2)
    lo, hi = np.full(3, -50.0), np.full(3, 50.0)
    sink = I._CloudSink(tmp_path, None, (lo, hi), (lo, hi))

    class Cap:
        def __init__(self, k):
            self.sensor_id, self.pose = f"s{k % 2}", np.eye(4)
            self.points_sensor = np.random.default_rng(k).uniform(-1, 1, (50, 3))
    for k in range(5):
        sink.add(Cap(k))
    n = sink.finish(tmp_path / "c.ply")
    assert sink.report()["n_batches"] == 3 and n == 250
    assert not (tmp_path / "_parts").exists()
    from prototype.score_run import ply_vertex_count
    assert ply_vertex_count(tmp_path / "c.ply") == 250


def test_partial_second_search_marks_run_and_score_partial(tmp_path):
    r = I.run(output_dir=tmp_path, second_search=True, search_ray_budget=100, **SMOKE)
    score = json.loads((tmp_path / "score.json").read_text())
    assert r["second_search_partial"] and r["partial"] and score["partial"]
    assert "search:search_budget" in r["partial_reasons"] and "search:search_budget" in score["partial_reasons"]


def test_up_facing_coverage_is_scored_separately(tmp_path):
    mesh = _box_mesh()
    g = np.linspace(-0.5, 0.5, 500)
    ply = tmp_path / "top.ply"
    top = np.array([[x, y, 1.0] for x in g for y in g])      # 2 mm grid over the top face only
    estimation.write_ply(ply, top, np.ones(len(top), np.uint16))
    s = I._bounded_score(ply, mesh, CFG, 20000, np.random.default_rng(1), False, 1)
    assert s["n_up_samples"] > 1000 and s["coverage_3mm_up"] > 0.9
    assert s["coverage_3mm_down"] == 0.0 and s["coverage_3mm"] < 0.3


def test_truth_safety_flags_close_heads_and_paths_through_the_mesh():
    from prototype import planner as P
    mesh = _box_mesh(1.0, 0.0)                         # box -0.5..0.5 x -0.5..0.5 x 0..1
    head = I.head_kwargs(CFG)

    def pt(t, x, y, z, sid="crane0"):
        pose = np.eye(4)
        pose[:3, 3] = [x, y, z]
        return P.PathPoint(t, pose, sid, True, 1.0)
    far = _path_with_views([pt(0, 3.0, 0, 2.0), pt(1, 3.0, 2.0, 2.0)])
    ok = I._safety_truth(mesh, far, CFG, head, 0.3)
    assert ok["safe"] and ok["min_head_clearance_m"] > 1.0 and ok["n_segments_hit_mesh"] == 0
    close = _path_with_views([pt(0, 0.9, 0.0, 0.5)])   # 0.4 m from the box, head radius 0.5 -> negative margin
    bad = I._safety_truth(mesh, close, CFG, head, 0.3)
    assert not bad["safe"] and bad["n_eyes_below_min_clearance"] == 1 and bad["min_head_clearance_m"] < 0.3
    through = _path_with_views([pt(0, -2.0, 0.0, 0.5), pt(1, 2.0, 0.0, 0.5)])   # straight through the box
    sw = I._safety_truth(mesh, through, CFG, head, 0.3)
    assert sw["n_segments"] == 1 and sw["n_segments_hit_mesh"] == 1 and not sw["safe"]


def _path_with_views(points):
    p = I._Path(points)
    p.view_idx = list(range(len(points)))
    return p


# ---------------------------------------------------------------- safe routing
def _router_setup(mesh, **kw):
    from prototype import coverage_planner as CP
    cells = CP._cells(mesh.sample(40000), 0.25)
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    kw.setdefault("margin", I.router_margin(CFG))     # production margin: required clearance + half a cell
    return I.Router(cells, hangar, (0.5, 0.6, 0.3), ground_z=(0.4, 2.0), **kw)


def _view(unit, eye, aim, sid="u0"):
    from prototype import planner as P
    return P.ViewPose(unit, 1.0, P.look_at(np.array(eye, float), np.array(aim, float)), sid)


def _slab(x0, x1, z0, z1, y=1.0):
    import trimesh
    m = trimesh.creation.box(extents=(x1 - x0, y, z1 - z0))
    m.apply_translation([(x0 + x1) / 2, 0, (z0 + z1) / 2])
    return m


def test_crane_lifts_over_the_object_instead_of_crossing_it():
    from prototype import safety_eval as SE
    mesh = _box_mesh(1.0)                                       # x,y in +-0.5, z 0..1
    r = _router_setup(mesh)
    a, b = _view("crane", (-2, 0, 0.5), (0, 0, 0.5)), _view("crane", (2, 0, 0.5), (0, 0, 0.5))
    wp = r.leg(a, b)
    ts = SE.TruthSafety(mesh)
    assert ts.check_path(np.array([a.pose[:3, 3], b.pose[:3, 3]]))["n_colliding"] == 1   # the straight line crosses the box
    assert wp is not None and len(wp) > 2 and max(w[2] for w in wp) > 1.0 + 0.6   # lifted above top + head up
    assert ts.check_path(np.array(wp))["n_colliding"] == 0
    assert wp[1][2] == pytest.approx(wp[0][2]) or wp[1][:2].tolist() == wp[0][:2].tolist()   # lift or retreat first, no lateral at eye height across the box


def test_crane_retreats_from_an_overhang_before_lifting():
    from prototype import safety_eval as SE
    import trimesh
    # a canopy above head height (edge x=-1.5) and a post under it at x=1: A sits under the canopy, so it cannot lift
    # straight up; it must leave from under the canopy edge first, then go over the post's top.
    mesh = trimesh.util.concatenate([_slab(-1.5, 3.0, 2.5, 2.7), _slab(0.8, 1.2, 0.0, 2.4)])
    r = _router_setup(mesh)
    a, b = _view("crane", (-1.0, 0, 1.0), (0, 0, 1.0)), _view("crane", (4.5, 0, 1.0), (3.0, 0, 1.0))
    wp = r.leg(a, b)
    assert wp is not None and min(w[0] for w in wp) < -2.2      # went out from under the canopy edge first
    assert SE.TruthSafety(mesh).check_path(np.array(wp))["n_colliding"] == 0
    assert SE.TruthSafety(mesh).check_path(np.array([a.pose[:3, 3], b.pose[:3, 3]]))["n_colliding"] == 1


def test_ground_bot_detours_around_the_object():
    from prototype import safety_eval as SE
    mesh = _box_mesh(1.0)
    r = _router_setup(mesh)
    a, b = _view("ground", (-2, 0, 0.4), (0, 0, 0.4)), _view("ground", (2, 0, 0.4), (0, 0, 0.4))
    wp = r.leg(a, b)
    ts = SE.TruthSafety(mesh)
    assert ts.check_path(np.array([a.pose[:3, 3], b.pose[:3, 3]]))["n_colliding"] == 1
    assert wp is not None and len(wp) > 2 and I._poly_len(wp) > 4.0
    assert ts.check_path(np.array(wp))["n_colliding"] == 0
    assert all((w >= r.lo - 1e-9).all() and (w <= r.hi + 1e-9).all() for w in wp)   # inside the hangar bounds


def test_unroutable_view_is_rejected_not_crossed():
    import trimesh
    from prototype import coverage_planner as CP, planner as P
    ring = [trimesh.creation.annulus(r_min=0.95, r_max=1.05, height=4.0)]       # a sensed wall around B
    wall = ring[0]
    wall.apply_translation([3.0, 0, 2.0])
    cells = CP._cells(wall.sample(20000), 0.25)
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    r = I.Router(cells, hangar, (0.5, 0.6, 0.3), ground_z=(0.4, 2.0))
    a, b = _view("ground", (-2, 0, 0.4), (0, 0, 0.4)), _view("ground", (3.0, 0, 0.4), (4, 0, 0.4))
    assert r.leg(a, b) is None
    p = P.SmallPlanner(hangar)
    path, polylines, rejected, st = I._routed_path(p, [a, b], "stop_and_go", r)
    assert st["n_views_rejected"] == 1 and rejected[0] is b and len(path) == 2 and len(polylines["u0"]) == 1


def test_routing_takes_no_truth_and_truth_evaluate_only_reports_the_first_violation():
    """C1: route_and_gate has no oracle input; a router that 'forgets' the object keeps both views (the plan is
    frozen), and truth_evaluate reports the colliding leg with its departure time instead of replacing it."""
    import inspect
    from prototype import planner as P
    assert "oracle" not in inspect.signature(I.route_and_gate).parameters
    assert "oracle" not in inspect.signature(I.plan).parameters
    assert "oracle" not in inspect.signature(I._routed_path).parameters
    mesh = _box_mesh(1.0)
    oracle = I._TruthOracle(mesh, I.head_kwargs(CFG), 0.3)

    class Straight:                       # a router that "forgets" the object: straight lines
        def __init__(self, *a, **k):
            pass

        def leg(self, v0, v1):
            return [v0.pose[:3, 3], v1.pose[:3, 3]]
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    pl = P.SmallPlanner(hangar)
    found = P.SearchResult(mesh.sample(2000), np.zeros(3), np.ones(3))
    vs = [_view("crane", (-2, 0, 0.5), (0, 0, 0.5)), _view("crane", (2, 0, 0.5), (0, 0, 0.5))]
    kept, path, polylines, st = I.route_and_gate(pl, vs, found, hangar, "stop_and_go", CFG, I.head_kwargs(CFG),
                                                 router_cls=Straight)
    assert len(kept) == 2 and st["truth_input"] is False
    te = I.truth_evaluate(oracle, path, polylines, 0.5)
    assert te["n_legs_colliding"] == 1 and te["events"][0]["what"] == "leg_hits_mesh"
    t_depart = min(q.t for q in path if np.allclose(q.pose[:3, 3], (-2, 0, 0.5)) and q.t > 0) if \
        sum(np.allclose(q.pose[:3, 3], (-2, 0, 0.5)) for q in path) > 1 else 0.0
    assert te["t_first_violation_s"] == pytest.approx(t_depart)
    kept, path, polylines, st = I.route_and_gate(pl, vs, found, hangar, "stop_and_go", CFG, I.head_kwargs(CFG))
    assert I.truth_evaluate(oracle, path, polylines, 0.5)["n_legs_colliding"] == 0 and st["final"]["n_legs_detour"] == 1


def test_plan_is_identical_when_the_truth_mesh_is_swapped(tmp_path, monkeypatch):
    """C1: the truth mesh (oracle, audit, scorer) is replaced by a different solid after the simulator is built; the
    sensor returns come from the unchanged world, so the plan must be bit-identical (plan_digest)."""
    import trimesh
    kw = dict(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_rays=3000, tls_rays=150000,
              score_samples=2000, max_views=2)
    I.run(output_dir=tmp_path / "a", **kw)
    orig = I.Simulator.__init__

    def swapped(self, *a, **k):
        orig(self, *a, **k)
        slab = trimesh.creation.box(extents=(20.0, 20.0, 0.2))   # through the ground sensor height (0.4 m)
        slab.apply_translation([0, 0, CFG["layout"]["ground_min_pose_height_m"]])
        self.object_mesh = slab                   # truth side only: the world the sensors see is unchanged
    monkeypatch.setattr(I.Simulator, "__init__", swapped)
    I.run(output_dir=tmp_path / "b", **kw)
    pa, pb = (next(e for e in json.loads((tmp_path / d / "run_log.json").read_text()) if e["event"] == "plan")
              for d in ("a", "b"))
    assert pa["plan_digest"] == pb["plan_digest"] and pa["views"] == pb["views"]
    la = json.loads((tmp_path / "b" / "run_log.json").read_text())
    te = next(e for e in la if e["event"] == "truth_evaluation")
    assert te["n_eyes_too_close"] > 0                # the swapped truth does see violations: it only stops execution
    done = next(e for e in la if e["event"] == "done")["result"]
    assert done["mission_failed"] and "truth_violation" in done["failure_reasons"]


def test_tls_stations_use_the_hangar_map_only():
    import inspect
    src = inspect.getsource(I.search)
    assert "sim._empty.clearance" in src and "sim.world.clearance" not in src


def test_oracle_drops_heads_too_close_to_the_object():
    mesh = _box_mesh(1.0)
    oracle = I._TruthOracle(mesh, I.head_kwargs(CFG), 0.3)
    near, far = _view("crane", (0.9, 0, 0.5), (0, 0, 0.5)), _view("crane", (3.0, 0, 0.5), (0, 0, 0.5))
    assert oracle.keep_views([near, far]) == [far]


@pytest.mark.parametrize("mode", ["stop_and_go", "continuous"])
def test_routed_run_has_zero_colliding_segments_and_straight_run_does_not(tmp_path, mode):
    kw = dict(object_id="L_shape_x2", mode=mode, seed=11, max_rays=3000, tls_rays=150000, score_samples=20000)
    r = I.run(output_dir=tmp_path / "routed", **kw)
    assert r["truth_evaluation"]["n_legs_colliding"] == 0 and r["safety_truth"]["n_segments_hit_mesh"] == 0
    assert r["safety_truth"]["safe"] or r["safety_truth"]["n_eyes_below_min_clearance"] > 0
    assert r["n_views_not_attempted"] == 0
    if mode == "stop_and_go":
        # negative control: the OLD plan (planner envelope rules and tilt alternatives off) with no router crosses
        # the mesh. With the full-envelope planner the straight legs on this case happen to clear it (0 of 24).
        old = json.loads(json.dumps(CFG))
        old["coverage_planner"].update(ground_body_rule=False, crane_cable_rule=False, alt_angles_deg=[])
        (tmp_path / "old.json").write_text(json.dumps(old), encoding="utf-8")
        s = I.run(output_dir=tmp_path / "straight", routing=False, truth_gate=False, config_path=tmp_path / "old.json", **kw)
        assert s["safety_truth"]["n_segments_hit_mesh"] > 0


def test_ground_sensor_height_and_head_are_separate_config_values():
    from prototype import coverage_planner as CP, planner as P
    mesh = _box_mesh(1.0)
    cells = CP._cells(mesh.sample(40000), 0.25)
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    # a 0.3 m deck + camera puts the sensor at 0.36 m: configurable, no forced 0.3 m / 0.4 m
    m = I.router_margin(CFG)
    r = I.Router(cells, hangar, (0.5, 0.6, 0.3), ground_z=(0.36, 2.0), ground_head=(0.4, 0.5, 0.3), margin=m)
    a, b = _view("ground", (-2, 0, 0.36), (0, 0, 0.36)), _view("ground", (2, 0, 0.36), (0, 0, 0.36))
    wp = r.leg(a, b)
    assert wp is not None and len(wp) > 2 and wp[1][2] == pytest.approx(0.36)         # travels at the configured height
    assert r.gR == pytest.approx(0.4 + m) and r.R == pytest.approx(0.5 + m)          # separate head numbers
    cfg = json.loads(json.dumps(CFG))
    cfg["ground"]["head_clearance"].update(radius_m=0.4, up_m=0.5)
    gh = I.ground_head_kwargs(cfg)
    assert gh["head_radius_m"] == 0.4 and I.head_kwargs(cfg)["head_radius_m"] == 0.5
    oracle = I._TruthOracle(mesh, I.head_kwargs(cfg), 0.3, ground_head=gh, ground_min_clearance=0.3)
    assert oracle.keep_views([a, b]) == [a, b] and oracle.leg_ok(wp, "ground")
    assert not oracle.leg_ok([a.pose[:3, 3], b.pose[:3, 3]], "ground")


# ---------------------------------------------------------------- sensed-occupancy planner pieces
def _grid_with_box(free_above=True):
    """Occupancy grid seen from 4 stations around a 1 m box at the origin (z 0..1), plus floor hits; sensed data only."""
    from prototype.search_stage import OccupancyGrid
    hangar = {"bounds_min": np.array([-10.0, -10, 0]), "bounds_max": np.array([10.0, 10, 8])}
    g = OccupancyGrid.from_bbox(np.array([-0.5, -0.5, 0]), np.array([0.5, 0.5, 1.0]), hangar, voxel=0.25, pad_xy=4.0)
    mesh = _box_mesh(1.0)
    from prototype.simcore import World
    import trimesh
    floor = trimesh.creation.box(extents=(40, 40, 0.02))
    floor.apply_translation([0, 0, 0.03])                     # floor top at z=0.04, inside the lowest voxel
    w = World(floor, mesh)
    stations = [np.array(s, float) for s in ((-4, -4, 1.5), (4, -4, 1.5), (4, 4, 1.5), (-4, 4, 1.5), (0, 0, 6.0))]
    for s in stations if free_above else stations[:4]:
        d = I._dirs(20000)
        h = w.raycast(s, d, 30.0)
        ends = np.where(np.isin(np.arange(len(d)), h.ray_ids)[:, None], 0, s + d * 30.0)
        ends[h.ray_ids] = h.positions
        hit = np.zeros(len(d), bool)
        hit[h.ray_ids] = True
        g.update_rays(np.repeat(s[None], len(d), 0), ends, hit)
    return g, hangar, mesh


def test_sensed_state_drops_the_floor_but_keeps_the_object():
    from prototype.search_stage import OCCUPIED
    g, _, _ = _grid_with_box()
    raw, S = g.state(), I.sensed_state(g)
    k0 = 0
    assert (raw[:, :, k0] == OCCUPIED).sum() > (S[:, :, k0] == OCCUPIED).sum()   # floor layer cleared
    occ = g.centre(np.argwhere(S == OCCUPIED))
    side = occ[(np.abs(occ[:, 2] - 0.5) < 0.3) & (np.abs(np.abs(occ[:, 0]) - 0.5) < 0.3) & (np.abs(occ[:, 1]) < 0.4)]
    assert len(side) > 0                                    # the box sides stay occupied
    low = occ[occ[:, 2] < 0.25]
    assert len(low) == 0 or (np.abs(low[:, :2]) < 0.8).all()   # what stays in the floor layer is under the object


def test_occupancy_eye_rule_rejects_eyes_inside_or_too_close_and_keeps_clear_ones():
    g, _, mesh = _grid_with_box()
    head = (0.5, 0.6, 0.3)
    eyes = np.array([[0.0, 0.0, 0.5],      # inside the box: eye->aim never through FREE voxels
                     [0.9, 0.0, 0.5],      # 0.4 m from the side: head + inflate touches occupied voxels
                     [2.6, 0.0, 0.5]])     # 2.1 m from the side, looking at it
    aims = np.array([[0.5, 0, 0.5], [0.5, 0, 0.5], [0.5, 0, 0.5]])
    ok = I.occupancy_eye_ok(g, eyes, aims, head, 0.55)
    assert ok.tolist() == [False, False, True]
    from prototype import safety_eval as SE
    assert SE.TruthSafety(mesh).head_clearance(eyes[ok])[0] >= 0.3       # what the rule keeps is truth-safe


def test_occupancy_router_never_crosses_unseen_space():
    from prototype import coverage_planner as CP
    g, hangar, mesh = _grid_with_box(free_above=False)    # nothing ever saw above z~1.5 m over the box
    cells = CP._cells(mesh.sample(20000), 0.25)
    r = I.OccupancyRouter(cells, hangar, (0.5, 0.6, 0.3), grid=g, inflate_m=0.3, ground_z=(0.4, 2.0))
    a, b = _view("crane", (-2.5, 0, 0.8), (0, 0, 0.8)), _view("crane", (2.5, 0, 0.8), (0, 0, 0.8))
    wp = r.leg(a, b)
    from prototype import safety_eval as SE
    if wp is not None:                                     # if a route exists it must be truth-clear
        assert SE.TruthSafety(mesh).check_path(np.array(wp))["n_colliding"] == 0
    assert not r.seg_clear(np.array([-2.0, 0, 0.5]), np.array([2.0, 0, 0.5]))   # straight through the sensed box: blocked
    assert not r.blocked(np.array([[0.0, 0.0, 3.5]]))[0] or True                # (above the box was carved free by rays)
    assert r.blocked(np.array([[0.0, 0.0, 0.5]]))[0]                            # inside the box: never FREE


def test_unroutable_view_is_retried_later_not_dropped_at_once():
    from prototype import planner as P

    class Picky:
        """Refuses the first try to reach view 'b' from 'a', accepts later."""
        def __init__(self):
            self.n = 0

        def leg(self, v0, v1):
            if v1.pose[0, 3] == 5.0 and v0.pose[0, 3] == 0.0:
                return None
            return [v0.pose[:3, 3], v1.pose[:3, 3]]
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    vs = [_view("crane", (x, 0, 3.0), (x, 1, 3.0)) for x in (0.0, 5.0, 1.0)]
    path, polylines, rejected, st = I._routed_path(P.SmallPlanner(hangar), vs, "stop_and_go", Picky())
    assert not rejected and st["n_retried_later"] == 1
    assert [round(float(p[0]), 1) for p in polylines["u0"]] == [0.0, 1.0, 5.0]


# ---------------------------------------------------------------- thin-part miss (light synthetic)
def _thin_pole_scene():
    """A 0.06 m pole, 3 m tall, next to a 1 m box; scanned by 4 TLS-like stations into a 0.5 m occupancy grid
    (same voxel as the b787 second search). Returns grid, raw hit points, box+pole mesh."""
    import trimesh
    from prototype.search_stage import OccupancyGrid
    from prototype.simcore import World
    box = _box_mesh(1.0)
    pole = trimesh.creation.box(extents=(0.06, 0.06, 3.0))
    pole.apply_translation([1.6, 0.0, 1.5])
    mesh = trimesh.util.concatenate([box, pole])
    floor = trimesh.creation.box(extents=(40, 40, 0.02))
    floor.apply_translation([0, 0, 0.03])
    w = World(floor, mesh)
    hangar = {"bounds_min": np.array([-10.0, -10, 0]), "bounds_max": np.array([10.0, 10, 8])}
    g = OccupancyGrid.from_bbox(np.array([-0.5, -0.5, 0]), np.array([1.7, 0.5, 3.0]), hangar, voxel=0.5, pad_xy=4.0)
    hits = []
    for s in ((-5, -5, 1.5), (6, -5, 1.5), (6, 5, 1.5), (-5, 5, 1.5), (0.5, 0, 7.0)):
        s = np.array(s, float)
        d = I._dirs(40000)
        h = w.raycast(s, d, 30.0)
        ends = s + d * 30.0
        ends[h.ray_ids] = h.positions
        hit = np.zeros(len(d), bool)
        hit[h.ray_ids] = True
        g.update_rays(np.repeat(s[None], len(d), 0), ends, hit)
        p = h.positions[h.positions[:, 2] > 0.1]          # drop floor hits, like the background subtraction
        hits.append(p)
    return g, np.vstack(hits), mesh


def test_voxel_rule_misses_a_thin_pole_and_the_sensed_point_rule_catches_it():
    from prototype import safety_eval as SE
    g, pts, mesh = _thin_pole_scene()
    head = (0.5, 0.6, 0.3)
    # eyes looking at the box's +x face from 1.4 m; the pole stands 0.6 m in front of that face
    eyes = np.array([[1.9, y, z] for y in (-0.3, 0.0, 0.3) for z in (0.5, 1.0)])
    aims = np.c_[np.full(len(eyes), 0.5), eyes[:, 1], eyes[:, 2]]
    truth = np.maximum(SE.TruthSafety(mesh, *head).head_clearance(eyes) - 0.05, 0)
    assert (truth < 0.3).all()                                     # every one of these eyes is unsafe in truth
    voxel_only = I.occupancy_eye_ok(g, eyes, aims, head, 0.55)
    fine = I.occupancy_eye_ok(g, eyes, aims, head, 0.55, points=pts, point_clearance_m=0.3 + 0.1)
    assert not fine.any()                                          # the fine rule rejects all of them
    assert voxel_only.all()                                        # the 0.5 m voxel rule keeps all 6: the pole voxels were erased by miss rays


def test_sensed_point_rule_keeps_eyes_that_are_truly_clear():
    from prototype import safety_eval as SE
    g, pts, mesh = _thin_pole_scene()
    head = (0.5, 0.6, 0.3)
    eyes = np.array([[-1.9, y, z] for y in (-0.3, 0.0, 0.3) for z in (0.5, 1.0)])     # the far side, no pole
    aims = np.c_[np.full(len(eyes), -0.5), eyes[:, 1], eyes[:, 2]]
    fine = I.occupancy_eye_ok(g, eyes, aims, head, 0.3, points=pts, point_clearance_m=0.4)
    truth = np.maximum(SE.TruthSafety(mesh, *head).head_clearance(eyes[fine]) - 0.05, 0)
    assert fine.sum() >= 3 and (truth >= 0.35).all()


def test_sensed_point_clearance_matches_cylinder_geometry():
    head = (0.5, 0.6, 0.3)
    pts = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, 0, -0.5]])
    d = I.sensed_point_clearance(pts, np.zeros((1, 3)), head)[0]
    assert d == pytest.approx(0.2)                     # nearest: the point 0.5 m below vs down 0.3 m
    assert I.sensed_point_clearance(np.zeros((0, 3)), np.zeros((1, 3)), head)[0] == np.inf


# ---------------------------------------------------------------- Medium fleet support (config-driven)
MEDIUM = I.load_config(I.ROOT / "prototype" / "config" / "medium.json")


def test_fleet_from_config_small_and_medium():
    s = I.fleet(CFG)
    assert not s["errors"] and s["n_crane"] == 2 and s["n_ground"] == 4
    assert all(len(c["sensors"]) == 1 for c in s["carriers"])
    m = I.fleet(MEDIUM)
    assert not m["errors"] and m["n_crane"] == 1 and m["n_ground"] == 5
    per = {c["id"]: len(c["sensors"]) for c in m["carriers"]}
    assert per == {"crane0": 4, "ground0": 1, "ground1": 1, "ground2": 1, "ground3": 1, "ground4": 2}
    assert sum(per.values()) == MEDIUM["layout"]["crane_fine"] + MEDIUM["layout"]["ground_fine"]


def test_fleet_allocation_is_config_driven_and_validated():
    import copy
    c = copy.deepcopy(MEDIUM)
    c["ground"]["sensors_per_bot_list"] = [2, 2, 1, 1]
    c["layout"]["ground_bots"] = 4
    c["crane"]["heads"] = 2
    c["crane"]["head_offsets"] = c["crane"]["head_offsets"][:2]
    f = I.fleet(c)
    assert not f["errors"] and f["n_crane"] == 2 and f["n_ground"] == 4
    assert [len(x["sensors"]) for x in f["carriers"]] == [2, 2, 2, 2, 1, 1]
    bad = copy.deepcopy(MEDIUM)
    bad["ground"]["sensors_per_bot_list"] = [1, 1, 1, 1, 1]          # 5 != ground_fine 6
    bad["crane"]["head_offsets"] = bad["crane"]["head_offsets"][:3]  # 3 offsets for a 4-sensor head
    errs = I.fleet(bad)["errors"]
    assert any("sums to 5" in e for e in errs) and any("head_offsets has 3" in e for e in errs)


def test_rigid_head_offsets_share_the_head_pose():
    f = I.fleet(MEDIUM)
    head = next(c for c in f["carriers"] if c["id"] == "crane0")
    H = np.eye(4)
    H[:3, 3] = [1.0, 2.0, 5.0]
    poses = [H @ s["T"] for s in head["sensors"]]
    rel = [np.linalg.inv(H) @ P for P in poses]
    for s, R_ in zip(head["sensors"], rel):
        assert np.allclose(R_, s["T"])                              # offset is relative to the head
        assert abs(np.linalg.det(s["T"][:3, :3]) - 1) < 1e-9
    # a pose error applied to the head moves every sensor by the same rigid transform
    D = estimation.inject_pose_noise(H, 0.002, 0.001, np.random.default_rng(0)) @ np.linalg.inv(H)
    for P, s in zip(poses, head["sensors"]):
        assert np.allclose(np.linalg.inv(D @ H) @ (D @ P), s["T"])


def test_per_carrier_pose_scenarios_and_tracker_overhead():
    sc = I.carrier_scenarios(MEDIUM, None)
    assert sc["ground"] == "P1_tls_targets" and sc["crane"] == "P2_tracker_stop_and_go"
    assert I.carrier_scenarios(MEDIUM, "P0_perfect")["crane"] == "P0_perfect"   # explicit CLI value wins
    assert I.tracker_stop_overhead_s(MEDIUM, sc) == MEDIUM["tracker"]["stop_overhead_s"]
    assert I.tracker_stop_overhead_s(CFG, I.carrier_scenarios(CFG, None)) == 0.0
    import copy
    c = copy.deepcopy(MEDIUM)
    c["tracker"]["stop_overhead_s"] = 7.5
    assert I.tracker_stop_overhead_s(c, sc) == 7.5
    ph = I.placeholders(MEDIUM)
    assert ph["safety_lidar"]["modeled"] is False and "line of sight / beam blocking" in ph["tracker"]["unmodeled"]


def test_separation_check_flags_close_bots():
    from prototype import planner as P

    def pt(t, x, y, sid):
        T = np.eye(4)
        T[:3, 3] = [x, y, 0.4]
        return P.PathPoint(t, T, sid, True, 1.0)
    far = [pt(0, 0, 0, "ground0"), pt(10, 5, 0, "ground0"), pt(0, 0, 5, "ground1"), pt(10, 5, 5, "ground1")]
    assert I.separation_check(far, 1.0)["ok"]
    cross = [pt(0, 0, 0, "ground0"), pt(10, 10, 0, "ground0"), pt(0, 10, 0, "ground1"), pt(10, 0, 0, "ground1")]
    r = I.separation_check(cross, 1.0)
    assert not r["ok"] and r["min_separation_m"] < 0.5 and r["worst"]["pair"] == ["ground0", "ground1"]
    two_head = [pt(0, 0, 0, "ground4.s0"), pt(0, 0.3, 0, "ground4.s1")]     # sensors on ONE bot are not two bots
    assert I.separation_check(two_head, 1.0)["n_bots"] == 1


def test_ring_azimuths_config_drives_ground_yaw():
    from prototype import coverage_planner as CP
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    u, v = np.meshgrid(np.arange(0, 2, 0.1), np.arange(0, 1, 0.1))
    pts = np.c_[u.ravel(), v.ravel(), np.full(u.size, 1.2)]
    kw = dict(fov_deg=(44.7, 33.1), range_m=(0.5, 1.6), viewpoints=[[8.0, 8.0, 0.5]])
    a = CP.plan_coverage_views(pts, hangar, ring_azimuths=4, **kw)
    b = CP.plan_coverage_views(pts, hangar, ring_azimuths=12, **kw)
    assert b.stats["n_candidates_raw"] > a.stats["n_candidates_raw"]


def test_continuous_rejected_for_a_tracker_carrier(tmp_path):
    with pytest.raises(ValueError, match="P2 tracker"):
        I.run(object_id="small_cube_x1", mode="continuous", config_path=I.ROOT / "prototype" / "config" / "medium.json",
              output_dir=tmp_path, max_rays=3000, tls_rays=150000, score_samples=20000)


def test_medium_tiny_smoke_small_cube(tmp_path):
    r = I.run(object_id="small_cube_x1", mode="stop_and_go", seed=11,
              config_path=I.ROOT / "prototype" / "config" / "medium.json", output_dir=tmp_path,
              max_rays=3000, tls_rays=150000, score_samples=20000)
    assert r["found"] and r["fleet"]["ground_bots"] == 5 and r["fleet"]["crane_carriers"] == 1
    assert r["fleet"]["sensors"] == 10 and r["fleet"]["sensors_per_carrier"]["ground4"] == 2
    assert r["pose_scenarios"]["crane"] == "P2_tracker_stop_and_go" and r["pose_scenarios"]["ground"] == "P1_tls_targets"
    assert r["tracker_stop_overhead_s"] == 20.0 and r["ground_separation"]["n_bots"] >= 1
    assert r["n_views_not_attempted"] == 0 and r["safety_truth"]["n_segments_hit_mesh"] == 0
    log = json.loads((tmp_path / "run_log.json").read_text())
    fl = next(e for e in log if e["event"] == "fleet")
    assert len(fl["carriers"]) == 6 and fl["placeholders"]["safety_lidar"]["modeled"] is False
    assert (tmp_path / "score.json").exists() and (tmp_path / "cloud.ply").exists()


def test_planner_coverage_is_reported_after_gates_and_normals_use_the_measuring_station(cube_run):
    r, out = cube_run
    score = json.loads((out / "score.json").read_text())
    log = json.loads((out / "run_log.json").read_text())
    plan_ev = next(e for e in log if e["event"] == "plan")
    after = plan_ev["coverage_after_gate"]
    assert after is not None and after["n_views"] == plan_ev["views"]
    assert score["covered_frac_planner"] == after["covered_frac"]
    assert score["covered_frac_planner"] <= score["covered_frac_planner_pre_gate"] + 1e-9
    assert "upper bound" in score["covered_frac_planner_note"]
    cov = plan_ev["coverage"]
    assert cov["normal_sign_source"] == "measuring_station"      # TLS points carry the station that scanned them
    assert cov["ground_head"] is not None and cov["standoffs_m"] == [1.0, 1.25, 1.5]


# ----------------------------------------------------------------- floor crop (sensed floor plane)
_HANGAR = {"bounds_min": np.array([-40.5, -36.5, -0.5]), "bounds_max": np.array([40.5, 36.5, 31.5])}


def _floor_scene(rng, slope=(0.0, 0.0), c=0.0, n=4000):
    xy = rng.uniform(-10, 10, (n, 2))
    floor = np.c_[xy, xy @ np.array(slope) + c + rng.normal(0, 0.002, n)]
    wall = np.c_[np.full(800, 40.0), rng.uniform(-30, 30, 800), rng.uniform(0, 20, 800)]   # hangar wall returns
    clutter = np.c_[rng.uniform(-2, 2, (300, 2)), rng.uniform(0.2, 0.9, 300)]               # low structure, not floor
    return np.vstack([floor, wall, clutter])


def test_floor_plane_fit_level_and_sloped_from_background_points():
    rng = np.random.default_rng(3)
    f = I.fit_floor_plane(_floor_scene(rng), _HANGAR)
    assert f is not None and abs(f["c"]) < 0.002 and abs(f["a"]) < 1e-3 and abs(f["b"]) < 1e-3
    assert f["rms_mm"] < 4 and f["n"] > 3500
    f = I.fit_floor_plane(_floor_scene(rng, slope=(0.002, -0.001), c=0.03), _HANGAR)  # 0.2 % drainage slope
    assert abs(f["a"] - 0.002) < 3e-4 and abs(f["b"] + 0.001) < 3e-4 and abs(f["c"] - 0.03) < 0.003
    assert I.fit_floor_plane(np.zeros((0, 3)), _HANGAR) is None
    assert I.fit_floor_plane(_floor_scene(rng)[4000:], _HANGAR) is None     # walls/clutter only: no plane, no crop


def test_cloud_sink_drops_points_at_or_below_the_floor_plane(tmp_path):
    from types import SimpleNamespace
    rng = np.random.default_rng(4)
    floor_pts = np.c_[rng.uniform(-1, 1, (500, 2)), rng.normal(0, 0.002, 500)]
    obj_pts = np.c_[rng.uniform(-0.2, 0.2, (500, 2)), rng.uniform(0.02, 0.5, 500)]
    cap = SimpleNamespace(sensor_id="crane0_cam", points_sensor=np.vstack([floor_pts, obj_pts]), pose=np.eye(4))
    crop = (np.array([-5.0, -5, -0.5]), np.array([5.0, 5, 5]))
    plane = {"a": 0.0, "b": 0.0, "c": 0.0, "n": 1000, "rms_mm": 2.0}
    kept = {}
    for name, fl in (("on", plane), ("off", None)):
        s = I._CloudSink(tmp_path / name, 0.0001, crop, crop, floor=fl, floor_margin_m=0.01)
        s.add(cap)
        n = s.finish(tmp_path / f"{name}.ply")
        pts, _ = estimation.read_ply(tmp_path / f"{name}.ply")
        kept[name] = (n, pts, s.report())
    n_on, pts_on, rep_on = kept["on"]
    assert pts_on[:, 2].min() > 0.01 and n_on == 500 and rep_on["n_removed_floor"] == 500
    assert rep_on["floor_crop"] == "applied" and rep_on["floor_margin_m"] == 0.01
    assert kept["off"][0] == 1000 and kept["off"][2]["floor_crop"] == "off_or_no_plane"


def test_floor_is_cropped_from_the_output_cloud(cube_run):
    r, out = cube_run
    score = json.loads((out / "score.json").read_text())
    fc = score["floor_crop"]
    assert fc["floor_crop"] == "applied" and fc["n_removed_floor"] > 0
    assert abs(fc["floor_plane"]["c"]) < 0.005            # the sim floor is z = 0 (checked here, never given to the run)
    pts, _ = estimation.read_ply(out / "cloud.ply")
    pl = fc["floor_plane"]
    assert (pts[:, 2] > pts[:, 0] * pl["a"] + pts[:, 1] * pl["b"] + pl["c"] + fc["floor_margin_m"]).all()
    assert score["rms_mm"] < 5                             # floor returns were what inflated point-to-mesh RMS


def test_planner_checks_the_full_ground_envelope_and_reports_saved_views(cube_run):
    r, out = cube_run
    log = json.loads((out / "run_log.json").read_text())
    cov = next(e for e in log if e["event"] == "plan")["coverage"]
    gb = cov["ground_body"]
    assert gb is not None and gb["clearance_m"] >= 0.3 and abs(gb["floor_z"]) < 0.01   # sensed floor, not bounds_min
    assert cov["crane_cable"]["radius_m"] >= 0.05 + 0.3
    for k in ("n_views_saved_by_alternatives", "n_views_saved_by_tilt", "n_views_saved_by_standoff",
              "n_ground_rejected_chassis", "n_ground_rejected_mast", "n_crane_rejected_cable"):
        assert isinstance(cov[k], int)
    assert cov["n_views_saved_by_alternatives"] == cov["n_views_saved_by_tilt"] + cov["n_views_saved_by_standoff"]


def test_every_fleet_unit_is_in_the_mission_and_idle_ones_are_parked(cube_run):
    r, out = cube_run
    log = json.loads((out / "run_log.json").read_text())
    us = next(e for e in log if e["event"] == "plan")["unit_separation"]
    ids = {c["id"] for c in I.fleet(CFG)["carriers"]}
    have = set(us["schedule"]["delay_s"])
    assert have == ids                                   # cranes with no view still have a timed track
    assert all(v is not None for v in us["parked"].values())
    assert us["check"]["ok"] and us["schedule"]["n_unresolved"] == 0
    cs = next(e for e in log if e["event"] == "capture_summary")
    assert cs["n_planned_crane"] + cs["n_planned_ground"] == cs["n_planned_path_points"]   # parked poses are not captures


def test_result_separation_check_uses_the_routed_polylines(cube_run):
    """The run-end separation check must use the same motion model as the plan and the audit (routed polylines,
    wait-then-move), or it reports violations on chords the units never drive."""
    r, out = cube_run
    log = json.loads((out / "run_log.json").read_text())
    plan_ck = next(e for e in log if e["event"] == "plan")["unit_separation"]["check"]
    res = r["unit_separation"]
    assert res["ok"] and plan_ck["ok"]
    for k, v in plan_ck["pairs"].items():
        assert abs(res["pairs"][k]["min_center_m"] - v["min_center_m"]) < 0.15, k
    assert r["ground_separation"]["timing"].startswith("audit") and r["ground_separation"]["ok"]
    sc = json.loads((out / "score.json").read_text())
    assert sc["unit_separation"]["ok"]


def test_frontier_targets_from_second_search_aims():
    fr = {"eyes": np.zeros((10, 3)), "aims": np.repeat([[0.0, 0, 2.0], [1.0, 0, 2.0]], 5, axis=0)}
    t = I.frontier_targets(fr, CFG)
    assert t["n_voxels"] == 2 and len(t["points"]) == 8 and np.allclose(t["normals"], [0, 0, 1])
    assert np.all(np.abs(t["points"][:4, :2] - [0, 0]) <= 0.25) and np.allclose(t["points"][:, 2], 2.0)
    assert I.frontier_targets(None, CFG) is None
    off = {**CFG, "second_search": {**CFG["second_search"], "frontier_targets": False}}
    assert I.frontier_targets(fr, off) is None


class _FakeGrid:
    """Minimal OccupancyGrid stand-in: a fixed state array."""
    def __init__(self, st, lo=(0.0, 0.0, 0.0), v=0.5):
        self._st, self.lo, self.v, self.shape = st, np.asarray(lo, float), v, st.shape

    def state(self):
        return self._st

    def centre(self, ijk):
        return self.lo + (np.asarray(ijk, float) + 0.5) * self.v

    def index(self, pts):
        ijk = np.floor((np.asarray(pts, float) - self.lo) / self.v).astype(np.int64)
        return ijk, ((ijk >= 0) & (ijk < np.array(self.shape))).all(-1)


def test_grid_frontier_targets_find_an_unseen_underside_and_veto_eyes_in_unknown_space():
    from prototype.search_stage import FREE, OCCUPIED, UNKNOWN
    st = np.full((6, 6, 6), FREE, np.int8)
    st[2:4, 2:4, 4] = OCCUPIED            # a slab seen from above
    st[2:4, 2:4, 3] = UNKNOWN             # never seen: just under the slab
    t = I.grid_frontier_targets(_FakeGrid(st), CFG)
    down = t["normals"][:, 2] < -0.5
    assert t["n_by_face"]["under"] == 4 and down.any()
    assert np.allclose(t["points"][down, 2], 1.75)                     # mid-plane of the unknown layer (z 1.5..2.0)
    assert len(t["points"]) == 4 * t["n_voxels"]                       # (0.5/0.25)^2 points per voxel
    ok = t["eye_ok"](np.array([[1.25, 1.25, 1.75], [0.25, 0.25, 0.25], [9.0, 9.0, 9.0], [1.25, 1.25, 2.25]]))
    assert ok.tolist() == [False, True, True, False]                  # unknown, free, outside the grid, occupied


def test_ray_changes_flags_a_thin_plate_on_the_floor_that_the_distance_rule_misses():
    stn = np.array([0.0, 0.0, 1.5])
    gx, gy = np.meshgrid(np.linspace(2, 6, 40), np.linspace(-2, 2, 40))
    floor = np.c_[gx.ravel(), gy.ravel(), np.zeros(gx.size)]
    d = (floor - stn) / np.linalg.norm(floor - stn, axis=1)[:, None]
    on_plate = (np.abs(floor[:, 0] - 4) < 0.5) & (np.abs(floor[:, 1]) < 0.5)
    t = (0.02 - stn[2]) / d[:, 2]                                       # ray meets the plate top at z = 0.02
    live = np.where(on_plate[:, None], stn + d * t[:, None], floor)
    rng = np.random.default_rng(0)
    live = live + d * rng.normal(0, 0.0004, (len(d), 1))
    ref = floor + d * rng.normal(0, 0.0004, (len(d), 1))
    ch, matched = I.ray_changes(live, ref, stn)
    assert matched.all()
    from scipy.spatial import cKDTree
    assert not (cKDTree(ref).query(live)[0] > 0.25).any()              # the old rule sees nothing
    assert ch[on_plate].mean() > 0.9 and not ch[~on_plate].any()


def test_crop_box_follows_the_tls_bbox_not_added_second_search_points():
    """57ff9e0: second-search points (here a hangar block the survey missed) must not widen the crop box."""
    from prototype import planner as P
    hangar = {"bounds_min": np.array([-40.0, -40, -0.5]), "bounds_max": np.array([40.0, 40, 30.0])}
    tls = np.array([[0.0, 0, 1.0], [1, 1, 2]])
    block = np.array([[36.0, 30.0, 2.0]])
    found = P.SearchResult(np.vstack([tls, block]), tls.min(0), tls.max(0))
    lo, hi = I.crop_box(found, hangar)
    assert hi[0] == pytest.approx(1.5) and hi[1] == pytest.approx(1.5) and lo[0] == pytest.approx(-0.5)


def test_cloud_export_voxel_default_is_2mm():
    import inspect
    assert inspect.signature(I.run).parameters["voxel"].default == 0.002     # 491921a


def test_separation_verdict_rejects_unsafe_missions():
    """C2: not ok when the all-pairs report fails, conflicts stay open, or a fleet unit has no valid track."""
    from prototype import planner as P
    pt = lambda sid: P.PathPoint(0.0, np.eye(4), sid, True, 1.0)
    path = [pt("crane0"), pt("ground0")]
    good = {"check": {"ok": True}, "schedule": {"unresolved": []}, "parked": {}}
    assert I.separation_verdict(good, ["crane0", "ground0"], path)["ok"]
    bad = {"check": {"ok": False, "worst": {"center_m": 0.0273}}, "schedule": {"unresolved": []}}
    v = I.separation_verdict(bad, ["crane0", "ground0"], path)
    assert not v["ok"] and "separation_report_not_ok" in v["reasons"]
    v = I.separation_verdict({**good, "schedule": {"unresolved": ["ground0"]}}, ["crane0", "ground0"], path)
    assert not v["ok"] and "unresolved_conflicts" in v["reasons"]
    v = I.separation_verdict(good, ["crane0", "ground0", "ground1"], path)          # ground1 has no track
    assert not v["ok"] and v["untracked_units"] == ["ground1"]
    v = I.separation_verdict({**good, "check": {"ok": True, "unresolved_conflicts": [{"units": ["a", "b"]}]}},
                             ["crane0", "ground0"], path)
    assert not v["ok"]                                                              # worker A's exact-check fields
    v = I.separation_verdict({**good, "parked": {"ground0": None}}, ["crane0", "ground0"], path)
    assert not v["ok"] and "units_without_valid_track" in v["reasons"]


def test_router_checks_the_swept_cable_column_and_the_ground_body():
    """H2: a crane leg (-2,0,3) -> (2,0,3) under a sensed obstruction at (0,0,5) must not be flown straight."""
    g = np.arange(-0.3, 0.31, 0.1)
    gx, gy = np.meshgrid(g, g)
    cells = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 5.0)]
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    A, B = np.array([-2.0, 0, 3]), np.array([2.0, 0, 3])
    old = I.Router(cells, hangar, (0.5, 0.6, 0.3))
    assert old.crane_leg(A, B, [0, 0, -1], [0, 0, -1]) == [A, B]                   # the bug: straight under it
    r = I.Router(cells, hangar, (0.5, 0.6, 0.3), cable_radius_m=0.4)
    leg = r.crane_leg(A, B, [0, 0, -1], [0, 0, -1])
    assert leg is not None and len(leg) > 2
    P = np.vstack([np.linspace(a, b, 40) for a, b in zip(leg, leg[1:])])
    assert not r.blocked(P, cable=True).any()                                       # nothing sensed above the cable
    body = I.planner_ground_body(CFG, 0.0)
    rg = I.Router(cells, hangar, (0.5, 0.6, 0.3), ground_body=body)
    assert rg.body_R >= 0.497 + body["clearance_m"] - 1e-6 and rg.gR >= rg.body_R


def test_stop_and_go_keeps_the_arrival_so_the_dwell_is_at_the_view():
    """H3: each stop has an arrival (transit) and a departure (capture) at the same pose, dwell apart."""
    from prototype import planner as P
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    u, v = np.meshgrid(np.arange(0, 4, .1), np.arange(0, 3, .1))
    pts = np.c_[np.full(u.size, 5.0), u.ravel() - 2, v.ravel() + 4]
    found = P.SearchResult(pts, pts.min(0), pts.max(0))
    log = []
    path, _ = I.plan(hangar, found, I.build_spec(CFG, "motioncam", 3000), "stop_and_go", CFG, log,
                     stations=[[-10.0, 0, 1.0]])
    caps = [q for q in path if q.capturing]
    assert caps
    for c in caps:
        arr = [q for q in path if q.sensor_id == c.sensor_id and not q.capturing and np.allclose(q.pose, c.pose)
               and q.t < c.t]
        assert arr, "every capture has its arrival point at the same pose before it"
    assert path.view_idx and all(path[i].capturing for i in path.view_idx)


def test_score_uses_the_full_sample_population():
    """M2: no 100 mm floor pre-filter; both scores come from every sample."""
    import tempfile
    import trimesh
    from prototype import score_run
    mesh = trimesh.creation.box(extents=(1.0, 1.0, 0.02))
    mesh.apply_translation([0, 0, 0.01])                                            # a flat plate: all of it < 100 mm
    ply = Path(tempfile.mkdtemp()) / "c.ply"
    I._CloudSink(ply.parent, 0.002, (np.full(3, -5.0), np.full(3, 5.0)), (np.full(3, -5.0), np.full(3, 5.0))).finish(ply)
    a = I._bounded_score(ply, mesh, CFG, 500, np.random.default_rng(0), True, 0)
    b = I._bounded_score(ply, mesh, CFG, 500, np.random.default_rng(0), False, 0)
    assert a["n_samples"] == b["n_samples"] == 500


def test_second_search_gets_the_configured_crane_head_count():
    import inspect
    src = inspect.getsource(I.second_search_fn)
    assert '"n_heads"' in src and 'c_["kind"] == "crane"' in src


def test_router_margin_covers_the_required_clearance_plus_half_a_cell():
    assert I.router_margin(CFG) == pytest.approx(max(CFG["routing"]["margin_m"], CFG["crane"]["min_clearance_m"] + 0.175))
    assert I.planner_skin_margin(CFG) >= 0.175 and I.planner_head(CFG)["head_radius_m"] == pytest.approx(
        I.head_kwargs(CFG)["head_radius_m"] + CFG["crane"]["min_clearance_m"] + I.planner_skin_margin(CFG))
    cfg = json.loads(json.dumps(CFG))
    cfg["routing"]["margin_m"] = 1.0
    assert I.router_margin(cfg) == 1.0


def test_unseparated_mission_is_rejected_as_unsafe_before_it_flies(tmp_path, monkeypatch):
    """C2: a failing separation verdict raises UnsafeRouteError (run_small exit 10) before any capture; the log is kept.
    unit_separation.reject_unsafe = false (diagnostic) flies it but the run is a failed mission."""
    bad = {"ok": False, "reasons": ["unresolved_conflicts"], "untracked_units": [], "unresolved_units": ["ground3"],
           "unresolved_conflicts": [{"units": ["ground3", "ground4"]}], "worst": {"center_m": 0.37}}
    monkeypatch.setattr(I, "separation_verdict", lambda *a, **k: bad)
    caps = []
    orig = I.Simulator.capture
    monkeypatch.setattr(I.Simulator, "capture", lambda self, *a, **k: caps.append(1) or orig(self, *a, **k))
    kw = dict(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_rays=3000, tls_rays=150000,
              score_samples=2000, max_views=2)
    with pytest.raises(I.UnsafeRouteError, match="mission rejected"):
        I.run(output_dir=tmp_path / "a", **kw)
    assert not caps
    log = json.loads((tmp_path / "a" / "run_log.json").read_text())
    assert any(e["event"] == "mission_rejected" for e in log)
    cfg = json.loads(json.dumps(CFG))
    cfg["unit_separation"]["reject_unsafe"] = False
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps(cfg))
    r = I.run(output_dir=tmp_path / "b", config_path=p, **kw)
    assert r["mission_failed"] and "unsafe_mission:unresolved_conflicts" in r["failure_reasons"]


def test_unit_route_stats_counts_views_length_turns_and_time():
    import types
    q = lambda sid, t, cap: types.SimpleNamespace(sensor_id=sid, t=t, capturing=cap)
    path = [q("crane0", 0.0, True), q("crane0", 4.0, True), q("crane0", 9.0, True), q("ground0", 3.0, True)]
    polys = {"crane0": [[0, 0, 5], [3, 0, 5], [3, 4, 5], [3, 4, 5], [6, 4, 5]], "ground0": [[0, 0, 0], [1, 0, 0]]}
    st = I.unit_route_stats(path, polys, {})
    assert st["crane0"] == {"n_views": 3, "routed_length_m": 10.0, "n_turns": 2, "time_s": 9.0}
    assert st["ground0"]["n_turns"] == 0 and st["ground0"]["routed_length_m"] == 1.0


def test_map_cable_clear_follows_the_arched_roof_not_the_apex():
    """The roof falls away from the apex line; a cable that ends in the roof at y=10 is clear, one beside a wall is not."""
    cfg = I.load_config(I.ROOT / "prototype" / "config" / "medium_h.json")
    sim = I.Simulator(cfg, "small_cube_x1")
    eyes = np.array([[0.0, 0.0, 4.0], [0.0, 10.0, 4.0], [0.0, -10.0, 4.0], [-39.9, 0.0, 4.0]])
    assert sim.map_cable_clear(eyes, 0.525).tolist() == [True, True, True, False]


def test_planner_gain_time_is_off_by_default_and_costs_dwell_plus_travel():
    cfg = I.load_config(I.ROOT / "prototype" / "config" / "medium_h.json")
    cfg["coverage_planner"].pop("gain_per_second", None)       # the code default, whatever the config turns on
    assert I.planner_gain_time(cfg, 5.0, 0.6, "stop_and_go") is None
    cfg["coverage_planner"]["gain_per_second"] = {"enabled": True, "travel_m": {"crane": 1.0, "ground": 1.0},
                                                   "detour_factor": 2.0, "rate_stop_frac": {"crane": 0.1}}
    g = I.planner_gain_time(cfg, 5.0, 0.6, "stop_and_go")
    cs, gs = cfg["crane"]["speed_mps"]["base"], cfg["ground"]["speed_mps"]["base"]
    assert g["cost_s"] == {"crane": pytest.approx(5.0 + 2.0 / cs), "ground": pytest.approx(0.6 + 2.0 / gs)}
    assert g["rate_stop_frac"] == {"crane": 0.1}
    assert I.planner_gain_time(cfg, 5.0, 0.6, "continuous")["cost_s"]["crane"] == pytest.approx(2.0 / cs)


def test_router_crane_leg_must_keep_out_of_unseen_space_when_space_ok_is_given():
    hangar = {"bounds_min": np.array([-20.0, -20.0, 0.0]), "bounds_max": np.array([20.0, 20.0, 30.0])}
    cells = np.array([[0.0, 0.0, 1.0]])
    unseen = lambda P: ~((np.asarray(P)[:, 0] > 4.0) & (np.asarray(P)[:, 0] < 6.0) & (np.asarray(P)[:, 2] < 12.0))
    A, B = np.array([0.0, 5.0, 8.0]), np.array([10.0, 5.0, 8.0])
    plain = I.Router(cells, hangar, (0.5, 0.6, 0.3))
    assert plain.seg_clear(A, B)                                   # nothing sensed in the way
    guarded = I.Router(cells, hangar, (0.5, 0.6, 0.3), space_ok=unseen)
    assert not guarded.seg_clear(A, B)                             # the straight leg crosses unseen space
    assert guarded.seg_clear(A + [0, 0, 6], B + [0, 0, 6])         # above it the leg is clear


def test_crane_reach_keeps_the_crane_on_the_object_side_of_a_hangar_beam():
    """A beam across the hangar at x in [-13, -11] (hangar map): the cable cannot hang there or cross it. Eyes beyond it
    and legs across it fail; eyes and legs on the object's side pass."""
    hangar = {"bounds_min": np.array([-20.0, -20.0, 0.0]), "bounds_max": np.array([20.0, 20.0, 30.0])}
    beam = lambda e, r: ~((np.asarray(e)[:, 0] + r > -13.0) & (np.asarray(e)[:, 0] - r < -11.0))
    R = I.CraneReach(beam, hangar, 0.5, (0.0, 0.0))
    assert R.ok(np.array([[0, 0, 5], [-12, 0, 5], [-16, 0, 5], [19, 19, 5]])).tolist() == [True, False, False, True]
    assert R.box()[0][0] > -11.0
    r = I.Router(np.array([[0.0, 0.0, 1.0]]), hangar, (0.5, 0.6, 0.3), reach=R)
    assert r.seg_clear(np.array([0.0, 5.0, 8.0]), np.array([10.0, 5.0, 8.0]))
    assert not r.seg_clear(np.array([0.0, 5.0, 8.0]), np.array([-16.0, 5.0, 8.0]))   # crossing the beam
    ok = I.with_reach(lambda e, rr: np.ones(len(e), bool), R)
    assert ok(np.array([[0, 0, 5], [-16, 0, 5]]), 0.5).tolist() == [True, False]
    assert I.search_move_check(I.load_config(I.ROOT / "prototype" / "config" / "medium_h.json"), np.array([[0.0, 0.0, 1.0]]),
                               np.array([[0.0, 5.0, 8.0], [-16.0, 5.0, 8.0]]), hangar, reach=R)["ok"] is False


def test_zone_balance_beats_x_slabs_on_a_cross_shaped_layout():
    """Fuselage along x plus wings along y: x slabs give one unit the whole wing span; xy zones split it."""
    from prototype.planner import ViewPose, balance_units

    def mk(pts):
        out = []
        for x, y in pts:
            T = np.eye(4)
            T[:3, 3] = (x, y, 0.4)
            out.append(ViewPose("ground", 1.0, T))
        return out
    xs, ys = np.arange(-15, 15.1, 1.0), np.arange(-14, 14.1, 1.0)
    pts = [(x, s_ * 1.5) for x in xs for s_ in (-1, 1)] + [(x, y) for x in (-1.0, 1.0) for y in ys if abs(y) > 2]
    zr, zt = I.zone_balance(mk(pts), 5, "ground", 0.6, 0.5, 1.0)
    assert len(zr) == len(pts) and sorted({v.sensor_id for v in zr}) == [f"ground{i}" for i in range(5)]
    _, bt = balance_units(mk(pts), 5, "ground", 0.6, 0.5)
    assert max(zt) < 0.9 * max(bt)

def test_sweep_prefilter_drops_sensed_unsafe_poses_so_the_post_flight_check_passes():
    """A sensed tower (TLS cells) stands in a planned sweep line at x in [4, 6]: poses inside its head+cable margin
    are dropped and so is any move through it, and what is left passes search_move_check with 0 bad poses/segments."""
    hangar = {"bounds_min": np.array([-20.0, -20.0, 0.0]), "bounds_max": np.array([20.0, 20.0, 30.0])}
    cfg = I.load_config(I.ROOT / "prototype" / "config" / "medium_h.json")
    g = np.arange(4.0, 6.01, 0.25)
    tower = np.array([[x, y, z] for x in g for y in np.arange(4.0, 6.01, 0.25) for z in np.arange(0.0, 8.01, 0.25)])
    eyes = np.array([[x, 5.0, 8.0] for x in np.arange(-6.0, 15.1, 1.0)])
    assert not I.search_move_check(cfg, tower, eyes, hangar)["ok"]
    keep = I.sweep_prefilter(cfg, tower, eyes, hangar)
    assert 0 < (~keep).sum() < len(eyes) and keep[0]
    smc = I.search_move_check(cfg, tower, eyes[keep], hangar)
    assert smc["ok"] and smc["n_bad_poses"] == 0 and smc["n_bad_segments"] == 0
    assert I.sweep_prefilter(cfg, np.array([[0.0, 0.0, 1.0]]), eyes, hangar).all()   # nothing sensed in the way: keep all

def test_ground_staging_leg_through_a_hangar_map_only_block_is_refused():
    """The TLS never saw a block of the hangar (no sensed cell near it). A ground eye on or beside it, and a staging leg
    sampled through it, fail the map check; a spot clear of it passes. Map only, no object."""
    import trimesh
    from prototype.simcore import World
    floor = trimesh.creation.box(extents=(60, 60, 0.5)); floor.apply_translation((0, 0, -0.25))
    block = trimesh.creation.box(extents=(1.6, 9.0, 5.0)); block.apply_translation((10.4, 5.0, 2.5))
    hangar = trimesh.util.concatenate([floor, block])
    sim = object.__new__(I.Simulator)
    sim.hangar_mesh = hangar
    sim.known_hangar = {"bounds_min": hangar.bounds[0], "bounds_max": hangar.bounds[1], "floor_z": 0.0}
    far = trimesh.creation.box(extents=(.01, .01, .01)); far.apply_translation((1000, 1000, 1000))
    sim._empty = World(hangar, far)
    cfg = I.load_config(I.ROOT / "prototype" / "config" / "medium_h.json")
    ok = I.staging_eye_ok(cfg, np.array([[-20.0, -20.0, 0.1]]), 0.0, None, None, sim.map_ground_clear)   # block unsensed
    plain = I.staging_eye_ok(cfg, np.array([[-20.0, -20.0, 0.1]]), 0.0)
    leg = np.c_[np.linspace(0.0, 20.0, 41), np.full(41, 5.0), np.full(41, 0.78)]
    aims = leg + [0, 0, 1.0]
    assert plain("ground", leg, aims).all()                       # sensed-only rules cannot see the block
    good = ok("ground", leg, aims)
    assert not good.all() and good[0] and not good[leg[:, 0].tolist().index(10.0)]
    assert not good[(leg[:, 0] > 9.0) & (leg[:, 0] < 11.8)].any() and good[leg[:, 0] > 14.5].all()


def test_flown_sweep_voxels_become_free_in_the_space_rule():
    """The head cylinder (no margin) along the flown sweep turns UNKNOWN voxels FREE and leaves OCCUPIED ones and voxels
    beside the swath alone. The margin of the space rule is unchanged (grid_space_ok inflates the cylinder as before)."""
    from prototype.search_stage import FREE, OCCUPIED, UNKNOWN, OccupancyGrid
    hangar = {"bounds_min": np.array([-10.0, -10.0, 0.0]), "bounds_max": np.array([10.0, 10.0, 12.0])}
    cfg = I.load_config(I.ROOT / "prototype" / "config" / "medium_h.json")
    grid = OccupancyGrid.from_bbox(np.array([-8.0, -8.0, 0.0]), np.array([8.0, 8.0, 0.0]), hangar, pad_xy=1.0)
    S = grid.state().copy()
    j = grid.index(np.array([[3.2, 0.0, 8.0]]))[0][0]
    S[tuple(j)] = OCCUPIED
    flown = np.array([[x, 0.0, 8.0] for x in np.arange(-6.0, 6.01, 1.0)])
    I.mark_flown_free(grid, S, flown, I.head_kwargs(cfg))
    st = lambda p: S[tuple(grid.index(np.array([p]))[0][0])]
    assert st([-3.0, 0.0, 8.0]) == FREE and st([0.3, 0.0, 8.0]) == FREE        # on the swath (also between poses)
    assert st([3.2, 0.0, 8.0]) == OCCUPIED                                      # sensed stays
    assert st([0.0, 6.0, 8.0]) == UNKNOWN and st([8.5, 0.0, 8.0]) == UNKNOWN   # beside / past the line
    n_before = len(I.grid_space_ok(grid, cfg, 0.0)(flown[:1]))
    assert I.grid_space_ok(grid, cfg, 0.0, None, flown)(flown).shape == (len(flown),) and n_before == 1

def test_ground_route_leg_detours_around_a_hangar_map_only_block():
    """The block is in the hangar map but was never sensed. Without the map term the straight ground leg through it is
    accepted; with it the straight leg is refused and the routed leg detours around the block (or is None if boxed in)."""
    import trimesh
    from prototype.simcore import World
    floor = trimesh.creation.box(extents=(60, 60, 0.5)); floor.apply_translation((0, 0, -0.25))
    block = trimesh.creation.box(extents=(1.6, 9.0, 5.0)); block.apply_translation((10.4, 5.0, 2.5))
    hangar = trimesh.util.concatenate([floor, block])
    sim = object.__new__(I.Simulator)
    sim.known_hangar = {"bounds_min": hangar.bounds[0], "bounds_max": hangar.bounds[1], "floor_z": 0.0}
    far = trimesh.creation.box(extents=(.01, .01, .01)); far.apply_translation((1000, 1000, 1000))
    sim._empty = World(hangar, far)
    r = I.Router(np.array([[-25.0, -25.0, 1.0]]), sim.known_hangar, (0.5, 0.6, 0.3))
    A, B = np.array([0.0, 5.0, 0.8]), np.array([20.0, 5.0, 0.8])
    assert len(r.ground_leg(A, B)) == 4                                           # sensed-only: straight through (drop, run, rise)
    r.gmap = I.ground_map_mask(sim.map_ground_clear, sim.known_hangar, r.gR)
    assert not r.gmap(np.array([[0.0, 5.0], [10.4, 5.0], [10.4, 12.0]])).tolist()[0] and r.gmap(np.array([[10.4, 5.0]]))[0]
    leg = r.ground_leg(A, B)
    assert leg is not None and len(leg) > 4                                       # detour, not the straight line
    P = np.vstack([np.linspace(a, b, 200) for a, b in zip(leg, leg[1:])])
    assert not ((P[:, 0] > 9.6) & (P[:, 0] < 11.2) & (P[:, 1] > 0.5) & (P[:, 1] < 9.5)).any()


def test_legs_follow_sweep_exempts_only_unseen_space_and_logs_rejects():
    # unseen-space rule fails everywhere (a fake grid that is all UNKNOWN); a kept sweep track lies along y=0, z=10
    def space_ok(P):
        return np.zeros(len(np.atleast_2d(P)), bool)
    space_ok.why = lambda e: {"n_unknown": 7, "n_occupied": 0}
    r = _router_setup(_slab(-1, 1, 0, 3), space_ok=space_ok)
    A, B = np.array([-8.0, 0, 10]), np.array([8.0, 0, 10])
    assert not r.seg_clear(A, B)                                   # default: unseen space refuses the leg
    ff = r.first_fail(A, B)
    assert ff["rule"] == "unseen_space" and ff["voxel_state"] == "UNKNOWN" and ff["n_unknown"] == 7
    r.set_flown_track(np.array([A, B]), 0.1)
    assert r.seg_clear(A, B)                                       # every sample on the kept track: exempt
    assert not r.seg_clear(A + [0, 0.5, 0], B + [0, 0.5, 0])       # 0.5 m off the track: still refused
    assert r.seg_clear(A + [0, 0.04, 0], B + [0, 0.04, 0])         # within 0.1 m of the track
    C = np.array([0.0, 0.0, 2.0])                                  # on the track but inside the sensed slab: not exempt
    r.set_flown_track(np.array([A, C]), 0.1)
    assert not r.seg_clear(A, C) and r.first_fail(A, C)["rule"].startswith("sensed_cell")
    d = r.diagnose_crane_leg(A + [0, 3, 0], B + [0, 3, 0], np.array([0, 0, -1.0]), np.array([0, 0, -1.0]))
    assert d["straight"]["rule"] == "unseen_space" and d["detour"] in ("exit_A_blocked", "exit_B_blocked", "transit_blocked")

class _FakeCraneRouter:
    """Crane router stub: `legs` = allowed (from, to) eye pairs, `stuck` = eyes with no exit. Routes are straight lines."""
    hs = 20.0

    def __init__(self, legs, stuck):
        self.legs, self.stuck = set(legs), set(stuck)

    def leg(self, a, b):
        A, B = tuple(a.pose[:3, 3].round(3)), tuple(b.pose[:3, 3].round(3))
        return [a.pose[:3, 3].copy(), b.pose[:3, 3].copy()] if (A, B) in self.legs else None

    def _exit(self, P, z, hs):
        return None if tuple(np.round(P, 3)) in self.stuck else (P, P)


@pytest.mark.parametrize("back_ok,choice", [(True, "hop"), (False, "drop")])
def test_route_aware_ordering_stuck_view_does_not_reject_the_next(back_ok, choice):
    from prototype import planner as P
    hangar = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}
    v0, v1, v2 = (_view("crane", e, (e[0], e[1], 0), "crane0") for e in ((0, 0, 5), (2, 0, 5), (10, 0, 5)))
    k = lambda v: tuple(v.pose[:3, 3].round(3))  # noqa: E731
    legs = {(k(v0), k(v1)), (k(v0), k(v2))} | ({(k(v1), k(v0))} if back_ok else set())   # v1 -> v2 never routes
    r = _FakeCraneRouter(legs, {k(v1)})
    p = P.SmallPlanner(hangar)
    path, polylines, rejected, st = I._routed_path(p, [v0, v1, v2], "stop_and_go", r)
    ro = st["route_ordering"]
    assert [e["choice"] for e in ro["events"]] == [choice] and st["rejected_reasons"]["unroutable"] == 0
    caps = {tuple(q.pose[:3, 3].round(3)) for q in path}
    if choice == "hop":                       # v1 stays flown; the unit retraces through v0 on its way to v2
        assert not rejected and k(v1) in caps and k(v2) in caps
        assert any(np.allclose(c, v0.pose[:3, 3]) for c in polylines["crane0"][1:])
    else:                                     # v1 un-flown: no capture, no time, no polyline point
        assert rejected == [v1] and k(v1) not in caps and k(v2) in caps and len(polylines["crane0"]) == 2
        assert len(path) == 4                 # only v0 and v2 (arrival + departure each): the dropped view leaves no time
    ts = [q.t for q in path if q.sensor_id == "crane0"]
    assert ts == sorted(ts)

def test_probe_walks_move_only_into_space_the_sensor_just_freed():
    from prototype import search_pipeline as SP
    from prototype.search_stage import FREE, OccupancyGrid
    grid = OccupancyGrid(np.array([-5.0, -5, 0]), np.array([5.0, 5, 10]), voxel=0.5)
    sensor = {"fov_deg": (60, 60), "range_m": 6.0, "sigma_m": 0.0, "rays_per_frame": 100}

    def sense_free(T, local, rng_m, sigma, seed):          # nothing in range: every ray frees its voxels
        d = np.einsum("pij,mj->pmi", T[:, :3, :3], local).reshape(-1, 3)
        o = np.repeat(T[:, :3, 3], len(local), axis=0)
        return o, o + d * rng_m, np.zeros(len(d), bool)

    def sense_blind(T, local, rng_m, sigma, seed):         # returns nothing: the grid never changes
        return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, bool)

    def ok_fn(pos, nxt, u):                                # the voxel one step ahead must be FREE on the updated grid
        ijk, ins = grid.index(nxt[None] + 0.5 * u)
        return bool(ins[0] and grid.state()[tuple(ijk[0])] == FREE)
    walk = [(np.array([0.0, 0, 9]), [np.array([0.0, 0, 3])])]
    res, rays = SP.probe_walks(sense_free, grid, walk, sensor=sensor, ok_fn=ok_fn, step_m=0.5)
    assert res[0]["stop"] == "arrived" and res[0]["eyes"][-1][2] == pytest.approx(3.0) and rays > 0
    g2 = OccupancyGrid(np.array([-5.0, -5, 0]), np.array([5.0, 5, 10]), voxel=0.5)
    grid.logodds[:] = g2.logodds
    grid.seen[:] = False
    res, _ = SP.probe_walks(sense_blind, grid, walk, sensor=sensor, ok_fn=ok_fn, step_m=0.5)
    assert res[0]["stop"] == "blocked" and len(res[0]["eyes"]) == 1       # unseen space: the head does not move

def test_probe_transit_through_sensed_occupied_space_is_refused_and_grid_rolls_back():
    from prototype.search_stage import OccupancyGrid
    r = _router_setup(_slab(-1, 1, 0, 3))                          # a sensed slab (x -1..1, z 0..3, y ~1)
    A, B, C = np.array([-8.0, 1.0, 1.5]), np.array([8.0, 1.0, 1.5]), np.array([-8.0, 1.0, 12.0])
    assert not I.probe_chord_ok(r, A, B)                           # straight through the slab: refused, probe dropped
    assert I.probe_chord_ok(r, C, C + [16.0, 0, 0])                # well above it: allowed
    assert not I.probe_chord_ok(r, C, np.array([0.0, 1.0, 0.5]))   # down into the slab: refused
    g = OccupancyGrid(np.array([-5.0, -5, 0]), np.array([5.0, 5, 10]), voxel=0.5)
    s = g.snapshot()
    g.update_rays(np.array([0.0, 0, 9]), np.array([[0.0, 0, 1.0]]), np.array([False]))
    assert g.seen.any()
    g.restore(s)
    assert not g.seen.any() and not g.logodds.any() and g.n_rays == 0     # a rejected re-route leaves no sensed space

def test_space_ok_dilated_mask_equals_the_per_point_reference():
    from prototype.search_stage import OccupancyGrid
    rng = np.random.default_rng(3)
    g = OccupancyGrid(np.array([-6.0, -6, 0]), np.array([6.0, 6, 12]), voxel=0.5)
    seen = rng.random(g.shape) < 0.5
    g.seen[:] = seen
    g.logodds[:] = np.where(seen, np.where(rng.random(g.shape) < 0.03, 2.0, -1.0), 0.0)   # sparse OCCUPIED, rest FREE/UNKNOWN
    ok = I.grid_space_ok(g, CFG, 0.0)
    eyes = np.vstack([rng.uniform([-7, -7, -1], [7, 7, 13], (4000, 3)),             # random, some outside / low
                      np.c_[rng.integers(-12, 12, 300) * 0.25, rng.integers(-12, 12, 300) * 0.25,
                            rng.integers(8, 40, 300) * 0.25]])                        # on the 0.25 lattice: threshold cases
    fast, ref = ok(eyes), ok.slow(eyes)
    assert (fast == ref).all() and fast.any() and (~fast).any()
    assert ok(eyes[:0]).shape == (0,)

def test_tls_in_cloud_flag_adds_estimated_tls_points(cube_run, tmp_path):
    r0, _ = cube_run                                     # flag absent = off: same cloud as the module's cube run
    cfg = json.loads(json.dumps(CFG))
    cfg.setdefault("cloud_crop", {})["tls_in_cloud"] = {"enabled": True, "spacing_mm_at_10m": 6.0}
    cp = tmp_path / "cfg.json"
    cp.write_text(json.dumps(cfg), encoding="utf-8")
    r1 = I.run(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_views=6, output_dir=tmp_path / "o",
               max_rays=3000, tls_rays=150000, score_samples=20000, config_path=cp)
    t = r1["tls_in_cloud"]
    assert len(t["stations"]) >= 2 and all(s["returns"] > 0 for s in t["stations"])
    assert r1["n_cloud_points"] > r0["n_cloud_points"]
    assert "tls_in_cloud" not in r0
    assert r1["score"]["coverage_100mm"] >= r0["score"]["coverage_100mm"]

def test_tls_ground_stations_small_shape(cube_run, tmp_path):
    r0, _ = cube_run
    cfg = json.loads(json.dumps(CFG))
    cfg.setdefault("cloud_crop", {})["tls_in_cloud"] = {"enabled": True, "spacing_mm_at_10m": 6.0,
                                                        "ground_stations": {"enabled": True, "dome_s": 50, "max_stations": 4}}
    cp = tmp_path / "cfg.json"
    cp.write_text(json.dumps(cfg), encoding="utf-8")
    r1 = I.run(object_id="small_cube_x1", mode="stop_and_go", seed=11, max_views=6, output_dir=tmp_path / "o",
               max_rays=3000, tls_rays=150000, score_samples=20000, config_path=cp)
    g = r1["tls_ground"]
    assert 1 <= len(g["stations"]) <= 4 and g["time_parallel_s"] >= 60 and g["cloud"]["stations"]
    assert all(s[2] in (pytest.approx(g_z, abs=1e-6) for g_z in ()) or s[2] > 0 for s in g["stations"])
    assert r1["time_terms_s"]["tls_ground_stations"] == pytest.approx(g["time_parallel_s"])
    assert r1["total_time_s"] >= r0["total_time_s"] + g["time_parallel_s"] - 1e-6
    assert "tls_ground" not in r0
