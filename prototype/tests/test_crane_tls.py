"""crane_tls: sensor numbers, sensed-only candidates, range/incidence/line-of-sight credit, greedy, capture, boundary.
Pure numpy: no simulator, no mesh, no run. Writes nothing."""
import math
import re
from pathlib import Path

import numpy as np
import pytest

from prototype import crane_tls as T
from prototype import integration as I

HANGAR = {"bounds_min": np.array([0.0, 0.0, 0.0]), "bounds_max": np.array([30.0, 30.0, 25.0])}
HEAD = {"head_radius_m": 1.0, "head_up_m": 1.4, "head_down_m": 1.1}
CT = {"grid_m": 3.0, "heights_above_local_top_m": [1.5, 3.0], "min_gain_per_s": 0.5, "min_gain_cells": 8}


@pytest.fixture(scope="module")
def p():
    return T.params_from_config(I.load_config())


def plate(x0=11.0, x1=19.0, z=2.0, step=0.1):
    g = np.arange(x0, x1, step)
    gx, gy = np.meshgrid(g, g)
    return np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, z)]


def plan(points, p, **kw):
    return T.plan_stops(points, HANGAR, p, CT, head=HEAD, cable_r=0.5, min_clearance=0.5, wall_margin=0.15,
                        speed_mps=0.5, viewpoints=np.array([[15.0, 15.0, 20.0]]), **kw)


def test_params_come_from_the_datasheet_and_the_gate_follows_the_spacing(p):
    assert p.ang_rad == pytest.approx(0.6e-3)                    # 6 mm @ 10 m
    assert p.sigma_m == pytest.approx(0.4e-3)                    # datasheet point precision
    assert p.range_gate_m == pytest.approx((3e-3 - 0.4e-3) / (0.5 * 0.6e-3))      # 8.67 m, not a typed 9
    assert 8.5 < p.range_gate_m < 9.0
    assert p.stop_s == pytest.approx(10 + 60 + 8)                # hung settle + dome + overhead
    assert p.source["dome_s_from_point_rate"] < 20               # 2 M pts/s alone would be about 16 s: 60 s is a judgement
    finer = T.params_from_config({**I.load_config(), "crane_tls": {"setting_mm_at_10m": 3}})
    assert finer.range_gate_m == pytest.approx(2 * p.range_gate_m)             # 3 mm @ 10 m: half the pitch, twice the reach
    with pytest.raises(ValueError):
        T.params_from_config({**I.load_config(), "crane_tls": {"setting_mm_at_10m": 5}})


def test_credit_is_gated_by_range_incidence_blind_cone_and_line_of_sight(p):
    up = np.array([0.0, 0.0, 1.0])
    near = np.array([[0.0, 0.0, 0.0]])                           # 6 m below the eye, facing up
    eye = np.array([[0.0, 0.0, 6.0]])
    n = up[None]
    assert len(T.credit_sets(near, n, eye, p)[0]) == 1
    far = np.array([[0.0, 0.0, -4.0]])                           # 10 m: beyond the 8.67 m gate
    assert len(T.credit_sets(far, n, eye, p)[0]) == 0
    tilt = np.array([[math.sin(math.radians(80)), 0.0, math.cos(math.radians(80))]])   # 80 deg incidence
    assert len(T.credit_sets(near, tilt, eye, p)[0]) == 0
    t60 = np.array([[math.sin(math.radians(60)), 0.0, math.cos(math.radians(60))]])
    assert len(T.credit_sets(near, t60, eye, p)[0]) == 1
    assert len(T.credit_sets(near, np.full((1, 3), np.nan), eye, p)[0]) == 0      # no normal: not credited
    above = np.array([[0.0, 0.0, 9.0]])                          # inside the blind cone (straight up)
    assert len(T.credit_sets(above, -up[None], eye, p)[0]) == 0
    strict = T.TlsParams(**{**p.__dict__, "strict_slant": True})
    assert len(T.credit_sets(near, t60, np.array([[0.0, 0.0, 8.0]]), strict)[0]) == 0     # 8 m / cos60 = 16 m
    assert len(T.credit_sets(near, t60, np.array([[0.0, 0.0, 8.0]]), p)[0]) == 1
    # a sensed plate between eye and cell hides the cell (sensed-free space only)
    g = np.arange(-1.0, 1.01, 0.25)
    gx, gy = np.meshgrid(g, g)
    cover = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 3.0)]
    cells = np.vstack([near, cover])
    nrm = np.vstack([n, np.tile(up, (len(cover), 1))])
    assert 0 not in T.credit_sets(cells, nrm, eye, p)[0]
    assert 0 in T.credit_sets(cells[:1], nrm[:1], eye, p)[0]


def test_stops_are_planned_from_sensed_cells_above_the_local_top_and_cover_the_plate(p):
    pl = plan(plate(), p)
    assert pl.stats["n_stops"] >= 1
    assert pl.stats["covered_frac"] > 0.9
    top = pl.cells[:, 2].max()
    assert (pl.eyes[:, 2] >= top + 1.5 - 1e-9).all()             # flat plate: every eye is above the sensed top
    d = np.linalg.norm(pl.cells[None, :, :] - pl.eyes[:, None, :], axis=2)
    assert (d[:, pl.covered].min(0) <= p.range_gate_m).all()      # every covered cell is inside the gate of some stop
    assert len(pl.remaining) + int(pl.covered.sum()) == len(pl.cells)
    assert pl.stats["time_s"] == pytest.approx(sum(r["stop_s"] + r["travel_s"] for r in pl.stops))
    assert np.allclose(T.stop_pose(pl.eyes[0])[:3, 2], [0, 0, -1])


def test_candidates_keep_the_head_and_cable_rules(p):
    cells, _ = T.sensed_cells(np.vstack([plate(), plate(14, 16, 6.0)]))
    eyes = T.candidate_eyes(cells, HANGAR, head=HEAD, cable_r=0.5, min_clearance=0.5, wall_margin=0.15,
                            reach_m=p.range_gate_m, grid_m=3.0, heights_m=(1.5, 3.0))
    assert len(eyes)
    assert (eyes[:, 2] <= 25 - 0.15 - 0.5).all()
    for e in eyes:                                               # no sensed cell in the head cylinder or above the eye
        dxy = np.linalg.norm(cells[:, :2] - e[:2], axis=1)
        assert not ((dxy < HEAD["head_radius_m"]) & (cells[:, 2] > e[2] - HEAD["head_down_m"])
                    & (cells[:, 2] < e[2] + HEAD["head_up_m"])).any()
        assert not ((dxy < 0.5) & (cells[:, 2] > e[2])).any()
    veto = T.candidate_eyes(cells, HANGAR, head=HEAD, cable_r=0.5, min_clearance=0.5, wall_margin=0.15,
                            reach_m=p.range_gate_m, grid_m=3.0, heights_m=(1.5,), eye_ok=lambda e: np.zeros(len(e), bool))
    assert len(veto) == 0


def test_greedy_stops_when_a_stop_earns_less_than_the_threshold(p):
    s = [np.arange(100, dtype=np.int32), np.arange(100, 160, dtype=np.int32), np.arange(120, 125, dtype=np.int32)]
    eyes = np.array([[0.0, 0, 5], [10.0, 0, 5], [20.0, 0, 5]])
    order, cov, rows = T.greedy_stops(eyes, s, 160, p, 0.5, min_gain_per_s=0.5, min_gain_cells=8)
    assert order == [0, 1]                                       # the 5-cell set is under min_gain_cells
    assert rows[1]["travel_s"] == pytest.approx(20.0)            # 10 m at 0.5 m/s
    assert rows[0]["gain_cells"] == 100 and rows[1]["gain_cells"] == 60
    assert T.greedy_stops(eyes, s, 160, p, 0.5, min_gain_per_s=5.0)[0] == []     # 100 / 78 s = 1.3 cells/s < 5


class _FakeSim:
    """Only `tls_scan`, like integration.Simulator: rays hit the plane z=2."""
    def __init__(self):
        self.calls = 0

    def tls_scan(self, station, d, rng, sigma_m, range_m, empty=False):
        self.calls += 1
        dz = d[:, 2]
        m = dz < -1e-6
        t = (2.0 - station[2]) / dz[m]
        m2 = t <= range_m
        pts = station + d[m][m2] * t[m2][:, None]
        return pts + d[m][m2] * rng.normal(0, sigma_m, (len(pts), 1))


def test_capture_uses_tls_scan_with_datasheet_noise_and_reports_density(p):
    sim, rng = _FakeSim(), np.random.default_rng(1)
    eye = np.array([15.0, 15.0, 6.0])
    tc = np.array([[15.0, 15.0, 2.0], [16.0, 15.0, 2.0]])
    pts, info = T.capture_stop(sim, eye, tc, p, rng, max_rays=50_000)
    assert sim.calls == 1 and len(pts) > 1000
    assert info["n_rays"] <= 50_000 and info["n_rays_full"] > 50_000 and 0 < info["density_scale"] < 1
    assert abs(np.std(pts[:, 2] - 2.0)) < 3 * p.sigma_m          # the only z spread is the 0.4 mm range noise
    pts2, info2 = T.capture_stop(sim, eye, tc, p, rng, max_rays=10 ** 9)
    assert info2["density_scale"] == 1.0
    nn = np.sort(np.linalg.norm(pts2[:200, :2][:, None] - pts2[:200, :2][None], axis=2), axis=1)[:, 1]
    assert np.median(nn) < 2.5 * p.ang_rad * 4.0                 # 4 m range: sample pitch of order 0.6 mrad * 4 m
    assert T.capture_stop(sim, eye, np.zeros((0, 3)), p, rng)[1]["n_points"] == 0


def test_module_has_no_truth_access():
    src = Path(T.__file__).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    code = re.sub(r'""".*?"""', "", code, flags=re.S)
    for bad in ("simcore", "actual_pose", "trimesh", "object_mesh", "world.", "raycast", "integration"):
        assert bad not in code, bad
