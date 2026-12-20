"""Standalone second-search pipeline: plan_sweep -> search_scan -> occupancy -> frontier.

Bridge module. It calls the truth-side `search_scan` (a ray cast against the simulator world) but
returns planner-facing data only: estimated world points, frontier eyes/aims/poses, occupancy
counts and flags. Triangle ids, distances to truth, the world and any `actual_pose` stay inside.
`assert_planner_safe` checks that on any output.

Inputs are arguments: a world, the known hangar bounds, the TLS-sensed points and their
(estimated) station origins, occupancy settings and sensor parameters. No hardware is chosen
here. Deterministic: sweep poses and ray fans have no randomness; range noise uses `seed`.
"""
from __future__ import annotations

import math

import numpy as np

from prototype.coverage_planner import _cells
from prototype.planner import look_at
from prototype.search_scan import search_scan_poses
from prototype.search_stage import (OccupancyGrid, concat_frontier, frontier_candidates, plan_sweep,  # noqa: F401
                                    sweep_poses)

PLANNER_KEYS = ("points", "viewpoints", "frontier", "up_points", "stats", "partial", "partial_reasons", "grid")
_FORBIDDEN = ("triangle", "actual", "truth", "world", "mesh", "distances", "no_hit")


def ray_fan(fov_deg, n):
    """Deterministic n-ray grid in the sensor frame (+z forward) covering the full fov."""
    k = max(int(math.ceil(math.sqrt(n))), 1)
    tu = math.tan(math.radians(fov_deg[0] / 2))
    tv = math.tan(math.radians(fov_deg[1] / 2))
    u, v = np.meshgrid(np.linspace(-tu, tu, k) if k > 1 else [0.0], np.linspace(-tv, tv, k) if k > 1 else [0.0])
    d = np.c_[u.ravel(), v.ravel(), np.ones(k * k)]
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def seed_from_found(grid, found_points, origins):
    """Mark TLS-sensed points occupied and free the space from their (estimated) station to them.
    Each point is attributed to its nearest station origin."""
    pts = np.asarray(found_points, float).reshape(-1, 3)
    pts = pts[np.isfinite(pts).all(1)]
    if not len(pts):
        return 0
    org = np.asarray(origins, float).reshape(-1, 3)
    if not len(org):
        raise ValueError("seed_from_found needs at least one station origin")
    near = np.argmin(((pts[:, None, :] - org[None]) ** 2).sum(-1), axis=1)
    grid.update_rays(org[near], pts, np.ones(len(pts), bool))
    return len(pts)


def run_search_pipeline(world, hangar, found_points, station_origins, *, sensor, occupancy=None,
                        sweep=None, step_m=1.0, ray_budget=None, seed=0, poses=None, up_angle_max_deg=60.0,
                        frontier=None, merge_cell=None, pose_filter=None):
    """Second search stage.
      world            simulator world (truth side, only passed to search_scan)
      hangar           known bounds dict (bounds_min, bounds_max)
      found_points     TLS-sensed world points (estimated)
      station_origins  their estimated station positions
      sensor           dict(fov_deg=(h,v), range_m, sigma_m, rays_per_frame, frame_hz, speed_mps)
      occupancy        dict(voxel, pad_xy, l_hit, l_miss, l_clamp, occ_thresh)
      ray_budget       max rays actually cast; whole lines only, never mid-line (partial + reason search_budget)
      sweep            extra plan_sweep keyword arguments (raise_m, search_clear_m, overlap, n_heads, ...)
      poses            optional (P,4,4) ESTIMATED sweep poses; when given plan_sweep is skipped and they are
                       cast in order (ray_budget still applies; the array is one block)
      pose_filter      optional callable(eyes (N,3)) -> bool keep mask over all sweep poses in flight order; it must use
                       ESTIMATED data only. Dropped poses are never cast (sweep poses are filtered before they fly).
      frontier         extra frontier_candidates keyword arguments (standoff, min_clearance, ...)
    Returns a dict with only the PLANNER_KEYS (see assert_planner_safe)."""
    occ = dict(voxel=0.5, pad_xy=3.0)
    occ.update(occupancy or {})
    pad = occ.pop("pad_xy")
    found = np.asarray(found_points, float).reshape(-1, 3)
    found = found[np.isfinite(found).all(1)]
    if not len(found):
        raise ValueError("found_points is empty")
    grid = OccupancyGrid.from_bbox(found.min(0), found.max(0), hangar, pad_xy=pad, **occ)
    stations = np.asarray(station_origins, float).reshape(-1, 3)
    seed_from_found(grid, found, stations)
    up_before = grid.n_up_facing(stations, up_angle_max_deg)
    counts_before = grid.counts()

    fov, rng_m = tuple(sensor["fov_deg"]), float(sensor["range_m"])
    m = int(sensor["rays_per_frame"])
    local = ray_fan(fov, m)
    reasons: list = []
    plan_info = {}
    if poses is None:
        plan = plan_sweep(found.min(0), found.max(0), hangar, fov_deg=fov, range_m=rng_m,
                          speed_mps=sensor["speed_mps"], rays_per_frame=m, frame_hz=sensor["frame_hz"],
                          occ_pts=grid.occupied_centres(), **(sweep or {}))  # budget is enforced on rays actually cast, below
        blocks = []
        for a, b in plan["lines"]:
            e, aim = sweep_poses({"lines": [(a, b)]}, step_m)
            blocks.append(np.array([look_at(x, y) for x, y in zip(e, aim)]))
        reasons += plan["reasons"]
        plan_info = {k: plan[k] for k in ("n_lines", "path_len_m", "time_s", "height_m", "rays_planned", "events",
                                          "ceiling_limit_m", "swath_m", "spacing_m", "heads") if k in plan}
    else:
        blocks = [np.asarray(poses, float).reshape(-1, 4, 4)]
        plan_info = {"n_lines": 1, "given_poses": True, "events": []}

    if pose_filter is not None and blocks:
        keep = np.asarray(pose_filter(np.vstack([T[:, :3, 3] for T in blocks])), bool)
        k0, nb = 0, []
        for T in blocks:
            nb.append(T[keep[k0:k0 + len(T)]])
            k0 += len(T)
        plan_info = {**plan_info, "n_poses_dropped_prefilter": int((~keep).sum())}
        blocks = [T for T in nb if len(T)]
    rays_cast = n_poses = lines_cast = 0
    eyes_used = []
    for i, T in enumerate(blocks):
        if ray_budget is not None and rays_cast + len(T) * len(local) > ray_budget:
            if "search_budget" not in reasons:
                reasons.append("search_budget")
            break
        sc = search_scan_poses(world, T, local, rng_m, sensor.get("sigma_m", 0.0), seed + i)
        grid.update_rays(sc.origins, sc.points, ~sc.no_hit)
        rays_cast += len(sc.points)
        n_poses += len(T)
        lines_cast += 1
        eyes_used.append(T[:, :3, 3])
    eyes = np.vstack(eyes_used) if eyes_used else np.zeros((0, 3))
    viewpoints = np.vstack([stations, eyes]) if len(eyes) else stations

    hits, nrm, up = grid.classify(viewpoints, up_angle_max_deg)
    merged = np.vstack([found, hits]) if len(hits) else found
    merged = _cells(merged, merge_cell or grid.v / 2)
    fr = frontier_candidates(grid, hangar, **(frontier or {}))
    stats = {"sweep": {**plan_info, "lines_cast": lines_cast, "poses_cast": n_poses, "rays_cast": int(rays_cast),
                       "ray_budget": ray_budget},
             "occupancy_before": counts_before, "occupancy_after": grid.counts(),
             "up_facing_before": up_before, "up_facing_after": int(up.sum()),
             "n_found": len(found), "n_hit_points": len(hits), "n_merged": len(merged),
             "frontier": fr["stats"], "seed": seed}
    return {"points": merged, "viewpoints": viewpoints, "frontier": fr, "up_points": hits[up], "stats": stats,
            "partial": bool(reasons), "partial_reasons": reasons, "grid": grid}


def assert_planner_safe(out):
    """Raise if the output carries anything that looks like truth: key names, or non-numeric payloads."""
    assert set(out) <= set(PLANNER_KEYS), set(out) - set(PLANNER_KEYS)

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                if any(f in str(k).lower() for f in _FORBIDDEN):
                    raise AssertionError(f"truth-looking key {path}/{k}")
                walk(v, f"{path}/{k}")
        elif isinstance(o, (list, tuple)):
            for v in o:
                walk(v, path)
        elif isinstance(o, np.ndarray):
            if o.dtype == object:
                raise AssertionError(f"object array at {path}")
    walk({k: v for k, v in out.items() if k != "grid"}, "")
    return True


def probe_walks(sense, grid, walks, *, sensor, ok_fn, seed=0, step_m=0.5, max_steps=200):
    """Sense-before-move walks of the crane head (planner side, ESTIMATED data only). Each walk starts at a position the
    head already flew (a kept sweep pose or an earlier walk) and goes toward its waypoints in `step_m` steps. Before every
    step the head casts the search sensor's ray fan along its heading and the grid is updated (voxels along rays that
    returned past them become FREE, hits OCCUPIED). The step is taken only if `ok_fn(pos, next, heading)` accepts the NEW
    position on that updated grid; otherwise the walk stops there ("blocked"). Nothing is assumed free.
      sense(poses (1,4,4), local_dirs, range_m, sigma_m, seed) -> (origins, ends, hit mask); the caller owns the world.
    Returns ([{"eyes": (n,3), "stop": reason, "steps": n}], rays_cast)."""
    local = ray_fan(tuple(sensor["fov_deg"]), int(sensor["rays_per_frame"]))
    rng_m, sig = float(sensor["range_m"]), float(sensor.get("sigma_m", 0.0))
    out, rays = [], 0
    for wi, (start, way) in enumerate(walks):
        pos = np.asarray(start, float)
        eyes, steps, stop = [pos.copy()], 0, None
        for tgt in way:
            tgt = np.asarray(tgt, float)
            while stop is None:
                d = tgt - pos
                L = float(np.linalg.norm(d))
                if L < 1e-6:
                    break
                u = d / L
                o, e, h = sense(look_at(pos, pos + u)[None], local, rng_m, sig, seed + wi * 100003 + steps)
                grid.update_rays(o, e, h)
                rays += len(e)
                nxt = pos + u * min(step_m, L)
                if not ok_fn(pos, nxt, u):
                    stop = "blocked"
                    break
                pos = nxt
                eyes.append(pos.copy())
                steps += 1
                if steps >= max_steps:
                    stop = "max_steps"
            if stop:
                break
        out.append({"eyes": np.array(eyes), "stop": stop or "arrived", "steps": steps})
    return out, rays