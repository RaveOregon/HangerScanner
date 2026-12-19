"""Diagnostic arguments of the coverage planner: default plan unchanged, reasons attribute lost cells."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import coverage_planner as C  # noqa: E402

HANGAR = {"bounds_min": np.array([-20.0, -20.0, 0.0]), "bounds_max": np.array([20.0, 20.0, 15.0])}
KW = dict(fov_deg=(44.7, 33.1), range_m=(0.5, 1.6), overlap=0.3, standoff=1.0)


def _plane(f):
    u, v = np.meshgrid(np.arange(0, 4, 0.1), np.arange(0, 3, 0.1))
    return f(u.ravel(), v.ravel())


def _roof_and_deck():
    """A sensed deck at z=7 under a sensed roof at z=9: eyes between them are fine; eyes above the deck
    but under the roof are blocked by the crane column rule; the roof's own view is above everything."""
    deck = _plane(lambda u, v: np.c_[u, v, np.full(u.size, 7.0)])
    roof = _plane(lambda u, v: np.c_[u, v, np.full(u.size, 8.2)])
    return np.vstack([deck, roof])


def test_diagnose_does_not_change_the_plan():
    wall = _plane(lambda u, v: np.c_[np.full(u.size, 5.0), u - 2, v + 4])
    a = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], **KW)
    b = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], diagnose=True, **KW)
    assert [v.sensor_id for v in a.views] == [v.sensor_id for v in b.views]
    assert all(np.array_equal(x.pose, y.pose) for x, y in zip(a.views, b.views))
    assert b.diag["reason"].shape == (b.stats["n_cells"],)


def test_reasons_partition_cells_and_baseline_matches_greedy_reach():
    pts = _roof_and_deck()
    p = C.plan_coverage_views(pts, HANGAR, viewpoints=[[8.0, 8.0, 0.5]], diagnose=True, **KW)
    d = p.stats["diagnosis"]
    counts = np.bincount(p.diag["reason"], minlength=6)
    assert counts.sum() == p.stats["n_cells"]
    assert counts[0] == d["coverable"]["baseline"]
    assert d["coverable"]["baseline"] <= d["coverable"]["no_column_rule"] <= d["coverable"]["no_rules"]
    assert d["coverable"]["baseline"] <= d["coverable"]["no_clearance"] <= d["coverable"]["no_rules"]
    assert p.stats["covered_cells"] <= d["coverable"]["baseline"]


def test_crane_column_rule_loses_cells_and_switch_recovers_them():
    pts = _roof_and_deck()
    on = C.plan_coverage_views(pts, HANGAR, viewpoints=[[8.0, 8.0, 0.5]], diagnose=True, crane_rule="legacy", **KW)
    off = C.plan_coverage_views(pts, HANGAR, viewpoints=[[8.0, 8.0, 0.5]], crane_column_rule=False, **KW)
    assert on.diag["reason"].tolist().count(2) > 0           # cells lost only to the column rule
    assert off.stats["covered_cells"] > on.stats["covered_cells"]
    assert off.stats["covered_cells"] == on.stats["diagnosis"]["coverable"]["no_column_rule"]


def test_default_arguments_keep_column_rule_on():
    import inspect
    sig = inspect.signature(C.plan_coverage_views).parameters
    assert sig["crane_column_rule"].default is True and sig["crane_rule"].default == "head_clearance" and sig["diagnose"].default is False


def _head_ok(plan, p):
    h = plan.stats["head"]
    cells = C._cells(p, plan.stats["cell_m"])
    crane = np.array([v.pose[:3, 3] for v in plan.views if v.unit == "crane"]).reshape(-1, 3)
    return C.head_violations(crane, cells, h["radius_m"], h["up_m"], h["down_m"]), len(crane)


def test_head_rule_no_planned_crane_eye_violates_head_clearance():
    pts = _roof_and_deck()
    for kw in ({}, dict(head_radius_m=0.8, head_up_m=1.0, head_down_m=0.5, head_raise_max_m=1.0)):
        p = C.plan_coverage_views(pts, HANGAR, viewpoints=[[8.0, 8.0, 0.5]], **kw, **KW)
        v, n = _head_ok(p, pts)
        assert n > 0 and (v == 0).all()


def test_head_rule_covers_at_least_legacy_and_raises_eyes():
    # a wall with a ledge cell row 0.1 m below where the eye lands: head rule lifts the eye, legacy cannot
    wall = _plane(lambda u, v: np.c_[np.full(u.size, 5.0), u - 2, v + 4])
    ledge = np.c_[np.full(30, 4.3), np.linspace(-1.5, 1.5, 30), np.full(30, 5.4)]
    pts = np.vstack([wall, ledge])
    a = C.plan_coverage_views(pts, HANGAR, viewpoints=[[-10.0, 0, 1.0]], **KW)
    b = C.plan_coverage_views(pts, HANGAR, viewpoints=[[-10.0, 0, 1.0]], crane_rule="legacy", **KW)
    assert a.stats["covered_cells"] >= b.stats["covered_cells"]
    v, n = _head_ok(a, pts)
    assert (v == 0).all()


def test_head_rule_never_lifts_through_geometry_above():
    # roof 0.4 m above the only possible eye height and sensed cells just below it: nothing may be planned there
    low = _plane(lambda u, v: np.c_[u, v, np.full(u.size, 6.0)])
    roof = _plane(lambda u, v: np.c_[u, v, np.full(u.size, 6.4)])
    p = C.plan_coverage_views(np.vstack([low, roof]), HANGAR, viewpoints=[[8.0, 8.0, 0.5]], **KW)
    v, n = _head_ok(p, np.vstack([low, roof]))
    assert (v == 0).all()
