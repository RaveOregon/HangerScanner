"""Rule 17: per-event collision log (simulator / truth side). NOT for planning: planner, registration and cloud code must
never import this module (it reads the object and hangar geometry).

audit_trajectory(path, object_mesh, hangar_bounds, ...) walks each unit's timed trajectory and checks its physical parts
(sensor head, crane cable column, ground chassis, wheels, mast, sensor body; dimensions from physical_clearance.DEFAULT_PARTS)
against the object mesh, the hangar box (walls, ceiling, floor) and the other units. It returns one EVENT per contiguous
contact: sim time (t_start, t_end, t at the worst sample), unit, part, other body ("object", "hangar:<wall>", unit id), the
other part (unit contacts), min clearance (negative = penetration depth), position, and `planned` (wheels on the floor).
write_collision_log() writes collision_log.json next to the PLY.

Inputs: `path` = integration path points (attrs t, pose 4x4 camera->world +z boresight, sensor_id), `polylines` = optional
{unit: routed waypoints}, `speed_mps` = travel speed (motion fills the last L/speed of each interval, the unit waits before).

shortcuts (limits, upgrade when real vehicle data exists):
  * envelopes are the physical_clearance boxes/cylinders, sampled on their surface every `step_m`: a clearance can read up to
    step_m/2 high. Unmodeled parts (arm, tracker, cable sway, bot-to-bot arms) are NOT checked and are listed in the summary.
  * object: watertight mesh = surface distance plus mesh.contains(). A non-watertight mesh (the 787) has no inside test, so
    contact = nearest surface closer than `nonwatertight_clearance_m` (default 5 cm; event detection="nearest_surface";
    clearance is never negative). A part buried deeper than cap_m from any surface is missed.
  * between two stops the sensor orientation is held at the leg's start pose; ground yaw follows the travel direction.
  * unit-unit contact is reported when the sampled surface distance is under contact_tol + pair_step/2 (crossing surfaces
    can slip between samples), so a clearance there can read up to ~2 cm high.
  * crane head vs ground unit is this unit-unit check (crane_head / sensor_body / cable vs ground parts), xy range pair_range_m.
  * pair checks run on a time grid of `dt_pair_s`; a contact shorter than that between grid steps can be missed.
  * hangar: the axis-aligned box (walls, ceiling, floor) is always checked. With `hangar_mesh=` the real mesh is also checked
    (other="hangar:mesh"; wheels on the floor and the crane cable within `cable_anchor_m` (1 m) of the ceiling, where it is anchored, are skipped). Only what is in the STL counts; cost grows with triangles.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage
from scipy.spatial import cKDTree

from prototype import physical_clearance as PC

FILE_NAME = "collision_log.json"
UNMODELED = ["crane_arm", "crane_tracker", "ground_arm", "cable sway", "MotionCam CAD", "ground sensor offset/heading"]


def unit_of(sensor_id: str) -> str:
    return sensor_id.split(".")[0]


# ------------------------------------------------------------------ trajectories
class Trajectory:
    """Dense timed samples of one unit: t, xyz, R (sensor rotation), yaw. State at time t is interpolated / held."""

    def __init__(self, uid, kind, rows):
        self.uid, self.kind = uid, kind
        self.t = np.array([r[0] for r in rows])
        self.xyz = np.array([r[1] for r in rows])
        self.R = [r[2] for r in rows]
        self.yaw = np.array([r[3] for r in rows])

    def at(self, t):
        i = max(int(np.searchsorted(self.t, t, side="right")) - 1, 0)
        p = np.array([np.interp(t, self.t, self.xyz[:, k]) for k in range(3)])
        return p, self.R[i], float(self.yaw[i])


def _sub_polyline(poly, cursor, a, b):
    """Waypoints from a to b along the routed polyline (matched by position from `cursor`), else the straight chord."""
    if poly is None:
        return [a, b], cursor
    ia = next((i for i in range(cursor, len(poly)) if np.linalg.norm(poly[i] - a) < 1e-6), None)
    if ia is None:
        return [a, b], cursor
    ib = next((i for i in range(ia, len(poly)) if np.linalg.norm(poly[i] - b) < 1e-6), None)
    if ib is None or ib == ia:
        return [a, b], cursor
    return [poly[i] for i in range(ia, ib + 1)], ib


def build_trajectories(path, polylines=None, speed_mps=None, ds_m=0.25):
    by = {}
    for q in path:
        by.setdefault(unit_of(q.sensor_id), []).append(q)
    out = {}
    for uid, qs in by.items():
        qs = sorted(qs, key=lambda q: q.t)
        kind = "crane" if uid.startswith("crane") else "ground"
        polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
        poly = polys.get(qs[0].sensor_id)
        if poly is None:
            poly = next((v for k, v in polys.items() if unit_of(k) == uid), None)
        row = lambda t, p, q, yaw: (float(t), np.asarray(p, float), np.asarray(q.pose, float)[:3, :3], yaw)
        q0 = qs[0]
        rows = [row(0.0, q0.pose[:3, 3], q0, PC._yaw_from_pose(q0.pose))] if q0.t > 0 else []
        rows.append(row(q0.t, q0.pose[:3, 3], q0, PC._yaw_from_pose(q0.pose)))
        cursor = 0
        for a, b in zip(qs, qs[1:]):
            pa, pb = np.asarray(a.pose[:3, 3], float), np.asarray(b.pose[:3, 3], float)
            wp, cursor = _sub_polyline(poly, cursor, pa, pb)
            seg = [float(np.linalg.norm(y - x)) for x, y in zip(wp, wp[1:])]
            L = sum(seg)
            dur = max(b.t - a.t, 0.0)
            t_move = min(dur, L / speed_mps) if (speed_mps and L > 0) else dur
            t0 = b.t - t_move
            if L > 1e-9:
                if t0 > a.t + 1e-9:
                    rows.append(row(t0, pa, a, rows[-1][3]))
                cum = np.r_[0.0, np.cumsum(seg)]
                for k, (x, y) in enumerate(zip(wp, wp[1:])):
                    if seg[k] < 1e-9:
                        continue
                    yaw = float(np.arctan2(y[1] - x[1], y[0] - x[0]))
                    n = max(int(np.ceil(seg[k] / ds_m)), 1)
                    for j in range(n + (k == len(wp) - 2)):
                        s = cum[k] + seg[k] * j / n
                        rows.append(row(t0 + t_move * s / L, x + (y - x) * j / n, a, yaw))
            rows.append(row(b.t, pb, b, PC._yaw_from_pose(b.pose)))
        rows.sort(key=lambda r: r[0])
        out[uid] = Trajectory(uid, kind, rows)
    return out


# ------------------------------------------------------------------ envelopes
def unit_parts(tr, t, P, ceiling_z, floor_z, step_m, cable_top_z=None):
    """{part: (points, radius_m)} for one unit at time t, plus the reference position."""
    p, R, yaw = tr.at(t)
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, p
    parts = {}
    if tr.kind == "crane":
        h = P["crane_head"]
        parts["crane_head"] = (PC.cylinder_points(p, h["radius_m"], p[2] - h["down_m"], p[2] + h["up_m"], step_m), 0.0)
        parts["crane_sensor_body"] = (PC.box_points(T, P["crane_sensor_body"]["lo"], P["crane_sensor_body"]["hi"], step_m), 0.0)
        parts["crane_cable"] = (PC.line_points(p, [p[0], p[1], ceiling_z if cable_top_z is None else cable_top_z], step_m), P["crane_cable"]["radius_m"])
    else:
        C = PC._chassis_T(p[:2], yaw, floor_z, P["ground_chassis"]["sensor_offset_xy_m"])
        for name in ("ground_chassis", "ground_wheels"):
            parts[name] = (PC.box_points(C, P[name]["lo"], P[name]["hi"], step_m), 0.0)
        parts["ground_sensor_body"] = (PC.box_points(T, P["ground_sensor_body"]["lo"], P["ground_sensor_body"]["hi"], step_m), 0.0)
        z0 = floor_z + P["ground_chassis"]["hi"][2]  # the mast starts on top of the chassis
        if p[2] > z0:
            parts["ground_mast"] = (PC.line_points([p[0], p[1], z0], p, step_m), P["ground_mast"]["radius_m"])
    return parts, p


class _Events:
    """Groups consecutive contact samples of one (unit, part, other) key into one event."""

    def __init__(self):
        self.open, self.done = {}, []

    def add(self, key, idx, t, clear, pos, extra):
        e = self.open.get(key)
        if e is not None and idx - e["_idx"] <= 1:
            e["t_end"], e["_idx"], e["n_samples"] = t, idx, e["n_samples"] + 1
            if clear < e["min_clearance_m"]:
                e.update(min_clearance_m=clear, t=t, position_xyz=pos, **extra)
            return
        if e is not None:
            self.done.append(e)
        self.open[key] = {"key": key, "t_start": t, "t_end": t, "t": t, "n_samples": 1, "_idx": idx,
                          "min_clearance_m": clear, "position_xyz": pos, **extra}

    def all(self):
        return self.done + list(self.open.values())


def _mesh_check(md, mesh, watertight, pts, cap):
    """(clearance, nearest envelope point). Negative clearance = penetration depth (watertight mesh only)."""
    d0, _ = md.tree.query(pts)
    near = d0 - md.coarse_m <= cap
    if not near.any():
        return cap, None
    sub = pts[near]
    ex = md.exact(sub)
    i = int(ex.argmin())
    clear, pt = float(ex[i]), sub[i]
    if watertight:
        probe = np.vstack([pts[:1], sub])
        inside = mesh.contains(probe)
        if inside.any():
            depth = float(md.exact(probe[inside]).max())
            j = int(np.flatnonzero(inside)[md.exact(probe[inside]).argmax()])
            return -depth, probe[j]
    return min(clear, cap), pt


class HangarNear:
    """Exact prefilter for the hangar-mesh check. A voxel is 'flagged' when some triangle's bounding box, grown by
    `margin`, overlaps it. A point in an unflagged voxel is farther than `margin` from every triangle (proof: a point
    within `margin` of a triangle lies in that triangle's grown box), and an unflagged voxel has no surface in it, so
    all its points are on the same side (inside or outside the solid). Flagged points go to trimesh closest_point, but
    only against the triangles whose grown box touches the points' box (same nearest triangle whenever the distance is
    below `margin`). Contacts need distance < thr + radius <= margin, so the events are the same as with the full mesh."""

    def __init__(self, mesh, margin, voxel=0.25):
        self.mesh, self.margin, self.vs = mesh, float(margin), float(voxel)
        tri = np.asarray(mesh.triangles, float)
        self.tlo, self.thi = tri.min(1) - self.margin, tri.max(1) + self.margin
        self.o = self.tlo.min(0) - self.vs
        self.shape = tuple(int(n) + 2 for n in np.ceil((self.thi.max(0) - self.o) / self.vs))
        self.grid = np.zeros(self.shape, bool)
        i0 = np.floor((self.tlo - self.o) / self.vs).astype(int)
        i1 = np.floor((self.thi - self.o) / self.vs).astype(int)
        for a, b in zip(i0, i1):
            self.grid[a[0]:b[0] + 1, a[1]:b[1] + 1, a[2]:b[2] + 1] = True
        self.label = ndimage.label(~self.grid)[0]  # blocks of face-connected unflagged voxels
        self.side = {}  # block label -> inside the solid?
        self._tri, self._cache, self._block = tri, {}, {}  # triangle corners, voxel / 8-voxel block -> candidate triangle ids

    def _vox(self, pts):
        v = np.floor((pts - self.o) / self.vs).astype(int)
        out = (v < 0).any(1) | (v >= np.array(self.shape)).any(1)
        v = np.clip(v, 0, np.array(self.shape) - 1)
        return v, out

    def flagged(self, pts):
        v, out = self._vox(pts)
        return self.grid[v[:, 0], v[:, 1], v[:, 2]] & ~out

    def _cand(self, key):
        """Triangles whose grown box touches voxel `key` (cached; two levels, an 8-voxel block first, so a miss does
        not scan every triangle). Any point of the voxel nearer than `margin` to a triangle lies in that triangle's
        grown box, so the nearest triangle is in this set."""
        c = self._cache.get(key)
        if c is None:
            bk = tuple(k // 8 for k in key)
            blk = self._block.get(bk)
            if blk is None:
                lo = self.o + np.array(bk) * (8 * self.vs)
                ids = np.flatnonzero(((self.tlo <= lo + 8 * self.vs) & (self.thi >= lo)).all(1))
                blk = self._block[bk] = (ids, self.tlo[ids], self.thi[ids])
            ids, tlo, thi = blk
            lo = self.o + np.array(key) * self.vs
            c = self._cache[key] = ids[((tlo <= lo + self.vs) & (thi >= lo)).all(1)]
        return c

    def exact(self, pts):
        """Exact distances for flagged points (valid wherever the true distance is below margin). One batched
        point-to-triangle pass over the cached per-voxel candidate triangles (no per-call rtree/KD build)."""
        v, _ = self._vox(pts)
        uv, inv = np.unique(v, axis=0, return_inverse=True)
        ucand = [self._cand(tuple(r)) for r in uv]
        cands = [ucand[i] for i in np.ravel(inv)]
        n = np.array([len(c) for c in cands])
        out = np.full(len(pts), np.inf)
        if not n.any():
            return out
        idx = np.repeat(np.arange(len(pts)), n)
        q = pts[idx]
        d = np.linalg.norm(q - trimesh.triangles.closest_point(self._tri[np.concatenate(cands)], q), axis=1)
        starts = np.r_[0, np.cumsum(n)[:-1]]
        ok = n > 0
        out[ok] = np.minimum.reduceat(d, starts[ok])
        return out

    def unflagged_inside(self, pts):
        """True if any unflagged point lies inside the solid. Two unflagged voxels that share a face have no surface
        between them, so a connected block of unflagged voxels is all inside or all outside: one contains() call per
        block (cached), not per voxel."""
        v, out = self._vox(pts)
        v = v[~out]
        if not len(v):
            return False
        lab = self.label[v[:, 0], v[:, 1], v[:, 2]]
        ids, first = np.unique(lab, return_index=True)
        new = [(i, f) for i, f in zip(ids, first) if i > 0 and i not in self.side]
        if new:
            c = self.o + (v[[f for _, f in new]] + 0.5) * self.vs
            self.side.update(zip((i for i, _ in new), (bool(x) for x in self.mesh.contains(c))))
        return any(self.side.get(i, False) for i in ids)


def _hangar_mesh_check(hn, get_md, mesh, watertight, pts, cap):
    """Same result as _mesh_check(md, mesh, watertight, pts, cap) whenever the clearance is below hn.margin
    (otherwise it returns cap or a value >= margin; callers only record contacts)."""
    fl = hn.flagged(pts)
    sub = pts[fl]
    if watertight and hn.unflagged_inside(pts[~fl]):
        return _mesh_check(get_md(), mesh, watertight, pts, cap)  # a point deep inside the solid: take the full path
    if not len(sub):
        return cap, None
    ex = hn.exact(sub)
    i = int(ex.argmin())
    clear, pt = float(ex[i]), sub[i]
    if watertight and mesh.contains(np.vstack([pts[:1], sub])).any():
        return _mesh_check(get_md(), mesh, watertight, pts, cap)  # penetration: depth needs the full computation
    return min(clear, cap), pt


def _hangar_check(pts, lo, hi, floor_z, use_floor=True, use_ceiling=True):
    """(clearance, wall name, point): smallest signed distance of any envelope point to a hangar boundary."""
    cand = [(pts[:, 0] - lo[0], "wall_x_min"), (hi[0] - pts[:, 0], "wall_x_max"),
            (pts[:, 1] - lo[1], "wall_y_min"), (hi[1] - pts[:, 1], "wall_y_max")]
    if use_ceiling:
        cand.append((hi[2] - pts[:, 2], "ceiling"))
    if use_floor:
        cand.append((pts[:, 2] - floor_z, "floor"))
    best = min(((float(d.min()), n, pts[int(d.argmin())]) for d, n in cand), key=lambda x: x[0])
    return best


class RoofHeight:
    """Local roof height z(x, y) of the real hangar mesh, from a grid of rays straight down from above the apex (one hit per
    ray, the first = top of the roof). The roof is arched (apex 31.5 m, about 25 m at the walls), so the cable anchor zone
    is `cable_anchor_m` under the ceiling, lowered by how far THIS roof point lies below the apex (`drop_at`): on a flat roof
    the drop is 0 and the rule is the old one (ceiling - anchor). `drop_at` takes the lowest of the four surrounding nodes
    (conservative: a lower roof skips less of the cable). A cell with no hit falls back to `top`. Same rule as
    integration.Simulator.map_cable_clear."""

    def __init__(self, mesh, top, cell=1.0):
        lo, hi = np.asarray(mesh.bounds[0], float), np.asarray(mesh.bounds[1], float)
        self.x0, self.y0, self.cell, self.top = lo[0], lo[1], float(cell), float(top)
        xs = np.arange(lo[0], hi[0] + cell, cell)
        ys = np.arange(lo[1], hi[1] + cell, cell)
        gx, gy = np.meshgrid(xs, ys, indexing="ij")
        o = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, hi[2] + 1.0)]
        z = np.full(len(o), self.top)
        loc, ray, _ = mesh.ray.intersects_location(o, np.tile([0.0, 0.0, -1.0], (len(o), 1)), multiple_hits=False)
        z[ray] = loc[:, 2]
        self.z = z.reshape(gx.shape)
        self.apex = float(self.z.max())

    def drop_at(self, x, y):
        return self.apex - self.at(x, y)

    def at(self, x, y):
        fx, fy = (np.asarray(x, float) - self.x0) / self.cell, (np.asarray(y, float) - self.y0) / self.cell
        i0 = np.clip(np.floor(fx).astype(int), 0, self.z.shape[0] - 1)
        j0 = np.clip(np.floor(fy).astype(int), 0, self.z.shape[1] - 1)
        i1, j1 = np.minimum(i0 + 1, self.z.shape[0] - 1), np.minimum(j0 + 1, self.z.shape[1] - 1)
        return np.minimum.reduce([self.z[i0, j0], self.z[i1, j0], self.z[i0, j1], self.z[i1, j1]])


def audit_trajectory(path, object_mesh, hangar_bounds, polylines=None, speed_mps=None, ceiling_z=None, floor_z=0.0,
                     parts=None, mission_time_cap_s=None, ds_m=0.25, step_m=0.08, dt_pair_s=0.5, contact_tol_m=0.01,
                     cap_m=2.0, pair_range_m=3.0, pair_step_m=0.04, mesh_dist=None, hangar_mesh=None,
                     nonwatertight_clearance_m=0.05, cable_anchor_m=1.0, cable_top_z=None) -> dict:
    lo, hi = np.asarray(hangar_bounds["bounds_min"], float), np.asarray(hangar_bounds["bounds_max"], float)
    ceiling_z = float(hi[2] if ceiling_z is None else ceiling_z)
    P = {k: {**PC.DEFAULT_PARTS[k], **(parts or {}).get(k, {})} for k in PC.DEFAULT_PARTS}
    if mission_time_cap_s:
        path = [q for q in path if q.t <= mission_time_cap_s]
    trs = build_trajectories(path, polylines, speed_mps, ds_m)
    _omd = []  # exact full-mesh distance (slow to build on the 787): only the penetration fallback needs it
    def get_md():
        if not _omd:
            _omd.append(mesh_dist or PC.MeshDistance(object_mesh))
        return _omd[0]
    wt = bool(object_mesh.is_watertight)
    ev = _Events()
    # a non-watertight object has no inside test: flag "nearest surface closer than the threshold" instead
    obj_thr = contact_tol_m if wt else max(contact_tol_m, nonwatertight_clearance_m)
    # hangar is ~100 m across: a 0.25 m coarse grid needs 46M triangles (3 GB), so use a 2 m grid (prefilter only, distances stay exact)
    _hmd = []  # built on first use: the fast path (HangarNear) rarely needs it
    def get_hmd():
        if not _hmd:
            _hmd.append(PC.MeshDistance(hangar_mesh, coarse_m=2.0))
        return _hmd[0]

    hwt = bool(hangar_mesh.is_watertight) if hangar_mesh is not None else True
    hthr = contact_tol_m if hwt else max(contact_tol_m, nonwatertight_clearance_m)
    rmax = max(float(p.get("radius_m", 0.0)) for p in P.values())
    on = HangarNear(object_mesh, obj_thr + rmax + 0.05)  # object broad phase, same exact prefilter as the hangar mesh
    roof = None if hangar_mesh is None else RoofHeight(hangar_mesh, ceiling_z)
    hn = None if hangar_mesh is None else HangarNear(hangar_mesh, hthr + max(float(p.get("radius_m", 0.0)) for p in P.values()) + 0.05)

    # ---- each unit against the object and the hangar, along its own samples
    for uid, tr in trs.items():
        for idx, t in enumerate(tr.t):
            parts_t, pos = unit_parts(tr, t, P, ceiling_z, floor_z, step_m, cable_top_z)
            for name, (pts, rad) in parts_t.items():
                c, pt = _hangar_mesh_check(on, get_md, object_mesh, wt, pts, cap_m)
                c -= rad if c > 0 else 0.0
                if c < obj_thr:
                    ev.add((uid, name, "object", None), idx, float(t), float(c), pos.tolist(),
                           {"unit": uid, "part": name, "other": "object", "other_part": None, "planned": False,
                            "detection": "inside_test" if wt else "nearest_surface",
                            "contact_point_xyz": None if pt is None else pt.tolist()})
                wheels = name == "ground_wheels"
                if hangar_mesh is not None:  # real hangar geometry (structure), not just the box
                    # the cable is fixed to the roof: skip only its top `cable_anchor_m` under the LOCAL (arched) roof
                    hp = (pts if cable_top_z is not None else pts[pts[:, 2] < ceiling_z - cable_anchor_m - roof.drop_at(pts[:, 0], pts[:, 1])]
                          if name == "crane_cable" else pts)
                    if len(hp):
                        c, pt = _hangar_mesh_check(hn, get_hmd, hangar_mesh, hwt, hp, cap_m)
                        c -= rad if c > 0 else 0.0
                        on_floor = wheels and pt is not None and pt[2] <= floor_z + contact_tol_m + step_m
                        if c < hthr and not on_floor:
                            ev.add((uid, name, "hangar:mesh", None), idx, float(t), float(c), pos.tolist(),
                                   {"unit": uid, "part": name, "other": "hangar:mesh", "other_part": None, "planned": False,
                                    "detection": "inside_test" if hwt else "nearest_surface",
                                    "contact_point_xyz": None if pt is None else pt.tolist()})
                c, wall, pt = _hangar_check(pts, lo, hi, floor_z, use_ceiling=name != "crane_cable")
                c -= rad if c > 0 else 0.0
                if c < contact_tol_m:
                    ev.add((uid, name, "hangar:" + wall, None), idx, float(t), float(c), pos.tolist(),
                           {"unit": uid, "part": name, "other": "hangar:" + wall, "other_part": None,
                            "planned": bool(wheels and wall == "floor"), "contact_point_xyz": pt.tolist(),
                            **({"note": "wheels roll on the hangar floor by design"} if wheels and wall == "floor" else {})})

    # ---- unit against unit on a common time grid
    ids = sorted(trs)
    T_end = max((tr.t[-1] for tr in trs.values()), default=0.0)
    grid = np.arange(0.0, T_end + dt_pair_s, dt_pair_s)
    for gi, t in enumerate(grid):
        pos = {u: trs[u].at(t)[0] for u in ids}
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if np.linalg.norm(pos[a][:2] - pos[b][:2]) > pair_range_m:
                    continue
                pa = unit_parts(trs[a], t, P, ceiling_z, floor_z, pair_step_m)[0]
                pb = unit_parts(trs[b], t, P, ceiling_z, floor_z, pair_step_m)[0]
                for na, (xa, ra) in pa.items():
                    ta = cKDTree(xa)
                    for nb, (xb, rb) in pb.items():
                        d, j = ta.query(xb)
                        k = int(d.argmin())
                        c = float(d[k]) - ra - rb
                        if c < contact_tol_m + pair_step_m / 2:  # sampling slack: crossing surfaces can miss by step/2
                            ev.add((a, na, b, nb), gi, float(t), c, ((xa[j[k]] + xb[k]) / 2).tolist(),
                                   {"unit": a, "part": na, "other": b, "other_part": nb, "planned": False,
                                    "contact_point_xyz": ((xa[j[k]] + xb[k]) / 2).tolist()})

    events = sorted(ev.all(), key=lambda e: (e["t_start"], e["unit"], e["part"]))
    for n, e in enumerate(events):
        e.pop("key"), e.pop("_idx")
        e["id"] = n
        e["penetration_m"] = max(0.0, -e["min_clearance_m"])
    unplanned = [e for e in events if not e["planned"]]
    return {"events": events,
            "summary": {"n_events": len(events), "n_unplanned": len(unplanned), "n_planned": len(events) - len(unplanned),
                        "n_object": sum(e["other"] == "object" for e in unplanned),
                        "n_hangar": sum(e["other"].startswith("hangar") for e in unplanned),
                        "n_unit_unit": sum(e["other"] in trs for e in unplanned),
                        "units": {u: {"kind": tr.kind, "n_samples": int(len(tr.t)), "t_end_s": float(tr.t[-1])} for u, tr in trs.items()},
                        "object_watertight": wt, "unmodeled_parts": UNMODELED},
            "settings": {"contact_tol_m": contact_tol_m, "ds_m": ds_m, "step_m": step_m, "dt_pair_s": dt_pair_s,
                         "cap_m": cap_m, "nonwatertight_clearance_m": nonwatertight_clearance_m, "cable_anchor_m": cable_anchor_m, "hangar_mesh": hangar_mesh is not None, "pair_range_m": pair_range_m, "pair_step_m": pair_step_m, "speed_mps": speed_mps, "floor_z": floor_z,
                         "ceiling_z": ceiling_z, "mission_time_cap_s": mission_time_cap_s,
                         "hangar_bounds": {"min": lo.tolist(), "max": hi.tolist()},
                         "parts": P, "trajectory": "full planned path (not limited by --max-views)"}}


def write_collision_log(out_dir, result: dict, extra: dict | None = None) -> Path:
    f = Path(out_dir) / FILE_NAME
    f.write_text(json.dumps({**(extra or {}), **result}, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)),
                 encoding="utf-8")
    return f
