"""Post-run battery report (Rule 3). Reads the planned path of a finished run, applies battery.py with cfg["battery"],
writes battery_report.json next to cloud.ply. No simulator or integration import; a failure never fails the run.

Per unit: energy_wh, final_soc (after any swap/charge), min_soc, needs_service (over budget), added_time_s.
shortcut: busy time split drive/capture by cfg battery.capture_fraction, not from the real dwell times; upgrade when
the trajectory carries per-pose dwell. Power numbers are [E] estimates, see battery.py.
"""
from __future__ import annotations

import json
from pathlib import Path

from prototype import battery


def unit_times(path) -> dict:
    """Busy seconds per sensor id: last pose time (same rule as integration._unit_times)."""
    t1 = {}
    for q in path:
        t1[q.sensor_id] = max(t1.get(q.sensor_id, q.t), q.t)
    return {k: t1[k] for k in sorted(t1)}


def build_report(cfg: dict, unit_busy_s: dict) -> dict:
    b = cfg.get("battery")
    if not b:
        return {"schema": "hangerscanner.battery_report/1", "note": "no battery block in config", "units": {},
                "n_over_budget": 0, "added_time_s": 0.0}
    bat = battery.mission_battery(cfg, unit_busy_s)
    units = {}
    for c, r in bat["per_unit"].items():
        units[c] = {"mains": r["mains"], "busy_s": r["busy_s"], "energy_wh": round(r["energy_wh"], 2),
                    "final_soc": round(r["final_soc"], 4), "min_soc": round(r["min_soc"], 4),
                    "needs_service": r["needs_service"], "over_budget": r["needs_service"],
                    "service_events": r["service_events"], "added_time_s": round(r["added_time_s"], 1)}
    return {"schema": "hangerscanner.battery_report/1", "units": units,
            "n_over_budget": sum(u["over_budget"] for u in units.values()),
            "makespan_before_s": bat["makespan_before_s"], "makespan_after_s": bat["makespan_after_s"],
            "added_time_s": round(bat["added_time_s"], 1),
            "note": "[E] estimates; drive/capture split by capture_fraction"}


def write_battery_report(out_dir, path, cfg: dict) -> Path:
    f = Path(out_dir) / "battery_report.json"
    f.write_text(json.dumps(build_report(cfg, unit_times(path)), indent=1), encoding="utf-8")
    return f
