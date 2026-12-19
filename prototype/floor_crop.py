"""Remove hangar-floor points from an exported cloud using SENSED data only (no mesh, no truth).

The floor is found in the cloud itself: a RANSAC plane fit on the lowest points, constrained to be near-horizontal.
Points within `margin_m` above that plane (or below it) are floor returns and are dropped before export.
Fallback when no plane is found: a z threshold at `fallback_z` (e.g. the known hangar floor) + margin.

shortcut: one global plane; a sloped or stepped floor needs a per-tile fit. Object parts closer to the floor than
`margin_m` (tyre contact patches) are dropped with it; they are floor-contact surface and not scannable anyway.
"""
from __future__ import annotations

import numpy as np

__all__ = ["fit_floor_plane", "floor_mask", "FloorCrop"]


def fit_floor_plane(pts, z_band_m=0.05, tol_m=0.005, iters=300, max_tilt_deg=3.0, min_inliers=100, seed=0,
                    max_points=200_000):
    """RANSAC plane n.x + d = 0 (n up) through the points within `z_band_m` of the lowest sensed z (0.5th percentile).
    The band is tight on purpose: the floor is the LOWEST sensed surface, so a wide band lets a low horizontal object
    face (an L-shape step at 0.26 m in the first test) win the fit. Returns dict(n, d, n_inliers, inlier_frac,
    z_at_origin) or None when no near-horizontal plane has enough support (then nothing is cropped)."""
    p = np.asarray(pts, float).reshape(-1, 3)
    p = p[np.isfinite(p).all(1)]
    if len(p) < 3:
        return None
    z0 = np.percentile(p[:, 2], 0.5)
    low = p[p[:, 2] <= z0 + z_band_m]
    rng = np.random.default_rng(seed)
    if len(low) > max_points:
        low = low[rng.choice(len(low), max_points, replace=False)]
    if len(low) < min_inliers:
        return None
    cos_tilt = np.cos(np.radians(max_tilt_deg))
    best = None
    for _ in range(iters):
        a, b, c = low[rng.choice(len(low), 3, replace=False)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            continue
        n /= nn
        if n[2] < 0:
            n = -n
        if n[2] < cos_tilt:
            continue
        d = -float(n @ a)
        k = int((np.abs(low @ n + d) <= tol_m).sum())
        if best is None or k > best[2]:
            best = (n, d, k)
    if best is None or best[2] < min_inliers:
        return None
    n, d, _ = best
    inl = low[np.abs(low @ n + d) <= tol_m]          # least-squares refine on the inliers
    c = inl.mean(0)
    _, _, vt = np.linalg.svd(inl - c, full_matrices=False)
    n = vt[2] if vt[2][2] > 0 else -vt[2]
    d = -float(n @ c)
    k = int((np.abs(low @ n + d) <= tol_m).sum())
    c_xy = p[:, :2].mean(0)
    z_c = -(d + n[0] * c_xy[0] + n[1] * c_xy[1]) / n[2]
    if abs(z_c - z0) > z_band_m:                      # the plane must sit at the lowest sensed height
        return None
    return {"n": n, "d": d, "n_inliers": k, "inlier_frac": k / len(low), "z_at_origin": -d / n[2]}


def floor_mask(pts, plane=None, margin_m=0.02, fallback_z=None):
    """True for floor points: height above the plane <= margin_m (and everything below it).
    plane None -> z <= fallback_z + margin_m; both None -> nothing is floor."""
    p = np.asarray(pts, float).reshape(-1, 3)
    if plane is not None:
        return p @ plane["n"] + plane["d"] <= margin_m
    if fallback_z is not None:
        return p[:, 2] <= fallback_z + margin_m
    return np.zeros(len(p), bool)


class FloorCrop:
    """Streaming use: `observe(chunk)` keeps a bounded sample of low points from every chunk, `fit()` fits the plane
    once, `apply(chunk)` returns the chunk without floor points. Memory is bounded by `reservoir`."""

    def __init__(self, margin_m=0.02, fallback_z=None, reservoir=200_000, seed=0, **fit_kw):
        self.margin, self.fallback_z, self.cap = margin_m, fallback_z, int(reservoir)
        self.rng = np.random.default_rng(seed)
        self.fit_kw = fit_kw
        self._low = np.zeros((0, 3))
        self.plane = None
        self.n_in = self.n_dropped = 0

    def observe(self, pts):
        p = np.asarray(pts, float).reshape(-1, 3)
        if not len(p):
            return
        cut = np.percentile(p[:, 2], 30)                  # only the low part can hold the floor
        cand = np.vstack([self._low, p[p[:, 2] <= cut]])
        if len(cand) > self.cap:                          # keep the lowest, then thin at random
            cand = cand[np.argsort(cand[:, 2])[: 2 * self.cap]]
            cand = cand[self.rng.choice(len(cand), self.cap, replace=False)]
        self._low = cand

    def fit(self):
        self.plane = fit_floor_plane(self._low, **self.fit_kw) if len(self._low) else None
        return self.plane

    def apply(self, pts):
        p = np.asarray(pts, float).reshape(-1, 3)
        m = floor_mask(p, self.plane, self.margin, self.fallback_z)
        self.n_in += len(p)
        self.n_dropped += int(m.sum())
        return ~m

    def report(self):
        pl = self.plane
        return {"method": "ransac_plane" if pl is not None else ("z_threshold" if self.fallback_z is not None else "none"),
                "margin_m": self.margin, "fallback_z": self.fallback_z,
                "plane_n": None if pl is None else [float(x) for x in pl["n"]],
                "plane_z_at_origin": None if pl is None else float(pl["z_at_origin"]),
                "plane_inlier_frac": None if pl is None else float(pl["inlier_frac"]),
                "n_in": int(self.n_in), "n_dropped": int(self.n_dropped)}
