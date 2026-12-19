import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import coverage_planner as C  # noqa: E402

HANGAR = {"bounds_min": np.array([-20.0, -20.0, 0.0]), "bounds_max": np.array([20.0, 20.0, 15.0])}
KW = dict(fov_deg=(44.7, 33.1), range_m=(0.5, 1.6), overlap=0.3, standoff=1.0)


def _plane(axis_pts):
    u, v = np.meshgrid(np.arange(0, 4, 0.1), np.arange(0, 3, 0.1))
    return axis_pts(u.ravel(), v.ravel())


def test_wall_views_face_the_sensing_station_and_cover_it():
    # vertical wall at x=5 sensed from a station at x=-10: views must sit on the station side
    wall = _plane(lambda u, v: np.c_[np.full(u.size, 5.0), u - 2, v + 4])
    plan = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], **KW)
    assert plan.stats["covered_frac"] > 0.95 and plan.views
    for v in plan.views:
        eye, z = v.pose[:3, 3], v.pose[:3, 2]
        assert eye[0] < 5.0 and z[0] > 0.5            # in front of the wall, looking at it
        assert 0.5 <= np.linalg.norm(eye - [5, eye[1], eye[2]]) <= 1.6 + 1e-6
        assert v.sensor_id.startswith(("crane", "ground"))


def test_low_underside_gets_ground_views_at_pose_height():
    # underside plane at z=1.2 sensed from below: only a low (>= 0.4 m) ground bot can look up at it
    under = _plane(lambda u, v: np.c_[u - 2, v - 1.5, np.full(u.size, 1.2)])
    plan = C.plan_coverage_views(under, HANGAR, viewpoints=[[8.0, 8.0, 0.5]], **KW)
    assert plan.stats["covered_frac"] > 0.9
    assert all(v.unit == "ground" and v.pose[2, 3] >= 0.4 - 1e-9 and v.pose[2, 2] > 0.3 for v in plan.views)


def test_unreachable_points_stay_uncovered_not_faked():
    # a belly at z=6 with nothing sensed beside it: eyes under it would be crane-blocked (points above)
    # and above the ground-bot reach, so nothing may be planned for it
    belly = _plane(lambda u, v: np.c_[u, v, np.full(u.size, 6.0)])
    plan = C.plan_coverage_views(belly, HANGAR, viewpoints=[[8.0, 8.0, 0.5]], crane_rule="legacy", **KW)
    assert plan.stats["covered_frac"] < 0.5 and len(plan.uncovered) > 0


def test_deterministic_and_balanced_units():
    wall = _plane(lambda u, v: np.c_[np.full(u.size, 5.0), u * 5 - 10, v + 4])
    a = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], **KW)
    b = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], **KW)
    assert [v.sensor_id for v in a.views] == [v.sensor_id for v in b.views]
    assert all(np.array_equal(x.pose, y.pose) for x, y in zip(a.views, b.views))
    assert len({v.sensor_id for v in a.views}) > 1


def test_empty_input():
    plan = C.plan_coverage_views(np.zeros((0, 3)), HANGAR, **KW)
    assert plan.views == [] and plan.stats["n_views"] == 0


def test_frontier_candidates_go_through_the_same_checks():
    wall = _plane(lambda u, v: np.c_[np.full(u.size, 5.0), u - 2, v + 4])
    fr = {"eyes": np.array([[4.0, 0, 6.0], [4.0, 0, 99.0], [-30.0, 0, 6.0]]),   # ok, above ceiling, outside hangar
          "aims": np.array([[5.0, 0, 6.0]] * 3)}
    a = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], **KW)
    b = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], frontier=fr, **KW)
    assert b.stats["n_frontier_candidates_in"] == 3 and a.stats["n_frontier_candidates_in"] == 0
    assert b.stats["n_candidates"] == a.stats["n_candidates"] + 1   # only the in-bounds eye survives
    c = C.plan_coverage_views(wall, HANGAR, viewpoints=[[-10.0, 0, 1.0]], frontier={"eyes": np.zeros((0, 3)), "aims": np.zeros((0, 3))}, **KW)
    assert c.stats["n_candidates"] == a.stats["n_candidates"]


def test_raised_crane_eye_still_has_range_and_clearance():
    wall = _plane(lambda u, v: np.c_[np.full(u.size, 5.0), u - 2, v + 4])
    ledge = np.c_[np.full(30, 4.3), np.linspace(-1.5, 1.5, 30), np.full(30, 5.4)]
    pts = np.vstack([wall, ledge])
    p = C.plan_coverage_views(pts, HANGAR, viewpoints=[[-10.0, 0, 1.0]], head_raise_max_m=0.6, **KW)
    cells = C._cells(pts, p.stats["cell_m"])
    from scipy.spatial import cKDTree
    t = cKDTree(cells)
    for v in p.views:
        eye = v.pose[:3, 3]
        d = t.query(eye)[0]
        assert 0.3 - 1e-9 <= d <= 1.6 + 1e-6        # clearance kept, a surface cell stays inside sensor range
    assert p.stats["n_crane_eyes_raised"] >= 0


# ---- planner-side ground head rule and alternatives (sensed cells only)
GH = {"radius_m": 0.8, "up_m": 0.9, "down_m": 0.6}   # ground head 0.5/0.6/0.3 inflated by 0.3 m clearance


def _table_cells(top_z=1.56, half=(1.2, 1.0)):
    """What a far, low TLS senses of a table: the slab edge ring and the legs (no underside, no top)."""
    hx, hy = half
    t = np.linspace(-1, 1, 25)
    ring = np.vstack([np.c_[t * hx, np.full(25, s * hy)] for s in (-1, 1)] +
                     [np.c_[np.full(25, s * hx), t * hy] for s in (-1, 1)])
    slab = np.vstack([np.c_[ring, np.full(len(ring), z)] for z in (top_z, top_z + 0.08)])
    legs = np.vstack([np.c_[np.full(7, sx * (hx - 0.2)), np.full(7, sy * (hy - 0.2)), np.linspace(0.1, top_z - 0.1, 7)]
                      for sx in (-1, 1) for sy in (-1, 1)])
    return np.vstack([slab, legs])


def test_ground_head_rejects_a_sensed_leg_inside_the_cylinder():
    leg = np.c_[np.zeros(7), np.zeros(7), np.linspace(0, 1.5, 7)]
    ok, why = C.ground_head_check(np.array([[0.5, 0, 0.4], [1.2, 0, 0.4]]), leg, **{k + "_m" if not k.endswith("_m") else k: v for k, v in GH.items()})
    assert list(ok) == [False, True] and list(why) == [1, 0]


def test_ground_head_under_a_sensed_overhang_must_stay_below_the_underside():
    cells = _table_cells()
    ok, why = C.ground_head_check(np.array([[0, 0, 1.0], [0, 0, 0.4]]), cells, GH["radius_m"], GH["up_m"], GH["down_m"])
    # head top 1.0 + 0.9 reaches the slab edge ring (1.56): unseen underside -> reject (the ring in the head band
    # surrounds the eye, so "walled" fires first; a sparse ring is left to "overhang"); 0.4 + 0.9 = 1.3 stays below it
    assert why[0] in (2, 3) and why[1] == 0 and list(ok) == [False, True]


def test_sparse_overhang_edges_still_cap_the_head_height():
    corners = np.array([[sx * 1.2, sy * 1.0, 1.56] for sx in (-1, 1) for sy in (-1, 1)] +
                       [[0, sy * 1.0, 1.56] for sy in (-1, 1)])
    ok, why = C.ground_head_check(np.array([[0, 0, 1.0], [0, 0, 0.4]]), corners, GH["radius_m"], GH["up_m"], GH["down_m"])
    assert list(why) == [2, 0]


def test_wall_beside_the_eye_is_not_an_overhang():
    y, z = np.meshgrid(np.linspace(-2, 2, 17), np.linspace(0, 3, 13))
    wall = np.c_[np.full(y.size, 1.0), y.ravel(), z.ravel()]
    ok, why = C.ground_head_check(np.array([[0, 0, 0.4], [0, 0, 1.0]]), wall, GH["radius_m"], GH["up_m"], GH["down_m"])
    assert ok.all() and not why.any()


def _box_sides():
    u, z = np.meshgrid(np.linspace(-1, 1, 21), np.linspace(0.05, 1.45, 15))
    u, z = u.ravel(), z.ravel()
    one = np.ones_like(u)
    return np.vstack([np.c_[u, -one, z], np.c_[u, one, z], np.c_[-one, u, z], np.c_[one, u, z]])


STATIONS = [[-15.0, -15.0, 1.0], [15.0, -15.0, 1.0], [-15.0, 15.0, 1.0], [15.0, 15.0, 1.0]]


def test_old_rule_picks_ground_views_the_head_rule_forbids():
    pts = _box_sides()
    old = C.plan_coverage_views(pts, HANGAR, viewpoints=STATIONS, **KW)
    cells = C._cells(pts, old.stats["cell_m"])
    g = np.array([v.pose[:3, 3] for v in old.views if v.unit == "ground"])
    ok, _ = C.ground_head_check(g, cells, GH["radius_m"], GH["up_m"], GH["down_m"])
    assert len(g) and not ok.all()   # the bug this rule fixes: unsafe ground heads were planned


def test_head_rule_with_alternatives_keeps_every_ground_head_clear_and_the_coverage():
    pts = _box_sides()
    single = C.plan_coverage_views(pts, HANGAR, viewpoints=STATIONS, ground_head=GH, occlusion_aware_normals=True, **KW)
    alt = C.plan_coverage_views(pts, HANGAR, viewpoints=STATIONS, ground_head=GH, standoffs=(1.0, 1.25, 1.5),
                                occlusion_aware_normals=True, **KW)
    cells = C._cells(pts, alt.stats["cell_m"])
    for p in (single, alt):
        g = np.array([v.pose[:3, 3] for v in p.views if v.unit == "ground"])
        assert C.ground_head_check(g, cells, GH["radius_m"], GH["up_m"], GH["down_m"])[0].all()
        assert p.stats["n_ground_rejected_cylinder"] > 0
    assert alt.stats["covered_frac"] >= single.stats["covered_frac"] and alt.stats["covered_frac"] > 0.95
    assert set(alt.stats["n_views_by_standoff"]) == {"1.0", "1.25", "1.5"}
    for v in alt.views:                                   # each view carries the stand-off it was built with
        assert v.standoff in (1.0, 1.25, 1.5)


def test_standoffs_outside_sensor_range_are_ignored():
    pts = _box_sides()
    p = C.plan_coverage_views(pts, HANGAR, viewpoints=STATIONS, standoffs=(1.0, 2.5), **KW)
    assert p.stats["standoffs_m"] == [1.0]


def test_covered_frac_of_tracks_dropped_views():
    pts = _box_sides()
    p = C.plan_coverage_views(pts, HANGAR, viewpoints=STATIONS, ground_head=GH, standoffs=(1.0, 1.25, 1.5), **KW)
    full = C.covered_frac_of(p, p.views)
    assert abs(full - p.stats["covered_frac"]) < 1e-9
    assert C.covered_frac_of(p, p.views[: len(p.views) // 2]) < full
    assert C.covered_frac_of(p, []) == 0.0


def test_eye_inside_a_walled_enclosure_is_rejected_but_under_a_table_is_not():
    walls = _box_sides()                                       # 2 x 2 m box sides, no top sensed
    ok, why = C.ground_head_check(np.array([[0, 0, 0.4]]), walls, GH["radius_m"], GH["up_m"], GH["down_m"])
    assert list(why) == [3]
    ok, why = C.ground_head_check(np.array([[0, 0, 0.4]]), _table_cells(), GH["radius_m"], GH["up_m"], GH["down_m"])
    assert list(why) == [0]


def test_occlusion_aware_normals_point_out_of_a_box_seen_from_both_sides():
    cells = C._cells(_box_sides(), 0.25)
    out = cells - cells.mean(0)
    out[:, 2] = 0
    old = C.estimate_normals(cells, STATIONS)
    new = C.estimate_normals(cells, STATIONS, occlusion_aware=True)
    inward = lambda n: int((np.einsum("ij,ij->i", n, out) < 0).sum())
    assert inward(old) > len(cells) // 2       # the bug: stations behind the box outvote the one that sensed the cell
    assert inward(new) <= 0.05 * len(cells)


def test_no_planned_eye_inside_the_box_with_the_fixed_rules():
    p = C.plan_coverage_views(_box_sides(), HANGAR, viewpoints=STATIONS, ground_head=GH, standoffs=(1.0, 1.25, 1.5),
                              occlusion_aware_normals=True, **KW)
    eyes = np.array([v.pose[:3, 3] for v in p.views])
    assert not ((np.abs(eyes[:, :2]) < 1.0).all(1) & (eyes[:, 2] < 1.5)).any()   # crane eyes above the open top are fine
    assert p.stats["covered_frac"] > 0.95


def _pole_scan():
    """A 0.4 x 0.4 x 6 m pole as three far TLS stations measure it: each face point carries the station that saw it."""
    st = np.array([[-38.0, -34.0, 1.0], [38.0, -34.0, 1.0], [-38.0, 34.0, 1.0]])
    z = np.linspace(0.2, 5.8, 23)
    u = np.linspace(-0.18, 0.18, 4)
    U, Z = np.meshgrid(u, z)
    U, Z = U.ravel(), Z.ravel()
    h = np.full(U.size, 0.2)
    faces = [(np.c_[U, -h, Z], [0, -1, 0]), (np.c_[U, h, Z], [0, 1, 0]), (np.c_[-h, U, Z], [-1, 0, 0]), (np.c_[h, U, Z], [1, 0, 0])]
    pts, ids = [], []
    for P, n in faces:
        to = st[None] - P[:, None]
        dots = np.einsum("j,nsj->ns", np.asarray(n, float), to / np.linalg.norm(to, axis=2, keepdims=True))
        ids.append(np.argmax(dots, axis=1))   # the station in front of this face measured it
        pts.append(P)
    return np.vstack(pts), np.concatenate(ids), st


def test_measuring_station_signs_thin_pole_normals_outward():
    pts, ids, st = _pole_scan()
    cells = C._cells(pts, 0.25)
    out = cells - cells.mean(0)
    out[:, 2] = 0
    vd = C.cell_view_dirs(pts, 0.25, ids, st)
    old = C.estimate_normals(cells, st)
    new = C.estimate_normals(cells, st, view_dirs=vd)
    inward = lambda n: int((np.einsum("ij,ij->i", n, out) < 0).sum())
    assert inward(old) > len(cells) // 2      # stations on both sides of each face outvote the one that measured it
    assert inward(new) == 0


def test_planner_uses_station_attribution_when_given():
    pts, ids, st = _pole_scan()
    p = C.plan_coverage_views(pts, HANGAR, viewpoints=st, point_station=ids, station_pos=st, ground_head=GH,
                              standoffs=(1.0, 1.25, 1.5), **KW)
    assert p.stats["normal_sign_source"] == "measuring_station"
    eyes = np.array([v.pose[:3, 3] for v in p.views])
    assert not ((np.abs(eyes[:, :2]) < 0.2).all(1)).any()       # no eye inside the pole
    q = C.plan_coverage_views(pts, HANGAR, viewpoints=st, point_station=ids[:-1], station_pos=st, **KW)
    assert q.stats["normal_sign_source"] == "largest_dot"       # length mismatch (e.g. merged points): ignored


# ----------------------------------------------------------------- full ground envelope, crane cable, tilt alternatives
BODY = {"lo": [-0.404, -0.29, 0.0], "hi": [0.395, 0.29, 0.30], "mast_radius_m": 0.05, "clearance_m": 0.3}


def test_planner_envelope_copy_matches_the_truth_side_parts():
    import json
    from prototype import physical_clearance as PC
    root = Path(__file__).resolve().parents[1]
    for f in ("small.json", "medium_h.json", "medium.json"):
        env = json.loads((root / "config" / f).read_text(encoding="utf-8"))["coverage_planner"]["envelope"]
        for part in ("ground_chassis", "ground_wheels"):
            assert env[part]["lo"] == PC.DEFAULT_PARTS[part]["lo"] and env[part]["hi"] == PC.DEFAULT_PARTS[part]["hi"]
        assert env["ground_mast"]["radius_m"] == PC.DEFAULT_PARTS["ground_mast"]["radius_m"]
        assert env["crane_cable"]["radius_m"] == PC.DEFAULT_PARTS["crane_cable"]["radius_m"]


def test_ground_body_check_chassis_and_mast():
    leg = lambda x, y: np.c_[np.full(6, x), np.full(6, y), np.linspace(0.3, 1.0, 6)]
    eye, fwd, back = np.array([[0.0, 0, 0.4]]), np.array([[3.0, 0, 0.4]]), np.array([[-3.0, 0, 0.4]])
    assert C.ground_body_check(eye, fwd, leg(0.6, 0), 0.0, BODY)[0] == 4      # in front of the chassis
    assert C.ground_body_check(eye, back, leg(0.6, 0), 0.0, BODY)[0] == 4     # behind it (bot faces away)
    assert C.ground_body_check(eye, fwd, leg(0.0, 0.65), 0.0, BODY)[0] == 0   # beside it, outside 0.29 + 0.3
    assert C.ground_body_check(eye, np.array([[0.0, 3, 0.4]]), leg(0.0, 0.65), 0.0, BODY)[0] == 4  # yawed onto it
    high = np.array([[0.0, 0.0, 2.0]])
    shelf = np.array([[0.0, 0.2, 1.2]])                                      # above the chassis, beside the mast
    assert C.ground_body_check(high, fwd, shelf, 0.0, BODY)[0] == 5
    assert C.ground_body_check(high, fwd, np.array([[0.0, 0.0, 2.5]]), 0.0, BODY)[0] == 0   # above the eye: head rule's job
    assert C.ground_body_check(eye, fwd, leg(0.6, 0), 0.5, BODY)[0] == 4      # floor height shifts the box


def test_alternative_dirs_tilt_by_the_given_angles():
    n = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -0.6, 0.8]])
    d = C.alternative_dirs(n, (25.0, 45.0), 4)
    assert d.shape == (8, 3, 3)
    assert np.allclose(np.linalg.norm(d, axis=2), 1)
    cos = np.einsum("kij,ij->ki", d, n)
    assert np.allclose(cos[:4], np.cos(np.radians(25))) and np.allclose(cos[4:], np.cos(np.radians(45)))
    assert abs(d[0, 0, 2]) < 1e-9                                            # first bearing turns in the horizontal plane


def _wall_behind_pole():
    y, z = np.meshgrid(np.arange(-1.5, 1.5, 0.1), np.arange(3.0, 5.0, 0.1))
    wall = np.c_[np.zeros(y.size), y.ravel(), z.ravel()]                     # faces +x, crane height
    pole = np.c_[np.full(70, 1.2), np.zeros(70), np.linspace(0.1, 7.0, 70)]  # thin post 1.2 m in front of it
    return np.vstack([wall, pole])


def test_tilted_alternatives_save_views_whose_every_standoff_fails():
    pts = _wall_behind_pole()
    stn = [[-0.0 + 15, 0.0, 1.0], [15.0, 8.0, 1.0], [15.0, -8.0, 1.0]]
    kw = dict(viewpoints=stn, standoffs=(1.0, 1.25, 1.5), **KW)
    base = C.plan_coverage_views(pts, HANGAR, **kw)
    alt = C.plan_coverage_views(pts, HANGAR, alt_angles_deg=(25.0, 45.0), **kw)
    assert alt.stats["n_views_saved_by_tilt"] > 0 and alt.stats["n_alt_candidates_tried"] > 0
    assert alt.stats["covered_frac"] > base.stats["covered_frac"]
    assert alt.stats["n_views_saved_by_alternatives"] >= alt.stats["n_views_saved_by_tilt"]
    for v in alt.views:                                                      # every eye still clears the post
        e = v.pose[:3, 3]
        assert np.hypot(e[0] - 1.2, e[1]) >= 0.3 - 1e-9


def test_crane_cable_rule_rejects_eyes_under_sensed_structure():
    y, z = np.meshgrid(np.arange(-1.5, 1.5, 0.1), np.arange(3.0, 5.0, 0.1))
    wall = np.c_[np.zeros(y.size), y.ravel(), z.ravel()]
    x, yy = np.meshgrid(np.arange(0.0, 2.5, 0.1), np.arange(-2.0, 2.0, 0.1))
    slab = np.c_[x.ravel(), yy.ravel(), np.full(x.size, 8.0)]               # wing-like overhang far above the head
    pts = np.vstack([wall, slab])
    stn = [[15.0, 0.0, 1.0], [15.0, 8.0, 1.0]]
    off = C.plan_coverage_views(pts, HANGAR, viewpoints=stn, **KW)
    on = C.plan_coverage_views(pts, HANGAR, viewpoints=stn, crane_cable={"radius_m": 0.45}, **KW)
    under = lambda p: [v for v in p.views if v.unit == "crane" and v.pose[2, 3] < 8 and
                       -0.45 <= v.pose[0, 3] <= 2.45 and -2.0 <= v.pose[1, 3] <= 1.95]
    assert under(off) and not under(on)
    assert on.stats["n_crane_rejected_cable"] > 0 and on.stats["crane_cable"] == {"radius_m": 0.45}


def test_hypothesis_targets_win_a_view_of_an_unseen_top_without_entering_the_safety_rules():
    """Sides of a 2 m box are sensed, its top is not (frontier hypothesis). Without targets no view looks at the top;
    with them a downward crane view is chosen, covered_frac stays over sensed cells only."""
    y, z = np.meshgrid(np.arange(-1.0, 1.0, 0.1), np.arange(0.0, 2.0, 0.1))
    sides = np.vstack([np.c_[np.full(y.size, s_), y.ravel(), z.ravel()] for s_ in (-1.0, 1.0)]
                      + [np.c_[y.ravel(), np.full(y.size, s_), z.ravel()] for s_ in (-1.0, 1.0)])
    stn = [[8.0, 0, 1.0], [-8.0, 0, 1.0], [0, 8.0, 1.0], [0, -8.0, 1.0]]
    gx, gy = np.meshgrid(np.arange(-0.75, 1.0, 0.5), np.arange(-0.75, 1.0, 0.5))
    top = {"points": np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 2.0)], "normals": np.tile([0, 0, 1.0], (gx.size, 1))}
    kw = dict(KW, n_crane=1, n_ground=2)
    off = C.plan_coverage_views(sides, HANGAR, viewpoints=stn, **kw)
    on = C.plan_coverage_views(sides, HANGAR, viewpoints=stn, targets=top, **kw)
    down = lambda p: [v for v in p.views if v.pose[2, 2] < -0.7 and v.pose[2, 3] > 2.0]
    assert not down(off) and down(on)
    assert on.stats["n_targets"] == 16 and on.stats["n_targets_covered"] > 8 and on.stats["n_views_seeing_targets"] >= 1
    assert on.stats["n_cells"] == off.stats["n_cells"] and on.stats["covered_frac"] >= off.stats["covered_frac"] - 1e-9
    assert len(on.uncovered) <= on.stats["n_cells"]


def test_underside_targets_get_ground_eyes_below_and_respect_eye_ok():
    """A table top is sensed from above only; its underside (normal -z) is a hypothesis. Ground eyes at pose heights
    under it must cover the targets; an eye_ok veto removes them."""
    x, y = np.meshgrid(np.arange(-1.0, 1.0, 0.1), np.arange(-1.0, 1.0, 0.1))
    top = np.c_[x.ravel(), y.ravel(), np.full(x.size, 1.2)]
    gx, gy = np.meshgrid(np.arange(-0.75, 1.0, 0.5), np.arange(-0.75, 1.0, 0.5))
    under = {"points": np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 1.1)], "normals": np.tile([0, 0, -1.0], (gx.size, 1))}
    kw = dict(KW, n_crane=1, n_ground=2, viewpoints=[[0.0, 0.0, 6.0]], pose_heights=(0.4, 0.6, 1.0), ground_z=(0.4, 1.0))
    on = C.plan_coverage_views(top, HANGAR, targets=under, **kw)
    assert on.stats["n_targets_covered_down"] > 8
    assert any(v.unit == "ground" and v.pose[2, 2] > 0.3 for v in on.views)          # a ground eye looking up
    off = C.plan_coverage_views(top, HANGAR, **kw)
    assert not any(v.unit == "ground" and v.pose[2, 2] > 0.3 for v in off.views)      # nothing earns credit from below
    veto = C.plan_coverage_views(top, HANGAR, targets={**under, "eye_ok": lambda e: np.zeros(len(e), bool)}, **kw)
    assert veto.stats["n_target_eyes_rejected_not_free"] > 0                           # only target-made eyes are vetoed
    assert veto.stats["n_targets_covered_down"] <= on.stats["n_targets_covered_down"]


def _head_T():
    """The medium_h crane head: 4 sensors at (+-0.25, +-0.2) m, splayed 12 deg in roll and pitch."""
    import math
    out = []
    for (x, y, r, p) in ((-0.25, -0.2, -12, 12), (0.25, -0.2, -12, -12), (-0.25, 0.2, 12, 12), (0.25, 0.2, 12, -12)):
        r, p = math.radians(r), math.radians(p)
        Rx = np.array([[1, 0, 0], [0, math.cos(r), -math.sin(r)], [0, math.sin(r), math.cos(r)]])
        Ry = np.array([[math.cos(p), 0, math.sin(p)], [0, 1, 0], [-math.sin(p), 0, math.cos(p)]])
        T = np.eye(4)
        T[:3, :3], T[:3, 3] = Ry @ Rx, (x, y, 0.0)
        out.append(T)
    return out


def test_full_crane_head_footprint_cuts_crane_poses_without_losing_coverage():
    x, y = np.meshgrid(np.arange(-3.0, 3.0, 0.1), np.arange(-3.0, 3.0, 0.1))
    roof = np.c_[x.ravel(), y.ravel(), np.full(x.size, 3.0)]                 # a 6 x 6 m top only cranes see
    kw = dict(KW, n_crane=1, n_ground=1, viewpoints=[[0.0, 0.0, 10.0]], ground_z=(0.4, 1.0), pose_heights=(0.4, 1.0))
    one = C.plan_coverage_views(roof, HANGAR, **kw)
    head = C.plan_coverage_views(roof, HANGAR, crane_head=_head_T(), **kw)
    assert one.stats["n_crane"] >= 2 * head.stats["n_crane"]                  # >= 2x fewer crane poses
    assert head.stats["covered_frac"] >= one.stats["covered_frac"] - 0.02
    assert C.covered_frac_of(head, head.views) == pytest.approx(head.stats["covered_frac"], abs=1e-9)


def test_crane_head_splay_footprint_gain_and_central_gap():
    """At 1 m the four 12 deg splayed sensors overlap: the union is ~1.4x one sensor (not 4x) and has no hole in the
    central +-0.2 x +-0.15 m. The planner's head gain is therefore bounded by this overlap (see docs/design/crane_speed_fix.md)."""
    from scipy.spatial import cKDTree
    import math
    x, y = np.meshgrid(np.arange(-0.6, 0.61, 0.02), np.arange(-0.5, 0.51, 0.02))
    cells = np.c_[x.ravel(), y.ravel(), np.zeros(x.size)]
    normals = np.tile([0, 0, 1.0], (len(cells), 1))
    pose = np.eye(4); pose[:3, :3] = np.diag([1.0, -1.0, -1.0]); pose[2, 3] = 1.0  # looking straight down
    ft = (math.tan(math.radians(44.7 / 2)) * 0.7, math.tan(math.radians(33.1 / 2)) * 0.7)
    args = (cKDTree(cells), cells, normals, pose[None, :3, 3], pose[None], ft, (0.5, 1.6), math.cos(math.radians(60)))
    one = C._credit(*args)[0]
    s = C._credit_heads(*args, np.array([True]), _head_T())[0]
    assert 1.3 <= len(s) / len(one) <= 1.6
    central = (np.abs(cells[:, 0]) <= 0.2) & (np.abs(cells[:, 1]) <= 0.15)
    got = np.zeros(len(cells), bool); got[s] = True
    assert got[central].all()


def test_gain_per_second_prefers_the_cheap_unit_and_rate_stop_drops_the_tail():
    sets = [np.arange(0, 10), np.arange(0, 8), np.arange(10, 12), np.arange(12, 13)]
    plain, _, _ = C._lazy_greedy(sets, 13, 1, None)
    assert plain[0] == 0
    # candidate 0 (10 cells) costs 20 s, candidate 1 (8 cells, overlapping) costs 2 s: the cheap one goes first
    cost = np.array([20.0, 2.0, 2.0, 2.0])
    ch, cov, info = C._lazy_greedy(sets, 13, 1, None, cost)
    assert ch[0] == 1 and info["picks"][0][2] == pytest.approx(4.0)
    # stop at 0.6 cells/s: candidate 3 (1 cell / 2 s = 0.5) is cut, covers nothing, and is reported with its cells
    ch, cov, info = C._lazy_greedy(sets, 13, 1, None, cost, np.full(4, 0.6))
    assert 3 not in ch and not cov[12]
    assert sorted(info["dropped"]) == [(0, 2), (3, 1)] and 2 in ch
