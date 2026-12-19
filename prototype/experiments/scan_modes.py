"""Synthetic scan-mode comparison: continuous motion-camera vs stop-and-go.

Same synthetic route (straight rows of views, one or more sensor units), same
sensor spec, same speed/accel limits, planned through continuous_adapter.plan_adapted
in each mode. Synthetic only: no hangar, STL or simulator is read, and nothing here
is a hangar result. Stop-and-go uses the same spec with a unit-specific settle_s.

Completeness = fraction of views with a capturing sample within ``cover_radius_m``
of the view eye (a captured frame near the view position stands in for the view).
"""
from __future__ import annotations

import dataclasses
import itertools
from typing import Dict, Optional, Sequence

import numpy as np

from prototype import continuous_adapter as A
from prototype.sensors import MOTIONCAM_LIKE

# Unit limits follow config/small.json (crane: base 0.5 m/s, 0.2 m/s2, settle 5 s;
# ground: 0.5 m/s, 0.3 m/s2, settle 0.6 s). Copied as defaults, not read from config.
UNIT_DEFAULTS = {
    "crane": dict(max_speed=0.5, max_accel=0.2, settle_s=5.0),
    "ground": dict(max_speed=0.5, max_accel=0.3, settle_s=0.6),
}


def look_at(eye, target):
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    z = target - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, [1.0, 0, 0] if abs(z[2]) > 0.999 else [0, 0, 1.0])
    x /= np.linalg.norm(x)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, np.cross(z, x), z, eye
    return T


def synthetic_route(n_views: int, length_m: float, *, units: Sequence[str] = ("crane", "ground"),
                    standoff: float = 2.0) -> list:
    """n_views per unit, evenly spaced on a straight line of length_m, one row per unit."""
    views = []
    for k, u in enumerate(units):
        for x in np.linspace(0.0, length_m, n_views):
            eye = (float(x), 3.0 * k, standoff)
            views.append(dict(unit=u, kind="top", sensor_id=u, standoff=standoff,
                              pose=look_at(eye, (eye[0], eye[1], 0.0))))
    return views


def _completeness(views, rows, radius):
    caps = np.array([r.pose[:3, 3] for r in rows if r.capturing]).reshape(-1, 3)
    if not len(views):
        return 1.0
    if not len(caps):
        return 0.0
    hit = 0
    for v in views:
        e = np.asarray(v["pose"], float)[:3, 3]
        hit += bool(np.min(np.linalg.norm(caps - e, axis=1)) <= radius)
    return hit / len(views)


def run_mode(views, mode: str, *, spec=MOTIONCAM_LIKE, unit_params: Optional[Dict] = None,
             rate_hz: float = 10.0, blur_max_m: float = 0.001, cover_radius_m: float = 0.5) -> dict:
    """Plan one mode and return metrics. Stop-and-go gets each unit's settle_s."""
    unit_params = unit_params or UNIT_DEFAULTS
    ids = sorted({v["sensor_id"] for v in views})
    specs = {i: (dataclasses.replace(spec, settle_s=unit_params[i]["settle_s"])
                 if mode == A.STOP_AND_GO else spec) for i in ids}
    speed = min(p["max_speed"] for p in unit_params.values())  # one limit for both units
    accel = min(p["max_accel"] for p in unit_params.values())
    ap = A.plan_adapted(views, specs, mode=mode, rate_hz=rate_hz, max_speed=speed,
                        max_accel=accel, blur_max_m=blur_max_m)
    caps = ap.captures
    vmax = max((s.speed for s in ap.samples), default=0.0)
    vmax_cap = max((s.speed for s in caps), default=0.0)
    exp = spec.exposure_s
    return dict(
        mode=mode, unit_mode=ap.unit_mode,
        makespan_s=ap.makespan_s, unit_time_s=ap.unit_time_s,
        path_samples=len(ap.samples), captures=len(caps),
        max_speed_mps=vmax, max_capture_speed_mps=vmax_cap,
        speed_limit_mps=speed, blur_limit_m=blur_max_m, exposure_s=exp,
        max_capture_blur_m=vmax_cap * exp,
        blur_ok=all(s.speed * exp <= blur_max_m + 1e-9 for s in caps),
        completeness=_completeness(views, ap.samples, cover_radius_m),
        notes=ap.notes)


def compare(n_views: int, length_m: float, **kw) -> dict:
    views = synthetic_route(n_views, length_m)
    c = run_mode(views, A.CONTINUOUS, **kw)
    s = run_mode(views, A.STOP_AND_GO, **kw)
    return dict(n_views=n_views, length_m=length_m, n_units=len({v["sensor_id"] for v in views}),
                continuous=c, stop_and_go=s,
                speedup=(s["makespan_s"] / c["makespan_s"]) if c["makespan_s"] > 0 else None)


def sweep(view_counts=(5, 10, 20, 40), lengths_m=(5.0, 10.0, 20.0), **kw) -> list:
    return [compare(n, L, **kw) for n, L in itertools.product(view_counts, lengths_m)]


def table(rows: list) -> list:
    """Flat parameter table: one row per (n_views, length)."""
    out = []
    for r in rows:
        c, s = r["continuous"], r["stop_and_go"]
        out.append(dict(
            n_views=r["n_views"], length_m=r["length_m"],
            cont_makespan_s=round(c["makespan_s"], 2), stop_makespan_s=round(s["makespan_s"], 2),
            speedup=round(r["speedup"], 3) if r["speedup"] else None,
            cont_captures=c["captures"], stop_captures=s["captures"],
            cont_samples=c["path_samples"], stop_samples=s["path_samples"],
            cont_unit_time_s={k: round(v, 2) for k, v in c["unit_time_s"].items()},
            stop_unit_time_s={k: round(v, 2) for k, v in s["unit_time_s"].items()},
            cont_max_capture_speed=round(c["max_capture_speed_mps"], 4),
            cont_max_blur_m=round(c["max_capture_blur_m"], 6),
            cont_completeness=round(c["completeness"], 3),
            stop_completeness=round(s["completeness"], 3)))
    return out
