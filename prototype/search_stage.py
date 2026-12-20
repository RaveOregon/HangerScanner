"""Small second search stage (planner side): occupancy grid, coarse crane sweep, frontier candidates.

Truth boundary: inputs are sensed world points, ray origins (estimated poses), the known hangar
bounds and sensor-model numbers passed as arguments. No object mesh, no simulator, no pose truth.
No hardware is chosen here: range, fov, rates and margins are all arguments.

Pieces (docs/design/search_stage_plan.md sections 4-10):
  OccupancyGrid     log-odds voxels, ray updates, occupied points, normals, up-facing flags
  plan_sweep        constant-height lawnmower over the bbox, ceiling/keep-clear/budget handling
  frontier_candidates  unknown-next-to-occupied voxels -> crane eyes (nadir + obliques)
  concat_frontier   the contract for the planner hook: no frontier input returns inputs unchanged

shortcut: rays are sampled at voxel/2 steps (not an exact 3D DDA), so a grazing ray can skip a
corner voxel; upgrade to exact DDA if occupancy leaks show up at voxel <= 0.25 m.
shortcut: frontier line-of-sight treats UNKNOWN voxels as blocked (conservative, first version).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial import cKDTree

from prototype.coverage_planner import _cells, estimate_normals
from prototype.planner import look_at

UNKNOWN, FREE, OCCUPIED = 0, 1, 2


class OccupancyGrid:
    """Dense log-odds voxel grid clipped to the hangar. Voxels outside the grid are never candidates."""

    def __init__(self, lo, hi, voxel=0.5, l_hit=0.85, l_miss=-0.4, l_clamp=3.0, occ_thresh=0.5):
        self.lo = np.asarray(lo, float)
        self.hi = np.asarray(hi, float)
        self.v = float(voxel)
        self.shape = tuple(int(x) for x in np.maximum(np.ceil((self.hi - self.lo) / self.v), 1))
        self.l_hit, self.l_miss, self.l_clamp, self.occ_thresh = l_hit, l_miss, l_clamp, occ_thresh
        self.logodds = np.zeros(self.shape, np.float32)
        self.seen = np.zeros(self.shape, bool)
        self._hits: list = []
        self.n_rays = 0
        self._cnt = None  # scratch per-voxel counts, zeroed after every update

    @classmethod
    def from_bbox(cls, bbox_min, bbox_max, hangar, voxel=0.5, pad_xy=3.0, **kw):
        h_lo, h_hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
        lo = np.maximum(np.asarray(bbox_min, float) - [pad_xy, pad_xy, 0.0], h_lo)
        lo[2] = h_lo[2]
        hi = np.minimum(np.asarray(bbox_max, float) + [pad_xy, pad_xy, 0.0], h_hi)
        hi[2] = h_hi[2]
        return cls(lo, hi, voxel, **kw)

    # ---- indexing
    def index(self, pts):
        ijk = np.floor((np.asarray(pts, float) - self.lo) / self.v).astype(np.int64)
        ok = ((ijk >= 0) & (ijk < np.array(self.shape))).all(-1)
        return ijk, ok

    def centre(self, ijk):
        return self.lo + (np.asarray(ijk, float) + 0.5) * self.v

    # ---- ray update
    def update_rays(self, origins, ends, hit, chunk=4000):
        """Free the voxels along each ray, mark the end voxel occupied when `hit`.
        origins (3,) or (N,3); ends (N,3); hit (N,) bool. A no-hit ray frees to its end."""
        ends = np.asarray(ends, float).reshape(-1, 3)
        n = len(ends)
        org = np.broadcast_to(np.asarray(origins, float).reshape(-1, 3), (n, 3))
        hit = np.broadcast_to(np.asarray(hit, bool), (n,))
        for s in range(0, n, chunk):
            self._update_chunk(org[s:s + chunk], ends[s:s + chunk], hit[s:s + chunk])
        self.n_rays += n

    def _update_chunk(self, org, end, hit, max_samples=16384):
        d = end - org
        r = np.linalg.norm(d, axis=1)
        good = np.isfinite(r) & (r > 1e-9)
        org, end, d, r, hit = org[good], end[good], d[good], r[good], hit[good]
        if not len(r):
            return
        step = self.v * 0.5
        ns = np.maximum(np.ceil(r / step).astype(np.int64), 1)
        u = d / r[:, None]
        order = np.argsort(ns, kind="stable")  # similar lengths share a padded block
        flats = []
        s = 0
        while s < len(order):
            e = s + 1
            while e < len(order) and (e - s + 1) * int(ns[order[e]]) <= max_samples:
                e += 1
            idx = order[s:e]
            s = e
            kmax = int(ns[idx].max())
            t = np.arange(kmax) * step
            # same arithmetic per axis as the reference (org + u*t, then floor((p-lo)/v)): bit-identical voxels
            ii = []
            for ax in range(3):
                p = org[idx, ax][:, None] + u[idx, ax][:, None] * t[None, :]
                ii.append(np.floor((p - self.lo[ax]) / self.v).astype(np.int64))
            sx, sy, sz = self.shape
            # unsigned view: a negative index wraps to a huge value, so one compare tests both bounds
            ok = (ii[0].view(np.uint64) < sx) & (ii[1].view(np.uint64) < sy) & (ii[2].view(np.uint64) < sz)
            ok &= np.where(hit[idx][:, None], t[None, :] < (r[idx] - 0.5 * self.v)[:, None],
                           t[None, :] <= r[idx][:, None])
            flat = np.where(ok, (ii[0] * sy + ii[1]) * sz + ii[2], -1)
            # A ray visits each voxel contiguously (convex cells, straight line), so a sample equal to its
            # predecessor is a repeat: this counts each voxel once per ray without a sort.
            first = flat >= 0
            first[:, 1:] &= flat[:, 1:] != flat[:, :-1]
            flats.append(flat[first])
        self._bump(np.concatenate(flats), self.l_miss)
        hflat, hok = self._flat(end[hit])
        if hok.any():
            self._bump(hflat[hok], self.l_hit)
            self._hits.append(end[hit][hok])
            if sum(len(h) for h in self._hits) > 2_000_000:
                self._compact()
    def _flat(self, pts):
        """Flat voxel index per point and an in-grid mask (same floor rule as `index`)."""
        ijk = np.floor((pts - self.lo) / self.v).astype(np.int64)
        sx, sy, sz = self.shape
        ok = (ijk[:, 0] >= 0) & (ijk[:, 0] < sx) & (ijk[:, 1] >= 0) & (ijk[:, 1] < sy) \
            & (ijk[:, 2] >= 0) & (ijk[:, 2] < sz)
        return (ijk[:, 0] * sy + ijk[:, 1]) * sz + ijk[:, 2], ok

    def _bump(self, flat, delta):
        """logodds[v] = clip(logodds[v] + count(v) * delta) for every touched voxel v, one clip per call."""
        if not len(flat):
            return
        if self._cnt is None:
            self._cnt = np.zeros(self.logodds.size, np.int32)
        np.add.at(self._cnt, flat, 1)
        lf = self.logodds.reshape(-1)
        v = lf.take(flat) + self._cnt.take(flat) * delta
        np.clip(v, -self.l_clamp, self.l_clamp, out=v)
        lf.put(flat, v)
        self.seen.reshape(-1).put(flat, True)
        self._cnt.put(flat, 0)

    def _compact(self):
        if self._hits:
            self._hits = [_cells(np.vstack(self._hits), self.v / 2)]

    def snapshot(self):
        """Copy of everything update_rays changes (for a rollback when the sensing is not kept)."""
        return self.logodds.copy(), self.seen.copy(), [h.copy() for h in self._hits], self.n_rays

    def restore(self, snap):
        self.logodds[:], self.seen[:] = snap[0], snap[1]
        self._hits, self.n_rays = [h.copy() for h in snap[2]], snap[3]

    # ---- state
    def state(self):
        st = np.full(self.shape, UNKNOWN, np.uint8)
        st[self.seen & (self.logodds < self.occ_thresh)] = FREE
        st[self.seen & (self.logodds >= self.occ_thresh)] = OCCUPIED
        return st

    def occupied_centres(self):
        return self.centre(np.argwhere(self.logodds >= self.occ_thresh))

    def hit_points(self):
        """Mean-per-(v/2) cell of hit points that fall in a voxel still occupied."""
        self._compact()
        if not self._hits:
            return np.zeros((0, 3))
        p = self._hits[0]
        ijk, ok = self.index(p)
        occ = np.zeros(len(p), bool)
        occ[ok] = self.logodds[tuple(ijk[ok].T)] >= self.occ_thresh
        return p[occ]

    def counts(self):
        st = self.state()
        return {"occupied": int((st == OCCUPIED).sum()), "free": int((st == FREE).sum()),
                "unknown": int((st == UNKNOWN).sum()), "voxels": int(st.size), "rays": int(self.n_rays)}

    def classify(self, viewpoints, up_angle_max_deg=60.0):
        """Normals of the hit points (signed toward `viewpoints`) and an up-facing flag per point."""
        pts = self.hit_points()
        if len(pts) < 5:
            return pts, np.full((len(pts), 3), np.nan), np.zeros(len(pts), bool)
        nrm = estimate_normals(pts, viewpoints, radius=max(1.0, 2 * self.v))
        up = np.nan_to_num(nrm[:, 2], nan=-1.0) > math.cos(math.radians(up_angle_max_deg))
        return pts, nrm, up

    def n_up_facing(self, viewpoints, up_angle_max_deg=60.0):
        return int(self.classify(viewpoints, up_angle_max_deg)[2].sum())


# ---------------------------------------------------------------- keep-clear

def eye_clear(occ_pts, eyes, min_clearance=0.3, column_radius=0.5):
    """True where an eye is >= min_clearance from every occupied point and has no occupied point
    above it within column_radius horizontally (the crane column rule, on the merged cloud)."""
    eyes = np.asarray(eyes, float).reshape(-1, 3)
    if len(occ_pts) == 0:
        return np.ones(len(eyes), bool)
    ok = cKDTree(occ_pts).query(eyes)[0] >= min_clearance
    txy = cKDTree(occ_pts[:, :2])
    for i in np.flatnonzero(ok):
        ids = txy.query_ball_point(eyes[i, :2], column_radius)
        if ids and (occ_pts[ids, 2] > eyes[i, 2]).any():
            ok[i] = False
    return ok


def sweep_height_needed(occ_pts, xy_a, xy_b, search_clear_m=2.0, horiz_m=3.0, min_clearance=0.3):
    """K1/K3: lowest height a horizontal leg a->b may fly: highest occupied point within horiz_m of
    the segment, plus search_clear_m (and at least min_clearance). -inf when nothing is near."""
    if len(occ_pts) == 0:
        return -math.inf
    a, b = np.asarray(xy_a, float), np.asarray(xy_b, float)
    ab = b - a
    L2 = max(float(ab @ ab), 1e-12)
    q = occ_pts[:, :2]
    tt = np.clip(((q - a) @ ab) / L2, 0, 1)
    dist = np.linalg.norm(q - (a + tt[:, None] * ab), axis=1)
    near = dist <= horiz_m
    if not near.any():
        return -math.inf
    return float(occ_pts[near, 2].max() + max(search_clear_m, min_clearance))


# ---------------------------------------------------------------- sweep

def plan_sweep(bbox_min, bbox_max, hangar, *, fov_deg, range_m, speed_mps, rays_per_frame, frame_hz,
               occ_pts=None, overlap=0.3, clear_above_m=2.0, raise_m=4.0, search_clear_m=2.0,
               ceiling_margin=0.5, wall_margin=0.15, wall_extra=0.5, bbox_pad_frac=0.25,
               z_ref=0.0, ray_budget=None, n_heads=2, home_z=None, hoist_mps=0.15, raise_step_m=1.0):
    """Coarse lawnmower over the bbox at constant height. Returns a dict:
      lines     list of (p0, p1) 3D segments in flying order (boustrophedon along the long axis)
      heads     per-head line index lists; time_s = longest head path / speed + hoist
      height_m, partial, reasons, events (leg_skipped_ceiling, raised), rays_planned, path_len_m ...
    Height H_s = min(ceiling - ceiling_margin, bbox top + raise_m); each leg is raised in raise_step_m
    steps until it clears the known occupied points by search_clear_m; if that needs more than the
    ceiling limit the leg is skipped. partial=True when legs were dropped for ray budget or ceiling."""
    lo_h, hi_h = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    bmin, bmax = np.asarray(bbox_min, float), np.asarray(bbox_max, float)
    pad = (bmax - bmin) * bbox_pad_frac / 2
    pad[2] = 0.0
    bmin, bmax = bmin - pad, bmax + pad
    m = wall_margin + wall_extra
    xy_lo = np.maximum(bmin[:2], lo_h[:2] + m)
    xy_hi = np.minimum(bmax[:2], hi_h[:2] - m)
    ceil_lim = float(hi_h[2] - ceiling_margin)
    h0 = min(ceil_lim, float(bmax[2]) + raise_m)
    occ = np.zeros((0, 3)) if occ_pts is None else np.asarray(occ_pts, float).reshape(-1, 3)
    out = {"lines": [], "heads": [], "height_m": h0, "partial": False, "reasons": [], "events": [],
           "path_len_m": 0.0, "time_s": 0.0, "rays_planned": 0, "n_lines": 0, "ceiling_limit_m": ceil_lim}
    if (xy_hi <= xy_lo).any():
        out["events"].append("no_room_inside_walls")
        out["partial"] = True
        out["reasons"].append("no_room")
        return out
    ext = xy_hi - xy_lo
    ax = int(np.argmax(ext))
    cr = 1 - ax
    half = math.radians(fov_deg[0] / 2)  # swath across lines uses the narrower cone for safety
    half = min(half, math.radians(fov_deg[1] / 2)) if len(fov_deg) > 1 else half
    swath = 2 * max(h0 - z_ref, 0.1) * math.tan(half)
    swath = min(swath, 2 * range_m * math.sin(half)) if range_m else swath
    spacing = max(swath * (1 - overlap), 0.5)
    n_lines = max(int(math.ceil(ext[cr] / spacing)) + 1, 1)
    offs = np.linspace(xy_lo[cr], xy_hi[cr], n_lines)
    legs = []
    for k, c in enumerate(offs):
        a, b = xy_lo[ax], xy_hi[ax]
        if k % 2:
            a, b = b, a
        p0, p1 = np.zeros(2), np.zeros(2)
        p0[ax], p0[cr], p1[ax], p1[cr] = a, c, b, c
        need = sweep_height_needed(occ, p0, p1, search_clear_m)
        h = h0
        while h < need - 1e-9 and h < ceil_lim - 1e-9:
            h = min(h + raise_step_m, ceil_lim)
            out["events"].append(f"raised_leg_{k}")
        if need > ceil_lim + 1e-9 and h >= ceil_lim - 1e-9 and need > h + 1e-9:
            out["events"].append("leg_skipped_ceiling")
            out["partial"] = True
            if "ceiling" not in out["reasons"]:
                out["reasons"].append("ceiling")
            continue
        legs.append((np.array([p0[0], p0[1], h]), np.array([p1[0], p1[1], h])))
    # ray budget: keep whole legs only, never mid-line
    per_m = frame_hz * rays_per_frame / max(speed_mps, 1e-9)
    kept, used = [], 0.0
    for a, b in legs:
        r = float(np.linalg.norm(b - a)) * per_m
        if ray_budget is not None and used + r > ray_budget:
            out["partial"] = True
            if "search_budget" not in out["reasons"]:
                out["reasons"].append("search_budget")
            break
        kept.append((a, b))
        used += r
    out["lines"] = kept
    out["n_lines"] = len(kept)
    nh = max(1, min(n_heads, len(kept))) if kept else 1
    out["heads"] = [list(map(int, c)) for c in np.array_split(np.arange(len(kept)), nh)] if kept else []
    lens = [sum(float(np.linalg.norm(kept[i][1] - kept[i][0])) for i in h) for h in out["heads"]]
    cross = [sum(float(np.linalg.norm(kept[i + 1][0] - kept[i][1])) for i in h[:-1]) for h in out["heads"]]
    path = [a + b for a, b in zip(lens, cross)]
    out["path_len_m"] = float(sum(path))
    hoist = 0.0 if home_z is None or not kept else 2 * max(h0 - home_z, 0.0) / hoist_mps
    out["time_s"] = (max(path) / speed_mps if path else 0.0) + hoist
    out["hoist_s"] = hoist
    out["rays_planned"] = int(used)
    out["swath_m"], out["spacing_m"] = float(swath), float(spacing)
    return out


def sweep_poses(plan, step_m, tilt_deg=0.0):
    """Eyes and aims along the kept lines every step_m: nadir, or tilted fore/aft along the line."""
    eyes, aims = [], []
    for a, b in plan["lines"]:
        L = float(np.linalg.norm(b - a))
        s = np.linspace(0, 1, max(int(L / step_m), 1) + 1)
        e = a + (b - a) * s[:, None]
        dirn = (b - a) / max(L, 1e-9)
        t = math.radians(tilt_deg)
        aim = e + np.array([0, 0, -1.0]) * math.cos(t) + dirn * math.sin(t)
        eyes.append(e)
        aims.append(aim)
    if not eyes:
        return np.zeros((0, 3)), np.zeros((0, 3))
    return np.vstack(eyes), np.vstack(aims)


# ---------------------------------------------------------------- frontier

def frontier_candidates(grid, hangar, *, standoff=1.0, min_clearance=0.3, wall_margin=0.15,
                        oblique_deg=35.0, max_candidates=5000, ceiling_margin=0.0):
    """Crane eyes over UNKNOWN voxels that touch an OCCUPIED voxel and have FREE space above.
    Per frontier voxel: nadir plus four obliques (N/E/S/W). Eye must be inside the hangar, clear of
    occupied points (min_clearance + column rule) and have a FREE line of sight (UNKNOWN blocks).
    Returns dict(eyes, aims, poses, stats). Estimated data only."""
    st = grid.state()
    occ = st == OCCUPIED
    unk = st == UNKNOWN
    pad = np.pad(occ, 1)
    nb_occ = np.zeros(st.shape, bool)
    for ax in range(3):
        for sgn in (-1, 1):
            sl = [slice(1, -1)] * 3
            sl[ax] = slice(1 + sgn, st.shape[ax] + 1 + sgn)
            nb_occ |= pad[tuple(sl)]
    free_up = np.zeros(st.shape, bool)
    free_up[:, :, :-1] = st[:, :, 1:] == FREE
    front = unk & nb_occ & free_up
    idx = np.argwhere(front)
    stats = {"n_frontier_cells": int(len(idx)), "n_frontier_used": 0, "n_frontier_candidates": 0, "n_raw": 0,
             "n_out_of_bounds": 0, "n_not_clear": 0, "n_blocked_los": 0}
    empty = {"eyes": np.zeros((0, 3)), "aims": np.zeros((0, 3)), "poses": np.zeros((0, 4, 4)), "stats": stats}
    if not len(idx):
        return empty
    # rank by unknown neighbours (fuller unknown = more to learn), cap
    upad = np.pad(unk, 1).astype(np.int16)
    score = np.zeros(len(idx), np.int32)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                score += upad[idx[:, 0] + 1 + dx, idx[:, 1] + 1 + dy, idx[:, 2] + 1 + dz]
    order = np.argsort(-score, kind="stable")[:max_candidates]
    idx = idx[order]
    stats["n_frontier_used"] = int(len(idx))
    aim = grid.centre(idx)
    t = math.radians(oblique_deg)
    dirs = [np.array([0.0, 0.0, 1.0])] + [np.array([math.sin(t) * c, math.sin(t) * s, math.cos(t)])
                                           for c, s in ((0, 1), (1, 0), (0, -1), (-1, 0))]
    eyes = np.vstack([aim + d * standoff for d in dirs])
    aims = np.vstack([aim] * len(dirs))
    stats["n_raw"] = len(eyes)
    lo = np.asarray(hangar["bounds_min"], float) + wall_margin
    hi = np.asarray(hangar["bounds_max"], float) - wall_margin
    hi = hi - [0, 0, ceiling_margin]
    inb = ((eyes >= lo) & (eyes <= hi)).all(1)
    stats["n_out_of_bounds"] = int((~inb).sum())
    eyes, aims = eyes[inb], aims[inb]
    clear = eye_clear(grid.occupied_centres(), eyes, min_clearance)
    stats["n_not_clear"] = int((~clear).sum())
    eyes, aims = eyes[clear], aims[clear]
    los = _los_free(grid, st, eyes, aims)
    stats["n_blocked_los"] = int((~los).sum())
    eyes, aims = eyes[los], aims[los]
    stats["n_frontier_candidates"] = len(eyes)
    poses = np.array([look_at(e, a) for e, a in zip(eyes, aims)]) if len(eyes) else np.zeros((0, 4, 4))
    return {"eyes": eyes, "aims": aims, "poses": poses, "stats": stats}


def _los_free(grid, st, eyes, aims):
    """True where every sample from eye to (aim minus one voxel) is FREE; UNKNOWN or OCCUPIED blocks."""
    if not len(eyes):
        return np.zeros(0, bool)
    ok = np.ones(len(eyes), bool)
    step = grid.v * 0.5
    d = aims - eyes
    L = np.linalg.norm(d, axis=1)
    for i in range(len(eyes)):
        n = int((L[i] - grid.v) / step)
        if n <= 0:
            continue
        p = eyes[i] + d[i] / L[i] * (np.arange(n + 1) * step)[:, None]
        ijk, inside = grid.index(p)
        if not inside.all() or (st[tuple(ijk.T)] != FREE).any():
            ok[i] = False
    return ok


def concat_frontier(eyes, aims, frontier=None):
    """Planner-hook contract: with no (or empty) frontier input the original arrays come back
    unchanged (same objects), so existing planning behaviour is identical."""
    if frontier is None or len(frontier["eyes"]) == 0:
        return eyes, aims
    return np.vstack([eyes, frontier["eyes"]]), np.vstack([aims, frontier["aims"]])
