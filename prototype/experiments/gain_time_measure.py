"""Before/after for the gain-per-second pick and the rate stop (one run_small process at a time).
Usage: python prototype/experiments/gain_time_measure.py <shape> <tag> [crane_rate] [ground_rate]
  shape: a key of crane_speed_measure.SHAPES or 'aircraft'.  tag 'off' = gain_per_second.enabled false (old pick by cell count);
  'on' = default config; any other tag = gain_per_second on with the two rate-stop fractions (of each unit's best first-pick rate) given.
Writes prototype/outputs/crane_speed/<tag>_<shape>/ and prints one JSON row. Not a test; outputs are never under tests/."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import crane_speed_measure as M  # noqa: E402

OUT = M.OUT
M.SHAPES["aircraft"] = ("prototype/experiments/aircraft_scene.stl", 1)


def cfg_for(tag, crane_rate, ground_rate):
    c = json.load(open(ROOT / "prototype/config/medium_h.json"))
    g = c.setdefault("coverage_planner", {}).setdefault("gain_per_second", {})
    g["enabled"] = tag != "off"
    if tag not in ("off", "on"):
        g["rate_stop_frac"] = {"crane": crane_rate, "ground": ground_rate}
    p = OUT / f"medium_h_{tag}.json"
    p.write_text(json.dumps(c, indent=1))
    return str(p.relative_to(ROOT))


def row(shape, tag, crane_rate=0.0, ground_rate=0.0):
    src, k = M.SHAPES[shape]
    stl = M.scaled(shape, src, k)
    r = M.one(shape, stl, cfg_for(tag, crane_rate, ground_rate), tag)
    d = OUT / f"{tag}_{shape}"
    try:
        plan = next(e for e in json.load(open(d / "run_log.json")) if e["event"] == "plan")
        r["ground_time_s"] = max((v["time_s"] for kk, v in plan["units"].items() if kk.startswith("ground")), default=0.0)
        gt = (plan["coverage"] or {}).get("gain_time")
        if gt:
            r["dropped_tail"] = {kk: gt[kk]["dropped_tail"] for kk in ("crane", "ground")}
    except Exception as e:
        r["log_error"] = repr(e)
    return r


if __name__ == "__main__":
    shape, tag = sys.argv[1], sys.argv[2]
    cr = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    gr = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
    print(json.dumps({"shape": shape, "tag": tag, **row(shape, tag, cr, gr)}), flush=True)
