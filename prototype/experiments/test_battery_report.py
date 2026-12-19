import json
from pathlib import Path

from prototype import battery_report

CFG = json.loads((Path(__file__).resolve().parents[1] / "config" / "small.json").read_text(encoding="utf-8"))


def test_over_budget_unit_is_flagged():
    busy = {"ground0.s0": 6 * 3600.0, "ground1.s0": 600.0, "crane0.s0": 6 * 3600.0}
    r = battery_report.build_report(CFG, busy)
    assert r["units"]["ground0"]["over_budget"] and r["units"]["ground0"]["added_time_s"] > 0
    assert not r["units"]["ground1"]["over_budget"] and r["units"]["ground1"]["energy_wh"] > 0
    assert not r["units"]["crane0"]["over_budget"]  # mains
    assert r["n_over_budget"] == 1


def test_write_from_path(tmp_path):
    class Q:  # only sensor_id and t are read
        def __init__(s, sid, t):
            s.sensor_id, s.t = sid, t
    f = battery_report.write_battery_report(tmp_path, [Q("ground0.s0", 60.0), Q("ground0.s0", 120.0)], CFG)
    assert json.loads(f.read_text(encoding="utf-8"))["units"]["ground0"]["busy_s"] == 120.0
