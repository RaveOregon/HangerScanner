"""Adapter: paths.PathSample streams -> runner-ready (t, pose, sensor_id) samples.

Wraps ``paths.build_path`` without changing it. Per sensor unit (``sensor_id``) it
plans one path, keeps per-unit time (every unit starts at t0, units run in
parallel, makespan = max), and gates capture by the sensor's motion mode:

* motion-capable spec (settle_s == 0 and exposure short enough): "continuous".
  Speed is capped so speed * exposure <= blur_max_m, and any sample that still
  exceeds that (or is out of range / accelerating) has capturing=False.
* anything else: "stop_and_go". The unit stops at every view for
  settle_s + exposure_s + one sample period and captures once, at the end of
  each dwell. A stop-and-go sensor is never flown continuously.

Inputs are view poses only (no object geometry, no simulator truth).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Sequence, Union

import numpy as np

from . import paths as P

CONTINUOUS = "continuous"
STOP_AND_GO = "stop_and_go"


@dataclass
class RunnerSample:
    t: float
    pose: np.ndarray
    sensor_id: str
    capturing: bool
    unit: str = ""
    speed: float = 0.0
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(3))
    mode: str = CONTINUOUS


@dataclass
class AdaptedPath:
    samples: list              # time-sorted RunnerSample, all units
    unit_time_s: dict          # sensor_id -> last sample time minus t0
    makespan_s: float          # max over units
    unit_mode: dict            # sensor_id -> mode actually used
    notes: list = field(default_factory=list)

    @property
    def captures(self):
        return [s for s in self.samples if s.capturing]


def motion_capable(spec, blur_max_m: float = 0.001, max_speed: float = 1.0) -> bool:
    """True if the spec can capture while moving: no settle, and it can fly at
    some useful speed (> 1% of max_speed) with blur <= blur_max_m."""
    if spec.settle_s > 0:
        return False
    if spec.exposure_s <= 0:
        return True
    return blur_max_m / spec.exposure_s > 0.01 * max_speed


def resolve_mode(spec, requested: str = CONTINUOUS, *, strict: bool = False, **kw) -> str:
    """Continuous only for motion-capable specs; otherwise stop_and_go."""
    if requested not in (CONTINUOUS, STOP_AND_GO):
        raise ValueError("mode must be 'continuous' or 'stop_and_go'")
    if requested == CONTINUOUS and not motion_capable(spec, **kw):
        if strict:
            raise ValueError(f"sensor {spec.name!r} is not motion capable; use stop_and_go")
        return STOP_AND_GO
    return requested


def _velocities(rows: list) -> None:
    for i, r in enumerate(rows):
        a, b = (i, i + 1) if i + 1 < len(rows) else (i - 1, i) if i else (i, i)
        dt = rows[b].t - rows[a].t
        if dt > 1e-9:
            r.velocity = (rows[b].pose[:3, 3] - rows[a].pose[:3, 3]) / dt


def adapt_samples(samples: Sequence, spec, *, mode: str = CONTINUOUS, blur_max_m: float = 0.001,
                  strict: bool = False, views: Optional[Sequence] = None) -> list:
    """Convert PathSample list (one unit, from build_path) to RunnerSamples.

    ``samples`` must have been built with the mode returned by ``resolve_mode``.
    Timestamps are copied unchanged. In continuous mode capturing is additionally
    gated by blur; in stop_and_go only the last sample of each dwell at a view eye
    captures (``views`` required). paths.PathSample.stopped is not trusted: it is
    set on stray single samples between views and not on the first dwell.
    """
    m = resolve_mode(spec, mode, strict=strict, blur_max_m=blur_max_m)
    eyes = np.array([np.asarray(P._get(v, "pose"), float)[:3, 3] for v in views]) if views else np.zeros((0, 3))
    if m == STOP_AND_GO and samples and not len(eyes):
        raise ValueError("views are required to gate stop_and_go capture")

    def at_view(q):
        return q.speed <= 1e-9 and len(eyes) and bool(np.min(np.linalg.norm(eyes - q.pose[:3, 3], axis=1)) < 1e-6)

    rows = []
    for k, q in enumerate(samples):
        cap = bool(q.capturing)
        if m == CONTINUOUS:
            cap = cap and q.speed * spec.exposure_s <= blur_max_m + 1e-12
        else:
            nxt = samples[k + 1] if k + 1 < len(samples) else None
            end_of_dwell = nxt is None or not at_view(nxt) or nxt.s != q.s
            cap = bool(q.in_range and at_view(q) and end_of_dwell)
        rows.append(RunnerSample(t=float(q.t), pose=q.pose, sensor_id=q.sensor_id, capturing=cap,
                                 unit=q.unit, speed=float(q.speed), mode=m))
    _velocities(rows)
    return rows


def plan_adapted(views: Sequence, spec: Union[object, Callable, Dict[str, object]], *,
                 mode: str = CONTINUOUS, rate_hz: float = 10.0, max_speed: float = 1.0,
                 max_accel: float = 0.5, blur_max_m: float = 0.001, strict: bool = False,
                 t0: float = 0.0, **build_kw) -> AdaptedPath:
    """Plan every sensor unit's path and merge into one time-sorted stream.

    ``spec`` is a SensorSpec, a dict sensor_id -> spec, or a callable(sensor_id).
    Views are grouped by their ``sensor_id`` (one physical unit each).
    """
    get = (lambda sid: spec[sid]) if isinstance(spec, dict) else spec if callable(spec) else (lambda sid: spec)
    groups: Dict[str, list] = {}
    for v in views:
        groups.setdefault(str(P._get(v, "sensor_id", default="")), []).append(v)
    out, unit_time, unit_mode, notes = [], {}, {}, []
    dt = 1.0 / rate_hz if rate_hz > 0 else 0.0
    for sid in sorted(groups):
        sp = get(sid)
        m = resolve_mode(sp, mode, strict=strict, blur_max_m=blur_max_m, max_speed=max_speed)
        if m != mode:
            notes.append(f"{sid}: {sp.name} is not motion capable, using stop_and_go")
        vmax = max_speed
        if m == CONTINUOUS and sp.exposure_s > 0:
            vmax = min(max_speed, blur_max_m / sp.exposure_s)
        dwell = sp.settle_s + sp.exposure_s + dt if m == STOP_AND_GO else 0.0
        path = P.build_path(P.order_views(groups[sid]), rate_hz=rate_hz, max_speed=vmax,
                            max_accel=max_accel, mode=m, dwell=dwell, t0=t0, **build_kw)
        rows = adapt_samples(path, sp, mode=m, blur_max_m=blur_max_m, views=groups[sid])
        for r in rows:
            r.sensor_id = r.sensor_id or sid
        out += rows
        unit_time[sid] = max((r.t for r in rows), default=t0) - t0
        unit_mode[sid] = m
    out.sort(key=lambda r: (r.t, r.sensor_id))  # stable: keeps per-unit order at equal t
    return AdaptedPath(out, unit_time, max(unit_time.values(), default=0.0), unit_mode, notes)
