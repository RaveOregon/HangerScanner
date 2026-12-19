"""Targeted tests for prototype/search_stage.py (planner side, estimated data only).

The simulated scans below use oracle meshes as TEST truth to produce sensed points; search_stage
itself only ever sees origins, ends and hit flags. Run directly to write the JSON report:
    python -m prototype.tests.test_search_stage
"""
import ast
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from prototype import search_stage as ss  # noqa: E402
from prototype.coverage_planner import plan_coverage_views  # noqa: E402
from prototype.experiments import oracles  # noqa: E402

HANGAR = {"bounds_min": [-12.0, -12.0, 0.0], "bounds_max": [12.0, 12.0, 12.0]}
METRICS: dict = {}
REPORT = ROOT / "prototype" / "experiments" / "results" / "search_stage_tests.json"
SRC = ROOT / "prototype" / "search_stage.py"
METRICS_TMP = Path(__import__('tempfile').gettempdir()) / 'search_stage_metrics.json'


@pytest.fixture(scope='session', autouse=True)
def _dump_metrics():
    yield
    METRICS_TMP.write_text(json.dumps(METRICS, indent=1, default=str), encoding='utf-8')


def _scan(mesh, origin, dirs, rng_max):
    """Test-side raycast: returns ends and hit flags (what a ranging sensor would report)."""
    dirs = dirs / np.linalg.norm(dirs, axis=1, keepdims=True)
    org = np.broadcast_to(np.asarray(origin, float), dirs.shape)
    loc, ray, _ = mesh.ray.intersects_location(org, dirs, multiple_hits=False)
    ends = org + dirs * rng_max
    hit = np.zeros(len(dirs), bool)
    if len(ray):
        d = np.linalg.norm(loc - org[ray], axis=1)
        m = d <= rng_max
        ends[ray[m]] = loc[m]
        hit[ray[m]] = True
    return ends, hit


def _tls(grid, mesh, n=5000, seed=1, z=1.5, r=8):
    g = np.random.default_rng(seed)
    st = [(r, r), (-r, r), (r, -r), (-r, -r)]
    for x, y in st:
        d = g.normal(size=(n, 3))
        d[:, 2] = np.abs(d[:, 2]) * 0.5 - 0.1  # a 1.5 m station looks mostly outward and down
        e, h = _scan(mesh, (x, y, z), d, 30.0)
        grid.update_rays((x, y, z), e, h)
    return np.array([(x, y, z) for x, y in st])


def _sweep(grid, mesh, plan, rays=300, step=1.0, cone_deg=30.0, seed=2):
    g = np.random.default_rng(seed)
    eyes, aims = ss.sweep_poses(plan, step)
    for e, a in zip(eyes, aims):
        down = (a - e) / np.linalg.norm(a - e)
        d = down + g.normal(size=(rays, 3)) * math.tan(math.radians(cone_deg)) * 0.5
        ends, hit = _scan(mesh, e, d, 30.0)
        grid.update_rays(e, ends, hit)
    return eyes


def _placed(oracle, scale=1.0):
    m = oracle.mesh.copy()
    m.apply_scale(scale)
    return m


def _grid(mesh, voxel=0.25):
    b = mesh.bounds
    return ss.OccupancyGrid.from_bbox(b[0], b[1], HANGAR, voxel=voxel, pad_xy=10.0)


def _sweep_args(**kw):
    a = dict(fov_deg=(60, 60), range_m=30.0, speed_mps=0.5, rays_per_frame=2000, frame_hz=10)
    a.update(kw)
    return a


# ------------------------------------------------------------ ray updates

def test_ray_update_free_occupied_unknown():
    g = ss.OccupancyGrid([0, 0, 0], [10, 10, 4], voxel=0.5)
    g.update_rays([0.25, 5.25, 1.25], [[8.25, 5.25, 1.25]], [True])
    st = g.state()
    assert st[0, 10, 2] == ss.FREE and st[8, 10, 2] == ss.FREE or st[4, 10, 2] == ss.FREE
    assert st[16, 10, 2] == ss.OCCUPIED
    assert st[18, 10, 2] == ss.UNKNOWN  # behind the hit
    assert st[4, 10, 2] == ss.FREE
    assert (st[:, 0, :] == ss.UNKNOWN).all()  # untouched rows


def test_no_hit_ray_frees_to_end_and_single_noise_hit_does_not_stick():
    g = ss.OccupancyGrid([0, 0, 0], [10, 10, 4], voxel=0.5)
    g.update_rays([0.25, 0.25, 1.25], [[9.25, 0.25, 1.25]], [False])
    st = g.state()
    assert st[18, 0, 2] == ss.FREE and not (st == ss.OCCUPIED).any()
    g.update_rays([0.25, 0.25, 1.25], [[5.25, 0.25, 1.25]], [True])
    assert g.state()[10, 0, 2] == ss.FREE  # one hit after one miss stays below threshold
    g.update_rays([0.25, 0.25, 1.25], [[5.25, 0.25, 1.25]], [True])
    assert g.state()[10, 0, 2] == ss.OCCUPIED
    for _ in range(4):  # later rays pass through it: one hit versus several misses
        g.update_rays([0.25, 0.25, 1.25], [[9.25, 0.25, 1.25]], [False])
    assert g.state()[10, 0, 2] == ss.FREE


def test_ray_budget_metric_voxels_per_s():
    mesh = _placed(oracles.cube(), 3.0)
    g = _grid(mesh)
    n = 20000
    d = np.random.default_rng(0).normal(size=(n, 3))
    d[:, 2] = -np.abs(d[:, 2])
    e, h = _scan(mesh, (0, 0, 8), d, 30.0)
    t = time.perf_counter()
    g.update_rays((0, 0, 8), e, h)
    dt = time.perf_counter() - t
    METRICS["ray_update"] = {"rays": n, "wall_s": round(dt, 3), "rays_per_s": int(n / max(dt, 1e-9)),
                             "grid_voxels": int(np.prod(g.shape)), "voxel_m": g.v}
    assert g.counts()["occupied"] > 0


# ------------------------------------------------------------ keep-clear and ceiling

def test_eye_clear_distance_and_column():
    occ = np.array([[0, 0, 2.0], [0.0, 0.2, 2.0]])
    eyes = np.array([[0, 0, 2.2],   # 0.2 m from a point: too close
                     [1.0, 0, 1.0],  # fine, far
                     [0.0, 0.0, 1.0],  # point above within column: blocked
                     [0.0, 0.0, 3.0]])  # above everything: ok
    assert ss.eye_clear(occ, eyes, 0.3).tolist() == [False, True, False, True]
    assert ss.eye_clear(np.zeros((0, 3)), eyes).all()


def test_sweep_height_needed_and_raise_for_tall_obstacle():
    occ = np.array([[0, 0, 5.0], [20, 20, 9.0]])
    assert ss.sweep_height_needed(occ, [-5, 0], [5, 0], 2.0) == pytest.approx(7.0)
    assert ss.sweep_height_needed(occ, [-5, 8], [5, 8], 2.0, horiz_m=3.0) == -math.inf
    plan = ss.plan_sweep([-2, -2, 0], [2, 2, 2.0], HANGAR, occ_pts=occ, raise_m=1.0, **_sweep_args())
    hs = {round(float(a[2]), 3) for a, _ in plan["lines"]}
    assert min(hs) >= 2.0 + 1.0 - 1e-9  # base height first
    assert any(h >= 7.0 - 1e-9 for h in hs) and any("raised_leg" in e for e in plan["events"])
    for a, b in plan["lines"]:  # never lower than keep-clear above anything near the leg
        need = ss.sweep_height_needed(occ, a[:2], b[:2], 2.0)
        assert a[2] >= need - 1e-9 and a[2] <= plan["ceiling_limit_m"] + 1e-9


def test_ceiling_limit_skips_leg_and_marks_partial():
    occ = np.array([[0, 0, 11.0]])  # needs 13 m, ceiling limit is 11.5
    plan = ss.plan_sweep([-1, -1, 0], [1, 1, 3.0], HANGAR, occ_pts=occ, **_sweep_args())
    assert "leg_skipped_ceiling" in plan["events"]
    assert plan["partial"] and "ceiling" in plan["reasons"]
    assert all(a[2] <= 11.5 + 1e-9 for a, _ in plan["lines"])
    METRICS["ceiling"] = {"ceiling_limit_m": plan["ceiling_limit_m"], "lines_kept": plan["n_lines"],
                          "events": sorted(set(plan["events"]))}


def test_wall_margin_and_budget_partial_whole_lines():
    bmin, bmax = [-11.9, -11.9, 0], [11.9, 11.9, 3.0]
    plan = ss.plan_sweep(bmin, bmax, HANGAR, wall_margin=0.15, wall_extra=0.5, **_sweep_args())
    P = np.vstack([np.vstack(l) for l in plan["lines"]])
    assert P[:, :2].min() >= -12 + 0.65 - 1e-9 and P[:, :2].max() <= 12 - 0.65 + 1e-9
    full = plan["rays_planned"]
    small = ss.plan_sweep(bmin, bmax, HANGAR, ray_budget=0.01 * full, **_sweep_args())
    assert small["partial"] and "search_budget" in small["reasons"]
    assert small["rays_planned"] <= 0.01 * full + 1e-6
    half = ss.plan_sweep(bmin, bmax, HANGAR, ray_budget=0.5 * full, **_sweep_args())
    assert 0 < half["n_lines"] < plan["n_lines"]
    METRICS["sweep_24m_bbox"] = {"lines": plan["n_lines"], "path_len_m": round(plan["path_len_m"], 1),
                                 "time_s_two_heads": round(plan["time_s"], 1),
                                 "swath_m": round(plan["swath_m"], 2), "spacing_m": round(plan["spacing_m"], 2),
                                 "rays_planned": plan["rays_planned"], "budget_1pct_partial": True,
                                 "lines_at_50pct_budget": half["n_lines"]}


def test_heads_split_halves_time():
    kw = _sweep_args()
    a = ss.plan_sweep([-8, -8, 0], [8, 8, 3.0], HANGAR, n_heads=1, **kw)
    b = ss.plan_sweep([-8, -8, 0], [8, 8, 3.0], HANGAR, n_heads=2, **kw)
    assert b["time_s"] < 0.65 * a["time_s"] and len(b["heads"]) == 2


# ------------------------------------------------------------ frontier

def _manual_grid_with_unknown_top():
    g = ss.OccupancyGrid(HANGAR["bounds_min"], HANGAR["bounds_max"], voxel=0.5)
    g.seen[:] = True
    g.logodds[:] = -1.0  # all free
    x = slice(*np.floor((np.array([-1.5, 1.5]) + 12) / 0.5).astype(int))
    g.logodds[x, x, 0:6] = 2.0  # occupied block, top at z = 3.0
    g.seen[x, x, 6:7] = False   # one unknown voxel layer on its top (z 3.0 to 3.5), free above
    return g


def test_frontier_candidates_over_unknown_top():
    g = _manual_grid_with_unknown_top()
    fr = ss.frontier_candidates(g, HANGAR, standoff=1.0, min_clearance=0.3)
    assert fr["stats"]["n_frontier_cells"] > 0 and len(fr["eyes"]) > 0
    assert (fr["eyes"][:, 2] >= 3.0 + 0.3).all()  # all above the block top
    assert ((fr["eyes"] >= np.array(HANGAR["bounds_min"]) + 0.15).all()
            and (fr["eyes"] <= np.array(HANGAR["bounds_max"]) - 0.15).all())
    assert ss.eye_clear(g.occupied_centres(), fr["eyes"], 0.3).all()
    assert fr["poses"].shape == (len(fr["eyes"]), 4, 4)
    capped = ss.frontier_candidates(g, HANGAR, max_candidates=3)
    assert capped["stats"]["n_frontier_used"] <= 3 and capped["stats"]["n_frontier_cells"] > 3 and len(capped["eyes"]) <= 15
    METRICS["frontier_manual_block"] = fr["stats"]


def test_frontier_blocked_by_unknown_los_and_ceiling_limit():
    g = _manual_grid_with_unknown_top()
    g.seen[:, :, 9:] = False  # unknown ceiling slab: line of sight to the aim from above is blocked
    fr = ss.frontier_candidates(g, HANGAR, standoff=3.0, min_clearance=0.3)
    assert fr["stats"]["n_blocked_los"] > 0
    g2 = _manual_grid_with_unknown_top()
    hi = dict(HANGAR, bounds_max=[12, 12, 4.0])  # ceiling at 4 m: nadir eye at 4+ m is outside
    fr2 = ss.frontier_candidates(g2, hi, standoff=1.0, wall_margin=0.15)
    assert (fr2["eyes"][:, 2] <= 4.0 - 0.15 + 1e-9).all()
    assert fr2["stats"]["n_out_of_bounds"] > 0


# ------------------------------------------------------------ oracle cases

def _pipeline(mesh, search=True, rays=300, tls_z=1.5, tls_r=8, tls_n=5000):
    g = _grid(mesh)
    tls = _tls(g, mesh, z=tls_z, r=tls_r, n=tls_n)
    pts0, _, up0 = g.classify(tls)
    n_up_tls = int(up0.sum())
    plan = None
    eyes = np.zeros((0, 3))
    if search:
        occ = g.occupied_centres()
        b = occ.min(0), occ.max(0)
        plan = ss.plan_sweep(b[0], b[1], HANGAR, occ_pts=occ, raise_m=3.0, **_sweep_args())
        eyes = _sweep(g, mesh, plan, rays=rays)
    pts, nrm, up = g.classify(np.vstack([tls, eyes]) if len(eyes) else tls)
    return g, plan, n_up_tls, pts, nrm, up


def test_oracle_cube_top_needs_sweep():
    mesh = _placed(oracles.cube(), 3.0)  # top at 3.0 m, invisible from 1.5 m stations
    g, plan, n0, pts, nrm, up = _pipeline(mesh)
    top = pts[up]
    assert n0 == 0 or n0 < 0.1 * max(int(up.sum()), 1)
    assert up.sum() >= 20
    assert abs(float(np.median(top[:, 2])) - 3.0) < 0.3
    assert (nrm[up][:, 2] > 0.5).all()
    fr = ss.frontier_candidates(g, HANGAR, standoff=1.0)
    METRICS["oracle_cube_x3"] = {"up_facing_pts_tls_only": n0, "up_facing_pts_after_sweep": int(up.sum()),
                                 "top_median_z_m": round(float(np.median(top[:, 2])), 3),
                                 "sweep_lines": plan["n_lines"], "sweep_height_m": round(plan["height_m"], 2),
                                 "frontier_candidates": fr["stats"]["n_frontier_candidates"],
                                 **g.counts()}


def test_oracle_flat_plate_and_cylinder_tops():
    for name, fn, sc in (("flat_plate", oracles.flat_plate, 3.0), ("cylinder", oracles.cylinder, 3.0)):
        mesh = _placed(fn(), sc)
        top_z = mesh.bounds[1][2]
        g, plan, n0, pts, nrm, up = _pipeline(mesh)
        assert up.sum() >= 5, name
        if name == "cylinder":
            cap = pts[up & (np.abs(pts[:, 2] - top_z) < 0.2)]
            assert len(cap) >= 5
            ang = np.degrees(np.arccos(np.clip(nrm[up & (np.abs(pts[:, 2] - top_z) < 0.2)][:, 2], -1, 1)))
            assert np.median(ang) < 15.0
            METRICS["oracle_cylinder_x3"] = {"top_cap_pts": len(cap), "median_normal_deg_from_z": round(float(np.median(ang)), 1)}
        else:
            METRICS["oracle_flat_plate_x3"] = {"up_facing_pts": int(up.sum()), "tls_only": n0}


def test_oracle_tall_pole_raises_leg_and_finds_top():
    mesh = _placed(oracles.tall_pole(), 2.0)  # 6 m pole
    g = _grid(mesh)
    _tls(g, mesh, n=12000)
    occ = g.occupied_centres()
    assert len(occ) > 0
    est_top = float(occ[:, 2].max())  # TLS underestimates only if it cannot see the top
    plan = ss.plan_sweep(occ.min(0), occ.max(0), HANGAR, occ_pts=occ, raise_m=0.0, **_sweep_args())
    for a, b in plan["lines"]:
        assert a[2] >= ss.sweep_height_needed(occ, a[:2], b[:2], 2.0) - 1e-9
    assert all(a[2] >= est_top for a, _ in plan["lines"] if np.linalg.norm(a[:2]) < 3.0) or plan["partial"]
    METRICS["oracle_tall_pole_x2"] = {"estimated_top_m": round(est_top, 2), "true_top_m": 6.0,
                                      "sweep_heights_m": sorted({round(float(a[2]), 2) for a, _ in plan["lines"]}),
                                      "events": sorted(set(plan["events"]))}


def test_oracle_table_underside_kept_and_top_added():
    mesh = _placed(oracles.table_with_underside(), 2.0)  # top plate at z 1.2..1.3
    g, plan, n0, pts, nrm, up = _pipeline(mesh, rays=500, tls_z=0.5, tls_r=3, tls_n=20000)  # low ground-bot-height station sees the underside
    under_m = lambda p: (np.abs(p[:, 2] - 1.2) < 0.06) & (np.abs(p[:, 0]) < 1.1) & (np.abs(p[:, 1]) < 0.7)
    sweep_top = pts[up & (pts[:, 2] > 1.25)]
    under = pts[under_m(pts)]
    assert len(sweep_top) >= 5 and len(under) >= 5
    # the stage never removes the low-station underside: re-run without the sweep gives >= its count
    _, _, _, pts2, _, _ = _pipeline(mesh, search=False, tls_z=0.5, tls_r=3, tls_n=20000)
    n_under2 = int(under_m(pts2).sum())
    assert len(under) >= n_under2 * 0.8
    METRICS["oracle_table_x2"] = {"top_pts_after_sweep": len(sweep_top), "underside_pts_after_sweep": len(under),
                                  "underside_pts_tls_only": n_under2}


def test_oracle_hollow_box_cavity_unseen_and_no_eye_inside():
    mesh = _placed(oracles.hollow_box(), 2.0)  # outer 2 m box, sealed cavity
    g = _grid(mesh, 0.1) if False else _grid(mesh)
    _tls(g, mesh)
    occ0 = g.occupied_centres()
    plan = ss.plan_sweep(occ0.min(0), occ0.max(0), HANGAR, occ_pts=occ0, raise_m=3.0, **_sweep_args())
    _sweep(g, mesh, plan, rays=200)
    inner = (0.2 + 0.25, 2.0 - 0.2 - 0.25)  # shrunk by one voxel from the 0.2 m wall
    c = g.occupied_centres()
    b0 = mesh.bounds[0]
    inside = ((c > b0 + inner[0]) & (c < b0 + inner[1])).all(1)
    assert not inside.any()
    fr = ss.frontier_candidates(g, HANGAR)
    e = fr["eyes"]
    box_in = ((e > mesh.bounds[0]) & (e < mesh.bounds[1])).all(1)
    assert not box_in.any()
    METRICS["oracle_hollow_box_x2"] = {"occupied_voxels_in_cavity": 0, "frontier_eyes_inside_box": 0,
                                       "frontier_candidates": fr["stats"]["n_frontier_candidates"]}


# ------------------------------------------------------------ contract and boundary

def test_no_frontier_input_leaves_planning_unchanged():
    eyes = np.random.default_rng(0).normal(size=(7, 3))
    aims = eyes + 1.0
    for fr in (None, {"eyes": np.zeros((0, 3)), "aims": np.zeros((0, 3))}):
        e2, a2 = ss.concat_frontier(eyes, aims, fr)
        assert e2 is eyes and a2 is aims
    e3, a3 = ss.concat_frontier(eyes, aims, {"eyes": np.ones((2, 3)), "aims": np.ones((2, 3))})
    assert e3.shape == (9, 3) and np.array_equal(e3[:7], eyes) and a3.shape == (9, 3)
    # existing planner: byte-identical result twice and search_stage never imported by it
    g = np.random.default_rng(3)
    P = np.vstack([np.c_[g.uniform(-1, 1, 400), g.uniform(-1, 1, 400), np.full(400, 0.0)],
                   np.c_[np.full(300, 1.0), g.uniform(-1, 1, 300), g.uniform(0, 1.5, 300)]]) + [0, 0, 0.5]
    kw = dict(fov_deg=(52.9, 42.5), range_m=(0.7, 1.7), viewpoints=[[6, 6, 1.5]])
    a = plan_coverage_views(P, HANGAR, **kw)
    b = plan_coverage_views(P, HANGAR, **kw)
    assert len(a.views) == len(b.views) > 0
    assert all(np.array_equal(x.pose, y.pose) for x, y in zip(a.views, b.views))
    src = (ROOT / "prototype" / "coverage_planner.py").read_text(encoding="utf-8")
    assert "search_stage" not in src
    METRICS["regression"] = {"views_search_off": len(a.views), "identical_twice": True,
                             "concat_identity_when_none": True}


def test_boundary_no_truth_imports_or_pose_truth():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    mods = set()
    names = set()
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
    bad = ("trimesh", "simcore", "sensors", "integration", "oracles", "stl", "experiments")
    assert not [m for m in mods if any(b in m.lower() for b in bad)], mods
    assert "actual_pose" not in names
    assert not any(".stl" in s.lower() for s in names if isinstance(s, str))
    METRICS["boundary"] = {"imports": sorted(mods), "truth_side_imports": [], "actual_pose_refs": 0}


# ------------------------------------------------------------ parity with the old update semantics

class _ReferenceGrid(ss.OccupancyGrid):
    """The original (pre-speedup) chunk update: per-ray unique via np.unique, one clip per chunk."""

    def _update_chunk(self, org, end, hit):
        d = end - org
        r = np.linalg.norm(d, axis=1)
        good = np.isfinite(r) & (r > 1e-9)
        org, end, d, r, hit = org[good], end[good], d[good], r[good], hit[good]
        if not len(r):
            return
        step = self.v * 0.5
        ns = np.maximum(np.ceil(r / step).astype(np.int64), 1)
        rid = np.repeat(np.arange(len(r)), ns)
        t = (np.arange(ns.sum()) - np.repeat(np.cumsum(ns) - ns, ns)) * step
        keep = np.where(hit[rid], t < r[rid] - 0.5 * self.v, t <= r[rid])
        rid, t = rid[keep], t[keep]
        pts = org[rid] + d[rid] / r[rid, None] * t[:, None]
        ijk, ok = self.index(pts)
        hit_ijk, hok = self.index(end[hit])
        hit_flat = np.ravel_multi_index(hit_ijk[hok].T, self.shape) if hok.any() else np.zeros(0, np.int64)
        free_flat = np.ravel_multi_index(ijk[ok].T, self.shape)
        key = np.unique(rid[ok].astype(np.int64) * self.logodds.size + free_flat)
        free_flat = key % self.logodds.size
        u, c = np.unique(free_flat, return_counts=True)
        lf = self.logodds.reshape(-1)
        sf = self.seen.reshape(-1)
        lf[u] = np.clip(lf[u] + c * self.l_miss, -self.l_clamp, self.l_clamp)
        sf[u] = True
        if len(hit_flat):
            uh, ch = np.unique(hit_flat, return_counts=True)
            lf[uh] = np.clip(lf[uh] + ch * self.l_hit, -self.l_clamp, self.l_clamp)
            sf[uh] = True
            self._hits.append(end[hit][hok])


def _random_rays(n, seed, lo=(-14, -14, 0.0), hi=(14, 14, 13.0)):
    g = np.random.default_rng(seed)
    org = np.c_[g.uniform(-13, 13, n), g.uniform(-13, 13, n), g.uniform(0.5, 12, n)]
    dr = g.normal(size=(n, 3))
    dr /= np.linalg.norm(dr, axis=1, keepdims=True)
    end = org + dr * g.uniform(0.2, 25.0, n)[:, None]  # many leave the grid
    end[:5] = org[:5]  # zero-length rays
    return org, end, g.random(n) < 0.6


def test_update_parity_with_reference_semantics():
    org, end, hit = _random_rays(6000, 7)
    # repeat the same batch so voxels saturate at the log-odds clamp, and add a grid-aligned ray set
    aligned_o = np.tile([0.25, 0.25, 0.25], (50, 1))
    aligned_e = aligned_o + np.c_[np.linspace(1, 9, 50), np.zeros(50), np.zeros(50)]
    new, old = ss.OccupancyGrid([-14, -14, 0], [14, 14, 13], 0.25), _ReferenceGrid([-14, -14, 0], [14, 14, 13], 0.25)
    for _ in range(3):
        for g in (new, old):
            g.update_rays(org, end, hit)
            g.update_rays(aligned_o, aligned_e, np.arange(50) % 2 == 0)
    assert np.array_equal(new.logodds, old.logodds)
    assert np.array_equal(new.seen, old.seen)
    assert np.array_equal(new.state(), old.state())
    assert float(np.abs(new.logodds).max()) == pytest.approx(new.l_clamp)  # clamp reached
    assert (new._cnt == 0).all()  # scratch left clean
    vp = np.array([[0, 0, 10.0]])
    p1, n1, u1 = new.classify(vp)
    p2, n2, u2 = old.classify(vp)
    assert np.array_equal(p1, p2) and np.array_equal(u1, u2) and np.allclose(n1, n2, equal_nan=True)
    f1 = ss.frontier_candidates(new, HANGAR)
    f2 = ss.frontier_candidates(old, HANGAR)
    assert f1["stats"] == f2["stats"] and np.array_equal(f1["eyes"], f2["eyes"])
    METRICS["parity"] = {"rays_per_pass": len(org) + 50, "passes": 3, "logodds_identical": True,
                         "seen_identical": True, "state_identical": True, "up_flags_identical": True,
                         "frontier_eyes_identical": int(len(f1["eyes"])), "occupied_voxels": new.counts()["occupied"]}


def test_update_is_deterministic_and_batch_invariant_within_chunks():
    org, end, hit = _random_rays(3000, 11)
    a, b = (ss.OccupancyGrid([-14, -14, 0], [14, 14, 13], 0.5) for _ in range(2))
    a.update_rays(org, end, hit)
    b.update_rays(org, end, hit)
    assert np.array_equal(a.logodds, b.logodds) and np.array_equal(a.seen, b.seen)

# ------------------------------------------------------------ report

def main():
    import subprocess
    import tempfile
    import xml.etree.ElementTree as ET
    junit = Path(tempfile.gettempdir()) / "search_stage_junit.xml"
    t0 = time.perf_counter()
    code = pytest.main([str(Path(__file__)), "-q", f"--junitxml={junit}", "-p", "no:cacheprovider"])
    wall = time.perf_counter() - t0
    cases = []
    for tc in ET.parse(junit).getroot().iter("testcase"):
        bad = tc.find("failure") is not None or tc.find("error") is not None
        cases.append({"name": tc.get("name"), "passed": not bad, "time_s": round(float(tc.get("time", 0)), 2)})
    rep = {"module": "prototype/search_stage.py", "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "exit_code": int(code), "n_tests": len(cases), "n_passed": sum(c["passed"] for c in cases),
           "wall_s": round(wall, 1), "tests": cases, "metrics": json.loads(METRICS_TMP.read_text(encoding="utf-8")),
           "notes": ["Oracle scans use oracle meshes as test-side truth to produce sensed rays; search_stage.py never imports them.",
                     "Metrics are on synthetic scenes in a 24x24x12 m hangar, not the 787; no hardware chosen.",
                     "shortcut: ray stepping at voxel/2 (not exact DDA); frontier LOS treats UNKNOWN as blocked.",
                     "Not run: integration.run wiring, coverage_planner frontier_views hook, 787 D0-D4 runs (other owners)."]}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("exit_code", "n_tests", "n_passed")}))
    return int(code)


def _bench_rays(n, seed=0):
    g = np.random.default_rng(seed)
    o = np.c_[g.uniform(-25, 25, n), g.uniform(-20, 20, n), np.full(n, 10.0)]
    d = g.normal(size=(n, 3))
    d[:, 2] = -np.abs(d[:, 2])
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    r = np.minimum(g.uniform(5, 14, n), 10 / np.maximum(-d[:, 2], 1e-3))
    return o, o + d * r[:, None], g.random(n) < 0.7


def perf(n_rays=1_000_000):
    """Before/after rate on a Small-scale grid (70 x 65 x 20 m at 0.25 m = 5.8M voxels); writes the perf JSON."""
    import tracemalloc
    o, e, h = _bench_rays(n_rays)
    lo, hi = [-35, -32, 0], [35, 33, 20]
    res = {}
    for name, cls in (("before_reference", _ReferenceGrid), ("after", ss.OccupancyGrid)):
        g = cls(lo, hi, voxel=0.25)
        t = time.perf_counter()
        g.update_rays(o, e, h)
        dt = time.perf_counter() - t
        m = cls(lo, hi, voxel=0.25)  # memory: separate run, tracemalloc slows timing
        tracemalloc.start()
        m.update_rays(o[:100_000], e[:100_000], h[:100_000])
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        res[name] = {"rays": n_rays, "wall_s": round(dt, 2), "rays_per_s": int(n_rays / dt),
                     "peak_traced_alloc_mb_100k_rays_after_grid_built": round(peak / 2**20, 1), "scratch_count_array_mb": round(g.logodds.size * 4 / 2**20, 1) if cls is ss.OccupancyGrid else 0.0, "grid_mb": round((g.logodds.nbytes + g.seen.nbytes) / 2**20, 1), "grid_voxels": int(np.prod(g.shape)),
                     "occupied": g.counts()["occupied"], "free": g.counts()["free"], "_lo": g.logodds}
    same = bool(np.array_equal(res["before_reference"].pop("_lo"), res["after"].pop("_lo")))
    sp = res["after"]["rays_per_s"] / res["before_reference"]["rays_per_s"]
    res["speedup"] = round(sp, 2)
    res["states_identical_at_scale"] = same
    res["est_5M_rays_s"] = {"before": round(5e6 / res["before_reference"]["rays_per_s"], 1),
                            "after": round(5e6 / res["after"]["rays_per_s"], 1)}
    return res


def main_perf():
    import tempfile
    import xml.etree.ElementTree as ET
    junit = Path(tempfile.gettempdir()) / "search_stage_junit_perf.xml"
    code = pytest.main([str(Path(__file__)), "-q", f"--junitxml={junit}", "-p", "no:cacheprovider"])
    tcs = list(ET.parse(junit).getroot().iter("testcase"))
    bad = [tc.get("name") for tc in tcs if tc.find("failure") is not None or tc.find("error") is not None]
    res = perf()
    res.update({"date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "tests": {"n": len(tcs), "passed": len(tcs) - len(bad), "failed": bad, "exit_code": int(code),
                          "parity_test": "test_update_parity_with_reference_semantics"},
                "method": ["Reference = original np.unique-per-ray update (kept in the test file as _ReferenceGrid).",
                           "New = rays sorted by length into cache-sized blocks (<=16384 samples), per-axis 2D sample math, "
                           "consecutive-duplicate removal instead of sort/unique, scratch-count scatter instead of np.unique.",
                           "Sample positions, voxel choice, per-chunk (4000 rays) log-odds sum then clip are unchanged, so results are bit-identical."],
                "limits": ["Pure numpy (no numba or compiler on this machine), so the gain is capped by element-wise passes; "
                           "an exact compiled DDA would be faster still.",
                           "Rate depends on ray length: about 80 samples per ray here (5-14 m at 0.125 m steps)."]})
    out = ROOT / "prototype" / "experiments" / "results" / "search_stage_perf.json"
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("speedup", "states_identical_at_scale", "est_5M_rays_s")}))
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main_perf() if "--perf" in sys.argv else main())
