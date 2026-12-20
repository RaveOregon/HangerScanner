"""Crane-mounted TLS stops (layout H: an RTC360 hung inverted from the crane hook).

Planner half (sensed data only) and capture half (takes the simulator as an argument, never imports it).

Truth boundary. The planner half reads: sensed search points (-> 0.25 m cells + normals, exactly as
`coverage_planner.plan_coverage_views` builds them), the known hangar bounds, sensor numbers from
`prototype/config/sensor_models.json` and the config, and two eye predicates handed in by the caller (second-search
grid, a-priori hangar map). It never sees the object mesh, `actual_pose`, or a truth oracle. The capture half calls
`sim.tls_scan(...)` (the existing TLS raycast in integration.py) and nothing else of the simulator. `tls_first` gets
its sensed data from a callback the caller supplies.

Credit rule (v2, honest). A stop credits a sensed cell when the sample spacing it gives that cell fits the 3 mm bar:
    sqrt( (p^2 + q^2) / 4 + sigma_range^2 + sigma_pose_t^2 + (R * sigma_pose_r)^2 ) <= tol
  p = ang * R           lateral pitch at slant range R (ang = setting_mm_at_10m / 10 m: 0.6 mrad at 6 mm, 0.3 mrad at 3 mm)
  q = p / cos(incidence) pitch along the slope (the 2-D half-diagonal of a p x q cell, i.e. pitch/sqrt2 when q = p)
  sigma_range 0.4 mm (datasheet), sigma_pose_t / sigma_pose_r the resection error of the stop (P1_tls_targets at the
  configured anchor distance). Also incidence <= incidence_max_deg with a known normal, range >= range_min, outside the
  inverted head's blind cone, and a sight line through sensed-free space.
Two strengths of the same rule: RANK credit (factor 1) orders the stops; SKIP credit multiplies the pitch by
`conservative` (default 1.5) and is the only credit that takes a cell away from the camera planner. A cell that is
ranked but not conservatively supported stays in the camera plan.

shortcut: the credit is binary per 0.25 m cell. Sampled 3 mm coverage of a credited patch is checked in
test_crane_tls and in experiments/crane_tls_patch_check.py.
shortcut: travel in the greedy is max(horizontal / speed, vertical / hoist speed) on straight chords.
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
# RTC360 manual p.46 (scan only, no HDR): single full dome per setting at 10 m, in seconds.
MANUAL_DOME_S = {12.0: 25.0, 6.0: 50.0, 3.0: 100.0}


# ----------------------------------------------------------------------------- sensor numbers
@dataclass(frozen=True)
class TlsParams:
    ang_rad: float                 # lateral sample pitch per metre of range (spacing at 10 m / 10 m)
    sigma_m: float                 # range noise 1 sigma (datasheet point precision)
    tol_m: float = 0.003
    pose_sigma_m: float = 0.0      # resection error per translation axis of one stop
    pose_sigma_rad: float = 0.0    # resection error per rotation axis
    conservative: float = 1.5      # pitch factor of the SKIP credit
    incidence_max_deg: float = 70.0
    range_min_m: float = 0.5
    blind_half_deg: float = 30.0   # 300 deg vertical FOV -> blind cone, pointing UP when inverted
    scan_s: float = 50.0           # one full dome, scan only (manual p.46)
    overhead_s: float = 8.0        # per-scan overhead
    settle_s: float = 10.0         # hook-hung settle ('hung' base)
    hoist_mps: float = 0.15
    source: dict = field(default_factory=dict)

    @property
    def stop_s(self) -> float:
        return self.settle_s + self.scan_s + self.overhead_s

    def range_max_m(self, cos_inc, factor: float = 1.0):
        """Largest slant range at which the rule above holds for an incidence of cos_inc (array ok); 0 where the
        tolerance is already used up by the noise and pose terms."""
        c = np.maximum(np.asarray(cos_inc, float), 1e-6)
        budget = self.tol_m ** 2 - self.sigma_m ** 2 - self.pose_sigma_m ** 2
        den = 0.25 * (factor * self.ang_rad) ** 2 * (1.0 + 1.0 / c ** 2) + self.pose_sigma_rad ** 2
        return np.sqrt(max(budget, 0.0) / den)

    @property
    def range_gate_m(self) -> float:
        """Reach of a stop: the rank credit at normal incidence (candidates and the capture cone use it)."""
        return float(self.range_max_m(1.0))


def pose_sigma(cfg: dict) -> tuple[float, float]:
    """(sigma_t m per axis, sigma_r rad per axis) of a crane TLS stop: resection on the TLS-surveyed targets
    (P1_tls_targets formula of integration.pose_sigmas) at the anchor distance crane_tls.anchor_dist_m."""
    ct = cfg.get("crane_tls", {})
    s = cfg["pose_scenarios"][ct.get("pose_scenario", "P1_tls_targets")]
    d = float(ct.get("anchor_dist_m", 20.0))
    n, lat = 0.35 + 0.04 * d, 0.50 + 0.06 * d
    return math.sqrt((n ** 2 + 2 * lat ** 2) / 3) / 1000.0, math.radians(s["orientation_deg"])


def params_from_config(cfg: dict, models: dict | None = None) -> TlsParams:
    """RTC360 numbers from sensor_models.json (id crane_tls.sensor_id) plus the crane_tls config block.
    Datasheet: spacing setting (3, 6, 12 mm @ 10 m), noise 0.4 mm, range min 0.5 m, FOV v 300 deg.
    Scan time per setting: crane_tls.scan_s, else the RTC360 manual p.46 value (12 mm 25 s, 6 mm 50 s, 3 mm 100 s; scan
    only, no HDR). The 10 s hung settle and the 8 s overhead are separate terms. The repo's sensor_models.json band
    30-120 s is an estimate and is not enforced."""
    ct = cfg.get("crane_tls", {})
    models = models or json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    sm = next(s for s in models["sensors"] if s["id"] == ct.get("sensor_id", "leica_rtc360"))
    setting = float(ct.get("setting_mm_at_10m", 6.0))
    if setting not in [float(x) for x in sm["spacing_setting_mm_at_10m"]]:
        raise ValueError(f"{sm['id']} has no {setting} mm @ 10 m setting")
    scan = float(ct["scan_s"]) if ct.get("scan_s") is not None else MANUAL_DOME_S[setting]
    ang = setting / 10_000.0
    blind = (360.0 - float(sm["fov_deg"]["v"])) / 2
    n_dome = (4 * math.pi - 2 * math.pi * (1 - math.cos(math.radians(blind)))) / ang ** 2
    settle = ct.get("settle_s")
    if settle is None:
        settle = cfg["crane"]["settle_s"]["hung"]["base"]
    st, sr = pose_sigma(cfg) if ct.get("pose_in_credit", True) else (0.0, 0.0)
    return TlsParams(
        ang_rad=ang, sigma_m=float(sm["noise_sigma_mm"]["datasheet_point_precision"]) / 1000.0,
        tol_m=float(ct.get("tol_mm", 3.0)) / 1000.0, pose_sigma_m=st, pose_sigma_rad=sr,
        conservative=float(ct.get("conservative", 1.5)), incidence_max_deg=float(ct.get("incidence_max_deg", 70.0)),
        range_min_m=float(sm["range_m"]["min"]), blind_half_deg=blind, scan_s=scan,
        overhead_s=float(ct.get("overhead_s", 8.0)), settle_s=float(settle),
        hoist_mps=float(cfg["crane"].get("hoist_speed_mps", 0.15)),
        source={"sensor": sm["id"], "setting_mm_at_10m": setting, "spacing_mm_at_10m": setting,
                "sigma_mm": sm["noise_sigma_mm"]["datasheet_point_precision"], "point_rate_pts_s": sm["point_rate_pts_per_s"],
                "n_dome_points": float(n_dome), "scan_s_from_point_rate": float(n_dome / sm["point_rate_pts_per_s"]),
                "scan_s_used": scan, "scan_s_source": "config" if ct.get("scan_s") is not None else "RTC360 manual p.46"})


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


def credit_sets(cells, normals, eyes, p: TlsParams, voxel=CELL_M, with_skip=False):
    """Per eye, the indices of cells it RANK-credits (see module docstring). with_skip=True also returns the per-eye
    indices that are conservatively supported (pitch x p.conservative): the subset that may skip camera views."""
    rank, skip = [], []
    if not len(cells):
        z = [np.zeros(0, np.int32)] * len(eyes)
        return (z, z) if with_skip else z
    tree = cKDTree(cells)
    occ, lo, shape = _occupancy(cells, voxel)
    reach, cos_inc = p.range_gate_m, math.cos(math.radians(p.incidence_max_deg))
    cos_blind = math.cos(math.radians(p.blind_half_deg))
    for e in eyes:
        ids = np.asarray(tree.query_ball_point(e, reach), int)
        if not len(ids):
            rank.append(np.zeros(0, np.int32))
            skip.append(np.zeros(0, np.int32))
            continue
        rel = cells[ids] - e
        r = np.linalg.norm(rel, axis=1)
        face = np.einsum("ij,ij->i", normals[ids], -rel) / np.maximum(r, 1e-9)      # cos(incidence), NaN = no normal
        with np.errstate(invalid="ignore"):
            base = (r >= p.range_min_m) & (face >= cos_inc) & (rel[:, 2] / np.maximum(r, 1e-9) <= cos_blind)
            ok_rank = base & (r <= p.range_max_m(face, 1.0))
            ok_skip = base & (r <= p.range_max_m(face, p.conservative))
        keep = np.flatnonzero(ok_rank)
        if len(keep):
            vis = _line_of_sight(occ, lo, shape, voxel, e, cells[ids[keep]], normals[ids[keep]])
            keep = keep[vis]
        rk = ids[keep]
        rank.append(rk.astype(np.int32))
        skip.append(rk[ok_skip[keep]].astype(np.int32))
    return (rank, skip) if with_skip else rank


def covered_by(eyes, cells, normals, p: TlsParams, skip=True) -> np.ndarray:
    """Cells that `eyes` (any stops) credit on this cell set: conservative (skip) support by default."""
    m = np.zeros(len(cells), bool)
    if len(eyes) and len(cells):
        rk, sk = credit_sets(cells, normals, np.asarray(eyes, float).reshape(-1, 3), p, with_skip=True)
        for s in (sk if skip else rk):
            m[s] = True
    return m


# ----------------------------------------------------------------------------- greedy
def leg_s(a, b, speed_mps, hoist_mps) -> float:
    """Crane move time: horizontal at `speed`, vertical at the (slower) hoist speed, axes in parallel."""
    d = np.asarray(b, float) - np.asarray(a, float)
    return float(max(math.hypot(d[0], d[1]) / speed_mps, abs(d[2]) / hoist_mps))


def greedy_stops(eyes, sets, n_cells, p: TlsParams, speed_mps, *, min_gain_per_s=0.5, min_gain_cells=8,
                 max_stops=120, start=None, covered0=None):
    """Pick stops by newly covered cells per second (stop time + travel from the previous stop, hoist at its own speed).
    Candidates under min_gain_cells are removed BEFORE ranking (a small near stop must not stop the search while a
    qualifying far one exists). Stops when the best rate falls under min_gain_per_s. Exact re-evaluation in order of the
    stale optimistic bound gain / stop_s."""
    covered = np.zeros(n_cells, bool) if covered0 is None else np.array(covered0, bool)
    g = np.array([len(s) for s in sets], float)
    cur, order, rows = (None if start is None else np.asarray(start, float)), [], []
    t_stop = p.stop_s
    while len(order) < max_stops and len(g):
        best, best_rate = None, 0.0
        for i in np.argsort(-g):
            if g[i] < min_gain_cells or g[i] / t_stop <= best_rate:
                break
            g[i] = float((~covered[sets[i]]).sum())
            if g[i] < min_gain_cells:
                g[i] = 0.0                       # filtered out for good: gains only fall
                continue
            travel = 0.0 if cur is None else leg_s(cur, eyes[i], speed_mps, p.hoist_mps)
            rate = g[i] / (t_stop + travel)
            if rate > best_rate:
                best, best_rate = i, rate
        if best is None or best_rate < min_gain_per_s:
            break
        travel = 0.0 if cur is None else leg_s(cur, eyes[best], speed_mps, p.hoist_mps)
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
    stops: list                      # [{eye, gain_cells, travel_s, stop_s, rate_cells_per_s, cells (rank), skip (support)}]
    covered: np.ndarray              # bool per sensed cell: conservatively supported (may skip camera views)
    cells: np.ndarray                # the sensed cells the plan was made on
    covered_cells: np.ndarray        # (K,3) centres of supported cells (the M+ planner skips these)
    stats: dict = field(default_factory=dict)

    @property
    def eyes(self):
        return np.array([s["eye"] for s in self.stops]).reshape(-1, 3)

    @property
    def remaining(self) -> np.ndarray:
        """Sensed cells left for the M+ crane head and the ground views."""
        return self.cells[~self.covered]


def restrict(plan: TlsPlan, keep) -> TlsPlan:
    """The plan with only stops `keep` (indices): used when routing or a gate dropped the others. Their cells are no
    longer covered, so the camera planner gets them back."""
    keep = sorted(set(int(k) for k in keep))
    stops = [plan.stops[k] for k in keep]
    cov = np.zeros(len(plan.cells), bool)
    for s in stops:
        cov[s["skip"]] = True
    st = {**plan.stats, "n_stops": len(stops), "n_covered": int(cov.sum()), "covered_frac": float(cov.mean()) if len(cov) else 0.0,
          "n_stops_dropped_by_routing": len(plan.stops) - len(stops)}
    return TlsPlan(stops, cov, plan.cells, plan.cells[cov], st)


def stop_pose(eye) -> np.ndarray:
    """4x4 pose of a crane TLS stop: scan axis down, the head hangs under the hook."""
    e = np.asarray(eye, float)
    return look_at(e, e + np.array([0.0, 0.0, -1.0]))


def plan_stops(points, hangar, p: TlsParams, ct: dict, *, head, cable_r, min_clearance, wall_margin, speed_mps,
               viewpoints=None, point_station=None, station_pos=None, occlusion_aware=False,
               eye_ok=None, map_cable_ok=None, start=None, prior_eyes=None) -> TlsPlan:
    """Sensed-data-only plan of crane TLS stops. `ct` is the config block crane_tls. prior_eyes: stops already flown
    (their supported cells on this cell set are not credited again)."""
    cells, normals = sensed_cells(points, viewpoints=viewpoints, point_station=point_station,
                                  station_pos=station_pos, occlusion_aware=occlusion_aware)
    empty = TlsPlan([], np.zeros(len(cells), bool), cells, np.zeros((0, 3)))
    st = {"n_cells": int(len(cells)), "range_gate_m": p.range_gate_m, "stop_s": p.stop_s, "n_candidates": 0,
          "n_stops": 0, "n_covered": 0}
    if len(cells) < 5:
        empty.stats = st
        return empty
    eyes = candidate_eyes(cells, hangar, head=head, cable_r=cable_r, min_clearance=min_clearance,
                          wall_margin=wall_margin, reach_m=p.range_gate_m, grid_m=float(ct.get("grid_m", 3.0)),
                          heights_m=tuple(ct.get("heights_above_local_top_m", (1.5, 3.0, 5.0))),
                          eye_ok=eye_ok, map_cable_ok=map_cable_ok)
    st["n_candidates"] = int(len(eyes))
    rank, skip = credit_sets(cells, normals, eyes, p, with_skip=True)
    covered0 = covered_by(prior_eyes, cells, normals, p, skip=False) if prior_eyes is not None and len(prior_eyes) else None
    order, ranked, rows = greedy_stops(
        eyes, rank, len(cells), p, speed_mps, covered0=covered0,
        min_gain_per_s=float(ct.get("min_gain_per_s", 0.5)), min_gain_cells=int(ct.get("min_gain_cells", 8)),
        max_stops=int(ct.get("max_stops", 120)), start=start)
    cov = np.zeros(len(cells), bool)
    for r, i in zip(rows, order):
        r["cells"], r["skip"] = rank[i], skip[i]
        cov[skip[i]] = True
    st.update(n_stops=len(order), n_covered=int(cov.sum()), covered_frac=float(cov.mean()),
              n_ranked=int(ranked.sum()), n_candidates_with_credit=int(sum(len(s) > 0 for s in rank)),
              time_s=float(sum(r["stop_s"] + r["travel_s"] for r in rows)))
    return TlsPlan(rows, cov, cells, cells[cov], st)


def tls_first(points, hangar, p: TlsParams, ct: dict, sense_fn, *, station_ids=None, station_pos=None, viewpoints=None,
              rounds=1, **plan_kw):
    """TLS first, then re-plan from the TLS data. Round r plans stops on the cells sensed so far (search points plus the
    clouds of earlier rounds), calls `sense_fn(eye) -> world points` for every new stop (the simulator-side capture with
    its pose error, supplied by the caller), appends them as sensed data (station-attributed) and re-plans. At the end
    the cells and normals are rebuilt from all points and every stop is credited on THOSE cells, so the camera planner
    sees what the TLS actually measured. Returns (TlsPlan on the final cells, points, station_ids, station_pos,
    viewpoints, info)."""
    pts = np.asarray(points, float).reshape(-1, 3)
    ids = None if station_ids is None else np.asarray(station_ids)
    pos = None if station_pos is None else np.asarray(station_pos, float).reshape(-1, 3)
    vp = None if viewpoints is None else np.asarray(viewpoints, float).reshape(-1, 3)
    eyes, rows, info = [], [], []
    for r in range(int(rounds)):
        pl = plan_stops(pts, hangar, p, ct, viewpoints=vp, point_station=ids, station_pos=pos,
                        prior_eyes=np.array(eyes) if eyes else None, start=eyes[-1] if eyes else None, **plan_kw)
        info.append({"round": r, "n_cells": pl.stats["n_cells"], "new_stops": len(pl.stops),
                     "n_candidates": pl.stats["n_candidates"]})
        if not pl.stops or len(eyes) + len(pl.stops) > int(ct.get("max_stops", 120)):
            if len(eyes) + len(pl.stops) > int(ct.get("max_stops", 120)):
                pl.stops = pl.stops[: max(0, int(ct.get("max_stops", 120)) - len(eyes))]
            if not pl.stops:
                break
        for s in pl.stops:
            e = np.asarray(s["eye"], float)
            new = np.asarray(sense_fn(e), float).reshape(-1, 3)
            if ids is not None and pos is not None:
                ids = np.concatenate([ids, np.full(len(new), len(pos))])
                pos = np.vstack([pos, e])
            if vp is not None:
                vp = np.vstack([vp, e])
            pts = np.vstack([pts, new])
            eyes.append(e)
            rows.append({k: v for k, v in s.items() if k not in ("cells", "skip")})
        info[-1]["points_after"] = int(len(pts))
    cells, normals = sensed_cells(pts, viewpoints=vp, point_station=ids, station_pos=pos,
                                  occlusion_aware=plan_kw.get("occlusion_aware", False))
    cov = np.zeros(len(cells), bool)
    if eyes and len(cells):
        rank, skip = credit_sets(cells, normals, np.array(eyes), p, with_skip=True)
        for r_, rk, sk in zip(rows, rank, skip):
            r_["cells"], r_["skip"] = rk, sk
            r_["gain_cells"] = int(len(rk))
            cov[sk] = True
    st = {"n_cells": int(len(cells)), "n_stops": len(rows), "n_covered": int(cov.sum()),
          "covered_frac": float(cov.mean()) if len(cov) else 0.0, "range_gate_m": p.range_gate_m, "stop_s": p.stop_s,
          "rounds": info, "n_points": int(len(pts)),
          "time_s": float(sum(r_["stop_s"] + r_["travel_s"] for r_ in rows))}
    return TlsPlan(rows, cov, cells, cells[cov], st), pts, ids, pos, vp, st


def search_time_s(stations, p: TlsParams, speed_mps, ct: dict) -> float:
    """ONE-unit option only (not measured in v2): modelled time of the SEARCH when it runs from the crane-mounted RTC360:
    per station settle + coarse dome (search_dome_s) + dense ROI dome (roi_dome_s, default one fine scan) + overhead,
    plus the travel between stations at crane speed. Hoist not charged separately."""
    st = np.asarray(stations, float).reshape(-1, 3)
    legs = float(np.linalg.norm(np.diff(st, axis=0), axis=1).sum()) if len(st) > 1 else 0.0
    per = p.settle_s + float(ct.get("search_dome_s", 30.0)) + float(ct.get("roi_dome_s", p.scan_s)) + p.overhead_s
    return len(st) * per + legs / speed_mps


# ----------------------------------------------------------------------------- capture (simulator side)
def dome_dirs(ang_rad, blind_half_deg):
    """Unit rays of a full dome at angular step ang_rad (Fibonacci), without the inverted head's blind cone (about +z)."""
    n = int(4 * math.pi / ang_rad ** 2) + 1
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    th = np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(np.maximum(0.0, 1 - z * z))
    d = np.stack([r * np.cos(th), r * np.sin(th), z], 1)
    return d[d[:, 2] <= math.cos(math.radians(blind_half_deg))]


def _cone_dirs(n, axis, half):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - (1 - math.cos(half)) * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
    z = np.asarray(axis, float) / np.linalg.norm(axis)
    x = np.cross(z, [0, 0, 1.0] if abs(z[2]) < 0.99 else [1.0, 0, 0])
    x /= np.linalg.norm(x)
    return d @ np.stack([x, np.cross(z, x), z])


def capture_stop(sim, eye, target_cells, p: TlsParams, rng, max_rays=400_000, cell=CELL_M, range_m=None):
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
    pts = sim.tls_scan(eye, d, rng, p.sigma_m, (p.range_gate_m + 1.0) if range_m is None else range_m)
    return pts, {"n_rays": int(len(d)), "n_rays_full": n_full, "density_scale": n / n_full, "n_points": int(len(pts)),
                 "cone_half_deg": math.degrees(half)}


def sense_dome(sim, eye, p: TlsParams, rng, ang_rad=0.008, range_m=20.0):
    """Thinned full dome for PLANNING data (about 0.1 m pitch at 12 m, finer than the 0.25 m planner cell): world hits of
    `sim.tls_scan` at an angular step much coarser than the scanner's own. The scored cloud is the full-pitch
    capture_stop; this one only gives the planner the cells the dome would measure."""
    return sim.tls_scan(np.asarray(eye, float), dome_dirs(ang_rad, p.blind_half_deg), rng, p.sigma_m, range_m)
