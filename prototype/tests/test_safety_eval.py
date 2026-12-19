"""Tests for prototype/safety_eval.py (truth-side head clearance and swept-path collision).

Writes prototype/experiments/results/safety_eval_tests.json at the end of the module.
The b787 test regenerates the planned crane eyes (same setup as experiments/planner_rule_fix.py,
seed 11) because planner_rule_fix.json stores only summary numbers, not eye positions.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.safety_eval import TruthSafety  # noqa: E402

REPORT = {"module": "prototype/safety_eval.py",
          "head_default_m": {"radius": 0.5, "up": 0.6, "down": 0.3},
          "note": "head dimensions are placeholders, not hardware numbers; truth mesh used for evaluation only",
          "tests": {}}
TOL = 0.011  # cube cases are axis aligned: sampling error is far below sample_m/2


def _evidence_path(name):
    """Evidence goes to SMALL_TEST_EVIDENCE_DIR or the system temp dir, never experiments/results."""
    import os, tempfile
    d = Path(os.environ.get("SMALL_TEST_EVIDENCE_DIR") or Path(tempfile.gettempdir()) / "small_test_evidence")
    d.mkdir(parents=True, exist_ok=True)
    return d / name

OUT = _evidence_path("safety_eval_tests.json")


@pytest.fixture(scope="module")
def cube():
    return TruthSafety(trimesh.creation.box(extents=(2, 2, 2)), path_search_m=3.0, check_inside=True)  # faces at +-1


@pytest.fixture(scope="module", autouse=True)
def _write_report():
    yield
    REPORT["passed_all_recorded"] = all(t.get("pass", True) for t in REPORT["tests"].values())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(REPORT, indent=1), encoding="utf-8")


def test_known_cube_clearances(cube):
    cases = {"above": ([0, 0, 3], 1.7),          # head bottom 2.7, cube top 1
             "beside": ([3, 0, 0], 1.5),         # head edge x=2.5, cube face 1
             "diag": ([2, 2, 0], np.hypot(1, 1) - 0.5),
             "below": ([0, 0, -3], 3 - 0.6 - 1)}  # head top -2.4, cube bottom -1
    got = {}
    for k, (eye, want) in cases.items():
        got[k] = {"eye": eye, "expected_m": float(want), "got_m": float(cube.head_clearance([eye])[0])}
        assert got[k]["got_m"] == pytest.approx(want, abs=TOL), k
    inside = float(cube.head_clearance([[0, 0, 0]])[0])
    touching = float(cube.head_clearance([[0, 0, 1.2]])[0])  # head bottom 0.9 is inside the top face
    assert inside == 0.0 and touching == 0.0
    REPORT["tests"]["known_cube_clearances"] = {"cases": got, "inside_m": inside, "touching_m": touching, "pass": True}


def test_raised_eyes_gain_clearance(cube):
    low, raised = [0, 0, 1.5], [0, 0, 1.8]
    d0, d1 = (float(cube.head_clearance([e])[0]) for e in (low, raised))
    assert d0 == pytest.approx(0.2, abs=TOL) and d1 == pytest.approx(0.5, abs=TOL)
    rep0, rep1 = cube.eye_report([low], 0.3), cube.eye_report([raised], 0.3)
    assert not rep0["pass"] and rep1["pass"] and rep0["n_below_min"] == 1
    REPORT["tests"]["raised_eyes"] = {"before_m": d0, "after_m": d1, "raise_m": 0.3, "min_required_m": 0.3,
                                      "before_pass": rep0["pass"], "after_pass": rep1["pass"], "pass": True}


def test_path_through_cube_collides(cube):
    eyes = [[-4, 0, 0], [4, 0, 0]]
    r = cube.check_path(eyes)
    assert r["colliding_segments"] == [0] and r["min_clearance_m"] == 0.0 and not r["pass"]
    # eyes at both ends clear, but a path that starts inside (no surface in the swept volume) still fails
    assert not cube.check_path([[0, 0, 0], [0.2, 0, 0]])["pass"]
    REPORT["tests"]["path_through_cube"] = {"eyes": eyes, "result": r, "pass": True}


def test_path_around_cube_is_clear(cube):
    around = [[-4, 0, 0], [-4, 4, 0], [4, 4, 0], [4, 0, 0]]
    over = [[-4, 0, 3], [4, 0, 3]]
    ra, ro = cube.check_path(around), cube.check_path(over)
    assert ra["pass"] and ra["n_colliding"] == 0
    assert ro["pass"] and ro["min_clearance_m"] == pytest.approx(1.7, abs=TOL)
    # (-4,4)->(4,4) is 2.5 m clear; the closest segment is the x=-4 leg at 3 - 0.5 = 2.5 as well
    assert ra["min_clearance_m"] == pytest.approx(2.5, abs=TOL)
    REPORT["tests"]["path_around_cube"] = {"around": ra, "over_top": ro, "pass": True}


def test_graze_threshold(cube):
    hit = cube.check_path([[-4, 1.4, 0], [4, 1.4, 0]])   # head edge y=0.9 < 1: intersects
    miss = cube.check_path([[-4, 1.6, 0], [4, 1.6, 0]], min_clearance_m=0.0)  # head edge y=1.1: 0.1 gap, contact-only test
    need = cube.check_path([[-4, 1.6, 0], [4, 1.6, 0]], min_clearance_m=0.3)
    assert hit["n_colliding"] == 1 and miss["n_colliding"] == 0 and need["n_colliding"] == 1
    assert miss["min_clearance_m"] == pytest.approx(0.1, abs=TOL)
    REPORT["tests"]["graze_threshold"] = {"hit": hit, "miss_0.1m": miss, "miss_with_0.3m_margin": need, "pass": True}


def test_head_size_changes_result():
    mesh = trimesh.creation.box(extents=(2, 2, 2))
    small = TruthSafety(mesh).head_clearance([[3, 0, 0]])[0]
    big = TruthSafety(mesh, radius=0.8, up=0.8, down=0.5).head_clearance([[3, 0, 0]])[0]
    assert small == pytest.approx(1.5, abs=TOL) and big == pytest.approx(1.2, abs=TOL)
    REPORT["tests"]["head_params_configurable"] = {"default_m": float(small), "conservative_m": float(big), "pass": True}


# ---- real b787 eye set (slow: runs the search + coverage plan once) ----
@pytest.fixture(scope="module")
def b787():
    from prototype import coverage_planner as C, integration as I, paths
    from prototype.experiments import planner_rule_fix as R
    cfg = I.load_config()
    sim, found, stations, spec, kw = R.setup(cfg, "b787_10", 11)
    out = {"mesh": sim.object_mesh}
    for name in ("head_default", "head_conservative"):
        plan = C.plan_coverage_views(found.points, sim.known_hangar, **R.SETTINGS[name], **kw)
        crane = [v for v in plan.views if v.unit == "crane"]
        ordered = paths.order_views(crane, unit="crane")
        out[name] = np.array([v.pose[:3, 3] for v in ordered])
    return out


def test_b787_eyes(b787):
    t0 = time.time()
    heads = {"head_default": (0.5, 0.6, 0.3), "head_conservative": (0.8, 0.8, 0.5)}
    res = {}
    for name, (r, u, d) in heads.items():
        eyes = b787[name]
        ts = TruthSafety(b787["mesh"], radius=r, up=u, down=d)
        t1 = time.time()
        eye_rep = ts.eye_report(eyes, 0.3)
        eye_s = time.time() - t1
        t1 = time.time()
        path_rep = ts.check_path(eyes)
        res[name] = {"head_m": {"radius": r, "up": u, "down": d}, "n_planned_crane_eyes": int(len(eyes)),
                     "eyes": eye_rep, "path_in_planner_order": path_rep,
                     "eval_seconds": {"eyes": round(eye_s, 1), "path": round(time.time() - t1, 1)}}
        assert eye_rep["n_eyes"] == len(eyes) > 1000
        assert path_rep["n_segments"] == len(eyes) - 1
        assert 0 <= eye_rep["min_clearance_m"] <= ts.search_m
        # cross-check the fast query against brute force over all samples for the worst eyes
        from prototype.safety_eval import _cyl_dist
        ins = ts.inside_solid(eyes)
        w = np.argsort(ts.head_clearance(eyes))[:5]
        for i in w:
            brute = float(_cyl_dist(ts.points, eyes[i], r, u, d).min())
            assert min(brute, ts.search_m) == pytest.approx(float(ts.head_clearance(eyes[i:i + 1])[0]), abs=1e-9)
        # collisions reported for a segment must be reproducible at its endpoints' clearance
        for i in path_rep["colliding_segments"][:5]:
            assert ts.segment_clearance(eyes[i], eyes[i + 1]) < ts.min_clearance_m
    REPORT["tests"]["b787_planned_crane_eyes"] = {
        "source": "regenerated: planner_rule_fix.setup(seed 11) + plan_coverage_views; eyes not stored in planner_rule_fix.json",
        "reference_planner_rule_fix_json": {"head_default_crane_views": 4624, "head_conservative_crane_views": None},
        "results": res, "total_seconds": round(time.time() - t0, 1),
        "pass": True, "gate_result_note": "pass above means the checks ran; see results.*.eyes.pass and results.*.path_in_planner_order.pass for the safety verdict"}


def test_check_path_defaults_to_required_clearance_not_zero():
    """A leg 0.2 m from the cube passes a zero requirement but fails the default 0.3 m one."""
    ts = TruthSafety(trimesh.creation.box(extents=(2, 2, 2)), path_search_m=3.0)
    assert ts.min_clearance_m == 0.3
    eyes = np.array([[-3.0, -1.7, 1.0], [3.0, -1.7, 1.0]])   # head radius 0.5 -> 0.2 m from the x=... face at y=-1
    assert ts.check_path(eyes, min_clearance_m=0.0)["pass"]
    r = ts.check_path(eyes)
    assert not r["pass"] and r["min_required_m"] == 0.3
    assert TruthSafety(trimesh.creation.box(extents=(2, 2, 2)), path_search_m=3.0, min_clearance_m=0.1).check_path(eyes)["pass"]
    assert ts.eye_report(eyes)["min_required_m"] == 0.3
