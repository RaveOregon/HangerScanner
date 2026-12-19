"""Battery model for every battery-powered unit (Rule 3).

Pure functions, no simulator imports. Specs live in cfg["battery"]["units"] (config/medium_h.json, small.json).
Power model per unit, constant in each phase:
    drive   : drive_w   + n_sensors * sensor_active_w
    capture : hold_w    + n_sensors * sensor_active_w     (platform stopped, sensor on)
    idle    : idle_w    + n_sensors * sensor_idle_w
Usable energy = capacity_wh * (1 - reserve_frac). When it is spent the unit swaps a pack (if swap_s and spare packs)
or charges back to full (charge_h scaled by the depth recharged, linear charge [E]) and the mission clock grows.
Mains units (crane head, tracker on its AC adapter) never deplete.

shortcut: constant power per phase and linear charging; no Peukert, temperature or cell ageing. Upgrade when a
datasheet discharge curve exists. Values tagged [E] in config are estimates, not datasheet numbers.
"""
from __future__ import annotations

PHASES = ("drive", "capture", "idle")


def _power_w(spec: dict, n_sensors: int) -> dict:
    s = n_sensors * spec.get("sensor_active_w", 0.0)
    return {"drive": spec.get("drive_w", 0.0) + s,
            "capture": spec.get("hold_w", spec.get("idle_w", 0.0)) + s,
            "idle": spec.get("idle_w", 0.0) + n_sensors * spec.get("sensor_idle_w", 0.0)}


def runtime_h(spec: dict, n_sensors: int = 0, phase: str = "drive") -> float:
    """Hours from full to the reserve at constant `phase` power. inf for mains units."""
    if spec.get("mains"):
        return float("inf")
    p = _power_w(spec, n_sensors)[phase]
    return float("inf") if p <= 0 else spec["capacity_wh"] * (1 - spec.get("reserve_frac", 0.2)) / p


def unit_battery(spec: dict, n_sensors: int, drive_s: float, capture_s: float, idle_s: float,
                 start_soc: float = 1.0) -> dict:
    """State of charge over one unit's timeline, run in the order drive, capture, idle.

    Returns soc_trace [(t_s, soc)] (t_s is mission time including service stops), energy_wh, service_events
    [{t_s, kind: swap|charge, duration_s}], needs_service, added_time_s, final_soc, min_soc."""
    if min(drive_s, capture_s, idle_s) < 0:
        raise ValueError("durations must be >= 0")
    busy = drive_s + capture_s + idle_s
    if spec.get("mains"):
        return {"mains": True, "soc_trace": [(0.0, 1.0), (busy, 1.0)], "energy_wh": 0.0, "service_events": [],
                "needs_service": False, "added_time_s": 0.0, "final_soc": 1.0, "min_soc": 1.0}
    cap = float(spec["capacity_wh"])
    reserve = float(spec.get("reserve_frac", 0.2))
    power = _power_w(spec, n_sensors)
    soc, t, used, added = float(start_soc), 0.0, 0.0, 0.0
    trace, events = [(0.0, soc)], []
    swap_s, spares = spec.get("swap_s"), int(spec.get("spare_packs", 0))
    for phase, dur in zip(PHASES, (drive_s, capture_s, idle_s)):
        left, p = float(dur), power[phase]
        while left > 1e-9:
            if p <= 0:
                t += left
                break
            avail_s = max(soc - reserve, 0.0) * cap / p * 3600.0
            step = min(left, avail_s)
            soc -= p * step / 3600.0 / cap
            used += p * step / 3600.0
            t += step
            left -= step
            trace.append((t, soc))
            if left > 1e-9:  # reserve reached with work left: swap or charge
                if swap_s is not None and spares > 0:
                    spares -= 1
                    kind, d = "swap", float(swap_s)
                else:
                    kind, d = "charge", float(spec["charge_h"]) * 3600.0 * (1.0 - soc)
                events.append({"t_s": t, "kind": kind, "duration_s": d})
                t += d
                added += d
                soc = 1.0
                trace.append((t, soc))
    return {"mains": False, "soc_trace": trace, "energy_wh": used, "service_events": events,
            "needs_service": bool(events), "added_time_s": added, "final_soc": soc,
            "min_soc": min(s for _, s in trace)}


def carrier_of(sensor_id: str) -> str:
    """'ground4.s1' -> 'ground4'; 'crane0.s0' -> 'crane0'."""
    return sensor_id.split(".")[0]


def mission_battery(cfg: dict, unit_busy_s: dict, sensors_per_carrier: dict | None = None,
                    capture_fraction: float | None = None) -> dict:
    """Battery effect on the mission clock.

    unit_busy_s: busy seconds per sensor id (integration._unit_times(path)); sensors of one carrier are merged
    by max. sensors_per_carrier: {carrier id: n sensors}; default counts the ids seen. capture_fraction: share
    of busy time spent stopped capturing; default cfg["battery"]["capture_fraction"].
    Returns {per_unit, makespan_before_s, makespan_after_s, added_time_s}. Mission time grows by added_time_s."""
    b = cfg.get("battery")
    if not b:
        return {"per_unit": {}, "makespan_before_s": max(unit_busy_s.values(), default=0.0),
                "makespan_after_s": max(unit_busy_s.values(), default=0.0), "added_time_s": 0.0}
    cf = b.get("capture_fraction", 0.4) if capture_fraction is None else capture_fraction
    busy, count = {}, {}
    for sid, t in unit_busy_s.items():
        c = carrier_of(sid)
        busy[c] = max(busy.get(c, 0.0), float(t))
        count[c] = count.get(c, 0) + 1
    count = sensors_per_carrier or count
    out = {}
    for c, t in busy.items():
        kind = "crane_head" if c.startswith("crane") else "ground_bot"
        r = unit_battery(b["units"][kind], count.get(c, 1), t * (1 - cf), t * cf, 0.0)
        r["busy_s"] = t
        r["total_s"] = t + r["added_time_s"]
        out[c] = r
    before = max((t for t in busy.values()), default=0.0)
    after = max((r["total_s"] for r in out.values()), default=0.0)
    return {"per_unit": out, "makespan_before_s": before, "makespan_after_s": after,
            "added_time_s": after - before}


def summary(bat: dict) -> dict:
    """mission_battery() result without the soc_trace arrays, for run_log.json."""
    per = {c: {k: v for k, v in r.items() if k != "soc_trace"} for c, r in bat["per_unit"].items()}
    return {**{k: v for k, v in bat.items() if k != "per_unit"}, "per_unit": per}
