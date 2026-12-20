"""crane_tls: sensor numbers, honest credit, sensed-only candidates, greedy, TLS-first replan, capture, patch sampling, boundary.
Pure numpy: no simulator, no mesh, no run. Writes nothing."""
import math
import re
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import cKDTree

from prototype import crane_tls as T
from prototype import integration as I

HANGAR = {"bounds_min": np.array([0.0, 0.0, 0.0]), "bounds_max": np.array([30.0, 30.0, 25.0])}
HEAD = {"head_radius_m": 1.0, "head_up_m": 1.4, "head_down_m": 1.1}
CT = {"grid_m": 3.0, "heights_above_local_top_m": [1.5, 3.0], "min_gain_per_s": 0.5, "min_gain_cells": 8}


def cfg_with(**ct):
    c = I.load_config()
    c["crane_tls"] = {"anchor_dist_m": 20.0, **ct}
    return c


@pytest.fixture(scope="module")
def p():
    return T.params_from_config(cfg_with())


@pytest.fixture(scope="module")
def p0():
    """No pose error in the credit: isolates the spacing terms."""
    return T.params_from_config(cfg_with(pose_in_credit=False))


def plate(x0=11.0, x1=19.0, z=2.0, step=0.1):
    g = np.arange(x0, x1, step)
    gx, gy = np.meshgrid(g, g)
    return np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, z)]


def plan(points, p, **kw):
    return T.plan_stops(points, HANGAR, p, CT, head=HEAD, cable_r=0.5, min_clearance=0.5, wall_margin=0.15,
                        speed_mps=0.5, viewpoints=np.array([[15.0, 15.0, 20.0]]), **kw)


def test_params_dome_times_per_setting_and_separate_overheads(p, p0):
    assert p.ang_rad == pytest.approx(0.6e-3) and p.sigma_m == pytest.approx(0.4e-3)
    assert p.scan_s == 50 and p.settle_s == 10 and p.overhead_s == 8 and p.stop_s == 68       # manual p.46, hung settle, overhead
    assert T.params_from_config(cfg_with(setting_mm_at_10m=3)).scan_s == 100
    assert T.params_from_config(cfg_with(setting_mm_at_10m=12)).scan_s == 25
    assert T.params_from_config(cfg_with(setting_mm_at_10m=3, scan_s=150)).source["scan_s_source"] == "config"
    assert p.hoist_mps == pytest.approx(0.15)
    with pytest.raises(ValueError):
        T.params_from_config(cfg_with(setting_mm_at_10m=5))


def test_credit_rule_is_2d_spacing_slant_noise_and_pose(p, p0):
    # closed form at normal incidence, no pose error: sqrt(R^2 ang^2 / 2 + sigma^2) = tol
    assert p0.range_max_m(1.0) == pytest.approx(math.sqrt((3e-3 ** 2 - 0.4e-3 ** 2) / (0.5 * (0.6e-3) ** 2)))
    assert p0.range_max_m(math.cos(math.radians(45))) < p0.range_max_m(1.0) * 0.85          # slope stretches the pitch
    assert p.range_max_m(1.0) < p0.range_max_m(1.0)                                          # pose error eats the budget
    p3 = T.params_from_config(cfg_with(setting_mm_at_10m=3))
    assert p3.range_max_m(1.0) == pytest.approx(2 * T.params_from_config(cfg_with(pose_in_credit=False)).range_max_m(1.0), rel=0.25) \
        or p3.range_max_m(1.0) > 1.6 * p.range_max_m(1.0)
    assert p.range_max_m(1.0, p.conservative) < p.range_max_m(1.0)                           # skip credit is stricter
    big = T.TlsParams(**{**p.__dict__, "pose_sigma_m": 4e-3})
    assert big.range_max_m(1.0) == 0.0                                                       # tolerance already used up


def test_credit_is_gated_by_range_incidence_blind_cone_and_line_of_sight(p0):
    up = np.array([0.0, 0.0, 1.0])
    n = up[None]
    r_ok = 0.9 * float(p0.range_max_m(1.0))
    cell = np.array([[0.0, 0.0, 0.0]])
    assert len(T.credit_sets(cell, n, np.array([[0.0, 0.0, r_ok]]), p0)[0]) == 1
    assert len(T.credit_sets(cell, n, np.array([[0.0, 0.0, 1.2 * float(p0.range_max_m(1.0))]]), p0)[0]) == 0
    t45 = np.array([[math.sin(math.radians(45)), 0.0, math.cos(math.radians(45))]])
    r45 = float(p0.range_max_m(math.cos(math.radians(45))))
    assert len(T.credit_sets(cell, t45, np.array([[0.0, 0.0, 0.9 * r45]]), p0)[0]) == 1
    assert len(T.credit_sets(cell, t45, np.array([[0.0, 0.0, 1.1 * r45]]), p0)[0]) == 0      # slope shortens the reach
    t80 = np.array([[math.sin(math.radians(80)), 0.0, math.cos(math.radians(80))]])
    assert len(T.credit_sets(cell, t80, np.array([[0.0, 0.0, 2.0]]), p0)[0]) == 0           # over 70 deg
    assert len(T.credit_sets(cell, np.full((1, 3), np.nan), np.array([[0.0, 0.0, 3.0]]), p0)[0]) == 0
    assert len(T.credit_sets(np.array([[0.0, 0.0, 9.0]]), -up[None], np.array([[0.0, 0.0, 6.0]]), p0)[0]) == 0   # blind cone
    # ranked is not the same as skipped: between the two reaches the cell ranks but does not skip camera views
    mid = np.array([[0.0, 0.0, 0.5 * (r_ok + float(p0.range_max_m(1.0, p0.conservative)))]])
    rk, sk = T.credit_sets(cell, n, mid, p0, with_skip=True)
    assert len(rk[0]) == 1 and len(sk[0]) == 0 or r_ok < float(p0.range_max_m(1.0, p0.conservative))
    # a sensed plate between eye and cell hides the cell
    g = np.arange(-1.0, 1.01, 0.25)
    gx, gy = np.meshgrid(g, g)
    cover = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 1.5)]
    cells = np.vstack([cell, cover])
    nrm = np.vstack([n, np.tile(up, (len(cover), 1))])
    assert 0 not in T.credit_sets(cells, nrm, np.array([[0.0, 0.0, 3.0]]), p0)[0]
    assert 0 in T.credit_sets(cells[:1], nrm[:1], np.array([[0.0, 0.0, 3.0]]), p0)[0]


def test_stops_are_planned_from_sensed_cells_above_the_local_top_and_cover_the_plate(p0):
    pl = plan(plate(), p0)
    assert pl.stats["n_stops"] >= 1 and pl.stats["covered_frac"] > 0.5
    assert (pl.eyes[:, 2] >= pl.cells[:, 2].max() + 1.5 - 1e-9).all()
    d = np.linalg.norm(pl.cells[None, :, :] - pl.eyes[:, None, :], axis=2)
    assert (d[:, pl.covered].min(0) <= p0.range_gate_m).all()
    assert len(pl.remaining) + int(pl.covered.sum()) == len(pl.cells)
    assert np.allclose(T.stop_pose(pl.eyes[0])[:3, 2], [0, 0, -1])
    sk = {int(i) for s in pl.stops for i in s["skip"]}
    rk = {int(i) for s in pl.stops for i in s["cells"]}
    assert sk <= rk                                                                           # skip credit is a subset of rank credit


def test_candidates_keep_the_head_and_cable_rules(p0):
    cells, _ = T.sensed_cells(np.vstack([plate(), plate(14, 16, 6.0)]))
    kw = dict(head=HEAD, cable_r=0.5, min_clearance=0.5, wall_margin=0.15, reach_m=p0.range_gate_m, grid_m=3.0, heights_m=(1.5, 3.0))
    eyes = T.candidate_eyes(cells, HANGAR, **kw)
    assert len(eyes) and (eyes[:, 2] <= 25 - 0.15 - 0.5).all()
    for e in eyes:
        dxy = np.linalg.norm(cells[:, :2] - e[:2], axis=1)
        assert not ((dxy < 1.0) & (cells[:, 2] > e[2] - 1.1) & (cells[:, 2] < e[2] + 1.4)).any()
        assert not ((dxy < 0.5) & (cells[:, 2] > e[2])).any()
    assert len(T.candidate_eyes(cells, HANGAR, eye_ok=lambda e: np.zeros(len(e), bool), **kw)) == 0


def test_greedy_filters_small_gains_before_ranking_and_charges_the_hoist_slowly(p0):
    # review bug: a 7-cell near set must not end the search while an 8-cell set 10 m away qualifies
    s = [np.arange(7, dtype=np.int32), np.arange(7, 15, dtype=np.int32)]
    eyes = np.array([[0.0, 0, 5], [10.0, 0, 5]])
    order, _, rows = T.greedy_stops(eyes, s, 15, p0, 0.5, min_gain_per_s=0.05, min_gain_cells=8, start=[0.0, 0, 5])
    assert order == [1]
    assert T.leg_s([0, 0, 0], [0, 0, 3], 0.5, 0.15) == pytest.approx(20.0)                   # 3 m hoist at 0.15 m/s, not 6 s
    assert T.leg_s([0, 0, 0], [10, 0, 0], 0.5, 0.15) == pytest.approx(20.0)
    assert T.leg_s([0, 0, 0], [10, 0, 3], 0.5, 0.15) == pytest.approx(20.0)                  # axes run in parallel
    s2 = [np.arange(100, dtype=np.int32), np.arange(100, 160, dtype=np.int32), np.arange(120, 125, dtype=np.int32)]
    e2 = np.array([[0.0, 0, 5], [10.0, 0, 5], [20.0, 0, 5]])
    order, cov, rows = T.greedy_stops(e2, s2, 160, p0, 0.5, min_gain_per_s=0.5, min_gain_cells=8)
    assert order == [0, 1] and rows[1]["travel_s"] == pytest.approx(20.0)
    assert T.greedy_stops(e2, s2, 160, p0, 0.5, min_gain_per_s=5.0)[0] == []


def test_restrict_gives_the_cells_of_a_dropped_stop_back(p0):
    pl = plan(plate(), p0)
    assert pl.stats["n_stops"] >= 1
    none = T.restrict(pl, [])
    assert not none.covered.any() and len(none.remaining) == len(pl.cells) and none.stats["n_stops_dropped_by_routing"] == len(pl.stops)
    assert (T.restrict(pl, range(len(pl.stops))).covered == pl.covered).all()


class _FakePlane:
    """Only `tls_scan`, like integration.Simulator: rays hit the plane through `point` with unit normal `n`."""
    def __init__(self, point=(0.0, 0.0, 2.0), n=(0.0, 0.0, 1.0), half=None):
        self.o, self.n, self.calls, self.half = np.array(point, float), np.array(n, float) / np.linalg.norm(n), 0, half

    def tls_scan(self, station, d, rng, sigma_m, range_m, empty=False):
        self.calls += 1
        dn = d @ self.n
        t = np.divide((self.o - station) @ self.n, dn, out=np.full(len(d), np.inf), where=np.abs(dn) > 1e-9)
        ok = (t > 0) & (t <= range_m)
        pts = station + d[ok] * t[ok][:, None]
        if self.half is not None:
            pts = pts[(np.abs(pts[:, :2] - self.o[:2]) <= self.half).all(1)]
        return pts + self.n * rng.normal(0, sigma_m, (len(pts), 1))


def test_capture_uses_tls_scan_with_datasheet_noise_and_reports_density(p0):
    sim, rng = _FakePlane(), np.random.default_rng(1)
    eye = np.array([15.0, 15.0, 6.0])
    tc = np.array([[15.0, 15.0, 2.0], [16.0, 15.0, 2.0]])
    pts, info = T.capture_stop(sim, eye, tc, p0, rng, max_rays=50_000)
    assert sim.calls == 1 and len(pts) > 1000
    assert info["n_rays"] <= 50_000 and info["n_rays_full"] > 50_000 and 0 < info["density_scale"] < 1
    assert abs(np.std(pts[:, 2] - 2.0)) < 3 * p0.sigma_m
    assert T.capture_stop(sim, eye, tc, p0, rng, max_rays=10 ** 9)[1]["density_scale"] == 1.0
    assert T.capture_stop(sim, eye, np.zeros((0, 3)), p0, rng)[1]["n_points"] == 0


def _patch_check(setting_mm, range_m=8.0, inc_deg=45.0, pose_sigma_m=0.0, seed=7):
    """The review's 1 m2 patch: sampled 3 mm coverage of the surface (nearest return within 3 mm) and the planner's credit
    for the same patch, with no ray cap (full 0.6 / 0.3 mrad pitch)."""
    c = cfg_with(setting_mm_at_10m=setting_mm, pose_in_credit=pose_sigma_m > 0)
    pr = T.params_from_config(c)
    inc = math.radians(inc_deg)
    n = np.array([math.sin(inc), 0.0, math.cos(inc)])
    eye = np.array([0.0, 0.0, range_m])
    sim = _FakePlane(point=(0, 0, 0), n=n, half=0.5)
    rng = np.random.default_rng(seed)
    cell = np.array([[0.0, 0.0, 0.0]])
    pts, info = T.capture_stop(sim, eye, cell, pr, rng, max_rays=10 ** 9, cell=1.2)
    if pose_sigma_m:
        pts = pts + rng.normal(0, pose_sigma_m, 3)                     # one rigid translation error of the stop
    # uniform surface samples on the 1 m patch (in-plane basis)
    a, b = np.cross(n, [0, 1.0, 0]), np.array([0, 1.0, 0])
    a /= np.linalg.norm(a)
    u = rng.uniform(-0.5, 0.5, (20000, 2))
    surf = u[:, :1] * a + u[:, 1:] * b
    inside = (np.abs(surf[:, :2]) <= 0.5).all(1)
    surf = surf[inside]
    d = cKDTree(pts).query(surf)[0]
    sampled = float((d <= 0.003).mean())
    rk, sk = T.credit_sets(cell, n[None], eye[None], pr, with_skip=True)
    return sampled, len(rk[0]) == 1, len(sk[0]) == 1, info["density_scale"], pr


def test_patch_8m_45deg_sampling_matches_the_credit():
    # 3 mm @ 10 m setting at 8 m, 45 deg: ranked (sampling bears it out), not conservatively supported (reach 7.6 m)
    s3, ranked3, skip3, scale3, _ = _patch_check(3.0)
    assert scale3 == 1.0 and ranked3 and not skip3 and s3 > 0.97
    s3n, ranked3n, skip3n, _, _ = _patch_check(3.0, range_m=6.0)                           # inside the conservative reach
    assert ranked3n and skip3n and s3n > 0.97
    # 6 mm @ 10 m setting (pitch 4.8 x 6.8 mm): not credited, and the sampling agrees
    s6, ranked6, skip6, scale6, _ = _patch_check(6.0)
    assert scale6 == 1.0 and not ranked6 and not skip6 and s6 < 0.6
    # a pose error of the size the credit budgets keeps a conservatively supported patch above 97%
    s3p, _, _, _, _ = _patch_check(3.0, range_m=6.0, pose_sigma_m=1.54e-3)
    assert s3p > 0.97

def test_tls_first_adds_the_clouds_as_sensed_data_and_rebuilds_cells(p0):
    sim = _FakePlane(point=(15, 15, 2.0), n=(0, 0, 1), half=3.0)
    rng = np.random.default_rng(3)
    calls = []

    def sense(eye):
        calls.append(eye)
        return sim.tls_scan(eye, T.dome_dirs(0.01, p0.blind_half_deg), rng, p0.sigma_m, 12.0)

    pts0 = plate(12.0, 18.0)
    pl, pts, ids, pos, vp, info = T.tls_first(
        pts0, HANGAR, p0, CT, sense, station_ids=np.zeros(len(pts0), int), station_pos=np.array([[15.0, 15.0, 20.0]]),
        viewpoints=np.array([[15.0, 15.0, 20.0]]), rounds=2, head=HEAD, cable_r=0.5, min_clearance=0.5, wall_margin=0.15,
        speed_mps=0.5)
    assert len(calls) == len(pl.stops) >= 1 and len(pts) > len(pts0)
    assert len(ids) == len(pts) and len(pos) == 1 + len(pl.stops)                              # TLS points are station-attributed
    assert pl.cells.shape[1] == 3 and info["n_stops"] == len(pl.stops) and info["rounds"][0]["round"] == 0
    assert pl.covered.shape == (len(pl.cells),) and (pl.covered_cells.shape[0] == int(pl.covered.sum()))


def test_module_has_no_truth_access():
    src = Path(T.__file__).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    code = re.sub(r'""".*?"""', "", code, flags=re.S)
    for bad in ("simcore", "actual_pose", "trimesh", "object_mesh", "world.", "raycast", "integration"):
        assert bad not in code, bad
