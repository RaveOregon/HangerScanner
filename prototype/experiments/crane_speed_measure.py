"""Before/after table for the crane head footprint credit (one run_small process at a time, small shapes only).
Usage: python prototype/experiments/crane_speed_measure.py  (writes prototype/outputs/crane_speed/table.json)
old = medium_h.json with coverage_planner.credit_full_head=false (one footprint per crane pose); new = unchanged."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "prototype" / "outputs" / "crane_speed"
SHAPES = {"cube": ("prototype/outputs/h_smoke/cube.stl", 1), "table": ("prototype/outputs/three_stl/table_yaw33.stl", 1),
          "lshape": ("prototype/outputs/three_stl/lshape_yaw-20.stl", 1),
          "pole": ("prototype/outputs/three_stl/pole_yaw71.stl", 1), "cave": ("prototype/outputs/crane_speed/cave.stl", 1),
          "table_x3": ("prototype/outputs/three_stl/table_yaw33.stl", 3),
          "lshape_x3": ("prototype/outputs/three_stl/lshape_yaw-20.stl", 3),
          "cave_x3": ("prototype/outputs/crane_speed/cave.stl", 3)}


def scaled(name, src, k):
    if k == 1:
        return src
    import trimesh
    m = trimesh.load(ROOT / src)
    m.apply_scale(k)
    dst = OUT / f"{name}.stl"
    m.export(dst)
    return str(dst.relative_to(ROOT))


def one(name, stl, cfg, tag):
    d = OUT / f"{tag}_{name}"
    r = subprocess.run([sys.executable, "prototype/run_small.py", "--stl", stl, "--output-dir", str(d), "--config", cfg,
                        "--mode", "stop_and_go", "--max-rays", "3000", "--seed", "11"], cwd=ROOT, capture_output=True, text=True)
    row = {"exit": r.returncode}
    try:
        log = json.load(open(d / "run_log.json"))
        plan = next(e for e in log if e["event"] == "plan")
        cr = {k: v for k, v in plan["units"].items() if k.startswith("crane")}
        sc = json.load(open(d / "score.json"))
        cl = json.load(open(d / "collision_log.json"))["summary"]
        row.update(crane_poses=sum(v["n_views"] for v in cr.values()), ground_views=plan["n_ground_views"],
                   crane_routed_m=round(sum(v["routed_length_m"] for v in cr.values()), 2),
                   crane_turns=sum(v["n_turns"] for v in cr.values()),
                   crane_time_s=max((v["time_s"] for v in cr.values()), default=0.0), makespan_s=round(plan["full_path_time_s"], 1),
                   c3=round(sc["coverage_3mm"], 4), c100=round(sc["coverage_100mm"], 4), unplanned=cl["n_unplanned"],
                   planner_cov=round(plan["coverage_after_gate"]["covered_frac"], 4))
    except Exception as e:  # report, keep going
        row["error"] = repr(e)
    return row


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    res = {}
    for name, (src, k) in SHAPES.items():
        stl = scaled(name, src, k)
        res[name] = {"old": one(name, stl, "prototype/outputs/crane_speed/medium_h_old.json", "old"),
                     "new": one(name, stl, "prototype/config/medium_h.json", "new")}
        print(name, json.dumps(res[name]), flush=True)
    (OUT / "table.json").write_text(json.dumps(res, indent=1))
