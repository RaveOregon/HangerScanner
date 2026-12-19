"""Truth-side safety checks for planned crane motion (evaluation only).

Uses the true object mesh, so planner/, estimation/ and the planning modules must
never import this file. The head is a vertical cylinder around the crane eye:
radius `radius`, extending `up` above and `down` below the eye (metres). The
defaults match coverage_planner's head_clearance rule and are placeholders, not
hardware numbers.

  * head_clearance(eyes): distance from each head cylinder to the mesh (0 = touching or inside).
  * check_path(eyes):     swept head volume along the straight segments eye[i] -> eye[i+1];
                          a segment collides when the swept volume reaches the mesh.

shortcut: the mesh is represented by surface samples at most `sample_m` apart (points
are within ~sample_m/2 of the true surface), so distances are upper bounds by
`err_m` = sample_m/2. `*_lb` values subtract it. Distances beyond `search_m` are
capped at `search_m`. Upgrade to an exact triangle-cylinder distance if thin
features (< sample_m) matter.
"""
from __future__ import annotations

import numpy as np
import trimesh
from scipy.spatial import cKDTree

DEFAULT_HEAD = {"radius": 0.5, "up": 0.6, "down": 0.3}
DEFAULT_MIN_CLEARANCE_M = 0.3  # = config crane.min_clearance_m; the default is never 0


def _cyl_dist(p, c, radius, up, down):
    """Distance from points p (N,3) to the solid vertical cylinder centred (xy) on c, z in [c_z-down, c_z+up]."""
    dr = np.maximum(np.hypot(p[:, 0] - c[0], p[:, 1] - c[1]) - radius, 0.0)
    dz = np.maximum(np.maximum((c[2] - down) - p[:, 2], p[:, 2] - (c[2] + up)), 0.0)
    return np.hypot(dr, dz)


class TruthSafety:
    def __init__(self, mesh: trimesh.Trimesh, radius=0.5, up=0.6, down=0.3, sample_m=0.1, search_m=2.0, path_search_m=0.5, check_inside=False, min_clearance_m=DEFAULT_MIN_CLEARANCE_M):
        self.min_clearance_m = float(min_clearance_m)  # required clearance; check_path and eye_report default to it
        self.radius, self.up, self.down = float(radius), float(up), float(down)
        self.sample_m, self.search_m = float(sample_m), float(search_m)
        # check_inside: also treat an eye inside the mesh solid as 0 clearance (ray parity). Off by default: the official 787 mesh has
        # overlapping/open parts, so parity flags eyes in free air. Cube-like closed meshes can turn it on.
        self.check_inside = bool(check_inside)
        self.path_search_m = float(path_search_m)  # sweeps only resolve clearance up to this; larger = ">= cap"
        self.err_m = self.sample_m / 2
        self.mesh = mesh
        v, f = trimesh.remesh.subdivide_to_size(mesh.vertices, mesh.faces, max_edge=self.sample_m)
        self.points = np.asarray(v, float)
        self.tree = cKDTree(self.points)
        self._reach = float(np.hypot(self.radius, max(self.up, self.down)))  # cylinder centre -> farthest point
        self._watertight = bool(mesh.is_watertight)

    # ---- eyes ----
    def _inside(self, eye):
        return self._watertight and bool(self.mesh.contains(np.asarray(eye, float)[None])[0])

    def head_clearance(self, eyes) -> np.ndarray:
        """Distance (m) from each head cylinder to the mesh; 0 if touching or the eye is inside the solid."""
        eyes = np.atleast_2d(np.asarray(eyes, float))
        out = np.full(len(eyes), self.search_m)
        for i, e in enumerate(eyes):
            idx = self.tree.query_ball_point(e, self._reach + self.search_m)
            if idx:
                out[i] = min(self.search_m, float(_cyl_dist(self.points[idx], e, self.radius, self.up, self.down).min()))
        if self.check_inside:
            out[self.inside_solid(eyes)] = 0.0
        return out

    def inside_solid(self, eyes) -> np.ndarray:
        """True where the eye point is inside the (watertight) mesh solid; all False if not watertight."""
        eyes = np.atleast_2d(np.asarray(eyes, float))
        return self.mesh.contains(eyes) if self._watertight and len(eyes) else np.zeros(len(eyes), bool)

    def eye_report(self, eyes, min_clearance_m=None) -> dict:
        min_clearance_m = self.min_clearance_m if min_clearance_m is None else min_clearance_m
        d = self.head_clearance(eyes)
        lb = np.maximum(d - self.err_m, 0.0)
        worst = int(d.argmin()) if len(d) else None
        return {"n_eyes": int(len(d)), "min_clearance_m": float(d.min()) if len(d) else None,
                "min_clearance_lb_m": float(lb.min()) if len(d) else None,
                "worst_eye_index": worst, "worst_eye": np.asarray(eyes, float)[worst].tolist() if len(d) else None,
                "search_cap_m": self.search_m, "n_at_cap": int((d >= self.search_m).sum()),
                "min_required_m": float(min_clearance_m),
                "n_below_min": int((lb < min_clearance_m).sum()),
                "n_touching": int((d <= 0).sum()), "n_eye_inside_solid_parity_diagnostic": int(self.inside_solid(eyes).sum()), "pass": bool(len(d) == 0 or lb.min() >= min_clearance_m)}

    # ---- swept volume ----
    def segment_clearance(self, a, b) -> float:
        """Min distance (m) from the head cylinder swept from eye a to eye b to the mesh (0 = collision)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        length = float(np.linalg.norm(b - a))
        cap = self.path_search_m
        step = 1.0
        n = max(int(np.ceil(length / step)), 1)
        rad = step / 2 + self._reach + cap
        idx = set()
        for t in np.linspace(0, 1, n + 1):
            idx.update(self.tree.query_ball_point(a + t * (b - a), rad))
        best = cap
        P = np.zeros((0, 3))
        if idx:
            P = self.points[np.fromiter(idx, int)]
            ab = b - a
            u = np.clip(((P - a) @ ab) / max(float(ab @ ab), 1e-12), 0, 1)
            P = P[np.linalg.norm(P - (a + u[:, None] * ab), axis=1) <= self._reach + cap]  # capsule round the path
        if len(P):
            lo, hi = np.zeros(len(P)), np.ones(len(P))
            f = lambda t: self._swept_f(P, a, b, t)  # convex in t: ternary search per point
            for _ in range(40):
                m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
                left = f(m1) <= f(m2)
                hi = np.where(left, m2, hi)
                lo = np.where(left, lo, m1)
            best = min(best, float(f((lo + hi) / 2).min()))
        if self.check_inside and best > 0 and (self._inside(a) or self._inside(b)):
            best = 0.0
        return best

    def _swept_f(self, P, a, b, t):
        c = a[None] + t[:, None] * (b - a)[None]
        dr = np.maximum(np.hypot(P[:, 0] - c[:, 0], P[:, 1] - c[:, 1]) - self.radius, 0.0)
        dz = np.maximum(np.maximum((c[:, 2] - self.down) - P[:, 2], P[:, 2] - (c[:, 2] + self.up)), 0.0)
        return np.hypot(dr, dz)

    def check_path(self, eyes, min_clearance_m=None) -> dict:
        """Segments eye[i] -> eye[i+1] whose swept head volume is within min_clearance_m of the mesh
        (default self.min_clearance_m, the configured requirement, 0.3 m). Segment i is reported by its start index."""
        min_clearance_m = self.min_clearance_m if min_clearance_m is None else float(min_clearance_m)
        eyes = np.atleast_2d(np.asarray(eyes, float))
        d = np.array([self.segment_clearance(eyes[i], eyes[i + 1]) for i in range(len(eyes) - 1)])
        bad = np.flatnonzero(d < min_clearance_m if min_clearance_m > 0 else d <= 0)
        return {"n_segments": int(len(d)), "min_clearance_m": float(d.min()) if len(d) else None,
                "min_clearance_lb_m": float(max(d.min() - self.err_m, 0.0)) if len(d) else None,
                "n_colliding": int(len(bad)), "colliding_segments": [int(i) for i in bad],
                "colliding_clearance_m": [float(d[i]) for i in bad], "min_required_m": min_clearance_m, "search_cap_m": self.path_search_m,
                "pass": bool(len(bad) == 0)}
