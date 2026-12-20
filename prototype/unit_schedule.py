"""Unit separation in space and time (planner side: path points, routed polylines, SENSED cells and config envelopes only;
never the object mesh or a true pose).

Every unit is a vertical keep-out cylinder:
  crane  radius r_crane, from eye_z - crane_down_m up to the roof (head + cable column)
  ground radius r_ground, from the floor up to eye_z + ground_up_m (chassis, wheels, mast, head)
Two units are separated when the gap between their cylinders is >= gap_m AND their reference points are >= min_center_m
apart (xy for crane-crane and ground-ground, 3D for crane-ground). With r = 0.5 m and gap 0.2 m the first rule already
implies 1.2 m centre distance for any pair that shares a height band.

Timing model = the one collision_log.build_trajectories uses (so the plan is checked the way it is audited): a unit sits
at its first path point from t = 0; between consecutive points a and b it waits at a and moves during the last L/speed
seconds before b.t, along the routed polyline when one matches, else the straight chord; after its last point it stays.

schedule_units() adds waits only (never reorders or drops views): units are placed one at a time, longest first; each
interval of a later unit is lengthened until its wait and its move keep the gap to every placed unit, backtracking when a
wait would be hit. add_staging() gives each unit a start and an end point outside the work zone, so a waiting unit is not
parked among the others.
shortcuts: conflicts are tested on a dt grid with speed*dt added to the gap; cylinders over-cover the real boxes; a unit
the scheduler cannot fit keeps its best schedule and the report says so (n_unresolved)."""
from __future__ import annotations

import dataclasses
import math

import numpy as np


def unit_of(sensor_id: str) -> str:
    return sensor_id.split(".")[0]


def kind_of(uid: str) -> str:
    return "crane" if uid.startswith("crane") else "ground"


# ------------------------------------------------------------------ trajectory model (mirrors collision_log)
def _sub_polyline(poly, cursor, a, b):
    if poly is None:
        return [a, b], cursor
    ia = next((i for i in range(cursor, len(poly)) if np.linalg.norm(poly[i] - a) < 1e-6), None)
    if ia is None:
        return [a, b], cursor
    ib = next((i for i in range(ia, len(poly)) if np.linalg.norm(poly[i] - b) < 1e-6), None)
    if ib is None or ib == ia:
        return [a, b], cursor
    return [poly[i] for i in range(ia, ib + 1)], ib


def _dwell_for(dwell_s, kind):
    if dwell_s is None:
        return 0.0
    if isinstance(dwell_s, dict):
        return float(dwell_s.get(kind, 0.0))
    return float(dwell_s)


def _is_poly_leg(poly, a, b):
    """True when a then b both lie on the polyline in order (the leg really was routed)."""
    ia = next((i for i in range(len(poly)) if np.linalg.norm(poly[i] - a) < 1e-6), None)
    if ia is None:
        return False
    return next((i for i in range(ia + 1, len(poly)) if np.linalg.norm(poly[i] - b) < 1e-6), None) is not None


class UnitTrack:
    """One unit: its points (time order), the leg geometry between them and the minimum interval durations.

    dwell_s (None, float or {kind: s}): stop_and_go keeps one point per stop, stamped at DEPARTURE, so the unit really
    arrives dwell_s earlier and sits at the point during the dwell. With dwell_s the move ends at t - dwell (capturing
    points only) and the dwell is spent at the point, not at the previous one. None keeps the legacy model (the
    collision_log one: the move ends at t).
    chord_legs: leg indices where a polyline was supplied but did not contain the leg, so a straight chord is used.
    unrouted: no polyline for this unit although others have one (every leg is a chord)."""

    def __init__(self, uid, points, poly, speed, dwell_s=None, polylines_given=False):
        self.uid, self.kind = uid, kind_of(uid)
        self.points = sorted(points, key=lambda q: q.t)
        self.P = np.array([np.asarray(q.pose[:3, 3], float) for q in self.points])
        self.T0 = np.array([q.t for q in self.points], float)
        dw = _dwell_for(dwell_s, self.kind)
        self.dw = np.array([dw if q.capturing else 0.0 for q in self.points], float)
        self.legs, self.cum, self.move, self.chord_legs = [], [], [], []
        self.unrouted = bool(polylines_given and poly is None)
        cursor = 0
        for k, (a, b) in enumerate(zip(self.P, self.P[1:])):
            wp, cursor = _sub_polyline(poly, cursor, a, b)
            wp = np.asarray(wp, float)
            if poly is not None and np.linalg.norm(a - b) > 1e-9 and not _is_poly_leg(poly, a, b):
                self.chord_legs.append(k)
            seg = np.linalg.norm(np.diff(wp, axis=0), axis=1)
            self.legs.append(wp)
            self.cum.append(np.r_[0.0, np.cumsum(seg)])
            self.move.append(float(seg.sum()) / speed if speed else 0.0)
        self.min_dur = np.maximum(np.diff(self.T0), 0.0)
        self.T = self.T0.copy()

    def leg_pos(self, k, s):
        """Position along leg k at arc fraction s in [0, 1] (vectorised over s)."""
        wp, cum = self.legs[k], self.cum[k]
        L = cum[-1]
        if L < 1e-12:
            return np.repeat(wp[:1], len(np.atleast_1d(s)), 0)
        d = np.clip(np.atleast_1d(s), 0, 1) * L
        return np.stack([np.interp(d, cum, wp[:, j]) for j in range(3)], 1)

    def leg_timing(self, k, T=None):
        """(move start, move end, move duration) of leg k under schedule T: the move ends dwell before T[k+1]."""
        T = self.T if T is None else T
        arr = max(T[k + 1] - self.dw[k + 1], T[k])
        mv = min(self.move[k], arr - T[k])
        return arr - mv, arr, mv

    def pos(self, t, T=None):
        """Positions at times t (array) under schedule T (default the current one)."""
        T = self.T if T is None else T
        t = np.atleast_1d(np.asarray(t, float))
        n = len(self.P)
        out = np.repeat(self.P[:1], len(t), 0)
        if n == 1:
            return out
        k = np.searchsorted(T, t, side="right") - 1
        out[k >= n - 1] = self.P[-1]
        mid = (k >= 0) & (k < n - 1)
        if not mid.any():
            return out
        idx = np.flatnonzero(mid)
        kk = k[idx]
        out[idx] = self.P[kk]
        for j in np.unique(kk):
            m0, _, mj = self.leg_timing(j, T)
            sel = idx[kk == j]
            mv = t[sel] >= m0
            if mj > 1e-12 and mv.any():
                out[sel[mv]] = self.leg_pos(j, (t[sel[mv]] - m0) / mj)
        return out

    def knots(self):
        """Exact trajectory as knots (times, positions): constant speed along each polyline segment, rest in between."""
        ts, ps = [0.0, self.T[0]], [self.P[0], self.P[0]]
        for k in range(len(self.P) - 1):
            m0, _, mj = self.leg_timing(k)
            b = self.T[k + 1]
            if mj > 1e-12:
                wp, cum = self.legs[k], self.cum[k]
                ts.append(m0), ps.append(self.P[k])
                for i in range(1, len(wp)):
                    ts.append(m0 + mj * cum[i] / cum[-1]), ps.append(wp[i])
                ts.append(b), ps.append(self.P[k + 1])
            else:                                    # no time to move: it jumps at b
                ts.append(b), ps.append(self.P[k])
                ts.append(b), ps.append(self.P[k + 1])
        return np.maximum.accumulate(np.asarray(ts, float)), np.asarray(ps, float)


def _build_tracks(path, polylines, speed, dwell_s=None):
    by = {}
    for q in path:
        by.setdefault(unit_of(q.sensor_id), []).append(q)
    polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
    tracks = {}
    for uid, qs in by.items():
        poly = polys.get(qs[0].sensor_id)
        if poly is None:
            poly = next((v for k, v in polys.items() if unit_of(k) == uid), None)
        tracks[uid] = UnitTrack(uid, qs, poly, speed, dwell_s, polylines_given=bool(polys))
    return tracks


# ------------------------------------------------------------------ envelope gap
def envelope(cfg: dict) -> dict:
    """Keep-out cylinders and separation rule from config (unit_separation + head/envelope sizes)."""
    us = cfg.get("unit_separation", {})
    ch = cfg["crane"].get("head_clearance", {})
    gh = cfg["ground"].get("head_clearance", {})
    env = cfg.get("coverage_planner", {}).get("envelope", {})
    reach = 0.0
    for part in ("ground_chassis", "ground_wheels"):
        if part in env:
            lo, hi = env[part]["lo"], env[part]["hi"]
            reach = max(reach, math.hypot(max(abs(lo[0]), abs(hi[0])), max(abs(lo[1]), abs(hi[1]))))
    return {"r_crane": float(us.get("crane_radius_m", ch.get("radius_m", 0.5))),
            "crane_down_m": float(ch.get("down_m", 0.3)),
            "r_ground": float(us.get("ground_radius_m", max(gh.get("radius_m", 0.5), reach))),
            "ground_up_m": float(gh.get("up_m", 0.6)),
            "gap_m": float(us.get("gap_m", 0.2)), "min_center_m": float(us.get("min_center_m",
                                                                                 cfg["ground"].get("bot_separation_min_m", 1.0))),
            "floor_z": float(us.get("floor_z", 0.0)), "ceiling_z": float(us.get("ceiling_z", 1e9))}


def pair_gap(ka, pa, kb, pb, env):
    """(cylinder gap, centre distance) between unit kinds ka/kb at positions pa/pb (N,3 arrays, broadcast)."""
    pa, pb = np.atleast_2d(pa), np.atleast_2d(pb)
    dxy = np.linalg.norm(pa[:, :2] - pb[:, :2], axis=1)
    r = {"crane": env["r_crane"], "ground": env["r_ground"]}

    def band(k, p):
        if k == "crane":
            return p[:, 2] - env["crane_down_m"], np.full(len(p), np.inf)
        return np.full(len(p), -np.inf), p[:, 2] + env["ground_up_m"]

    la, ha = band(ka, pa)
    lb, hb = band(kb, pb)
    zgap = np.maximum(np.maximum(la - hb, lb - ha), 0.0)
    xgap = np.maximum(dxy - r[ka] - r[kb], 0.0)
    gap = np.where(zgap > 0, np.hypot(xgap, zgap), dxy - r[ka] - r[kb])
    cen = dxy if ka == kb else np.linalg.norm(pa - pb, axis=1)
    return gap, cen


def _bad(ka, pa, kb, pb, env, slack):
    g, c = pair_gap(ka, pa, kb, pb, env)
    return (g < env["gap_m"] + slack) | (c < env["min_center_m"] + slack)


# ------------------------------------------------------------------ staging
def add_staging(path, centre_xy, radius_m, eye_ok, hangar, env, spread_deg=(0, 30, -30, 60, -60, 90, -90, 135, -135, 180),
                push_m=1.5, max_push=4, step_m=0.25, wall_margin=0.15, place_margin_m=0.3, wall_inset_m=2.0, corner_m=8.0):
    """Prepend and append a non-capturing staging point per unit, `radius_m` from the sensed centre, reached by a straight
    leg that `eye_ok(kind, eyes, aims) -> bool array` accepts at every `step_m` sample (sensed-cell rules). Staging points
    keep the envelope gap to each other (pushed outward when not). A bearing whose point would fall outside the walls
    (inset by wall_margin + r_ground + wall_inset_m) is CLAMPED to the wall along that bearing instead of skipped, and
    bearings that end in a hangar corner (both walls within corner_m) are tried last: wall-midpoint bearings first.
    Returns (new path, report)."""
    lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    by = {}
    for q in path:
        by.setdefault(q.sensor_id, []).append(q)
    placed, new, rep = [], list(path), {}
    c = np.asarray(centre_xy, float)[:2]
    route = {}   # every unit's views and straight legs, sampled: a staging point must not sit on another unit's way
    for sid, qs in by.items():
        P = np.array([q.pose[:3, 3] for q in sorted(qs, key=lambda q: q.t)], float)
        smp = [P[:1]]
        for a, b in zip(P, P[1:]):
            n = max(int(math.ceil(np.linalg.norm(b - a) / step_m)), 1)
            smp.append(a + (b - a) * np.linspace(0, 1, n + 1)[1:, None])
        route[sid] = np.vstack(smp)
    for sid in sorted(by):
        qs = sorted(by[sid], key=lambda q: q.t)
        k = kind_of(unit_of(sid))
        r_sid = {}
        for end, q in (("start", qs[0]), ("end", qs[-1])):
            e = np.asarray(q.pose[:3, 3], float)
            b0 = math.atan2(e[1] - c[1], e[0] - c[0]) if np.hypot(*(e[:2] - c)) > 1e-6 else 0.0
            got = None
            for push in range(max_push + 1):
                R = radius_m + push * push_m
                inner_lo = lo[:2] + wall_margin + env["r_ground"] + wall_inset_m
                inner_hi = hi[:2] - wall_margin - env["r_ground"] - wall_inset_m
                cands = []
                for dd in spread_deg:
                    b = b0 + math.radians(dd)
                    u = np.array([math.cos(b), math.sin(b)])
                    with np.errstate(divide="ignore"):
                        room = np.where(u > 1e-9, (inner_hi - c) / u, np.where(u < -1e-9, (inner_lo - c) / u, np.inf))
                    R_eff = min(R, float(room.min()))
                    if R_eff < 1.0:
                        continue
                    s = np.array([c[0] + R_eff * u[0], c[1] + R_eff * u[1], e[2]])
                    corner = bool((np.minimum(s[:2] - lo[:2], hi[:2] - s[:2]) < corner_m).all())
                    cands.append((corner, s))
                cands.sort(key=lambda x: x[0])   # stable: corners last, original bearing order otherwise
                for _, s in cands:
                    if (s[:2] < lo[:2] + wall_margin + env["r_ground"]).any() or (s[:2] > hi[:2] - wall_margin - env["r_ground"]).any():
                        continue
                    if any(_bad(k, s, kp, sp, env, place_margin_m)[0] for kp, sp in placed):
                        continue
                    if any(_bad(k, np.repeat(s[None], len(r), 0), kind_of(unit_of(o)), r, env, place_margin_m).any()
                           for o, r in route.items() if o != sid):
                        continue
                    n = max(int(math.ceil(np.linalg.norm(s - e) / step_m)), 1)
                    smp = e + (s - e) * np.linspace(0, 1, n + 1)[1:, None]  # the view itself was accepted by the planner
                    aim = smp + (s - e) / max(np.linalg.norm(s - e), 1e-9)
                    if not np.all(eye_ok(k, smp, aim)):
                        continue
                    if any(_bad(k, smp, kp, np.repeat(sp[None], len(smp), 0), env, place_margin_m).any() for kp, sp in placed):
                        continue                     # its own leg passes another unit's parked staging point
                    got = s
                    break
                if got is not None:
                    break
            if got is None:
                r_sid[end] = None
                continue
            placed.append((k, got))
            pose = np.eye(4)
            pose[:3, :3] = q.pose[:3, :3]
            pose[:3, 3] = got
            L = float(np.linalg.norm(got - e))
            r_sid[end] = {"xyz": got.tolist(), "leg_m": L}
            if end == "start":  # sits at staging from t=0; the scheduler decides when it leaves
                new.append(dataclasses.replace(q, t=q.t - 1e-6, pose=pose, capturing=False))
            else:
                new.append(dataclasses.replace(q, t=q.t + 1e-6, pose=pose, capturing=False))
        rep[sid] = r_sid
    # staging legs take L/speed: shift each unit so its first view keeps its original time offset after the leg
    return new, rep


def _retime_staging(tracks, speed):
    """Give staging legs their travel time (start leg before the first view, end leg after the last)."""
    for tr in tracks.values():
        if len(tr.points) < 2:
            continue
        T = tr.T0.copy()
        if not tr.points[0].capturing:          # start staging: first view is reached after the leg
            shift = tr.move[0]
            T[1:] += shift + 1e-6
            T[0] = 0.0
        if not tr.points[-1].capturing:         # end staging: leave after the last view's interval
            T[-1] = T[-2] + tr.move[-1]
        tr.T0 = T
        tr.min_dur = np.maximum(np.diff(T), 0.0)
        tr.T = T.copy()


def add_idle_units(path, unit_ids, centre_xy, radius_m, eye_ok, hangar, env, park_z, look_at, push_m=1.5, max_push=6,
                   n_bearings=24, wall_margin=0.15, place_margin_m=0.3, polylines=None, route_step_m=0.1):
    """Units of the fleet that got no view still exist: give each one a parked, non-capturing pose outside the work zone
    (gap to every other unit's COMPLETE route and parking), so the mission, the audit and the playback all carry it.
    The route is every leg of every unit (routed polyline when `polylines` matches, else the chord) sampled every
    `route_step_m`, with half a step added to the margin, so no parking spot lies on or within the separation distance of
    any point of a leg, not just of its path points. park_z: {"crane": z, "ground": z}.
    Returns (new path, report {uid: xyz or None}); None = no spot found (the caller must treat the unit as untracked)."""
    lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    have = {unit_of(q.sensor_id) for q in path}
    c = np.asarray(centre_xy, float)[:2]
    place_margin_m = place_margin_m + route_step_m / 2
    route = {}
    for uid, tr in _build_tracks(path, polylines, 0.0).items():   # speed 0: geometry only
        pts = [tr.P[:1]]
        for wp in tr.legs:
            for a, b in zip(wp, wp[1:]):
                n = max(int(math.ceil(np.linalg.norm(b - a) / route_step_m)), 1)
                pts.append(a + (b - a) * np.linspace(0, 1, n + 1)[1:, None])
        route[uid] = np.vstack(pts)
    new, rep, placed = list(path), {}, []
    for k_i, uid in enumerate(sorted(u for u in unit_ids if u not in have)):
        k = kind_of(uid)
        got = None
        for push in range(max_push + 1):
            R = radius_m + push * push_m
            for j in range(n_bearings):
                b = 2 * math.pi * ((j + 0.5 * k_i) % n_bearings) / n_bearings
                s = np.array([c[0] + R * math.cos(b), c[1] + R * math.sin(b), float(park_z[k])])
                if (s[:2] < lo[:2] + wall_margin + env["r_ground"]).any() or (s[:2] > hi[:2] - wall_margin - env["r_ground"]).any():
                    continue
                if any(_bad(k, np.repeat(s[None], len(r), 0), kind_of(o), r, env, place_margin_m).any() for o, r in route.items()):
                    continue
                if any(_bad(k, s, kp, sp, env, place_margin_m)[0] for kp, sp in placed):
                    continue
                aim = np.array([c[0], c[1], s[2] - (2.0 if k == "crane" else 0.0)])
                if not np.all(eye_ok(k, s[None], aim[None])):
                    continue
                got = (s, aim)
                break
            if got is not None:
                break
        if got is None:
            rep[uid] = None
            continue
        s, aim = got
        placed.append((k, s))
        pose = look_at(s, aim)
        from prototype.planner import PathPoint
        new.append(PathPoint(0.0, pose, uid, False, 0.0))
        new.append(PathPoint(1e-3, pose, uid, False, 0.0))   # stretched to the mission end after scheduling
        rep[uid] = s.tolist()
    return new, rep


def stretch_idle(path, idle_ids, t_end):
    """Hold each idle unit's parked pose to the mission end (its last point's time = t_end)."""
    out = []
    last = {}
    for i, q in enumerate(path):
        if q.sensor_id in idle_ids:
            last[q.sensor_id] = i
    for i, q in enumerate(path):
        out.append(dataclasses.replace(q, t=float(t_end)) if last.get(q.sensor_id) == i else q)
    out.sort(key=lambda q: (q.t, q.sensor_id))
    return out


# ------------------------------------------------------------------ scheduler
def schedule_units(path, polylines, speed, env, dt=0.25, max_delay_s=None, max_backtracks=60, step_s=1.0, retries=3,
                   dwell_s=None):
    """Add waits so every pair of units keeps the envelope gap over time. Units are placed longest first; when some stay
    unresolved the placement is retried with those units first (`retries`), and the attempt with the fewest unresolved
    units (then the shortest makespan) is kept. Returns (new path, report)."""
    best = None
    order = None
    for attempt in range(max(retries, 0) + 1):
        out, rep = _schedule_once(path, polylines, speed, env, dt, max_delay_s, max_backtracks, step_s, order, dwell_s)
        rep["attempt"] = attempt
        key = (rep["n_unresolved"], rep["makespan_after_s"])
        if best is None or key < best[0]:
            best = (key, out, rep)
        if not rep["unresolved"]:
            break
        order = rep["unresolved"] + [u for u in rep["order"] if u not in rep["unresolved"]]
        if order == rep["order"]:
            break
    best[2]["n_attempts"] = attempt + 1
    return best[1], best[2]


def _schedule_once(path, polylines, speed, env, dt, max_delay_s, max_backtracks, step_s, order=None, dwell_s=None):
    tracks = _build_tracks(path, polylines, speed, dwell_s)
    _retime_staging(tracks, speed)
    slack = speed * dt                               # a unit can move this far between grid samples
    if order is None:
        order = sorted(tracks, key=lambda u: (-tracks[u].T[-1], u))  # longest first: it gets no delay
    placed = []                                      # (kind, positions on the dt grid)
    report = {"order": list(order), "delay_s": {}, "n_backtracks": {}, "unresolved": [], "why": {}, "dt_s": dt,
              "step_s": step_s}
    horizon = max(tr.T[-1] for tr in tracks.values())
    if max_delay_s is None:                          # long enough to wait out every other unit's whole mission
        max_delay_s = max(600.0, 2.0 * sum(tr.T[-1] for tr in tracks.values()))

    def conflicts(kind, times, pos):
        bad = np.zeros(len(times), bool)
        idx = np.rint(np.asarray(times) / dt).astype(int)
        for kp, grid in placed:
            q = grid[np.clip(idx, 0, len(grid) - 1)]
            bad |= _bad(kind, pos, kp, q, env, slack)
        return bad

    for uid in order:
        tr = tracks[uid]
        n = len(tr.P)
        T = tr.T0.copy()
        lb = np.full(n, -np.inf)
        k, n_bt, ok = 0, 0, True
        while placed and k < n - 1:
            t_lo = max(T[k] + tr.min_dur[k], lb[k + 1])
            t0 = 0.0 if k == 0 else max(T[k] - tr.dw[k], 0.0)   # at its first point from t = 0; else from arrival
            W = 60.0
            Pk = tr.P[k]

            def first_hit(t_end):
                tw = np.arange(t0, t_end + dt, dt)
                h = conflicts(tr.kind, tw, np.repeat(Pk[None], len(tw), 0))
                return (tw[np.argmax(h)] if h.any() else np.inf), tw, h

            c_k, tw, hit = first_hit(t_lo + W)
            found, cand = None, t_lo
            while cand <= t_lo + max_delay_s:
                arr = max(cand - tr.dw[k + 1], T[k])  # the move ends dwell before the stamped time (0 dwell: collision_log)
                dep = arr - min(tr.move[k], arr - T[k])
                if not np.isfinite(c_k) and dep > t_lo + W - dt:
                    W *= 2
                    c_k, tw, hit = first_hit(t_lo + W)
                    continue
                if dep > c_k:                        # would still be waiting at P[k] when it is hit
                    break
                tm = np.arange(dep, cand + dt, dt)
                Tc = T.copy()
                Tc[k + 1:] += cand - T[k + 1]        # later points move with it (T must stay sorted)
                if not conflicts(tr.kind, tm, tr.pos(tm, Tc)).any():
                    found = cand
                    break
                cand += step_s
            if found is None:
                if k == 0 or n_bt >= max_backtracks:
                    ok = False
                    report["why"][uid] = f"no safe departure from point {k} ({'start' if k == 0 else 'backtrack limit'})"
                    break
                # the wait at P[k] is hit before any safe departure: arrive at P[k] after that episode instead
                after = tw[(tw > c_k) & ~hit] if np.isfinite(c_k) else np.zeros(0)
                lb[k] = after[0] if len(after) else (c_k + dt if np.isfinite(c_k) else T[k] + dt)
                n_bt += 1
                k -= 1
                continue
            T[k + 1:] += found - T[k + 1]            # later points keep their spacing until they are checked
            k += 1
        if ok and placed:                            # the last position is held to the end of every placed unit
            tw = np.arange(T[-1], max(horizon, T[-1]) + 4 * dt, dt)
            if conflicts(tr.kind, tw, np.repeat(tr.P[-1:], len(tw), 0)).any():
                ok = False
                report["why"][uid] = "its last position is hit after it parks"
        tr.T = T
        report["delay_s"][uid] = float(T[-1] - tr.T0[-1])
        report["n_backtracks"][uid] = n_bt
        if not ok:
            report["unresolved"].append(uid)
        placed.append((tr.kind, tr.pos(np.arange(0.0, T[-1] + 2 * dt, dt))))
        horizon = max(horizon, T[-1])
    # The dt grid above is conservative (slack = speed*dt covers the half-step error of both units), but it is not the
    # judge: the exact closest-approach check is. A unit that still violates it is unresolved, never silently accepted.
    _, _, viol = pair_stats(tracks, env)
    pos_in_order = {u: i for i, u in enumerate(report["order"])}
    report["exact_violations"] = [{"units": v["units"], "t": v["t"], "gap_m": v["gap_m"], "center_m": v["center_m"]} for v in viol]
    for v in viol:
        late = max(v["units"], key=lambda u: pos_in_order.get(u, -1))
        if late not in report["unresolved"]:
            report["unresolved"].append(late)
            report["why"][late] = "exact closest-approach check still violates the separation rule"
    report["chord_fallbacks"] = chord_fallbacks(tracks)
    out = []
    for tr in tracks.values():
        for q, t in zip(tr.points, tr.T):
            out.append(dataclasses.replace(q, t=float(t)))
    out.sort(key=lambda q: (q.t, q.sensor_id))
    report["n_unresolved"] = len(report["unresolved"])
    report["makespan_before_s"] = float(max(tr.T0[-1] for tr in tracks.values())) if tracks else 0.0
    report["makespan_after_s"] = float(max(tr.T[-1] for tr in tracks.values())) if tracks else 0.0
    return out, report


# ------------------------------------------------------------------ exact check (closest approach, not sampling)
def chord_fallbacks(tracks):
    """Units whose legs are straight chords although a route was expected: {uid: {"legs": [...], "unrouted": bool}}.
    The model (like collision_log) flies a chord when a polyline is missing or does not contain the leg; this lists it."""
    return {u: {"legs": list(tr.chord_legs), "unrouted": tr.unrouted} for u, tr in sorted(tracks.items())
            if tr.chord_legs or tr.unrouted}


def _minimise_convex(f, idx, iters):
    """Min of a convex f(u, idx) over u in [0, 1] for the intervals idx (ternary search, plus both ends)."""
    lo, hi = np.zeros(len(idx)), np.ones(len(idx))
    for _ in range(iters):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        left = f(m1, idx) < f(m2, idx)
        hi = np.where(left, m2, hi)
        lo = np.where(left, lo, m1)
    u = (lo + hi) / 2
    best, ub = f(u, idx), u
    for e in (np.zeros(len(idx)), np.ones(len(idx))):
        v = f(e, idx)
        better = v < best
        best, ub = np.where(better, v, best), np.where(better, e, ub)
    return best, ub


def _interp3(kt, kp, t):
    return np.stack([np.interp(t, kt, kp[:, j]) for j in range(3)], 1)


def pair_stats(tracks, env, iters=48):
    """Exact closest approach of every unit pair. Each unit is a piecewise-linear, constant-speed-per-segment trajectory
    (UnitTrack.knots); on every time window where both are linear the relative offset is linear in t, the signed gap and
    the centre distance are convex in it (signed distance to a convex set, a norm), so each window is minimised exactly
    (ternary search, 48 steps = 1e-8 of the window). Windows that provably cannot hold the global minimum or a violation
    (1-Lipschitz bound from the midpoint) are skipped. Returns (pairs, worst, violations)."""
    ids = sorted(tracks)
    kn = {u: tracks[u].knots() for u in ids}
    pairs, worst, viol = {}, None, []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            ka, kb = tracks[a].kind, tracks[b].kind
            (ta, pa), (tb, pb) = kn[a], kn[b]
            U = np.unique(np.r_[ta, tb])
            h = np.diff(U)
            keep = h > 1e-9
            t0, h = U[:-1][keep], h[keep]
            if not len(t0):
                t0, h = np.array([0.0]), np.array([1e-3])
            A1, A3 = _interp3(ta, pa, t0 + h / 4), _interp3(ta, pa, t0 + 3 * h / 4)
            B1, B3 = _interp3(tb, pb, t0 + h / 4), _interp3(tb, pb, t0 + 3 * h / 4)
            Da, Db = (A3 - A1) * 2, (B3 - B1) * 2                  # displacement over the window
            As, Bs = A1 - Da / 4, B1 - Db / 4
            half = np.linalg.norm(Da - Db, axis=1) / 2             # |offset change| / 2: Lipschitz slack from the midpoint

            def at(u, idx):
                return As[idx] + Da[idx] * u[:, None], Bs[idx] + Db[idx] * u[:, None]

            def fg(u, idx):
                return pair_gap(ka, *at(u, idx)[:1], kb, at(u, idx)[1], env)[0]

            def fc(u, idx):
                return pair_gap(ka, *at(u, idx)[:1], kb, at(u, idx)[1], env)[1]

            allx = np.arange(len(t0))
            half_u = np.full(len(t0), 0.5)
            gm, cm = fg(half_u, allx), fc(half_u, allx)
            out = {}
            for name, f, mid, thr in (("g", fg, gm, env["gap_m"]), ("c", fc, cm, env["min_center_m"])):
                lb = mid - half
                sel = np.flatnonzero(lb <= max(float(mid.min()), thr))
                best, ub = np.full(len(t0), np.inf), np.full(len(t0), 0.5)
                v, u = _minimise_convex(f, sel, iters)
                best[sel], ub[sel] = v, u
                out[name] = (best, ub)
            (gmin, ug), (cmin, uc) = out["g"], out["c"]
            bad = (gmin < env["gap_m"]) | (cmin < env["min_center_m"])
            k = int(np.argmin(gmin))
            name = "-".join(sorted((ka, kb)))
            p = pairs.setdefault(name, {"n_pairs": 0, "min_gap_m": None, "min_center_m": None, "n_violation_samples": 0,
                                        "n_violation_intervals": 0})
            p["n_pairs"] += 1
            p["min_gap_m"] = float(gmin[k]) if p["min_gap_m"] is None else min(p["min_gap_m"], float(gmin[k]))
            p["min_center_m"] = float(cmin.min()) if p["min_center_m"] is None else min(p["min_center_m"], float(cmin.min()))
            p["n_violation_samples"] += int(bad.sum())
            p["n_violation_intervals"] += int(bad.sum())
            tk = float(t0[k] + ug[k] * h[k])
            ck = float(fc(np.array([ug[k]]), np.array([k]))[0])
            if worst is None or gmin[k] < worst["gap_m"]:
                worst = {"units": [a, b], "t": tk, "gap_m": float(gmin[k]), "center_m": ck}
            if bad.any():
                score = np.where(bad, np.minimum(gmin - env["gap_m"], cmin - env["min_center_m"]), np.inf)
                w = int(np.argmin(score))
                uw = ug[w] if gmin[w] - env["gap_m"] <= cmin[w] - env["min_center_m"] else uc[w]
                viol.append({"units": [a, b], "t": float(t0[w] + uw * h[w]), "gap_m": float(gmin[w]),
                             "center_m": float(cmin[w]), "n_intervals": int(bad.sum())})
    return pairs, worst, viol


def separation_report(path, polylines, speed, env, dt=0.25, expected_units=None, parked=None, schedule=None,
                      dwell_s=None):
    """Exact minimum gap and centre distance per pair type over the whole mission (closest approach per time window, not
    grid samples; dt is only echoed) and whether the mission is safe to fly.

    ok is False when ANY of: a pair violates the rule (unresolved_conflicts); an expected unit has no valid track
    (untracked_units: not in the path, no finite positions, or parked[uid] is None); a unit could not be parked
    (parking_failed); the scheduler left a unit unresolved (unresolved_units, from `schedule`).
    expected_units: every configured unit id (integration: fleet ids). parked: add_idle_units report. schedule:
    schedule_units report. dwell_s: the dwell model used by schedule_units. Without them the check covers the path only.
    n_violation_samples is kept for compatibility and now counts violating time windows (same as n_violation_intervals).
    chord_fallbacks lists legs flown as straight chords because no polyline contained them."""
    tracks = _build_tracks(path, polylines, speed, dwell_s)
    pairs, worst, viol = pair_stats(tracks, env)
    untracked = {u for u in (expected_units or []) if u not in tracks}
    untracked |= {u for u, tr in tracks.items() if not np.isfinite(tr.P).all() or not np.isfinite(tr.T).all()}
    parking_failed = sorted(u for u, v in (parked or {}).items() if v is None)
    untracked |= set(parking_failed)
    unresolved_units = sorted({unit_of(u) for u in (schedule or {}).get("unresolved", [])})
    n_bad = sum(p["n_violation_intervals"] for p in pairs.values())
    cf = chord_fallbacks(tracks)
    reasons = (["pair violates the separation rule"] * bool(viol) + ["unit has no valid track"] * bool(untracked)
               + ["parking impossible"] * bool(parking_failed) + ["scheduler left a unit unresolved"] * bool(unresolved_units))
    return {"n_units": len(tracks), "pairs": pairs, "n_violation_samples": n_bad, "n_violation_intervals": n_bad,
            "ok": not reasons, "reasons": reasons, "worst": worst,
            "untracked_units": sorted(untracked), "parking_failed": parking_failed,
            "unresolved_conflicts": viol, "unresolved_units": unresolved_units,
            "chord_fallbacks": cf, "n_chord_fallback_legs": sum(len(v["legs"]) for v in cf.values()),
            "unrouted_units": sorted(u for u, v in cf.items() if v["unrouted"]),
            "method": "exact closest approach per linear time window",
            "rule": {"gap_m": env["gap_m"], "min_center_m": env["min_center_m"], "r_crane": env["r_crane"],
                     "r_ground": env["r_ground"]}, "dt_s": dt}