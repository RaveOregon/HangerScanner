"""Continuous scan paths through ViewPose-like inputs (no object geometry).

A view is a dict or object with ``pose`` (4x4 camera-to-world, +z boresight),
``standoff`` and optionally ``sensor_id``, ``kind``, ``unit``, ``target``.
The path interpolates eye and target with a C1 cubic Hermite spline, slerps
orientation between views, then tilts the camera minimally so the boresight
points at the interpolated target (or a caller-supplied target track).  A
trapezoidal speed profile (speed, along-track and centripetal acceleration
limits) turns the geometry into timed samples at the capture rate.

Samples outside the workspace are kept and marked ``in_range=False`` and
``capturing=False``; nothing is dropped.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Sequence

import numpy as np

_EPS = 1e-9


def _get(obj, *names, default=None):
    for n in names:
        if isinstance(obj, dict):
            if n in obj:
                return obj[n]
        elif hasattr(obj, n):
            return getattr(obj, n)
    return default


@dataclass
class PathSample:
    t: float
    pose: np.ndarray
    sensor_id: str
    capturing: bool
    standoff: float
    in_range: bool = True
    speed: float = 0.0
    accel: float = 0.0
    s: float = 0.0  # arc length travelled by the eye
    target: Optional[np.ndarray] = None
    kind: str = ""
    unit: str = ""
    stopped: bool = False  # dwelling at a waypoint (stop-and-go)


# ---------------------------------------------------------------- rotations
def _mat_to_quat(R) -> np.ndarray:
    R = np.asarray(R, float)
    tr = np.trace(R)
    if tr > 0:
        s = 2.0 * np.sqrt(tr + 1.0)
        q = [0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s,
             (R[1, 0] - R[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2.0 * np.sqrt(1.0 + R[i, i] - R[j, j] - R[k, k])
        q = [0.0] * 4
        q[0] = (R[k, j] - R[j, k]) / s
        q[1 + i] = 0.25 * s
        q[1 + j] = (R[j, i] + R[i, j]) / s
        q[1 + k] = (R[k, i] + R[i, k]) / s
    q = np.array(q, float)
    return q / np.linalg.norm(q)


def _quat_to_mat(q) -> np.ndarray:
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(R0, R1, u: float) -> np.ndarray:
    """Shortest-arc spherical interpolation between two rotation matrices."""
    q0, q1 = _mat_to_quat(R0), _mat_to_quat(R1)
    d = float(q0 @ q1)
    if d < 0:
        q1, d = -q1, -d
    if d > 0.9995:
        q = q0 + u * (q1 - q0)
    else:
        th = np.arccos(d)
        q = (np.sin((1 - u) * th) * q0 + np.sin(u * th) * q1) / np.sin(th)
    return _quat_to_mat(q)


def _align(R, direction) -> np.ndarray:
    """Rotate R by the shortest arc so its +z axis points along direction."""
    z = R[:, 2]
    d = np.asarray(direction, float)
    n = np.linalg.norm(d)
    if n < _EPS:
        return R
    d = d / n
    c = float(np.clip(z @ d, -1.0, 1.0))
    v = np.cross(z, d)
    sn = np.linalg.norm(v)
    if sn < 1e-12:
        if c > 0:
            return R
        axis = R[:, 0]  # 180 degrees: flip about the camera x axis
        K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]],
                      [-axis[1], axis[0], 0]])
        return (np.eye(3) + 2 * K @ K) @ R
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    Rot = np.eye(3) + K + K @ K * ((1 - c) / sn ** 2)
    return Rot @ R


# ----------------------------------------------------------------- ordering
def _eye(v) -> np.ndarray:
    return np.asarray(_get(v, "pose"), float)[:3, 3]


def lawnmower_order(views: Sequence, axis: int = 0, row_tol: Optional[float] = None) -> list:
    """Boustrophedon order: rows across the other horizontal axis, sweeping
    along ``axis`` and alternating direction each row."""
    views = list(views)
    if len(views) < 2:
        return views
    cross = 1 - axis
    c = np.array([_eye(v)[cross] for v in views])
    idx = np.argsort(c, kind="stable")
    cs = c[idx]
    gaps = np.diff(cs)
    tol = row_tol if row_tol is not None else (gaps.max() / 2 if gaps.max() > _EPS else np.inf)
    rows, cur = [], [idx[0]]
    for g, i in zip(gaps, idx[1:]):
        if g > tol:
            rows.append(cur)
            cur = []
        cur.append(i)
    rows.append(cur)
    out = []
    for r, row in enumerate(rows):
        row = sorted(row, key=lambda i: _eye(views[i])[axis], reverse=bool(r % 2))
        out.extend(views[i] for i in row)
    return out


def perimeter_order(views: Sequence, center=None) -> list:
    """Order views counter-clockwise (in xy) around ``center`` (default centroid)."""
    views = list(views)
    if len(views) < 2:
        return views
    eyes = np.array([_eye(v)[:2] for v in views])
    ctr = eyes.mean(axis=0) if center is None else np.asarray(center, float)[:2]
    ang = np.arctan2(eyes[:, 1] - ctr[1], eyes[:, 0] - ctr[0])
    return [views[i] for i in np.argsort(ang, kind="stable")]


def order_views(views: Sequence, unit: Optional[str] = None, center=None) -> list:
    """Crane: top lawnmower. Ground: perimeter ring (side views) then an
    underside lawnmower.  Views of an unknown kind are treated as side views."""
    views = list(views)
    if unit is not None:
        views = [v for v in views if _get(v, "unit", default=unit) == unit]
    top = [v for v in views if _get(v, "kind", default="side") == "top"]
    under = [v for v in views if _get(v, "kind", default="side") == "underside"]
    used = {id(v) for v in top + under}
    side = [v for v in views if id(v) not in used]
    return lawnmower_order(top) + perimeter_order(side, center) + lawnmower_order(under)


# ----------------------------------------------------------------- geometry
def _hermite_tangents(pts: np.ndarray, t: np.ndarray) -> np.ndarray:
    n = len(pts)
    m = np.zeros_like(pts)
    for i in range(n):
        a, b = max(i - 1, 0), min(i + 1, n - 1)
        m[i] = (pts[b] - pts[a]) / (t[b] - t[a])
    return m


def _hermite(p0, p1, m0, m1, h, u):
    u2, u3 = u * u, u ** 3
    return ((2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * h * m0
            + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * h * m1)


def _unpack_views(views):
    eyes, rots, targets, meta = [], [], [], []
    for v in views:
        T = np.asarray(_get(v, "pose"), float)
        if T.shape != (4, 4) or not np.all(np.isfinite(T)):
            raise ValueError("view pose must be a finite 4x4 matrix")
        standoff = float(_get(v, "standoff", default=1.0))
        tgt = _get(v, "target")
        tgt = T[:3, 3] + T[:3, 2] * standoff if tgt is None else np.asarray(tgt, float)
        if not np.all(np.isfinite(tgt)) or not np.isfinite(standoff):
            raise ValueError("view target/standoff must be finite")
        eyes.append(T[:3, 3])
        rots.append(T[:3, :3])
        targets.append(tgt)
        meta.append((str(_get(v, "sensor_id", default="")), str(_get(v, "kind", default="")),
                     str(_get(v, "unit", default="")), standoff))
    return np.array(eyes), rots, np.array(targets), meta


def _dense_geometry(eyes, rots, targets, meta, ds, smooth):
    """Dense nodes along the path: eye, target, rotation, standoff, meta index,
    plus the node index of each waypoint."""
    n = len(eyes)
    chord = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(eyes, axis=0), axis=1))]
    tchord = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(targets, axis=0), axis=1))]
    par = chord + tchord  # strictly increasing after dedupe
    me = _hermite_tangents(eyes, par) if smooth else None
    mt = _hermite_tangents(targets, par) if smooth else None
    E, Tg, Rs, So, Mi, wp = [], [], [], [], [], []
    for j in range(n - 1):
        k = max(int(np.ceil(max(chord[j + 1] - chord[j], 0.0) / ds)), 1)
        us = np.arange(k) / k
        h = par[j + 1] - par[j]
        for u in us:
            if smooth:
                e = _hermite(eyes[j], eyes[j + 1], me[j], me[j + 1], h, u)
                t = _hermite(targets[j], targets[j + 1], mt[j], mt[j + 1], h, u)
            else:
                e = eyes[j] + u * (eyes[j + 1] - eyes[j])
                t = targets[j] + u * (targets[j + 1] - targets[j])
            if u == 0:
                wp.append(len(E))
            E.append(e)
            Tg.append(t)
            Rs.append(slerp(rots[j], rots[j + 1], u))
            So.append((1 - u) * meta[j][3] + u * meta[j + 1][3])
            Mi.append(j if u < 0.5 else j + 1)
    wp.append(len(E))
    E.append(eyes[-1])
    Tg.append(targets[-1])
    Rs.append(rots[-1])
    So.append(meta[-1][3])
    Mi.append(n - 1)
    return np.array(E), np.array(Tg), Rs, np.array(So), Mi, wp


def _dedupe(views):
    out, last = [], None
    for v in views:
        T = np.asarray(_get(v, "pose"), float)
        key = T[:3, 3]
        if last is not None and np.linalg.norm(key - last) < _EPS:
            continue
        out.append(v)
        last = key
    return out


# ------------------------------------------------------------------ profile
def _speed_profile(s, kappa, stops, vmax, amax):
    """Squared-speed profile on nodes ``s``: v=0 at ``stops`` and ends, curvature
    cap v^2 <= amax/kappa, forward/backward sweeps for the accel limit."""
    ds = np.diff(s)
    v2 = np.full(len(s), vmax ** 2)
    with np.errstate(divide="ignore"):
        v2 = np.minimum(v2, np.where(kappa > _EPS, amax / np.maximum(kappa, _EPS), np.inf))
    v2 = np.maximum(v2, 1e-8)
    v2[list(stops)] = 0.0
    for i in range(len(ds)):
        v2[i + 1] = min(v2[i + 1], v2[i] + 2 * amax * ds[i])
    for i in range(len(ds) - 1, -1, -1):
        v2[i] = min(v2[i], v2[i + 1] + 2 * amax * ds[i])
    return v2


def _curvature(E, s):
    kap = np.zeros(len(E))
    for i in range(1, len(E) - 1):
        a, b = E[i] - E[i - 1], E[i + 1] - E[i]
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na < _EPS or nb < _EPS:
            continue
        ang = np.arccos(np.clip(a @ b / (na * nb), -1, 1))
        kap[i] = ang / (0.5 * (na + nb))
    return kap


def _in_bounds(p, bounds, margin, reach):
    ok = True
    if bounds is not None:
        lo = np.asarray(_get(bounds, "bounds_min"), float) - margin
        hi = np.asarray(_get(bounds, "bounds_max"), float) + margin
        ok = bool(np.all(p >= lo) and np.all(p <= hi))
    if ok and reach is not None:
        ok = bool(reach(p))
    return ok


# --------------------------------------------------------------------- main
def build_path(views: Sequence, *, rate_hz: float = 10.0, max_speed: float = 1.0,
               max_accel: float = 0.5, mode: str = "continuous", dwell: float = 0.5,
               capture_accel_max: Optional[float] = None, spacing: float = 0.05,
               smooth: bool = True, bounds=None, margin: float = 0.0,
               reach: Optional[Callable] = None,
               target_track: Optional[Callable[[float], Sequence[float]]] = None,
               t0: float = 0.0) -> list:
    """Sample a continuous path through ``views`` in the given order.

    mode "continuous": no stops except at both ends; capturing is gated off while
    |along-track accel| exceeds ``capture_accel_max`` (default 5% of max_accel),
    while out of range, and (when moving) never during stops.
    mode "stop_and_go": stops at every view for ``dwell`` s (>= one sample
    period) and captures only while dwelling; transit samples are not captured.
    ``target_track(f)`` (f = arc-length fraction 0..1) overrides the view targets.
    """
    if mode not in ("continuous", "stop_and_go"):
        raise ValueError("mode must be 'continuous' or 'stop_and_go'")
    if rate_hz <= 0 or max_speed <= 0 or max_accel <= 0 or spacing <= 0:
        raise ValueError("rate_hz, max_speed, max_accel and spacing must be > 0")
    views = _dedupe(list(views))
    if not views:
        return []
    cap_a = 0.05 * max_accel if capture_accel_max is None else capture_accel_max
    eyes, rots, targets, meta = _unpack_views(views)
    dt = 1.0 / rate_hz
    sg = mode == "stop_and_go"
    dw = max(dwell, dt) if sg else 0.0

    if len(views) == 1:
        E, Tg, Rs, So, Mi, wp = eyes, targets, rots, np.array([meta[0][3]]), [0], [0]
        s = np.zeros(1)
    else:
        E, Tg, Rs, So, Mi, wp = _dense_geometry(eyes, rots, targets, meta, spacing, smooth)
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    N = len(E)
    total_s = s[-1]
    if target_track is not None:
        for i in range(N):
            Tg[i] = np.asarray(target_track(s[i] / total_s if total_s > _EPS else 0.0), float)

    stops = {0, N - 1} | (set(wp) if sg else set())
    if N > 1:
        v2 = _speed_profile(s, _curvature(E, s), stops, max_speed, max_accel)
        v = np.sqrt(v2)
        seg_a = (v2[1:] - v2[:-1]) / (2 * np.diff(s))
        seg_t = 2 * np.diff(s) / np.maximum(v[:-1] + v[1:], 1e-12)
    else:
        v, seg_a, seg_t = np.zeros(1), np.zeros(0), np.zeros(0)
    t_arr = np.r_[0.0, np.cumsum(seg_t)]
    dwell_at = np.zeros(N)
    if sg:
        for i in wp:
            dwell_at[i] = dw
    shift = np.r_[0.0, np.cumsum(dwell_at[:-1])]
    t_arr = t_arr + shift
    t_dep = t_arr + dwell_at
    t_end = float(t_dep[-1])
    if sg and N == 1:
        t_end = dw

    times = list(np.arange(0.0, t_end, dt))
    if not times or t_end - times[-1] > 1e-9:
        times.append(t_end)

    out = []
    for t in times:
        i = int(np.clip(np.searchsorted(t_dep, t, side="right") - 1, 0, max(N - 2, 0)))
        stopped = False
        if N == 1 or t >= t_dep[-1] - 1e-12:
            k, sv, a, spd, stopped = N - 1, total_s, 0.0, 0.0, bool(sg)
            e, tg, R, so, mi = E[k], Tg[k], Rs[k], So[k], Mi[k]
        elif t < t_arr[i + 1] - 1e-12:
            tau = max(t - t_dep[i], 0.0)
            a = seg_a[i]
            spd = v[i] + a * tau
            ds_ = min(max(v[i] * tau + 0.5 * a * tau * tau, 0.0), s[i + 1] - s[i])
            sv = s[i] + ds_
            f = ds_ / (s[i + 1] - s[i])
            e = E[i] + f * (E[i + 1] - E[i])
            tg = Tg[i] + f * (Tg[i + 1] - Tg[i])
            R = slerp(Rs[i], Rs[i + 1], f)
            so = So[i] + f * (So[i + 1] - So[i])
            mi = Mi[i] if f < 0.5 else Mi[i + 1]
        else:  # dwelling at node i+1
            k = i + 1
            sv, a, spd, stopped = s[k], 0.0, 0.0, True
            e, tg, R, so, mi = E[k], Tg[k], Rs[k], So[k], Mi[k]
        R = _align(R, tg - e)
        pose = np.eye(4)
        pose[:3, :3], pose[:3, 3] = R, e
        rng = _in_bounds(e, bounds, margin, reach)
        cap = rng and (stopped if sg else abs(a) <= cap_a + 1e-12)
        out.append(PathSample(t=t0 + float(t), pose=pose, sensor_id=meta[mi][0], capturing=bool(cap),
                              standoff=float(np.linalg.norm(tg - e)) if np.linalg.norm(tg - e) > _EPS else float(so),
                              in_range=rng, speed=float(spd), accel=float(a), s=float(sv),
                              target=np.array(tg), kind=meta[mi][1], unit=meta[mi][2], stopped=stopped))
    return out


def plan_unit_path(views: Sequence, unit: Optional[str] = None, **kw) -> list:
    """Order views for the unit (crane top lawnmower / ground perimeter then
    underside) and build the continuous path."""
    return build_path(order_views(views, unit, kw.pop("center", None)), **kw)


def stop_and_go_to_continuous(views: Sequence, **kw) -> list:
    """Same views as a stop-and-go plan, flown without stopping."""
    kw["mode"] = "continuous"
    return build_path(views, **kw)
