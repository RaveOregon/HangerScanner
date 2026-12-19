"""Crane-mounted TLS stops (layout H: the search RTC360 hung inverted from the crane hook after the search phase).

Planner half (sensed data only) and capture half (takes the simulator as an argument, never imports it).

Truth boundary. The planner half reads: sensed search points (-> 0.25 m cells + normals, exactly as
`coverage_planner.plan_coverage_views` builds them), the known hangar bounds, sensor numbers from
`prototype/config/sensor_models.json` and the config, and two eye predicates handed in by the caller (second-search
grid, a-priori hangar map). It never sees the object mesh, `actual_pose`, or a truth oracle. The capture half calls
`sim.tls_scan(...)` (the existing TLS raycast in integration.py) and nothing else of the simulator.

Credit rule. A sensed cell counts as covered at the tolerance (3 mm) from a stop when
  1. range <= range_gate_m. The gate follows from the point spacing: at range R the scanner's lateral sample pitch is
     ang*R (ang = setting_mm_at_10m / 10 m, 0.6 mrad for the 6 mm @ 10 m setting). A surface point lies at most half a
     pitch from the nearest sample, and the range noise adds k_sigma*sigma, so  0.5*ang*R + k*sigma <= tol,
     R <= (tol - k*sigma) / (0.5*ang). RTC360 6 mm @ 10 m, tol 3 mm, sigma 0.4 mm -> 8.67 m ("about 9 m").
  2. the cell normal is known and incidence <= incidence_max_deg (70 deg),
  3. the cell is outside the inverted scanner's blind cone (30 deg half angle about +z, the base of the head),
  4. the sight line from the eye to the cell passes no other SENSED cell (unknown space does not block; the eye itself
     must lie in space the caller's `eye_ok` accepts, e.g. the second-search grid says free).
`strict_slant` (off by default) also stretches the pitch along the surface by 1/cos(incidence): R <= gate*cos(incidence).

shortcut: the credit is binary per 0.25 m cell. At the gate range a surface point is inside 3 mm of a sample with
probability about pi/4 (square grid), so true c3 is below the credited share; the capture measures it.
shortcut: the greedy charges travel as 3-D distance / crane speed (same as plan_path); the hoist is not slower.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from prototype import coverage_planner as cp
from prototype.planner import look_at

MODELS_PATH = Path(__file__).parent / "config" / "sensor_models.json"
CELL_M = 0.25


# ----------------------------------------------------------------------------- sensor numbers
@dataclass(frozen=True)
class TlsParams:
    ang_rad: float                 # lateral sample pitch per metre of range (spacing at 10 m / 10 m)
    sigma_m: float                 # range noise 1 sigma (datasheet point precision)
    tol_m: float = 0.003
    k_sigma: float = 1.0
    incidence_max_deg: float = 70.0
    range_min_m: float = 0.5
    blind_half_deg: float = 30.0   # 300 deg vertical FOV -> 60 deg blind cone, pointing UP when inverted
    dome_s: float = 60.0
    overhead_s: float = 8.0
    settle_s: float = 10.0
    strict_slant: bool = False
    source: dict = field(default_factory=dict)

    @property
    def range_gate_m(self) -> float:
        return max(0.0, (self.tol_m - self.k_sigma * self.sigma_m) / (0.5 * self.ang_rad))

    @property
    def stop_s(self) -> float:
        return self.settle_s + self.dome_s + self.overhead_s


def params_from_config(cfg: dict, models: dict | None = None) -> TlsParams:
    """RTC360 numbers from sensor_models.json (id crane_tls.sensor_id) plus the crane_tls config block.
    Datasheet values used: spacing setting 6 mm @ 10 m (spacing_setting_mm_at_10m), noise 0.4 mm @ 10 m
    (datasheet_point_precision), range min 0.5 m, fov v 300 deg. dome_s is NOT a datasheet number: the sheet's
    capture_time_s is 30-120 s (estimated), and 2 M pts/s would give about 16 s for the 33 M points of the dome, so
    the config value (60 s) is a judgement inside that range, checked here."""
    ct = cfg.get("crane_tls", {})
    models = models or json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    sm = next(s for s in models["sensors"] if s["id"] == ct.get("sensor_id", "leica_rtc360"))
    setting = float(ct.get("setting_mm_at_10m", 6.0))
    if setting not in [float(x) for x in sm["spacing_setting_mm_at_10m"]]:
        raise ValueError(f"{sm['id']} has no {setting} mm @ 10 m setting")
    dome = float(ct.get("dome_s", 60.0))
    lo, hi = sm["capture_time_s"]["min"], sm["capture_time_s"]["max"]
    if not lo <= dome <= hi:
        raise ValueError(f"dome_s {dome} outside the datasheet-range {lo}-{hi} s")
    ang = setting / 10_000.0
    blind = (360.0 - float(sm["fov_deg"]["v"])) / 2                 # 300 deg vertical FOV -> 30 deg half-angle blind cone
    omega = 2 * math.pi * (1 - math.cos(math.radians(blind)))       # its solid angle
    n_dome = (4 * math.pi - omega) / ang ** 2
    settle = ct.get("settle_s")
    if settle is None:
        settle = cfg["crane"]["settle_s"]["hung"]["base"]          # a hook-hung head swings: the 'hung' settle, not 'rigid'
    return TlsParams(
        ang_rad=ang, sigma_m=float(sm["noise_sigma_mm"]["datasheet_point_precision"]) / 1000.0,
        tol_m=float(ct.get("tol_mm", 3.0)) / 1000.0, k_sigma=float(ct.get("k_sigma", 1.0)),
        incidence_max_deg=float(ct.get("incidence_max_deg", 70.0)), range_min_m=float(sm["range_m"]["min"]),
        blind_half_deg=blind,
        dome_s=dome, overhead_s=float(ct.get("overhead_s", 8.0)), settle_s=float(settle),
        strict_slant=bool(ct.get("strict_slant", False)),
        source={"sensor": sm["id"], "setting_mm_at_10m": setting, "spacing_mm_at_10m": sm["spacing_mm"]["10.0"],
                "sigma_mm": sm["noise_sigma_mm"]["datasheet_point_precision"], "point_rate_pts_s": sm["point_rate_pts_per_s"],
                "n_dome_points": float(n_dome), "dome_s_from_point_rate": float(n_dome / sm["point_rate_pts_per_s"]),
                "capture_time_s_datasheet_range": [lo, hi], "dome_s_used": dome})


# ----------------------------------------------------------------------------- sensed cells (same as the M+ planner)
def sensed_cells(points, *, cell=CELL_M, viewpoints=None, point_station=None, station_pos=None, occlusion_aware=False):
    """(cells, normals) built exactly as plan_coverage_views builds them, so cell i here is cell i there."""
    raw = np.asarray(points, float).reshape(-1, 3)
    fin = np.isfinite(raw).all(1)
    pts = raw[fin]
    if not len(pts):
        return np.zeros((0, 3)), np.zeros((0, 3))
    vdirs = None
    if point_station is not None and station_pos is not None and len(point_station) == len(raw):
        vdirs = cp.cell_view_dirs(pts, cell, np.asarray(point_station)[fin], station_pos)
    cells = cp._cells(pts, cell)
    return cells, cp.estimate_normals(cells, viewpoints, occlusion_aware=occlusion_aware, view_dirs=vdirs)


# ----------------------------------------------------------------------------- candidates
def candidate_eyes(cells, hangar, *, head, cable_r, min_clearance, wall_margin, reach_m, grid_m=3.0,
                   heights_m=(1.5, 3.0, 5.0), eye_ok=None, map_cable_ok=None) -> np.ndarray:
    """Coarse grid of crane TLS eyes from SENSED cells only. For each (x, y) the local sensed top is the highest cell
    within the head/cable radius; the eye hangs `heights_m` above it, so the head cylinder and the cable column are
    free of sensed cells by construction. Then the same rules as the crane head: head cylinder (head_violations),
    cable column (no sensed cell above the eye within cable_r), point clearance, hangar bounds, and the caller's
    eye_ok (e.g. second-search grid says free) and map_cable_ok (hangar roof from the a-priori map)."""
    if not len(cells):
        return np.zeros((0, 3))
    lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    x0, y0 = np.maximum(cells[:, :2].min(0) - reach_m, lo[:2] + wall_margin)
    x1, y1 = np.minimum(cells[:, :2].max(0) + reach_m, hi[:2] - wall_margin)
    gx, gy = np.meshgrid(np.arange(x0, x1 + 1e-9, grid_m), np.arange(y0, y1 + 1e-9, grid_m))
    xy = np.c_[gx.ravel(), gy.ravel()]
    txy = cKDTree(cells[:, :2])
    near = np.array([len(i) > 0 for i in txy.query_ball_point(xy, reach_m)])   # some sensed cell within reach in plan
    xy = xy[near]
    r_loc = max(head["head_radius_m"], cable_r)
    ztop = np.array([cells[i, 2].max() if len(i) else lo[2] for i in txy.query_ball_point(xy, r_loc)])
    eyes = np.vstack([np.c_[xy, ztop + h] for h in heights_m])
    inb = (eyes[:, 2] <= hi[2] - wall_margin - 0.5) & (eyes[:, 2] >= lo[2] + wall_margin)
    eyes = eyes[inb]
    if not len(eyes):
        return eyes
    ok = cp.head_violations(eyes, cells, head["head_radius_m"], head["head_up_m"], head["head_down_m"]) == 0
    for k, e in enumerate(eyes):
        if ok[k]:
            ids = txy.query_ball_point(e[:2], cable_r)
            ok[k] = not (ids and (cells[ids, 2] > e[2]).any())
    ok &= cKDTree(cells).query(eyes)[0] >= min_clearance
    eyes = eyes[ok]
    if len(eyes) and map_cable_ok is not None:
        eyes = eyes[np.asarray(map_cable_ok(eyes, cable_r), bool)]
    if len(eyes) and eye_ok is not None:
        eyes = eyes[np.asarray(eye_ok(eyes), bool)]
    return eyes


# ----------------------------------------------------------------------------- credit
def _occupancy(cells, voxel):
    lo = cells.min(0) - 2 * voxel
    shape = np.floor((cells.max(0) + 2 * voxel - lo) / voxel).astype(int) + 1
    occ = np.zeros(shape, bool)
    q = np.floor((cells - lo) / voxel).astype(int)
    occ[q[:, 0], q[:, 1], q[:, 2]] = True
    return occ, lo, shape


def _line_of_sight(occ, lo, shape, voxel, eye, pts, normals, skip_m=0.5, plane_tol_m=0.3):
    """True where the straight line cell -> eye meets no sensed voxel. Same rule as coverage_planner.station_visibility:
    the first `skip_m` and samples within `plane_tol_m` of the cell's own tangent plane never block (a surface does not
    hide itself). Unknown space does not block."""
    d = eye - pts
    L = np.linalg.norm(d, axis=1)
    u = d / np.maximum(L, 1e-9)[:, None]
    off = np.abs(np.einsum("ij,ij->i", u, normals))
    blocked = np.zeros(len(pts), bool)
    step = voxel / 2
    for t in np.arange(skip_m, float(L.max()) + step, step):
        live = (t <= L - 0.3) & ~blocked
        if not live.any():
            break
        q = np.floor((pts[live] + u[live] * t - lo) / voxel).astype(int)
        inside = (q >= 0).all(1) & (q < shape).all(1)
        hit = np.zeros(len(q), bool)
        hit[inside] = occ[q[inside, 0], q[inside, 1], q[inside, 2]]
        hit &= off[live] * t > plane_tol_m
        blocked[np.flatnonzero(live)[hit]] = True
    return ~blocked


def credit_sets(cells, normals, eyes, p: TlsParams, voxel=CELL_M) -> list:
    """Per eye, the indices of cells it covers at the tolerance (see module docstring)."""
    out = []
    if not len(cells):
        return [np.zeros(0, np.int32)] * len(eyes)
    tree = cKDTree(cells)
    occ, lo, shape = _occupancy(cells, voxel)
    gate, cos_inc = p.range_gate_m, math.cos(math.radians(p.incidence_max_deg))
    cos_blind = math.cos(math.radians(p.blind_half_deg))
    for e in eyes:
        ids = np.asarray(tree.query_ball_point(e, gate), int)
        if not len(ids):
            out.append(np.zeros(0, np.int32))
            continue
        rel = cells[ids] - e
        r = np.linalg.norm(rel, axis=1)
        face = np.einsum("ij,ij->i", normals[ids], -rel) / np.maximum(r, 1e-9)      # cos(incidence), NaN = no normal
        with np.errstate(invalid="ignore"):
            ok = (r >= p.range_min_m) & (face >= cos_inc) & (rel[:, 2] / np.maximum(r, 1e-9) <= cos_blind)
            if p.strict_slant:
                ok &= r <= gate * face
        ids = ids[ok]
        if len(ids):
            ids = ids[_line_of_sight(occ, lo, shape, voxel, e, cells[ids], normals[ids])]
        out.append(ids.astype(np.int32))
    return out


# ----------------------------------------------------------------------------- greedy
def greedy_stops(eyes, sets, n_cells, p: TlsParams, speed_mps, *, min_gain_per_s=0.5, min_gain_cells=8,
                 max_stops=40, start=None):
    """Pick stops by newly covered cells per second (stop time + travel from the previous stop). Returns (order, covered
    mask, rows). Stops when the best rate falls under min_gain_per_s (the rate the M+ head earns, see the doc) or the
    best gain is under min_gain_cells. Exact re-evaluation in order of the stale optimistic bound gain / stop_s."""
    covered = np.zeros(n_cells, bool)
    g = np.array([len(s) for s in sets], float)
    cur, order, rows = (None if start is None else np.asarray(start, float)), [], []
    t_stop = p.stop_s
    while len(order) < max_stops and len(g):
        best, best_rate = None, 0.0
        for i in np.argsort(-g):
            if g[i] / t_stop <= best_rate:
                break
            g[i] = float((~covered[sets[i]]).sum())
            travel = 0.0 if cur is None else float(np.linalg.norm(eyes[i] - cur)) / speed_mps
            rate = g[i] / (t_stop + travel)
            if rate > best_rate:
                best, best_rate = i, rate
        if best is None or g[best] < min_gain_cells or best_rate < min_gain_per_s:
            break
        travel = 0.0 if cur is None else float(np.linalg.norm(eyes[best] - cur)) / speed_mps
        rows.append({"eye": eyes[best].tolist(), "gain_cells": int(g[best]), "travel_s": travel,
                     "stop_s": t_stop, "rate_cells_per_s": best_rate})
        covered[sets[best]] = True
        order.append(int(best))
        cur = eyes[best]
        g[best] = 0.0
    return order, covered, rows


# ----------------------------------------------------------------------------- plan
@dataclass
class TlsPlan:
    stops: list                      # [{eye, gain_cells, travel_s, stop_s, rate_cells_per_s, cells(indices)}]
    covered: np.ndarray              # bool per sensed cell
    cells: np.ndarray                # the sensed cells the plan was made on
    covered_cells: np.ndarray        # (K,3) centres of covered cells (the M+ planner skips these)
    stats: dict = field(default_factory=dict)

    @property
    def eyes(self):
        return np.array([s["eye"] for s in self.stops]).reshape(-1, 3)

    @property
    def remaining(self) -> np.ndarray:
        """Sensed cells left for the M+ crane head and the ground views."""
        return self.cells[~self.covered]


def stop_pose(eye) -> np.ndarray:
    """4x4 pose of a crane TLS stop: scan axis down, the head hangs under the hook."""
    e = np.asarray(eye, float)
    return look_at(e, e + np.array([0.0, 0.0, -1.0]))


def plan_stops(points, hangar, p: TlsParams, ct: dict, *, head, cable_r, min_clearance, wall_margin, speed_mps,
               viewpoints=None, point_station=None, station_pos=None, occlusion_aware=False,
               eye_ok=None, map_cable_ok=None, start=None) -> TlsPlan:
    """Sensed-data-only plan of crane TLS stops. `ct` is the config block crane_tls."""
    cells, normals = sensed_cells(points, viewpoints=viewpoints, point_station=point_station,
                                  station_pos=station_pos, occlusion_aware=occlusion_aware)
    empty = TlsPlan([], np.zeros(len(cells), bool), cells, np.zeros((0, 3)))
    st = {"n_cells": int(len(cells)), "range_gate_m": p.range_gate_m, "stop_s": p.stop_s, "n_candidates": 0,
          "n_stops": 0, "n_covered": 0, "strict_slant": p.strict_slant}
    if len(cells) < 5:
        empty.stats = st
        return empty
    eyes = candidate_eyes(cells, hangar, head=head, cable_r=cable_r, min_clearance=min_clearance,
                          wall_margin=wall_margin, reach_m=p.range_gate_m, grid_m=float(ct.get("grid_m", 3.0)),
                          heights_m=tuple(ct.get("heights_above_local_top_m", (1.5, 3.0, 5.0))),
                          eye_ok=eye_ok, map_cable_ok=map_cable_ok)
    st["n_candidates"] = int(len(eyes))
    sets = credit_sets(cells, normals, eyes, p)
    order, covered, rows = greedy_stops(
        eyes, sets, len(cells), p, speed_mps, min_gain_per_s=float(ct.get("min_gain_per_s", 0.5)),
        min_gain_cells=int(ct.get("min_gain_cells", 8)), max_stops=int(ct.get("max_stops", 40)), start=start)
    for r, i in zip(rows, order):
        r["cells"] = sets[i]
    st.update(n_stops=len(order), n_covered=int(covered.sum()), covered_frac=float(covered.mean()),
              n_candidates_with_credit=int(sum(len(s) > 0 for s in sets)),
              time_s=float(sum(r["stop_s"] + r["travel_s"] for r in rows)))
    return TlsPlan(rows, covered, cells, cells[covered], st)


def search_time_s(stations, p: TlsParams, speed_mps, ct: dict) -> float:
    """Modelled time of the SEARCH when it runs from the crane-mounted RTC360 (one unit for search and fine scan):
    the crane visits each search station in the given order, and at each one settles and runs a coarse dome
    (search_dome_s, datasheet minimum 30 s) plus a dense region-of-interest dome (roi_dome_s, the fine setting) with the
    per-scan overhead. The hoist to the search height is charged as 3-D distance like plan_path.
    shortcut: the ground search is charged the repo constant tests.T3_timing.serial_overhead_s.search (120 s), which has
    no travel or per-station terms, so this number is the honest one and the comparison is generous to the ground unit."""
    st = np.asarray(stations, float).reshape(-1, 3)
    legs = float(np.linalg.norm(np.diff(st, axis=0), axis=1).sum()) if len(st) > 1 else 0.0
    per = p.settle_s + float(ct.get("search_dome_s", 30.0)) + float(ct.get("roi_dome_s", p.dome_s)) + p.overhead_s
    return len(st) * per + legs / speed_mps


# ----------------------------------------------------------------------------- capture (simulator side)
def _cone_dirs(n, axis, half):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - (1 - math.cos(half)) * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
    z = np.asarray(axis, float) / np.linalg.norm(axis)
    x = np.cross(z, [0, 0, 1.0] if abs(z[2]) < 0.99 else [1.0, 0, 0])
    x /= np.linalg.norm(x)
    return d @ np.stack([x, np.cross(z, x), z])


def capture_stop(sim, eye, target_cells, p: TlsParams, rng, max_rays=400_000, cell=CELL_M):
    """Simulate the inverted RTC360 dome at `eye` with the existing `sim.tls_scan` (noise sigma from the datasheet).
    Casts the dome's rays at the full angular pitch (ang_rad) inside the cone that holds the cells this stop was
    credited with (a real dome also scans the rest; that part is not simulated, so the cloud is a lower bound), capped at
    `max_rays` rays; when capped the pitch is coarser and `density_scale` < 1 says by how much (then c3 is understated).
    Returns (world points before pose error, info)."""
    eye = np.asarray(eye, float)
    tc = np.asarray(target_cells, float).reshape(-1, 3)
    if not len(tc):
        return np.zeros((0, 3)), {"n_rays": 0, "n_rays_full": 0, "density_scale": 1.0, "n_points": 0}
    v = tc - eye
    r = np.linalg.norm(v, axis=1)
    u = v / r[:, None]
    axis = u.mean(0)
    axis = axis / max(np.linalg.norm(axis), 1e-9) if np.linalg.norm(axis) > 1e-6 else np.array([0, 0, -1.0])
    spread = np.arccos(np.clip(u @ axis, -1, 1)) + np.arctan2(cell * 0.75, r)
    half = float(min(spread.max(), math.pi - 1e-3))
    n_full = int(2 * math.pi * (1 - math.cos(half)) / p.ang_rad ** 2) + 1
    n = min(n_full, int(max_rays))
    d = _cone_dirs(n, axis, half)
    d = d[d[:, 2] <= math.cos(math.radians(p.blind_half_deg))]            # nothing inside the inverted head's blind cone
    pts = sim.tls_scan(eye, d, rng, p.sigma_m, p.range_gate_m + 1.0)
    return pts, {"n_rays": int(len(d)), "n_rays_full": n_full, "density_scale": n / n_full, "n_points": int(len(pts)),
                 "cone_half_deg": math.degrees(half)}
