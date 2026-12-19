"""Truth-side crane search raycast (search_stage_plan.md 2c / step 4).

Wraps simcore.World.raycast from outside simcore. Takes ESTIMATED sweep poses (no
true-pose input anywhere), casts rays against simulator truth, adds range noise, returns
per-ray hit points / distances / no-hit flags for occupancy updates.
Truth side only: planner and registration modules must not import this file.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np

__all__ = ["SearchScan", "search_scan", "search_scan_poses"]


class SearchScan(NamedTuple):
    """Per-ray arrays aligned with the input rays (length N)."""
    origins: np.ndarray    # (N, 3) estimated ray origins
    directions: np.ndarray  # (N, 3) unit directions
    points: np.ndarray     # (N, 3) hit point; for no-hit rays origin + dir * range_max
    distances: np.ndarray  # (N,) noisy hit distance; range_max for no-hit rays
    no_hit: np.ndarray     # (N,) bool, True when nothing was hit within range_max
    triangle_ids: np.ndarray  # (N,) face id, -1 for no-hit (diagnostics only)


def search_scan(world, origins, directions, range_max, sigma=0.0, seed=0) -> SearchScan:
    """Cast rays from estimated origins. Range noise ~ N(0, sigma) on hits, seeded."""
    o = np.atleast_2d(np.asarray(origins, float))
    d = np.atleast_2d(np.asarray(directions, float))
    if o.shape[0] == 1 and d.shape[0] > 1:
        o = np.repeat(o, d.shape[0], axis=0)
    if d.shape[0] == 1 and o.shape[0] > 1:
        d = np.repeat(d, o.shape[0], axis=0)
    if o.shape != d.shape or o.ndim != 2 or o.shape[1] != 3:
        raise ValueError("origins and directions must be (N,3)")
    if not range_max > 0 or sigma < 0:
        raise ValueError("range_max must be > 0 and sigma >= 0")
    n = np.linalg.norm(d, axis=1)
    if np.any(n == 0):
        raise ValueError("zero-length direction")
    d = d / n[:, None]
    N = len(o)
    h = world.raycast(o, d, range_max)
    dist = np.full(N, float(range_max))
    tri = np.full(N, -1, int)
    no_hit = np.ones(N, bool)
    ids = h.ray_ids
    dist[ids] = h.distances
    tri[ids] = h.triangle_ids
    no_hit[ids] = False
    if sigma > 0 and len(ids):
        # One draw per input ray keeps results independent of which rays hit.
        noise = np.random.default_rng(seed).normal(0.0, sigma, N)
        dist[ids] = np.clip(dist[ids] + noise[ids], 0.0, range_max)
    return SearchScan(o, d, o + d * dist[:, None], dist, no_hit, tri)


def search_scan_poses(world, poses, local_dirs, range_max, sigma=0.0, seed=0) -> SearchScan:
    """Rays from sensor poses: poses (P,4,4) estimated sensor-to-world, local_dirs (M,3).
    Output has P*M rays, pose-major."""
    T = np.asarray(poses, float).reshape(-1, 4, 4)
    L = np.atleast_2d(np.asarray(local_dirs, float))
    dirs = np.einsum("pij,mj->pmi", T[:, :3, :3], L).reshape(-1, 3)
    orig = np.repeat(T[:, :3, 3], len(L), axis=0)
    return search_scan(world, orig, dirs, range_max, sigma, seed)
