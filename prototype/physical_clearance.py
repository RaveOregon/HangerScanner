"""Simulator-side physical clearance audit (truth mesh). NOT for planning: the planner must never import this module.

audit_plan(plan, object_mesh, ...) returns, per physical part, the minimum EXACT distance (point-to-triangle, via
trimesh closest_point on surface samples of the part envelope) to the true object mesh and a collision count.

plan = {"views":     [(sensor_id, 4x4 pose camera->world, +z boresight), ...],      # accepted views; ids start 'crane' / 'ground'
        "polylines": {sensor_id: (N,3) array of travelled waypoints}}              # straight legs, optional

Every dimension comes from `DEFAULT_PARTS` or the `parts` override and carries a `source` label:
  repo_asset  = read from assets/models (MiR250 URDF collision bounds), still a product model not a measured vehicle
  config      = copied from prototype/config/small.json (itself marked placeholder)
  estimate    = my assumption, NOT a vendor figure. Replace when hardware numbers exist.
  unmodeled   = no geometry exists; the part reports modeled=False and no distance. Never read as "clear".

Distances are lower-bounded by sampling: envelope surfaces are sampled every `step_m` (default 0.05 m), so a reported
distance can read up to ~step_m/2 high for the envelope and (mesh prefilter) the mesh is only used through exact
triangle distances, so there is no mesh-sampling error. Collision = min distance < `contact_tol_m` (default 0.01).
shortcut: a envelope fully inside a closed mesh with no surface contact is not detected as collision (distance is to
the surface); the 787 mesh is not watertight, so no parity test is used. Upgrade with a watertight mesh + contains().
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree
from trimesh.proximity import closest_point
import trimesh

DEFAULT_PARTS = {
    "crane_cable": {"radius_m": 0.05, "source": "estimate"},
    "crane_head": {"radius_m": 0.5, "up_m": 0.6, "down_m": 0.3, "source": "config crane.head_clearance (placeholder)"},
    # box in the SENSOR frame (+z boresight): lo/hi corners. No MotionCam CAD in repo.
    "crane_sensor_body": {"lo": [-0.15, -0.05, -0.15], "hi": [0.15, 0.05, 0.0], "source": "estimate"},
    "ground_chassis": {"lo": [-0.404, -0.29, 0.034], "hi": [0.395, 0.29, 0.30], "sensor_offset_xy_m": [0.0, 0.0],
                       "source": "repo_asset mir250 collision bounds; sensor_offset is an estimate (sensor over body centre)"},
    "ground_wheels": {"lo": [-0.404, -0.29, 0.0], "hi": [0.395, 0.29, 0.10], "source": "estimate: wheel radius 0.1 m (URDF) applied to the whole footprint, conservative"},
    "ground_sensor_body": {"lo": [-0.15, -0.05, -0.15], "hi": [0.15, 0.05, 0.0], "source": "estimate"},
    "ground_mast": {"radius_m": 0.05, "source": "estimate"},
    "crane_arm": {"modeled": False, "source": "unmodeled: no arm/trolley dimensions in repo"},
    "crane_tracker": {"modeled": False, "source": "unmodeled: no tracker mount geometry in repo"},
    "ground_arm": {"modeled": False, "source": "unmodeled"},
}


# ---------------- exact distance ----------------
class MeshDistance:
    """Exact min distance from point sets to a mesh. A KD-tree of coarse surface samples skips points that are surely far
    (> cap + coarse error); only the rest go through exact point-to-triangle."""

    def __init__(self, mesh: trimesh.Trimesh, coarse_m: float = 0.25):
        self.mesh = mesh
        v, _ = trimesh.remesh.subdivide_to_size(mesh.vertices, mesh.faces, max_edge=coarse_m)
        self.tree = cKDTree(np.asarray(v, float))
        self.coarse_m = float(coarse_m)

    def exact(self, P) -> np.ndarray:
        return closest_point(self.mesh, np.atleast_2d(np.asarray(P, float)))[1]

    def min_dist(self, P, cap: float = 2.0) -> float:
        """Exact min distance over points P, or `cap` if every point is farther than cap."""
        P = np.atleast_2d(np.asarray(P, float))
        d0, _ = self.tree.query(P)                       # d0 >= true distance - 0 and d0 <= true + coarse_m
        ub = min(float(cap), float(d0.min()))            # true min <= d0.min() (samples lie on the surface)
        keep = d0 - self.coarse_m <= ub                  # true >= d0 - coarse_m (a sample is within coarse_m of the closest point)
        if ub >= cap and not (d0 - self.coarse_m <= cap).any():
            return float(cap)
        return float(min(cap, self.exact(P[keep]).min()))


# ---------------- envelope surface samples ----------------
def cylinder_points(c, radius, zlo, zhi, step=0.05):
    n = max(int(2 * np.pi * radius / step), 12)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    zs = np.linspace(zlo, zhi, max(int(np.ceil((zhi - zlo) / step)), 1) + 1)
    ring = lambda r, z: np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a), np.full(n, z)], 1)
    pts = [ring(radius, z) for z in zs]
    for z in (zlo, zhi):
        pts += [ring(r, z) for r in np.arange(step, radius, step)]
    pts.append(np.array([[c[0], c[1], zlo], [c[0], c[1], zhi]]))
    return np.vstack(pts)


def box_points(T, lo, hi, step=0.05):
    """Surface samples of the box lo..hi (local frame) placed by 4x4 T."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    g = [np.linspace(lo[i], hi[i], max(int(np.ceil((hi[i] - lo[i]) / step)), 1) + 1) for i in range(3)]
    X = np.stack(np.meshgrid(*g, indexing="ij"), -1).reshape(-1, 3)
    on = np.zeros(len(X), bool)
    for i in range(3):
        on |= np.isclose(X[:, i], lo[i]) | np.isclose(X[:, i], hi[i])
    X = X[on]
    return X @ T[:3, :3].T + T[:3, 3]


def line_points(a, b, step=0.05):
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(int(np.ceil(np.linalg.norm(b - a) / step)), 1)
    return a + np.linspace(0, 1, n + 1)[:, None] * (b - a)


def yaw_matrix(yaw, origin):
    c, s = np.cos(yaw), np.sin(yaw)
    T = np.eye(4)
    T[:2, :2] = [[c, -s], [s, c]]
    T[:3, 3] = origin
    return T


def _yaw_from_pose(p):
    f = p[:3, 2]
    return float(np.arctan2(f[1], f[0])) if np.hypot(f[0], f[1]) > 1e-6 else 0.0


def _chassis_T(xy, yaw, floor_z, off):
    """Robot frame placed so the SENSOR (at xy) sits `off` (robot frame) from the body origin."""
    c, s = np.cos(yaw), np.sin(yaw)
    o = np.array([xy[0] - (c * off[0] - s * off[1]), xy[1] - (s * off[0] + c * off[1]), floor_z])
    return yaw_matrix(yaw, o)


# ---------------- result bookkeeping ----------------
class _Acc:
    def __init__(self, source, tol):
        self.d, self.n, self.coll, self.below = np.inf, 0, 0, {}
        self.worst, self.source, self.tol = None, source, tol

    def add(self, dist, where, margins):
        self.n += 1
        if dist < self.d:
            self.d, self.worst = dist, where
        if dist < self.tol:
            self.coll += 1
        for m in margins:
            self.below[m] = self.below.get(m, 0) + int(dist < m)

    def out(self):
        return {"modeled": True, "source": self.source, "n_checked": self.n,
                "min_distance_m": None if self.n == 0 else float(self.d), "n_collisions": self.coll,
                "n_below_margin": {f"{m:g}": v for m, v in sorted(self.below.items())}, "worst": self.worst}


def audit_plan(plan: dict, object_mesh: trimesh.Trimesh, ceiling_z: float, floor_z: float = 0.0, parts: dict | None = None,
               margins=(0.1, 0.3), step_m: float = 0.05, leg_step_m: float = 0.25, cap_m: float = 2.0,
               contact_tol_m: float = 0.01, mesh_dist: MeshDistance | None = None) -> dict:
    """Per-part minimum exact distances and collision counts for an accepted plan against the truth mesh.

    Returns {"parts": {name: {...}}, "segments": {...}, "settings": {...}}. Unmodeled parts appear with modeled=False."""
    P = {k: {**DEFAULT_PARTS[k], **(parts or {}).get(k, {})} for k in DEFAULT_PARTS}
    md = mesh_dist or MeshDistance(object_mesh)
    views = [(s, np.asarray(p, float)) for s, p in plan.get("views", [])]
    acc = {k: _Acc(P[k]["source"], contact_tol_m) for k, v in P.items() if v.get("modeled", True)}
    d = lambda pts: md.min_dist(pts, cap_m)

    for i, (sid, pose) in enumerate(views):
        e = pose[:3, 3]
        if sid.startswith("crane"):
            c = P["crane_cable"]
            acc["crane_cable"].add(d(line_points(e, [e[0], e[1], ceiling_z], step_m)) - c["radius_m"], {"view": i, "eye": e.tolist()}, margins)
            h = P["crane_head"]
            acc["crane_head"].add(d(cylinder_points(e, h["radius_m"], e[2] - h["down_m"], e[2] + h["up_m"], step_m)), {"view": i, "eye": e.tolist()}, margins)
            b = P["crane_sensor_body"]
            acc["crane_sensor_body"].add(d(box_points(pose, b["lo"], b["hi"], step_m)), {"view": i, "eye": e.tolist()}, margins)
        elif sid.startswith("ground"):
            b = P["ground_sensor_body"]
            acc["ground_sensor_body"].add(d(box_points(pose, b["lo"], b["hi"], step_m)), {"view": i, "eye": e.tolist()}, margins)
            m = P["ground_mast"]
            acc["ground_mast"].add(d(line_points([e[0], e[1], floor_z], e, step_m)) - m["radius_m"], {"view": i, "eye": e.tolist()}, margins)
            T = _chassis_T(e[:2], _yaw_from_pose(pose), floor_z, P["ground_chassis"]["sensor_offset_xy_m"])
            for part in ("ground_chassis", "ground_wheels"):
                acc[part].add(d(box_points(T, P[part]["lo"], P[part]["hi"], step_m)), {"view": i, "eye": e.tolist()}, margins)

    # ---- travelled legs: swept head cylinder / swept chassis + wheels, sampled every leg_step_m
    seg = {"crane_head_swept": _Acc(P["crane_head"]["source"], contact_tol_m),
           "ground_chassis_swept": _Acc(P["ground_chassis"]["source"], contact_tol_m),
           "ground_wheels_swept": _Acc(P["ground_wheels"]["source"], contact_tol_m),
           "ground_head_swept": _Acc("config ground.head_clearance (placeholder)", contact_tol_m),
           "crane_cable_swept": _Acc(P["crane_cable"]["source"], contact_tol_m),
           "ground_mast_swept": _Acc(P["ground_mast"]["source"], contact_tol_m)}
    gh = P.get("ground_head", {"radius_m": 0.5, "up_m": 0.6, "down_m": 0.3})
    for sid, poly in (plan.get("polylines") or {}).items():
        poly = np.asarray(poly, float)
        for k in range(len(poly) - 1):
            a, b = poly[k], poly[k + 1]
            yaw = float(np.arctan2(b[1] - a[1], b[0] - a[0]))
            n = max(int(np.ceil(np.linalg.norm(b - a) / leg_step_m)), 1)
            ds = {}
            for t in np.linspace(0, 1, n + 1):
                q = a + t * (b - a)
                if sid.startswith("crane"):
                    h = P["crane_head"]
                    ds["crane_head_swept"] = min(ds.get("crane_head_swept", cap_m), d(cylinder_points(q, h["radius_m"], q[2] - h["down_m"], q[2] + h["up_m"], max(step_m, 0.08))))
                    c = P["crane_cable"]  # cable column from the head up to the ceiling, swept along the leg
                    ds["crane_cable_swept"] = min(ds.get("crane_cable_swept", cap_m), d(line_points(q, [q[0], q[1], ceiling_z], max(step_m, 0.08))) - c["radius_m"])
                else:
                    T = _chassis_T(q[:2], yaw, floor_z, P["ground_chassis"]["sensor_offset_xy_m"])
                    ds["ground_chassis_swept"] = min(ds.get("ground_chassis_swept", cap_m), d(box_points(T, P["ground_chassis"]["lo"], P["ground_chassis"]["hi"], max(step_m, 0.08))))
                    ds["ground_wheels_swept"] = min(ds.get("ground_wheels_swept", cap_m), d(box_points(T, P["ground_wheels"]["lo"], P["ground_wheels"]["hi"], max(step_m, 0.08))))
                    z0 = floor_z + P["ground_chassis"]["hi"][2]  # mast starts on top of the chassis (as collision_log.py)
                    if q[2] > z0:
                        m = P["ground_mast"]
                        ds["ground_mast_swept"] = min(ds.get("ground_mast_swept", cap_m), d(line_points([q[0], q[1], z0], q, max(step_m, 0.08))) - m["radius_m"])
                    ds["ground_head_swept"] = min(ds.get("ground_head_swept", cap_m), d(cylinder_points(q, gh["radius_m"], q[2] - gh["down_m"], q[2] + gh["up_m"], max(step_m, 0.08))))
            for name, v in ds.items():
                seg[name].add(v, {"unit": sid, "leg": k, "a": a.tolist(), "b": b.tolist()}, margins)

    out_parts = {k: (acc[k].out() if k in acc else {"modeled": False, "source": P[k]["source"], "min_distance_m": None, "n_collisions": None}) for k in P}
    return {"parts": out_parts, "segments": {k: v.out() for k, v in seg.items() if v.n},
            "settings": {"step_m": step_m, "leg_step_m": leg_step_m, "cap_m": cap_m, "contact_tol_m": contact_tol_m, "margins_m": list(margins),
                         "ceiling_z": ceiling_z, "floor_z": floor_z, "parts": P}}


def summarize(res: dict) -> dict:
    """{part: (min distance or None, collisions or None)} for gate wiring / quick prints."""
    return {k: (v.get("min_distance_m"), v.get("n_collisions")) for k, v in {**res["parts"], **res["segments"]}.items()}
