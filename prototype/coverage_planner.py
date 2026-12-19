"""Coverage view planner: greedy next-best-view over SENSED search points.

Truth boundary: the only inputs are the world points the TLS search sensed, the known hangar
bounds, the optional TLS station positions (sensed-side knowledge) and sensor-model numbers.
It never reads object geometry, meshes or `actual_pose`.

Method
  1. Voxel the search points into surface cells (`cell` m) and estimate a normal per cell (PCA).
     A sensed point faces the station that sensed it, so the normal sign is the one facing a
     station (fallback: away from the cloud centroid).
  2. Candidates: (a) eye = cell + normal * standoff looking back along the normal (the crane
     lane/ground ring at the skin), (b) low ground-bot eyes at pose heights (0.4 m ... ) on a ring
     around low cells, looking at the cell. Eyes inside the hangar, >= min_clearance from any
     sensed point, and for the crane a clear column above (no sensed point above it).
  3. A cell is covered by a view when it is inside range, inside the (overlap-shrunk) FOV and its
     normal is within the incidence limit. Lazy greedy picks the view covering most new cells.
  4. Views are split to units (z <= ground_z max: ground bots, else cranes), sliced along x so
     units stay apart, and ordered by nearest neighbour per unit.

shortcut: coverage is judged on sparse sensed cells, so surface between cells and every surface
the TLS never saw (tops facing up from a 1 m station) are not planned; they stay as gaps.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from prototype.planner import ViewPose, look_at

GROUND_POSE_HEIGHTS = (0.4, 1.0, 2.0)  # config ground.pose_heights_m
RING_AZIMUTHS = 8


@dataclass
class CoveragePlan:
    views: list
    stats: dict = field(default_factory=dict)
    uncovered: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    diag: dict = field(default_factory=dict)  # only filled when diagnose=True


def _cells(points: np.ndarray, cell: float) -> np.ndarray:
    key = np.floor(points / cell).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    n = inv.max() + 1
    cnt = np.bincount(inv, minlength=n)
    return np.stack([np.bincount(inv, points[:, k], n) / cnt for k in range(3)], axis=1)


def station_visibility(cells: np.ndarray, viewpoints, voxel: float = 0.25, skip_m: float = 0.1, dilate: int = 0,
                       plane_normals=None, plane_tol_m: float = 0.3):
    """(N, S) bool: station s has a line of sight to cell n through the SENSED cells (no mesh). Each ray is marched from
    the cell towards the station; it is blocked when a sample farther than `skip_m` from the cell falls in a voxel that
    holds a sensed cell. With `plane_normals` (unsigned per-cell normals) samples still within `plane_tol_m` of the
    cell's own tangent plane never block: a grazing ray along the cell's own face is not an occluder, while the far face
    of a thin part (a 0.4 m pole) is. Without them a fixed `skip_m` has to exceed the face's voxel thickness, and thin
    parts then look transparent. `dilate` grows occupied voxels (0 by default). Rays are clipped to the cells'
    bounding box (nothing outside it can block)."""
    c = np.asarray(cells, float)
    vp = np.asarray(viewpoints, float).reshape(-1, 3)
    out = np.zeros((len(c), len(vp)), bool)
    if not len(c) or not len(vp):
        return out
    pad = (dilate + 1) * voxel
    lo = c.min(0) - pad
    shape = np.floor((c.max(0) + pad - lo) / voxel).astype(int) + 1
    occ = np.zeros(shape, bool)
    ijk = np.floor((c - lo) / voxel).astype(int)
    for dx in range(-dilate, dilate + 1):
        for dy in range(-dilate, dilate + 1):
            for dz in range(-dilate, dilate + 1):
                q = np.clip(ijk + (dx, dy, dz), 0, shape - 1)
                occ[q[:, 0], q[:, 1], q[:, 2]] = True
    hi = lo + shape * voxel
    step = voxel / 2
    for s, v in enumerate(vp):
        d = v - c                                            # cell -> station
        L = np.linalg.norm(d, axis=1)
        u = d / np.maximum(L, 1e-9)[:, None]
        with np.errstate(divide="ignore", invalid="ignore"):  # distance along u until the ray leaves the bbox
            t_exit = np.where(u > 0, (hi - c) / u, np.where(u < 0, (lo - c) / u, np.inf)).min(1)
        t_end = np.minimum(L, t_exit)
        n = int(np.ceil(max(float(t_end.max()) - skip_m, 0.0) / step)) + 1
        blocked = np.zeros(len(c), bool)
        off_rate = None if plane_normals is None else np.abs(np.einsum("ij,ij->i", u, plane_normals))
        for t in skip_m + step * np.arange(n):
            live = (t <= t_end) & ~blocked
            if not live.any():
                break
            p = c[live] + u[live] * t
            q = np.floor((p - lo) / voxel).astype(int)
            inside = (q >= 0).all(1) & (q < shape).all(1)
            hit = np.zeros(len(q), bool)
            hit[inside] = occ[q[inside, 0], q[inside, 1], q[inside, 2]]
            if off_rate is not None:          # distance from the own tangent plane = t * |u . n|
                hit &= off_rate[live] * t > plane_tol_m
            idx = np.flatnonzero(live)
            blocked[idx[hit]] = True
        out[:, s] = ~blocked
    return out


def cell_view_dirs(points, cell, point_station, station_pos):
    """Per cell (same keys/order as `_cells`): summed unit vectors from each point to the station that MEASURED it
    (sensor data: every TLS scan belongs to one station). Zero rows where no point carries a station.
    Column 3 is the number of attributed points (for a confidence)."""
    pts = np.asarray(points, float).reshape(-1, 3)
    ids = np.asarray(point_station)
    st = np.asarray(station_pos, float).reshape(-1, 3)
    key = np.floor(pts / cell).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    n = inv.max() + 1
    good = (ids >= 0) & (ids < len(st))
    d = np.zeros_like(pts)
    d[good] = st[ids[good]] - pts[good]
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    cnt = np.bincount(inv, good.astype(float), n)
    return np.c_[np.stack([np.bincount(inv, d[:, k], n) for k in range(3)], axis=1), cnt]


def estimate_normals(cells: np.ndarray, viewpoints=None, k: int = 12, radius: float = 1.0, occlusion_aware=False,
                     view_dirs=None, view_conf_min: float = 0.15):
    """Unit normals (NaN where fewer than 5 neighbours), signed to face a station.
    view_dirs: per-cell direction towards the stations that measured the cell (`cell_view_dirs`); where present it
    decides the sign (a surface faces the scanner that saw it). This is the reliable rule.
    occlusion_aware (fallback for cells without view_dirs): only stations with a line of sight to the cell through the
    sensed cells vote (`station_visibility`). Without either, a station behind the object can outvote the one that
    sensed the cell, which flips the normal inward when stations sit on both sides of a face."""
    n = len(cells)
    normals = np.full((n, 3), np.nan)
    if n < 5:
        return normals
    kk = min(k, n)
    d, idx = cKDTree(cells).query(cells, k=kk, distance_upper_bound=radius)
    valid = np.isfinite(d)
    idx = np.where(valid, idx, 0)
    nb = cells[idx] * valid[..., None]
    cnt = valid.sum(1)
    mean = nb.sum(1) / np.maximum(cnt, 1)[:, None]
    rel = (cells[idx] - mean[:, None, :]) * valid[..., None]
    cov = np.einsum("nki,nkj->nij", rel, rel) / np.maximum(cnt, 1)[:, None, None]
    ok = cnt >= 5
    _, vec = np.linalg.eigh(cov[ok])
    nrm = vec[:, :, 0]
    if viewpoints is not None and len(viewpoints):
        vp = np.asarray(viewpoints, float).reshape(-1, 3)
        to = vp[None, :, :] - cells[ok][:, None, :]
        to /= np.linalg.norm(to, axis=2, keepdims=True)
        dots = np.einsum("ni,nsi->ns", nrm, to)
        flip = dots.max(1) < -dots.min(1)  # the larger |dot| side faces the station
        if occlusion_aware:
            vis = station_visibility(cells[ok], vp, skip_m=0.5)
            seen = vis.any(1)
            vote = (dots * vis).sum(1)                       # visible stations only
            flip = np.where(seen, vote < 0, flip)
    else:
        flip = np.einsum("ni,ni->n", nrm, cells[ok] - cells.mean(0)) < 0
    if view_dirs is not None:
        vd = np.asarray(view_dirs, float)[ok]
        cnt = vd[:, 3] if vd.shape[1] > 3 else np.linalg.norm(vd, axis=1)
        dot = np.einsum("ni,ni->n", nrm, vd[:, :3])
        has = cnt > 0
        conf = np.abs(dot) / np.maximum(cnt, 1e-9)       # mean |cos| between the normal and the measuring rays
        flip = np.where(has, dot < 0, flip)
        # ambiguous: e.g. the corner of a thin part, whose two faces were measured from opposite sides. Use "away from the
        # local neighbour centroid", right on convex corners (a concave corner is usually measured head-on, not ambiguous)
        off = np.einsum("ni,ni->n", nrm, cells[ok] - mean[ok])
        amb = has & (conf < view_conf_min) & (np.abs(off) > 0.02)
        flip = np.where(amb, off < 0, flip)
    nrm[flip] *= -1
    normals[ok] = nrm
    return normals


def _credit(tree, cells, normals, eyes, poses, fov_tan, rng_m, cos_inc):
    """Per candidate, indices of cells it covers."""
    near = tree.query_ball_point(eyes, rng_m[1])
    out = []
    for e, p, ids in zip(eyes, poses, near):
        if not ids:
            out.append(np.zeros(0, np.int32))
            continue
        ids = np.asarray(ids)
        rel = cells[ids] - e
        r = np.linalg.norm(rel, axis=1)
        ps = rel @ p[:3, :3]
        z = np.maximum(ps[:, 2], 1e-9)
        ok = (r >= rng_m[0]) & (ps[:, 2] > 0) & (np.abs(ps[:, 0]) / z <= fov_tan[0]) \
            & (np.abs(ps[:, 1]) / z <= fov_tan[1])
        nv = normals[ids]
        facing = np.einsum("ij,ij->i", nv, -rel) / np.maximum(r, 1e-9)
        ok &= np.isnan(facing) | (facing >= cos_inc)
        out.append(ids[ok].astype(np.int32))
    return out


def _credit_heads(tree, cells, normals, eyes, poses, fov_tan, rng_m, cos_inc, multi=None, heads=None):
    """_credit, but a candidate flagged in `multi` is a rigid head carrying one sensor per transform in `heads`
    (sensor pose = head pose @ T): it covers the union of those sensors' footprints."""
    if heads is None or multi is None or not np.any(multi):
        return _credit(tree, cells, normals, eyes, poses, fov_tan, rng_m, cos_inc)
    multi = np.asarray(multi, bool)
    out = list(_credit(tree, cells, normals, eyes, poses, fov_tan, rng_m, cos_inc)) if (~multi).any() else \
        [np.zeros(0, np.int32)] * len(eyes)
    mi = np.flatnonzero(multi)
    parts = []
    for T in heads:
        pk = poses[mi] @ np.asarray(T, float)
        parts.append(_credit(tree, cells, normals, pk[:, :3, 3], pk, fov_tan, rng_m, cos_inc))
    for j, i in enumerate(mi):
        out[i] = np.unique(np.concatenate([pt[j] for pt in parts])).astype(np.int32)
    return out


def _lazy_greedy(sets, n_cells, min_gain, max_views, cost_s=None, rate_stop=None, cell_w=None, exempt=None):
    """Lazy greedy set cover. Plain: pick by new-cell count. With `cost_s` (seconds of unit time per candidate: dwell plus
    an assumed travel) it picks by new cells per second; a gain only falls as cells are covered, so the key (gain / cost)
    only falls too and the lazy re-check stays exact. `rate_stop` (per candidate, cells per second, 0 = off): a candidate
    whose rate is below its own unit's stop rate is dropped for good and covers nothing, so each unit stops at its own
    knee. Returns (chosen, covered, info); info["picks"] = (index, gain, rate) in pick order, info["dropped"] = candidates
    cut by the rate stop, in rate order, with the cells they would still have added (shadow pass: never part of the plan).
    cell_w (per cell, default 1): the gain is the weighted sum of new cells (rate and stop use it too); min_gain still
    counts cells. exempt (per cell bool): a candidate that still adds an exempt cell is never cut by the rate stop
    (underside protection)."""
    covered = np.zeros(n_cells, bool)
    w = None if cell_w is None else np.asarray(cell_w, float)
    ex = None if exempt is None else np.asarray(exempt, bool)

    def wg(i):
        new = sets[i][~covered[sets[i]]]
        return len(new), (float(w[new].sum()) if w is not None else float(len(new))), new
    timed = cost_s is not None
    c = np.asarray(cost_s, float) if timed else None
    key = (lambda g, i: g / c[i]) if timed else (lambda g, i: float(g))
    heap = [(-key(float(w[s].sum()) if w is not None else len(s), i), i) for i, s in enumerate(sets) if len(s)]
    heapq.heapify(heap)
    chosen, picks, cut = [], [], []
    while heap and (max_views is None or len(chosen) < max_views):
        neg, i = heapq.heappop(heap)
        n_new, gain, new = wg(i)
        if n_new < min_gain:
            continue
        k = key(gain, i)
        if k < -neg - 1e-12:
            heapq.heappush(heap, (-k, i))
            continue
        if rate_stop is not None and rate_stop[i] > 0 and k < rate_stop[i] and not (ex is not None and ex[new].any()):
            cut.append(i)
            continue
        covered[sets[i]] = True
        chosen.append(i)
        picks.append((i, gain, k))
    dropped = []
    if cut:
        shadow = covered.copy()
        for i in cut:   # what the plan would still have added without the stop, in rate order
            g = int((~shadow[sets[i]]).sum())
            if g >= min_gain:
                shadow[sets[i]] = True
                dropped.append((i, g))
    return chosen, covered, {"picks": picks, "dropped": dropped}


def _gain_time_stats(info, isc, cost, stop, n_curve=60):
    """Per-unit-kind gain curve (sampled to about `n_curve` points) and the tail the rate stop cut."""
    out = {"cost_s": {"crane": float(cost[isc][0]) if isc.any() else None,
                      "ground": float(cost[~isc][0]) if (~isc).any() else None},
           "rate_stop": {"crane": float(stop[isc][0]) if isc.any() else 0.0,
                         "ground": float(stop[~isc][0]) if (~isc).any() else 0.0}}
    for name, m in (("crane", True), ("ground", False)):
        pk = [(g, r) for i, g, r in info["picks"] if bool(isc[i]) == m]
        dr = [g for i, g in info["dropped"] if bool(isc[i]) == m]
        cs = float(out["cost_s"][name] or 0.0)
        cum, curve = 0, []
        step = max(1, len(pk) // n_curve)
        for j, (g, r) in enumerate(pk):
            cum += g
            if j % step == 0 or j == len(pk) - 1:
                curve.append([j + 1, int(g), round(float(r), 4), cum])
        out[name] = {"n_views": len(pk), "cells_gained": int(cum), "unit_time_s": round(len(pk) * cs, 1),
                     "last_rate_cells_per_s": round(float(pk[-1][1]), 4) if pk else None,
                     "curve_view_gain_rate_cum": curve,
                     "dropped_tail": {"n_views": len(dr), "cells": int(sum(dr)), "unit_time_s": round(len(dr) * cs, 1)}}
    return out


def _order(views, n_units, prefix, axis):
    """Slice along `axis` into equal-count slabs, one per unit; nearest-neighbour order in each."""
    if not views:
        return []
    srt = sorted(views, key=lambda v: v.pose[axis, 3])
    out = []
    for u, chunk in enumerate(np.array_split(np.arange(len(srt)), n_units)):
        left = [srt[i] for i in chunk]
        if not left:
            continue
        cur = left.pop(0)
        route = [cur]
        while left:
            pos = np.array([v.pose[:3, 3] for v in left])
            j = int(np.argmin(np.linalg.norm(pos - cur.pose[:3, 3], axis=1)))
            cur = left.pop(j)
            route.append(cur)
        for v in route:
            v.sensor_id = f"{prefix}{u}"
        out += route
    return out


def head_violations(eyes, cells, radius_m, up_m, down_m):
    """Per eye, number of sensed cells inside the head cylinder (safety check used by tests and reports)."""
    eyes = np.atleast_2d(eyes)
    t = cKDTree(cells[:, :2])
    out = np.zeros(len(eyes), int)
    for i, e in enumerate(eyes):
        ids = t.query_ball_point(e[:2], radius_m)
        if ids:
            z = cells[ids, 2]
            out[i] = int(((z > e[2] - down_m) & (z < e[2] + up_m)).sum())
    return out


def _sector_ceiling(ang, z, band, n_sectors=8):
    """Estimated underside height over an enclosed eye: per angular sector, the lowest sensed cell within `band` of that
    sector's highest cell (the overhang's visible edge, not the legs under it); the minimum over sectors."""
    sec = np.floor((ang + math.pi) / (2 * math.pi / n_sectors)).astype(int) % n_sectors
    tops = []
    for s in np.unique(sec):
        zs = z[sec == s]
        tops.append(zs[zs >= zs.max() - band].min())
    return float(min(tops))


def ground_head_check(eyes, cells, radius_m, up_m, down_m, probe_m=2.5, band_m=0.3, walled_frac=0.85):
    """SENSED-cell rule for ground sensor heads (no mesh). The head is a vertical cylinder (radius, up, down) around
    the eye, already inflated by the required clearance. A ground eye fails when
      "cylinder": a sensed cell lies inside the head cylinder (a leg, wall or foot beside the bot), or
      "overhang": sensed cells above the eye surround it (no angular gap >= 180 deg within radius + probe_m), i.e. the
        eye is UNDER structure whose underside the search may not have sensed, and the head top is above the estimated
        underside (`_sector_ceiling`), or
      "walled": sensed cells in the head's height band occupy >= `walled_frac` of the bearings around the eye (36 bins):
        the eye is inside an enclosure a ground bot cannot drive into (e.g. behind a flipped normal). Legs or posts
        cover a few bins only, so the space under a table stays allowed.
    shortcut: an overhang whose sensed edges are farther than radius + probe_m is not detected (wide wings); the truth
    gate stays as the backstop and its rejections are reported.
    Returns (ok mask, reason array: 0 ok, 1 cylinder, 2 overhang, 3 walled)."""
    eyes = np.atleast_2d(np.asarray(eyes, float))
    reason = np.zeros(len(eyes), np.int8)
    if not len(eyes) or not len(cells):
        return reason == 0, reason
    txy = cKDTree(cells[:, :2])
    for i, (e, ids) in enumerate(zip(eyes, txy.query_ball_point(eyes[:, :2], radius_m + probe_m))):
        if not ids:
            continue
        c = cells[ids]
        d = np.hypot(c[:, 0] - e[0], c[:, 1] - e[1])
        z = c[:, 2]
        if ((d <= radius_m) & (z > e[2] - down_m) & (z < e[2] + up_m)).any():
            reason[i] = 1
            continue
        band = (z > e[2] - down_m) & (z < e[2] + up_m)
        if band.sum() >= 3:
            b = np.floor((np.arctan2(c[band, 1] - e[1], c[band, 0] - e[0]) + math.pi) / (2 * math.pi / 36)).astype(int) % 36
            if len(np.unique(b)) >= walled_frac * 36:
                reason[i] = 3
                continue
        hi = z > e[2]
        if hi.sum() < 3:
            continue
        ang = np.arctan2(c[hi, 1] - e[1], c[hi, 0] - e[0])
        a = np.sort(ang)
        if np.max(np.diff(np.r_[a, a[0] + 2 * math.pi])) >= math.pi:
            continue  # structure only on one side: beside the eye, not over it
        if e[2] + up_m > _sector_ceiling(ang, z[hi], band_m):
            reason[i] = 2
    return reason == 0, reason


GROUND_BODY_FAIL_CHASSIS, GROUND_BODY_FAIL_MAST = 4, 5
SPACE_FAIL = 10   # space_ok veto: the eye's head reaches unseen or occupied space of the sensed grid


def ground_body_check(eyes, aims, cells, floor_z, body):
    """Ground unit body below the sensor head, judged on SENSED cells only. body = dict(lo, hi, mast_radius_m,
    clearance_m): `lo`/`hi` = chassis+wheels box in the robot frame (x forward along the view's horizontal
    boresight, z up from the floor, sensor above the body origin), `mast_radius_m` = vertical mast from the floor to
    the eye. Both are inflated by `clearance_m`. Returns per eye 0 ok, 4 chassis/wheels box holds a sensed cell,
    5 mast column holds one.
    shortcut: the lowest ~0.25 m of an object is subtracted with the floor by the TLS search, so a part lower than
    that (a kerb, a tow bar) is not sensed and not checked; cells are 0.25 m centres, `clearance_m` should cover cell/2."""
    eyes, aims, cells = (np.asarray(x, float).reshape(-1, 3) for x in (eyes, aims, cells))
    out = np.zeros(len(eyes), np.int8)
    if not len(eyes) or not len(cells):
        return out
    c = float(body["clearance_m"])
    blo, bhi = np.asarray(body["lo"], float) - c, np.asarray(body["hi"], float) + c
    rm = float(body["mast_radius_m"]) + c
    reach = max(float(np.hypot(max(abs(blo[0]), abs(bhi[0])), max(abs(blo[1]), abs(bhi[1])))), rm)
    txy = cKDTree(cells[:, :2])
    near = txy.query_ball_point(eyes[:, :2], reach)
    for i, ids in enumerate(near):
        if not ids:
            continue
        q = cells[ids]
        f = aims[i, :2] - eyes[i, :2]
        yaw = math.atan2(f[1], f[0]) if np.hypot(*f) > 1e-6 else 0.0
        co, si = math.cos(yaw), math.sin(yaw)
        d = q[:, :2] - eyes[i, :2]
        x, y, z = co * d[:, 0] + si * d[:, 1], -si * d[:, 0] + co * d[:, 1], q[:, 2] - floor_z
        if ((x >= blo[0]) & (x <= bhi[0]) & (y >= blo[1]) & (y <= bhi[1]) & (z <= bhi[2])).any():
            out[i] = GROUND_BODY_FAIL_CHASSIS
        elif ((np.hypot(d[:, 0], d[:, 1]) < rm) & (z <= eyes[i, 2] - floor_z)).any():
            out[i] = GROUND_BODY_FAIL_MAST
    return out


def alternative_dirs(normals, angles_deg=(25.0, 45.0), n_around=4):
    """Directions tilted from each normal by every angle in `angles_deg`, at `n_around` bearings about it (the first
    bearing turns in the horizontal plane, the next tilts up/down). Returns (len(angles)*n_around, N, 3), mildest
    angle first."""
    n = np.asarray(normals, float).reshape(-1, 3)
    u = np.cross(np.array([0.0, 0.0, 1.0]), n)
    bad = np.linalg.norm(u, axis=1) < 1e-6
    u[bad] = [1.0, 0.0, 0.0]
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(n, u)
    out = []
    for a in angles_deg:
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        for b in np.linspace(0, 2 * math.pi, n_around, endpoint=False):
            d = ca * n + sa * (math.cos(b) * u + math.sin(b) * v)
            out.append(d / np.linalg.norm(d, axis=1, keepdims=True))
    return np.stack(out) if out else np.zeros((0, len(n), 3))


def plan_coverage_views(points, hangar, *, fov_deg, range_m, overlap=0.3, standoff=1.0,
                        incidence_max_deg=60.0, viewpoints=None,
                        ground_z=(0.4, 2.0), pose_heights=GROUND_POSE_HEIGHTS, n_crane=2, n_ground=4,
                        cell=0.25, min_clearance=0.3, wall_margin=0.15, min_gain=1,
                        max_views=None, crane_column_rule=True, diagnose=False, crane_rule="head_clearance",
                        head_radius_m=0.5, head_up_m=0.6, head_down_m=0.3, head_raise_max_m=0.6,
                        frontier=None, ring_azimuths=RING_AZIMUTHS, standoffs=None, ground_head=None,
                        overhang_probe_m=2.5, overhang_band_m=0.3, occlusion_aware_normals=False,
                        point_station=None, station_pos=None, ground_body=None, crane_cable=None,
                        alt_angles_deg=(), targets=None, space_ok=None, crane_head=None, gain_time=None) -> CoveragePlan:
    """Crane eye rule (`crane_rule`; sensed cells only, never object geometry):
      "head_clearance": the sensor head is a vertical cylinder of radius `head_radius_m` spanning
        [eye_z - head_down_m, eye_z + head_up_m] around the eye. A crane eye with a sensed cell inside is raised
        above the highest such cell (+ head_down_m) when every offender is below the eye and the lift is at most
        `head_raise_max_m`; otherwise it is rejected. A raised eye keeps its aim point and is re-checked.
        shortcut: nothing models the mast/cable from the hangar roof to the head; a head under an object is
        accepted if the cylinder is clear. Upgrade when the crane kinematics are specified.
      "legacy": reject a crane eye if any sensed cell within 0.5 m xy sits above it (over-broad on a fuselage).
    frontier: optional dict(eyes, aims) of extra candidate eyes from the second search (estimated data); they
    pass the same bounds, clearance and crane-rule checks as every other candidate.
    standoffs: candidate stand-off distances (default (standoff,)). Extra values give every cell alternative eyes
    farther out, so a view that fails a head rule is replaced by a safe one instead of leaving its cells uncovered.
    Values beyond range_m[1] are ignored.
    ground_head: optional dict(radius_m, up_m, down_m), the ground sensor head already inflated by its clearance;
    space_ok(eyes) -> bool (optional, sensed data): every candidate eye, after any crane raise and including tilted
    alternatives, must pass it (e.g. its head touches no unseen or occupied voxel of the search grid).
    ground candidates must pass `ground_head_check` (sensed cells only). None keeps the old point-clearance rule only.
    ground_body: optional dict(lo, hi, mast_radius_m, clearance_m, floor_z, wall_inset_m): the ground chassis+wheels box and
    mast (`ground_body_check`); ground candidates must keep them clear of sensed cells and the chassis inside the walls.
    crane_cable: optional dict(radius_m), already inflated: no sensed cell may sit above a crane eye within that xy radius
    (the cable column from the head to the roof).
    alt_angles_deg: when every stand-off of a cell's normal view fails a rule, also try directions tilted by these angles
    (`alternative_dirs`) at every stand-off; the mildest feasible tilt, then the nearest stand-off, replaces the view.
    crane_head: optional list of 4x4 sensor-in-head transforms (+z boresight). A crane candidate is then a rigid head
    and is credited with the union of its sensors' footprints (sensor pose = head pose @ T), as the capture does.
    None: one footprint per crane pose (old behaviour).
    gain_time: None = pick by new-cell count (old behaviour). Else dict(cost_s={"crane": s, "ground": s}, rate_stop={"crane":
    cells/s, "ground": cells/s}): pick by new cells per second of unit time (dwell + assumed travel), and drop a candidate
    whose rate is under its unit's stop rate (0/missing = no stop). down_weight (default 1): a down-facing cell (normal z
    < -0.5) counts this much in gain and rate. protect_down: a candidate that still adds a down-facing cell is never cut. rate_stop_frac = the same as a fraction of that unit's best
    first-pick rate (scale-free, for small and large objects alike). The per-view gain curve and the dropped tail go to
    stats["gain_time"]. Decided on sensed cells only, before the plan is frozen.
    targets: optional dict(points (M,3), normals (M,3), eye_ok=None): hypothesis surface the search could NOT see (e.g.
    second-search frontier: unknown voxels next to occupied ones with free space on one face, normal = that face).
    Each target gets a normal-view eye per stand-off and, unless it faces up, ground-ring eyes at the pose heights;
    eye_ok(eyes) -> bool may veto those eyes (e.g. not in known-free space). They earn credit in view selection
    (so a view of an unseen top or frontier can win) but are never used by the safety rules and are not in covered_frac,
    which stays over sensed cells; stats report n_targets / n_targets_covered.
    point_station / station_pos: per search point, the index of the TLS station whose scan measured it, and the station
    positions (sensor data). When given (same length as `points`) normals face the measuring station; otherwise
    occlusion_aware_normals=True uses line-of-sight voting (`station_visibility`), else the old largest-dot rule.
    crane_column_rule=False drops the crane rule altogether (diagnostic only); diagnose=True is diagnostic.
    diagnose=True also credits every in-bounds candidate once and reports, per sensed cell, whether it is
    coverable under the baseline rules, without the crane column rule, without the clearance rule, or neither
    (plan.diag["reason"], plan.stats["diagnosis"])."""
    pts = np.asarray(points, float).reshape(-1, 3)
    pts = pts[np.isfinite(pts).all(1)]
    if len(pts) == 0:
        return CoveragePlan([], {"n_cells": 0, "n_candidates": 0, "n_views": 0, "covered_frac": 0.0})
    lo = np.asarray(hangar["bounds_min"], float)
    hi = np.asarray(hangar["bounds_max"], float)
    vdirs = None
    if point_station is not None and station_pos is not None and len(point_station) == len(np.asarray(points).reshape(-1, 3)):
        fin = np.isfinite(np.asarray(points, float).reshape(-1, 3)).all(1)
        vdirs = cell_view_dirs(pts, cell, np.asarray(point_station)[fin], station_pos)
    cells = _cells(pts, cell)
    normals = estimate_normals(cells, viewpoints, occlusion_aware=occlusion_aware_normals, view_dirs=vdirs)
    tree = cKDTree(cells)
    n_tg = 0
    cr_cells, cr_normals, cr_tree = cells, normals, tree   # what the greedy credits: sensed cells + hypothesis targets
    if targets is not None and len(np.asarray(targets.get("points", ())).reshape(-1, 3)):
        tp = np.asarray(targets["points"], float).reshape(-1, 3)
        tn = np.asarray(targets["normals"], float).reshape(-1, 3)
        far = cKDTree(cells).query(tp)[0] > cell * 0.5          # a target that is already a sensed cell adds nothing
        tp, tn = tp[far], tn[far]
        n_tg = len(tp)
        if n_tg:
            cr_cells, cr_normals = np.vstack([cells, tp]), np.vstack([normals, tn])
            cr_tree = cKDTree(cr_cells)
    g_lo, g_hi = ground_z

    # ---- candidate eyes (a) along the normal, (b) low ground ring. Each (cell, direction) is one GROUP with one eye per
    # stand-off; after the safety checks a group keeps only its nearest feasible eye, so a farther stand-off is used
    # only to REPLACE a view that failed a rule, never to thin out views that were already safe.
    sos = sorted(s for s in (standoffs or (standoff,)) if range_m[0] <= s <= range_m[1]) or [standoff]
    eyes, aims, sof, grp = [], [], [], []
    nv = ~np.isnan(normals[:, 0])
    nc = len(cells)
    cidx = np.arange(nc)
    az = np.linspace(0, 2 * math.pi, int(ring_azimuths), endpoint=False)  # ground view yaw count (config)
    zgs = [h for h in pose_heights if g_lo - 1e-9 <= h <= g_hi + 1e-9]
    for so in sos:
        eyes.append(cells[nv] + normals[nv] * so)
        aims.append(cells[nv])
        sof.append(np.full(int(nv.sum()), so))
        grp.append(cidx[nv])
        for hi_, zg in enumerate(zgs):
            dz = cells[:, 2] - zg
            m = (np.abs(dz) < so) & (cells[:, 2] <= g_hi + range_m[1])
            h = np.sqrt(so ** 2 - dz[m] ** 2)
            c = cells[m]
            for ai, a in enumerate(az):
                e = np.stack([c[:, 0] + h * math.cos(a), c[:, 1] + h * math.sin(a), np.full(len(c), zg)], 1)
                eyes.append(e)
                aims.append(c)
                sof.append(np.full(len(c), so))
                grp.append(nc * (1 + hi_ * len(az) + ai) + cidx[m])
    n_frontier = 0
    if frontier is not None and len(frontier.get("eyes", ())):
        n_frontier = len(frontier["eyes"])
        eyes.append(np.asarray(frontier["eyes"], float).reshape(-1, 3))
        aims.append(np.asarray(frontier["aims"], float).reshape(-1, 3))
        sof.append(np.linalg.norm(eyes[-1] - aims[-1], axis=1))
        grp.append(nc * (1 + len(zgs) * len(az)) + np.arange(n_frontier))
    n_tg_eyes_rejected = 0
    if n_tg:   # hypothesis targets: a normal-view group per target, plus ground-ring groups for undersides and sides
        tbase = nc * (1 + len(zgs) * len(az)) + n_frontier
        tc, tnv, tix = cr_cells[nc:], cr_normals[nc:], np.arange(n_tg)
        t_eye_ok = targets.get("eye_ok") if isinstance(targets, dict) else None
        te, ta, ts, tg = [], [], [], []
        for so in sos:
            te.append(tc + tnv * so); ta.append(tc); ts.append(np.full(n_tg, so)); tg.append(tbase + tix)
            low = tnv[:, 2] <= 0.5                         # not a top: ground eyes at pose heights may see it
            for hi_, zg in enumerate(zgs):
                dz = tc[:, 2] - zg
                m = low & (np.abs(dz) < so)
                h = np.sqrt(so ** 2 - dz[m] ** 2)
                for ai, a in enumerate(az):
                    te.append(np.stack([tc[m, 0] + h * math.cos(a), tc[m, 1] + h * math.sin(a), np.full(int(m.sum()), zg)], 1))
                    ta.append(tc[m]); ts.append(np.full(int(m.sum()), so))
                    tg.append(tbase + n_tg * (1 + hi_ * len(az) + ai) + tix[m])
        te, ta, ts, tg = np.vstack(te), np.vstack(ta), np.concatenate(ts), np.concatenate(tg)
        if t_eye_ok is not None and len(te):   # e.g. eye must be in known-free space of the search grid
            k_ = np.asarray(t_eye_ok(te), bool)
            n_tg_eyes_rejected = int((~k_).sum())
            te, ta, ts, tg = te[k_], ta[k_], ts[k_], tg[k_]
        eyes.append(te); aims.append(ta); sof.append(ts); grp.append(tg)
    eyes, aims, sof, grp = np.vstack(eyes), np.vstack(aims), np.concatenate(sof), np.concatenate(grp)
    n_raw = len(eyes)

    # ---- feasibility (sensed cells only): inside the hangar, ground head + body + mast clear, crane head + cable clear,
    # point clearance. Crane eyes may be raised in place (head rule).
    floor_z = float(ground_body.get("floor_z", lo[2])) if ground_body is not None else float(lo[2])
    txy = cKDTree(cells[:, :2])
    n_raised, n_cable, n_space = 0, 0, 0

    def _feasible(eyes, aims):
        """-> (eyes, reason, col, clear). reason: 0 ok so far, 1-3 ground head, 4 chassis, 5 mast, 9 out of bounds.
        col: crane head/cable rule; clear: point clearance."""
        nonlocal n_raised, n_cable, n_space
        eyes = eyes.copy()
        reason = np.zeros(len(eyes), np.int8)
        inb = (eyes >= lo + wall_margin).all(1) & (eyes <= hi - wall_margin).all(1) & (eyes[:, 2] >= g_lo)
        is_g = eyes[:, 2] <= g_hi + 1e-9
        if ground_body is not None:  # the chassis, not only the eye, stays inside the walls
            ins = wall_margin + float(ground_body.get("wall_inset_m", 0.0))
            inb &= ~is_g | ((eyes[:, :2] >= lo[:2] + ins).all(1) & (eyes[:, :2] <= hi[:2] - ins).all(1))
        reason[~inb] = 9
        gi = np.flatnonzero(inb & is_g)
        if ground_head is not None and len(gi):
            _, reason[gi] = ground_head_check(eyes[gi], cells, ground_head["radius_m"], ground_head["up_m"],
                                              ground_head["down_m"], overhang_probe_m, overhang_band_m)
        gi = np.flatnonzero(inb & is_g & (reason == 0))
        if ground_body is not None and len(gi):
            reason[gi] = ground_body_check(eyes[gi], aims[gi], cells, floor_z, ground_body)
        col = np.ones(len(eyes), bool)
        if crane_column_rule or diagnose:
            for i in np.flatnonzero(inb & ~is_g):
                if crane_rule == "legacy":  # no sensed point above the eye
                    ids = txy.query_ball_point(eyes[i, :2], 0.5)
                    col[i] = not (ids and (cells[ids, 2] > eyes[i, 2]).any())
                    continue
                z0 = eyes[i, 2]
                for _ in range(4):  # raise at most a few times; each raise re-checks the new cylinder
                    ids = txy.query_ball_point(eyes[i, :2], head_radius_m)
                    z = cells[ids, 2] if ids else np.zeros(0)
                    hit = (z > eyes[i, 2] - head_down_m) & (z < eyes[i, 2] + head_up_m)
                    if not hit.any():
                        break
                    if (z[hit] >= eyes[i, 2]).any():  # offender at or above the eye: cannot lift through it
                        col[i] = False
                        break
                    eyes[i, 2] = z[hit].max() + head_down_m + 1e-3
                    if eyes[i, 2] - z0 > head_raise_max_m or eyes[i, 2] > hi[2] - wall_margin:
                        col[i] = False
                        break
                else:
                    col[i] = False
                if col[i] and crane_cable is not None:  # cable column from the head up to the roof
                    ids = txy.query_ball_point(eyes[i, :2], float(crane_cable["radius_m"]))
                    if ids and (cells[ids, 2] > eyes[i, 2]).any():
                        col[i] = False
                        n_cable += 1
                        continue
                n_raised += int(col[i] and eyes[i, 2] > z0)
        clear = tree.query(eyes)[0] >= min_clearance
        if space_ok is not None:
            chk = np.flatnonzero((reason == 0) & (col | is_g))
            if len(chk):
                bad = chk[~np.asarray(space_ok(eyes[chk]), bool)]
                reason[bad] = SPACE_FAIL
                n_space += int(len(bad))
        return eyes, reason, col, clear

    prf = np.zeros(len(eyes), np.int16)  # 0 = nominal direction; k > 0 = k-th tilted alternative
    eyes, reason, col, clear = _feasible(eyes, aims)
    n_inb = int((reason != 9).sum())
    g_reason = reason.copy()
    keep = reason == 0
    eyes, aims, sof, grp, prf, col, clear = eyes[keep], aims[keep], sof[keep], grp[keep], prf[keep], col[keep], clear[keep]
    col_used = col if crane_column_rule else np.ones(len(eyes), bool)
    n_alt_tried = 0
    if len(alt_angles_deg) and nv.any():  # second pass: tilted directions for normal-view cells with no feasible eye
        okg = np.zeros(nc, bool)
        good = clear & col_used & (grp < nc)
        okg[grp[good]] = True
        need = np.flatnonzero(nv & ~okg)
        if len(need):
            dirs = alternative_dirs(normals[need], alt_angles_deg)
            e2, a2, s2, g2, p2 = [], [], [], [], []
            for k, d in enumerate(dirs):
                for so in sos:
                    e2.append(cells[need] + d * so)
                    a2.append(cells[need])
                    s2.append(np.full(len(need), so))
                    g2.append(need)
                    p2.append(np.full(len(need), k + 1, np.int16))
            e2, a2, s2, g2, p2 = np.vstack(e2), np.vstack(a2), np.concatenate(s2), np.concatenate(g2), np.concatenate(p2)
            n_alt_tried = len(e2)
            e2, r2, c2, cl2 = _feasible(e2, a2)
            g_reason = np.concatenate([g_reason, r2])
            k2 = r2 == 0
            eyes, aims = np.vstack([eyes, e2[k2]]), np.vstack([aims, a2[k2]])
            sof, grp, prf = np.concatenate([sof, s2[k2]]), np.concatenate([grp, g2[k2]]), np.concatenate([prf, p2[k2]])
            col, clear = np.concatenate([col, c2[k2]]), np.concatenate([clear, cl2[k2]])
            col_used = col if crane_column_rule else np.ones(len(eyes), bool)
    is_crane = eyes[:, 2] > g_hi + 1e-9
    ov = 1 - overlap
    fov_tan = (math.tan(math.radians(fov_deg[0] / 2)) * ov, math.tan(math.radians(fov_deg[1] / 2)) * ov)
    cos_inc = math.cos(math.radians(incidence_max_deg))
    poses_all = np.array([look_at(e, a) for e, a in zip(eyes, aims)]) if len(eyes) else np.zeros((0, 4, 4))
    sel = np.flatnonzero(clear & col_used)
    if (len(sos) > 1 or n_alt_tried) and len(sel):  # one eye per group: mildest tilt first, then the nearest stand-off
        o = sel[np.lexsort((sof[sel], prf[sel], grp[sel]))]
        _, first = np.unique(grp[o], return_index=True)
        sel = np.sort(o[first])
    if diagnose:  # credit every in-bounds candidate once; each variant is a union over a mask
        all_sets = _credit_heads(cr_tree, cr_cells, cr_normals, eyes, poses_all, fov_tan, range_m, cos_inc, is_crane, crane_head)
        sets = [all_sets[i] for i in sel]
    else:
        sets = _credit_heads(cr_tree, cr_cells, cr_normals, eyes[sel], poses_all[sel], fov_tan, range_m, cos_inc,
                             is_crane[sel], crane_head)
    n_feas = len(sel)
    eyes, poses, sof, grp_sel, prf_sel = eyes[sel], poses_all[sel], sof[sel], grp[sel], prf[sel]
    gt = None
    if gain_time:
        cs, rs = gain_time["cost_s"], gain_time.get("rate_stop") or {}
        isc = is_crane[sel]
        cost = np.where(isc, float(cs["crane"]), float(cs["ground"]))
        stop = np.where(isc, float(rs.get("crane") or 0.0), float(rs.get("ground") or 0.0))
        fr = gain_time.get("rate_stop_frac") or {}   # scale-free stop: a fraction of the unit's own best first-pick rate
        for name, m in (("crane", isc), ("ground", ~isc)):
            if float(fr.get(name) or 0.0) > 0 and m.any():
                best = max((len(sets[j]) / cost[j] for j in np.flatnonzero(m)), default=0.0)
                stop[m] = np.maximum(stop[m], float(fr[name]) * best)
        down = cr_normals[:, 2] < -0.5                # down-facing cells (sensed or hypothesis targets)
        uw = float(gain_time.get("down_weight", 1.0))
        cw = np.where(down, uw, 1.0) if uw != 1.0 else None
        chosen, covered_all, ginfo = _lazy_greedy(sets, len(cr_cells), min_gain, max_views, cost,
                                                  stop if stop.any() else None, cw,
                                                  down if gain_time.get("protect_down", False) else None)
        gt = _gain_time_stats(ginfo, isc, cost, stop)
    else:
        chosen, covered_all, _ = _lazy_greedy(sets, len(cr_cells), min_gain, max_views)
    covered = covered_all[:nc]
    n_tg_cov = int(covered_all[nc:].sum())
    views_on_targets = int(sum(bool((np.asarray(sets[i]) >= nc).any()) for i in chosen))
    diag = {}
    if diagnose:
        def union(mask):
            u = np.zeros(len(cr_cells), bool)
            for i in np.flatnonzero(mask):
                u[all_sets[i]] = True
            return u[:nc]
        c_base, c_nocol = union(clear & col_used), union(clear)
        c_noclr, c_none = union(col_used), union(np.ones(len(clear), bool))
        reason = np.full(len(cells), 5, np.int8)  # 5 = lost even with both rules off
        reason[~nv & ~c_none] = 1                 # 1 = sparse: no normal and no candidate sees it
        reason[c_none & ~c_nocol & ~c_noclr] = 4  # 4 = needs both rules dropped
        reason[c_noclr & ~c_base] = 3             # 3 = clearance rule
        reason[c_nocol & ~c_base] = 2             # 2 = crane column rule (wins ties)
        reason[c_base] = 0                        # 0 = coverable
        names = {0: "coverable", 1: "sparse_no_normal", 2: "crane_column_rule", 3: "clearance_rule",
                 4: "both_rules", 5: "no_geometry_even_unruled"}
        diag = {"reason": reason, "cells": cells, "normals": normals, "reason_names": names,
                "coverable": {"baseline": int(c_base.sum()), "no_column_rule": int(c_nocol.sum()),
                              "no_clearance": int(c_noclr.sum()), "no_rules": int(c_none.sum())},
                "n_inbounds_candidates": n_inb, "n_pass_clearance": int(clear.sum()),
                "n_crane_candidates": int(is_crane.sum()), "n_crane_fail_column": int((is_crane & ~col).sum()),
                "n_crane_fail_clearance": int((is_crane & ~clear).sum())}

    views = []
    frontier_base = nc * (1 + len(zgs) * len(az))
    saved = [i for i in chosen if grp_sel[i] < frontier_base and (prf_sel[i] > 0 or sof[i] > sos[0] + 1e-9)]
    for i in chosen:
        is_crane = eyes[i, 2] > g_hi + 1e-9
        views.append(ViewPose("crane" if is_crane else "ground", float(sof[i]), poses[i], "",
                              "side" if abs(poses[i][2, 2]) < 0.7 else ("top" if poses[i][2, 2] < 0 else "underside")))
    routed = _order([v for v in views if v.unit == "crane"], n_crane, "crane", 0) \
        + _order([v for v in views if v.unit == "ground"], n_ground, "ground", 0)
    stats = {"n_points": len(pts), "n_cells": len(cells), "n_cells_no_normal": int((~nv).sum()),
             "n_candidates_raw": n_raw, "n_candidates": n_feas, "n_views": len(routed),
             "n_crane": sum(v.unit == "crane" for v in routed), "n_ground": sum(v.unit == "ground" for v in routed),
             "n_ground_low_0p4": int(sum(v.unit == "ground" and v.pose[2, 3] < 0.4 + 0.05 for v in routed)),
             "covered_cells": int(covered.sum()), "covered_frac": float(covered.mean()),
             "cell_m": cell, "standoff_m": standoff, "fov_deg": list(fov_deg), "range_m": list(range_m),
             "overlap": overlap, "incidence_max_deg": incidence_max_deg,
             "crane_rule": crane_rule if crane_column_rule else "off", "n_frontier_candidates_in": n_frontier, "n_crane_eyes_raised": n_raised,
             "head": {"radius_m": head_radius_m, "up_m": head_up_m, "down_m": head_down_m, "raise_max_m": head_raise_max_m},
             "standoffs_m": sos, "n_views_replaced_farther": int(sum(v.standoff > sos[0] + 1e-9 for v in routed)),
             "n_views_by_standoff": {str(s): int(sum(abs(v.standoff - s) < 1e-9 for v in routed)) for s in sos},
             "ground_head": dict(ground_head) if ground_head is not None else None, "occlusion_aware_normals": bool(occlusion_aware_normals),
             "normal_sign_source": "measuring_station" if vdirs is not None else ("visible_stations" if occlusion_aware_normals else "largest_dot"),
             "n_ground_rejected_cylinder": int((g_reason == 1).sum()), "n_ground_rejected_overhang": int((g_reason == 2).sum()),
             "n_ground_rejected_walled": int((g_reason == 3).sum()),
             "ground_body": dict(ground_body) if ground_body is not None else None,
             "crane_cable": dict(crane_cable) if crane_cable is not None else None,
             "n_ground_rejected_chassis": int((g_reason == GROUND_BODY_FAIL_CHASSIS).sum()),
             "n_ground_rejected_mast": int((g_reason == GROUND_BODY_FAIL_MAST).sum()),
             "n_crane_rejected_cable": n_cable, "alt_angles_deg": list(alt_angles_deg), "n_alt_candidates_tried": n_alt_tried,
             "n_views_saved_by_alternatives": len(saved),
             "n_views_saved_by_tilt": int(sum(prf_sel[i] > 0 for i in saved)),
             "n_views_saved_by_standoff": int(sum(prf_sel[i] == 0 for i in saved)),
             "gain_time": gt,
             "n_targets": n_tg, "n_targets_covered": n_tg_cov, "n_views_seeing_targets": views_on_targets,
             "n_target_eyes_rejected_not_free": n_tg_eyes_rejected, "n_eyes_rejected_unseen_space": n_space,
             "n_targets_by_face": dict(targets.get("n_by_face", {})) if isinstance(targets, dict) and n_tg else {},
             "n_targets_covered_down": int(covered_all[nc:][cr_normals[nc:, 2] < -0.5].sum()) if n_tg else 0}
    if diagnose:
        stats["diagnosis"] = {k: v for k, v in diag.items() if k not in ("reason", "cells", "normals", "reason_names")}
    out = CoveragePlan(routed, stats, cells[~covered], diag)
    out.credit_args = (tree, cells, normals, fov_tan, range_m, cos_inc, crane_head)
    out.target_args = (cr_tree, cr_cells, cr_normals, nc) if n_tg else None
    return out


def targets_covered_of(plan: CoveragePlan, views) -> int:
    """Hypothesis targets that `views` still cover (same rule as the greedy); recompute after routing, gates or
    grounding drop views. 0 when the plan had no targets."""
    ta, ca = getattr(plan, "target_args", None), getattr(plan, "credit_args", None)
    if ta is None or ca is None or not views:
        return 0
    cr_tree, cr_cells, cr_normals, nc = ta
    fov_tan, rng_m, cos_inc = ca[3:6]
    head = ca[6] if len(ca) > 6 else None
    eyes = np.array([v.pose[:3, 3] for v in views])
    poses = np.array([v.pose for v in views])
    cov = np.zeros(len(cr_cells), bool)
    multi = np.array([v.unit == "crane" for v in views])
    for st in _credit_heads(cr_tree, cr_cells, cr_normals, eyes, poses, fov_tan, rng_m, cos_inc, multi, head):
        cov[st] = True
    return int(cov[nc:].sum())


def covered_frac_of(plan: CoveragePlan, views) -> float:
    """Share of the plan's sensed cells that `views` still cover, judged by the same rule as the greedy. Use it after any
    later step drops views (routing, gates) so the reported planner coverage matches what is actually flown."""
    args = getattr(plan, "credit_args", None)
    if args is None:
        return 0.0
    tree, cells, normals, fov_tan, rng_m, cos_inc = args[:6]
    head = args[6] if len(args) > 6 else None
    if not len(cells):
        return 0.0
    if not views:
        return 0.0
    eyes = np.array([v.pose[:3, 3] for v in views])
    poses = np.array([v.pose for v in views])
    cov = np.zeros(len(cells), bool)
    multi = np.array([v.unit == "crane" for v in views])
    for s in _credit_heads(tree, cells, normals, eyes, poses, fov_tan, rng_m, cos_inc, multi, head):
        cov[s] = True
    return float(cov.mean())
