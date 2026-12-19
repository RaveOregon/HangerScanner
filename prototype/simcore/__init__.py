"""simcore: simulator-only ground-truth geometry, raycast and clearance.

Nothing outside this package should load or hold hangar/object meshes.
Units are metres.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np
import trimesh

__all__ = ["load_world", "World", "RayHits"]


class RayHits(NamedTuple):
    """Hits only (no-hit rays are absent). All arrays are aligned and sorted by ray_id."""
    positions: np.ndarray   # (M, 3)
    distances: np.ndarray   # (M,)
    ray_ids: np.ndarray     # (M,) index into the input rays
    triangle_ids: np.ndarray  # (M,) index into World.mesh.faces (hangar then object)


def _load(path) -> trimesh.Trimesh:
    m = trimesh.load(str(path), force="mesh")
    if not isinstance(m, trimesh.Trimesh) or len(m.faces) == 0:
        raise ValueError(f"no triangle mesh in {path}")
    return m


def load_world(hangar_path, object_path) -> "World":
    """Load hangar and object STLs (metres) into a World."""
    return World(_load(hangar_path), _load(object_path))


class World:
    def __init__(self, hangar: trimesh.Trimesh, obj: trimesh.Trimesh):
        self.n_hangar_faces = len(hangar.faces)
        # Concatenate so one ray query sees both; triangle ids < n_hangar_faces are hangar.
        self.mesh = trimesh.util.concatenate([hangar, obj])
        self._ray = self._make_ray(self.mesh)

    @staticmethod
    def _make_ray(mesh):
        try:
            from trimesh.ray.ray_pyembree import RayMeshIntersector
            return RayMeshIntersector(mesh)
        except Exception:  # Embree not available: fall back to pure-numpy/rtree
            from trimesh.ray.ray_triangle import RayMeshIntersector
            return RayMeshIntersector(mesh)

    def raycast(self, origins, directions, max_range=np.inf) -> RayHits:
        """First hit per ray within max_range. origins (N,3) or (3,), directions likewise."""
        o = np.atleast_2d(np.asarray(origins, dtype=float))
        d = np.atleast_2d(np.asarray(directions, dtype=float))
        if o.shape[0] == 1 and d.shape[0] > 1:
            o = np.repeat(o, d.shape[0], axis=0)
        if d.shape[0] == 1 and o.shape[0] > 1:
            d = np.repeat(d, o.shape[0], axis=0)
        if o.shape != d.shape or o.ndim != 2 or o.shape[1] != 3:
            raise ValueError("origins and directions must be (N,3)")
        norm = np.linalg.norm(d, axis=1)
        ok = norm > 0
        d = np.divide(d, norm[:, None], out=np.zeros_like(d), where=ok[:, None])
        empty = RayHits(np.zeros((0, 3)), np.zeros(0), np.zeros(0, int), np.zeros(0, int))
        if len(o) == 0 or not ok.any():
            return empty
        idx = np.flatnonzero(ok)
        loc, ray, tri = self._ray.intersects_location(
            o[idx], d[idx], multiple_hits=False)
        if len(ray) == 0:
            return empty
        ray = idx[ray]
        dist = np.linalg.norm(loc - o[ray], axis=1)
        keep = dist <= max_range
        order = np.argsort(ray[keep], kind="stable")
        return RayHits(loc[keep][order], dist[keep][order],
                       ray[keep][order].astype(int), np.asarray(tri)[keep][order].astype(int))

    def clearance(self, point, max_range=50.0, n_dirs=64) -> float:
        """Approximate free distance around a point: min first-hit distance over
        n_dirs Fibonacci-sphere rays (an upper bound on true nearest-surface
        distance; max_range if nothing is hit). shortcut: sampled, not exact."""
        i = np.arange(n_dirs) + 0.5
        phi = np.arccos(1 - 2 * i / n_dirs)
        th = np.pi * (1 + 5 ** 0.5) * i
        dirs = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
        hits = self.raycast(np.asarray(point, float), dirs, max_range)
        return float(hits.distances.min()) if len(hits.distances) else float(max_range)
