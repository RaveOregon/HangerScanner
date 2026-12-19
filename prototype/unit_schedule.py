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


class UnitTrack:
    """One unit: its points (time order), the leg geometry between them and the minimum interval durations."""

    def __init__(self, uid, points, poly, speed):
        self.uid, self.kind = uid, kind_of(uid)
        self.points = sorted(points, key=lambda q: q.t)
        self.P = np.array([np.asarray(q.pose[:3, 3], float) for q in self.points])
        self.T0 = np.array([q.t for q in self.points], float)
        self.legs, self.cum, self.move = [], [], []
        cursor = 0
        for a, b in zip(self.P, self.P[1:]):
            wp, cursor = _sub_polyline(poly, cursor, a, b)
            wp = np.asarray(wp, float)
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
        a, b = T[kk], T[kk + 1]
        mv = np.minimum(np.asarray(self.move)[kk], np.maximum(b - a, 0.0))
        out[idx] = self.P[kk]
        moving = (t[idx] >= b - mv) & (mv > 1e-12)
        if moving.any():
            for j in np.unique(kk[moving]):
                sel = idx[moving & (kk == j)]
                bj = T[j + 1]
                mj = min(self.move[j], max(bj - T[j], 0.0))
                out[sel] = self.leg_pos(j, (t[sel] - (bj - mj)) / mj)
        return out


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
                push_m=1.5, max_push=4, step_m=0.25, wall_margin=0.15, place_margin_m=0.3):
    """Prepend and append a non-capturing staging point per unit, `radius_m` from the sensed centre, reached by a straight
    leg that `eye_ok(kind, eyes, aims) -> bool array` accepts at every `step_m` sample (sensed-cell rules). Staging points
    keep the envelope gap to each other (pushed outward when not). Returns (new path, report)."""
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
                for dd in spread_deg:
                    b = b0 + math.radians(dd)
                    s = np.array([c[0] + R * math.cos(b), c[1] + R * math.sin(b), e[2]])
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
                   n_bearings=24, wall_margin=0.15, place_margin_m=0.3):
    """Units of the fleet that got no view still exist: give each one a parked, non-capturing pose outside the work zone
    (gap to every other unit's route and parking), so the mission, the audit and the playback all carry it.
    park_z: {"crane": z, "ground": z}. Returns (new path, report {uid: xyz or None})."""
    lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    have = {unit_of(q.sensor_id) for q in path}
    c = np.asarray(centre_xy, float)[:2]
    route = {}
    for q in path:
        route.setdefault(unit_of(q.sensor_id), []).append(np.asarray(q.pose[:3, 3], float))
    route = {u: np.array(v) for u, v in route.items()}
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
def schedule_units(path, polylines, speed, env, dt=0.25, max_delay_s=None, max_backtracks=60, step_s=1.0, retries=3):
    """Add waits so every pair of units keeps the envelope gap over time. Units are placed longest first; when some stay
    unresolved the placement is retried with those units first (`retries`), and the attempt with the fewest unresolved
    units (then the shortest makespan) is kept. Returns (new path, report)."""
    best = None
    order = None
    for attempt in range(max(retries, 0) + 1):
        out, rep = _schedule_once(path, polylines, speed, env, dt, max_delay_s, max_backtracks, step_s, order)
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


def _schedule_once(path, polylines, speed, env, dt, max_delay_s, max_backtracks, step_s, order=None):
    by = {}
    for q in path:
        by.setdefault(unit_of(q.sensor_id), []).append(q)
    polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
    tracks = {}
    for uid, qs in by.items():
        poly = polys.get(qs[0].sensor_id)
        if poly is None:
            poly = next((v for k, v in polys.items() if unit_of(k) == uid), None)
        tracks[uid] = UnitTrack(uid, qs, poly, speed)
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
            t0 = 0.0 if k == 0 else T[k]             # a unit sits at its first point from t = 0
            W = 60.0
            Pk = tr.P[k]

            def first_hit(t_end):
                tw = np.arange(t0, t_end + dt, dt)
                h = conflicts(tr.kind, tw, np.repeat(Pk[None], len(tw), 0))
                return (tw[np.argmax(h)] if h.any() else np.inf), tw, h

            c_k, tw, hit = first_hit(t_lo + W)
            found, cand = None, t_lo
            while cand <= t_lo + max_delay_s:
                m = min(tr.move[k], cand - T[k])     # collision_log: move during the last min(dur, L/speed)
                dep = cand - m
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
    out = []
    for tr in tracks.values():
        for q, t in zip(tr.points, tr.T):
            out.append(dataclasses.replace(q, t=float(t)))
    out.sort(key=lambda q: (q.t, q.sensor_id))
    report["n_unresolved"] = len(report["unresolved"])
    report["makespan_before_s"] = float(max(tr.T0[-1] for tr in tracks.values())) if tracks else 0.0
    report["makespan_after_s"] = float(max(tr.T[-1] for tr in tracks.values())) if tracks else 0.0
    return out, report


# ------------------------------------------------------------------ check (same model as the scheduler and the audit)
def separation_report(path, polylines, speed, env, dt=0.25):
    """Minimum gap and centre distance per pair type over the whole mission, and the grid samples that break the rule."""
    by = {}
    for q in path:
        by.setdefault(unit_of(q.sensor_id), []).append(q)
    polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
    tracks = {}
    for uid, qs in by.items():
        poly = polys.get(qs[0].sensor_id)
        if poly is None:
            poly = next((v for k, v in polys.items() if unit_of(k) == uid), None)
        tracks[uid] = UnitTrack(uid, qs, poly, speed)
    ids = sorted(tracks)
    H = max((tr.T[-1] for tr in tracks.values()), default=0.0)
    ts = np.arange(0.0, H + dt, dt)
    pos = {u: tracks[u].pos(ts) for u in ids}
    pairs = {}
    worst = None
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            ka, kb = tracks[a].kind, tracks[b].kind
            g, c = pair_gap(ka, pos[a], kb, pos[b], env)
            name = "-".join(sorted((ka, kb)))
            bad = (g < env["gap_m"]) | (c < env["min_center_m"])
            p = pairs.setdefault(name, {"n_pairs": 0, "min_gap_m": None, "min_center_m": None, "n_violation_samples": 0})
            p["n_pairs"] += 1
            k = int(np.argmin(g))
            p["min_gap_m"] = float(g[k]) if p["min_gap_m"] is None else min(p["min_gap_m"], float(g[k]))
            p["min_center_m"] = float(c.min()) if p["min_center_m"] is None else min(p["min_center_m"], float(c.min()))
            p["n_violation_samples"] += int(bad.sum())
            if worst is None or g[k] < worst["gap_m"]:
                worst = {"units": [a, b], "t": float(ts[k]), "gap_m": float(g[k]), "center_m": float(c[k])}
    n_bad = sum(p["n_violation_samples"] for p in pairs.values())
    return {"n_units": len(ids), "pairs": pairs, "n_violation_samples": n_bad, "ok": n_bad == 0, "worst": worst,
            "rule": {"gap_m": env["gap_m"], "min_center_m": env["min_center_m"], "r_crane": env["r_crane"],
                     "r_ground": env["r_ground"]}, "dt_s": dt}
