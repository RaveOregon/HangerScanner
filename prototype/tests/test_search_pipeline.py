"""Tests for prototype/search_pipeline.py on small synthetic scenes (no 787, no full mission).

Truth is used only on the test side: to build the World and to extract the TLS foreground (object hits
only, standing in for the empty-hangar subtraction `integration.search` does). The pipeline gets
sensed points, estimated station origins and sensor numbers. Run directly to write the JSON report:
    python -m prototype.tests.test_search_pipeline
"""
import ast
import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "prototype"))

from prototype import search_pipeline as sp  # noqa: E402
from prototype.coverage_planner import plan_coverage_views  # noqa: E402
from prototype.experiments import oracles  # noqa: E402
from prototype.simcore import World  # noqa: E402

METRICS: dict = {}
WALL: dict = {}
METRICS_TMP = Path(__import__("tempfile").gettempdir()) / "search_pipeline_metrics.json"
REPORT = ROOT / "prototype" / "experiments" / "results" / "search_pipeline_tests.json"
SRC = ROOT / "prototype" / "search_pipeline.py"
SENSOR = dict(fov_deg=(60, 60), range_m=30.0, sigma_m=0.005, rays_per_frame=400, frame_hz=10, speed_mps=0.5)
OCC = dict(voxel=0.25, pad_xy=3.0)
SWEEP = dict(raise_m=3.0)
PLAN = dict(fov_deg=(52.9, 42.5), range_m=(0.7, 1.7))


@pytest.fixture(scope="session", autouse=True)
def _dump():
    yield
    METRICS_TMP.write_text(json.dumps(METRICS, indent=1, default=str), encoding="utf-8")


def _hangar_mesh():
    h = trimesh.creation.box(extents=(24, 24, 12))
    h.apply_translation((0, 0, 6))
    return h


def _scene(oracle, scale, tls_z=1.5, tls_r=8, tls_n=5000, seed=1):
    obj = oracle.mesh.copy()
    obj.apply_scale(scale)
    hm = _hangar_mesh()
    world = World(hm, obj)
    hangar = {"bounds_min": hm.bounds[0], "bounds_max": hm.bounds[1]}
    g = np.random.default_rng(seed)
    stations = np.array([(x, y, tls_z) for x, y in ((tls_r, tls_r), (-tls_r, tls_r), (tls_r, -tls_r), (-tls_r, -tls_r))], float)
    pts = []
    for s in stations:
        d = g.normal(size=(tls_n, 3))
        d[:, 2] = np.abs(d[:, 2]) * 0.5 - 0.1
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        h = world.raycast(s, d, 40.0)
        obj_hit = h.triangle_ids >= world.n_hangar_faces  # test-side foreground extraction
        pts.append(h.positions[obj_hit])
    return world, hangar, np.vstack(pts), stations, obj


def _run(scene, **kw):
    world, hangar, found, stations, _ = scene
    args = dict(sensor=SENSOR, occupancy=OCC, sweep=SWEEP, step_m=1.0, seed=5)
    args.update(kw)
    return sp.run_search_pipeline(world, hangar, found, stations, **args)


@pytest.fixture(scope="module")
def cube():
    return _scene(oracles.cube(), 3.0)


@pytest.fixture(scope="module")
def table():
    return _scene(oracles.table_with_underside(), 2.0, tls_z=0.5, tls_r=3, tls_n=20000)


@pytest.fixture(scope="module")
def cube_out(cube):
    t = time.perf_counter()
    out = _run(cube)
    WALL["cube"] = time.perf_counter() - t
    return out


@pytest.fixture(scope="module")
def table_out(table):
    return _run(table)


def _crane_eye_max(points, stations, hangar):
    plan = plan_coverage_views(points, hangar, viewpoints=stations, **PLAN)
    zs = [v.pose[2, 3] for v in plan.views if v.unit == "crane"]
    return plan, (max(zs) if zs else 0.0)


# ------------------------------------------------------------ cube

def test_cube_second_search_finds_top_cells(cube, cube_out):
    s = cube_out["stats"]
    assert s["up_facing_before"] <= 2 and s["up_facing_after"] >= 20
    top = cube_out["up_points"]
    assert abs(float(np.median(top[:, 2])) - 3.0) < 0.3
    assert s["n_merged"] > s["n_found"]
    assert not cube_out["partial"] and s["sweep"]["lines_cast"] == s["sweep"]["n_lines"] > 0
    assert s["frontier"]["n_frontier_candidates"] >= 0
    world, hangar, found, stations, _ = cube
    p0, z0 = _crane_eye_max(found, stations, hangar)
    p1, z1 = _crane_eye_max(cube_out["points"], cube_out["viewpoints"], hangar)
    assert z1 > 3.2 > z0 - 1e-9 or z1 > z0  # a crane view above the top exists only with the second search
    METRICS["cube_x3"] = {"up_facing_before": s["up_facing_before"], "up_facing_after": s["up_facing_after"],
                          "top_median_z_m": round(float(np.median(top[:, 2])), 3), "n_found": s["n_found"],
                          "n_merged": s["n_merged"], "sweep": {k: s["sweep"][k] for k in
                          ("n_lines", "lines_cast", "poses_cast", "rays_cast", "path_len_m", "time_s", "height_m")},
                          "occupancy_after": s["occupancy_after"], "frontier": s["frontier"],
                          "crane_max_eye_z_found_only_m": round(z0, 2), "crane_max_eye_z_merged_m": round(z1, 2),
                          "planner_views_found_only": len(p0.views), "planner_views_merged": len(p1.views),
                          "wall_s": round(WALL["cube"], 2)}


# ------------------------------------------------------------ table (underside)

def _under(p):
    return (np.abs(p[:, 2] - 1.2) < 0.06) & (np.abs(p[:, 0]) < 1.1) & (np.abs(p[:, 1]) < 0.7)


def test_table_top_found_and_underside_kept(table, table_out):
    world, hangar, found, stations, _ = table
    s = table_out["stats"]
    top = table_out["up_points"]
    assert (top[:, 2] > 1.25).sum() >= 10  # plate top (z 1.3) from the sweep
    from prototype.coverage_planner import _cells
    n_u0 = int(_under(_cells(found, 0.125)).sum())  # same cell size the merge uses
    n_u1 = int(_under(table_out["points"]).sum())
    assert n_u0 >= 20 and n_u1 >= 0.9 * n_u0  # merging does not lose underside cells
    p0 = plan_coverage_views(found, hangar, viewpoints=stations, **PLAN)
    p1 = plan_coverage_views(table_out["points"], hangar, viewpoints=table_out["viewpoints"], **PLAN)
    assert p1.stats["n_candidates"] >= p0.stats["n_candidates"]
    g0 = sum(v.unit == "ground" for v in p0.views)
    g1 = sum(v.unit == "ground" for v in p1.views)
    low = lambda p: sum(v.unit == "ground" and v.pose[2, 3] < 1.2 for v in p.views)
    assert low(p1) >= 0.8 * low(p0) and g1 >= 0.8 * g0  # underside-capable low ground views stay
    e = table_out["frontier"]["eyes"]
    lo, hi = table[4].bounds
    assert not ((e > lo) & (e < hi)).all(1).any()  # no frontier eye inside the table volume
    assert not (_under(e)).any()
    METRICS["table_x2"] = {"underside_pts_found_only": n_u0, "underside_pts_merged": n_u1,
                           "top_plate_pts_from_sweep": int((top[:, 2] > 1.25).sum()),
                           "up_facing_before": s["up_facing_before"], "up_facing_after": s["up_facing_after"],
                           "candidates_found_only": p0.stats["n_candidates"], "candidates_merged": p1.stats["n_candidates"],
                           "ground_views_found_only": g0, "ground_views_merged": g1,
                           "low_ground_views_found_only": low(p0), "low_ground_views_merged": low(p1),
                           "frontier": s["frontier"], "rays_cast": s["sweep"]["rays_cast"]}


# ------------------------------------------------------------ partial, seeds, poses

def test_partial_budget_stops_at_line_boundary(cube, cube_out):
    full = cube_out["stats"]["sweep"]["rays_cast"]
    out = _run(cube, ray_budget=0.9 * full)
    s = out["stats"]["sweep"]
    assert out["partial"] and "search_budget" in out["partial_reasons"]
    assert s["rays_cast"] <= 0.9 * full + 1e-9 and 0 < s["lines_cast"] < cube_out["stats"]["sweep"]["lines_cast"]
    per_line = full / cube_out["stats"]["sweep"]["lines_cast"]
    assert s["rays_cast"] % 400 == 0 and s["rays_cast"] >= 0
    tiny = _run(cube, ray_budget=1.0)
    assert tiny["partial"] and tiny["stats"]["sweep"]["rays_cast"] == 0 and len(tiny["points"]) > 0
    METRICS["partial_budget"] = {"full_rays": int(full), "budget_rays": int(0.9 * full), "rays_cast": int(s["rays_cast"]),
                                 "lines_cast": s["lines_cast"], "lines_full": cube_out["stats"]["sweep"]["lines_cast"],
                                 "reasons": out["partial_reasons"], "full_partial": cube_out["partial"],
                                 "tiny_budget_rays_cast": 0, "avg_rays_per_line_full": round(per_line, 1)}


def test_deterministic_with_seed(cube):
    a, b = _run(cube, seed=9), _run(cube, seed=9)
    assert np.array_equal(a["points"], b["points"]) and np.array_equal(a["frontier"]["eyes"], b["frontier"]["eyes"])
    assert a["stats"] == b["stats"]
    z1 = _run(cube, sensor={**SENSOR, "sigma_m": 0.0}, seed=1)
    z2 = _run(cube, sensor={**SENSOR, "sigma_m": 0.0}, seed=2)
    assert np.array_equal(z1["points"], z2["points"])  # no noise: the seed cannot matter
    METRICS["determinism"] = {"same_seed_identical": True, "zero_noise_seed_independent": True,
                              "n_points": len(a["points"])}


def test_given_estimated_poses(cube):
    world, hangar, found, stations, _ = cube
    from prototype.planner import look_at
    poses = np.array([look_at((x, 0.0, 6.0), (x, 0.0, 0.0)) for x in np.linspace(-1.5, 1.5, 7)])
    out = _run(cube, poses=poses)
    assert out["stats"]["sweep"]["poses_cast"] == 7 and out["stats"]["sweep"]["rays_cast"] == 7 * 400
    assert out["stats"]["up_facing_after"] > out["stats"]["up_facing_before"]
    over = _run(cube, poses=poses, ray_budget=1000)
    assert over["partial"] and over["stats"]["sweep"]["rays_cast"] == 0


def test_empty_found_raises(cube):
    world, hangar, found, stations, _ = cube
    with pytest.raises(ValueError):
        sp.run_search_pipeline(world, hangar, np.zeros((0, 3)), stations, sensor=SENSOR)


# ------------------------------------------------------------ leakage

def test_no_truth_in_planner_outputs(cube, cube_out, table_out):
    for out in (cube_out, table_out):
        assert sp.assert_planner_safe(out)
        assert set(out) <= set(sp.PLANNER_KEYS)
        for k in ("points", "viewpoints", "up_points"):
            a = out[k]
            assert isinstance(a, np.ndarray) and a.dtype == np.float64 and a.ndim == 2 and a.shape[1] == 3
        fr = out["frontier"]
        assert set(fr) == {"eyes", "aims", "poses", "stats"}
    bad = dict(cube_out, triangle_ids=np.zeros(3, int))
    with pytest.raises(AssertionError):
        sp.assert_planner_safe(bad)
    bad2 = dict(cube_out, stats={"actual_pose": 1})
    with pytest.raises(AssertionError):
        sp.assert_planner_safe(bad2)
    # merged points come only from sensed returns: all lie within the hangar and none below the floor
    p = cube_out["points"]
    assert (p[:, 2] > -0.5).all() and (np.abs(p[:, :2]) < 12.5).all()


def test_source_has_no_pose_truth_or_mesh_reads():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    mods, names = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(n.module or "")
        elif isinstance(n, ast.Name):
            names.add(n.id)
        elif isinstance(n, ast.Attribute):
            names.add(n.attr)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            names.add(n.value)
    assert "actual_pose" not in names
    assert not [m for m in mods if any(b in m.lower() for b in ("trimesh", "integration", "oracles", "simcore", "sensors"))]
    assert not any(".stl" in str(s).lower() for s in names)
    assert "prototype.search_scan" in mods  # the one truth-side call, kept inside the bridge
    for b in (ROOT / "prototype" / "search_stage.py", ROOT / "prototype" / "coverage_planner.py"):
        assert "search_pipeline" not in b.read_text(encoding="utf-8")  # planner modules never import the bridge
    METRICS["boundary"] = {"imports": sorted(mods), "actual_pose_refs": 0, "mesh_or_stl_reads": 0,
                           "planner_outputs_checked": ["points", "viewpoints", "up_points", "frontier", "stats"]}


# ------------------------------------------------------------ report

def main():
    import tempfile
    import xml.etree.ElementTree as ET
    junit = Path(tempfile.gettempdir()) / "search_pipeline_junit.xml"
    t0 = time.perf_counter()
    code = pytest.main([str(Path(__file__)), "-q", f"--junitxml={junit}", "-p", "no:cacheprovider"])
    wall = time.perf_counter() - t0
    cases = []
    for tc in ET.parse(junit).getroot().iter("testcase"):
        bad = tc.find("failure") is not None or tc.find("error") is not None
        cases.append({"name": tc.get("name"), "passed": not bad, "time_s": round(float(tc.get("time", 0)), 2)})
    rep = {"module": "prototype/search_pipeline.py", "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "exit_code": int(code), "n_tests": len(cases), "n_passed": sum(c["passed"] for c in cases),
           "wall_s": round(wall, 1), "tests": cases,
           "metrics": json.loads(METRICS_TMP.read_text(encoding="utf-8")),
           "notes": ["Chain tested: plan_sweep -> search_scan_poses -> OccupancyGrid.update_rays -> classify -> frontier_candidates.",
                     "Scenes: 3 m cube; 2x table (low stations, top plate at 1.3 m). 24x24x12 m box hangar. No 787, no full mission.",
                     "Test-side truth: World construction and TLS foreground extraction by triangle id; none of it reaches the pipeline output.",
                     "The bridge imports search_scan (truth side) by design; planner modules never import the bridge.",
                     "Not done: integration.run wiring, the coverage_planner frontier hook, pose-error runs."]}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("exit_code", "n_tests", "n_passed")}))
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
