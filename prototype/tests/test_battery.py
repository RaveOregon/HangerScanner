"""Analytic tests for prototype/battery.py. No simulator, no mission."""
import json
import math
from pathlib import Path

import pytest

from prototype import battery

CFG = json.loads((Path(__file__).resolve().parents[1] / "config" / "medium_h.json").read_text(encoding="utf-8"))
SPEC = {"capacity_wh": 100.0, "drive_w": 100.0, "hold_w": 50.0, "idle_w": 10.0, "sensor_active_w": 0.0,
        "sensor_idle_w": 0.0, "reserve_frac": 0.2, "charge_h": 2.0, "swap_s": None, "spare_packs": 0}


def test_runtime_hours():
    assert battery.runtime_h(SPEC, 0, "drive") == pytest.approx(0.8)  # 80 Wh usable / 100 W
    assert battery.runtime_h({**SPEC, "sensor_active_w": 20.0}, 2, "drive") == pytest.approx(80 / 140)


def test_no_service_and_soc_value():
    r = battery.unit_battery(SPEC, 0, 1800.0, 0.0, 0.0)  # 0.5 h * 100 W = 50 Wh
    assert not r["needs_service"] and r["added_time_s"] == 0
    assert r["final_soc"] == pytest.approx(0.5) and r["energy_wh"] == pytest.approx(50.0)


def test_charge_event_added_time():
    r = battery.unit_battery(SPEC, 0, 3600.0, 0.0, 0.0)  # drains to 20% at 0.8 h, 0.2 h left
    (e,) = r["service_events"]
    assert e["kind"] == "charge" and e["t_s"] == pytest.approx(0.8 * 3600)
    assert e["duration_s"] == pytest.approx(2.0 * 3600 * 0.8)  # 20% -> 100%
    assert r["added_time_s"] == pytest.approx(5760.0)
    assert r["final_soc"] == pytest.approx(1 - 0.2 * 100 / 100)  # 0.2 h at 100 W after full


def test_swap_instead_of_charge():
    r = battery.unit_battery({**SPEC, "swap_s": 120.0, "spare_packs": 1}, 0, 3600.0, 0.0, 0.0)
    assert [e["kind"] for e in r["service_events"]] == ["swap"] and r["added_time_s"] == 120.0


def test_phases_use_own_power():
    r = battery.unit_battery(SPEC, 0, 0.0, 3600.0, 3600.0)  # 50 Wh capture then 10 Wh idle
    assert r["energy_wh"] == pytest.approx(60.0) and not r["needs_service"]


def test_mains_never_depletes():
    r = battery.unit_battery({"mains": True}, 3, 1e6, 1e6, 1e6)
    assert r["added_time_s"] == 0 and r["final_soc"] == 1.0
    assert math.isinf(battery.runtime_h({"mains": True}))


def test_negative_duration_rejected():
    with pytest.raises(ValueError):
        battery.unit_battery(SPEC, 0, -1.0, 0.0, 0.0)


def test_mission_battery_h_47_min_needs_no_service():
    busy = {"crane0.s0": 2820.0, "ground0": 2700.0, "ground4.s0": 2820.0, "ground4.s1": 2820.0}
    r = battery.mission_battery(CFG, busy)
    assert r["added_time_s"] == 0 and r["makespan_after_s"] == 2820.0
    assert set(r["per_unit"]) == {"crane0", "ground0", "ground4"}


def test_mission_battery_long_run_adds_time():
    cfg = json.loads(json.dumps(CFG))
    cfg["battery"]["units"]["ground_bot"]["capacity_wh"] = 100.0  # tiny pack forces a charge
    r = battery.mission_battery(cfg, {"ground0": 3600.0, "crane0.s0": 3000.0})
    assert r["added_time_s"] > 0 and r["makespan_after_s"] == pytest.approx(3600.0 + r["added_time_s"])


def test_config_blocks_present_and_ground_runtime_beats_mission():
    for f in ("medium_h", "small"):
        c = json.loads((Path(__file__).resolve().parents[1] / "config" / f"{f}.json").read_text(encoding="utf-8"))
        u = c["battery"]["units"]
        assert set(u) == {"ground_bot", "crane_head", "tls", "tracker"}
        assert battery.runtime_h(u["ground_bot"], 2, "drive") > 47 / 60
