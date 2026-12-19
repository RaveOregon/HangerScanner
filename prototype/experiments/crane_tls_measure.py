"""Crane TLS measurement: base (no crane TLS) vs ONE (one RTC360 on the crane for search and fine scan) vs TWO (a second
RTC360 stays on the ground for the search). One run_small process at a time, --max-rays 3000, memory checked before each run.

Run from a worktree with the crane_tls patch applied (it needs crane_tls.enabled in the config):
    python prototype/experiments/crane_tls_measure.py --out prototype/experiments/results/crane_tls_measure.json
It writes derived configs crane_tls_cfg_{base,one,two}.json next to the output (config copies with crane_tls.enabled /
dedicated_unit set; nothing else changes) and one output dir per run under prototype/outputs/tlscrane/.
Writes nothing under prototype/tests."""
import argparse
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VARIANTS = {"base": (False, False, {}), "one": (True, False, {}), "two": (True, True, {}),
            "one_low": (True, False, {"search_height_m": 1.5})}   # ONE with the crane lowered to the ground search height
SHAPES = ["small_cube_x1", "flat_plate_x1", "table_overhang_x2", "L_shape_x2", "tall_pole_x2"]
MIN_FREE_GB = 2.5


def free_gb():
    class MS(ctypes.Structure):
        _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                    ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                    ("ae", ctypes.c_ulonglong)]
    m = MS()
    m.l = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ap / 2 ** 30


def one(shape, variant, cfgs, outroot, extra):
    while free_gb() < MIN_FREE_GB:          # never start a run below the memory gate
        print(f"waiting: {free_gb():.2f} GB free", flush=True)
        time.sleep(30)
    d = outroot / f"{variant}_{Path(shape).stem}"
    arg = ["--stl", shape] if shape.endswith(".stl") else ["--object", shape]
    t = time.time()
    r = subprocess.run([sys.executable, "prototype/run_small.py", *arg, "--output-dir", str(d), "--config", str(cfgs[variant]),
                        "--mode", "stop_and_go", "--max-rays", "3000", "--seed", "11", *extra], cwd=ROOT, capture_output=True, text=True)
    row = {"shape": Path(shape).stem, "variant": variant, "exit": r.returncode, "wall_s": round(time.time() - t), "free_gb_after": round(free_gb(), 2)}
    try:
        log = json.load(open(d / "run_log.json"))
        row["found"] = next(e for e in log if e["event"] == "search")["found"]
        plan = next(e for e in log if e["event"] == "plan")
        done = next(e for e in log if e["event"] == "done")["result"]
        cr = {k: v for k, v in plan["units"].items() if k.startswith("crane")}
        ct = (plan.get("crane_tls") or {})
        row.update(crane_tls_stops=ct.get("n_stops", 0), crane_views_all=sum(v["n_views"] for v in cr.values()),
                   crane_time_s=max((v["time_s"] for v in cr.values()), default=0.0), ground_views=plan["n_ground_views"],
                   search_time_s=(done.get("crane_tls") or {}).get("search_time_s", done["time_terms_s"]["serial_search_plan_register"]),
                   total_time_s=round(done["total_time_s"], 1),
                   tls_cells_covered=ct.get("n_covered"), n_cells=ct.get("n_cells"),
                   planner_cov=round(plan["coverage_after_gate"]["covered_frac"], 4))
        row["crane_mplus_views"] = row["crane_views_all"] - row["crane_tls_stops"]
        sc = json.load(open(d / "score.json"))
        row.update(c3=round(sc["coverage_3mm"], 4), c100=round(sc["coverage_100mm"], 4))
        row["unplanned_contacts"] = json.load(open(d / "collision_log.json"))["summary"]["n_unplanned"]
        caps = (done.get("crane_tls") or {}).get("captures") or []
        row["tls_density_scale"] = [round(c["density_scale"], 2) for c in caps]
    except Exception as e:                       # report and keep going
        row["error"] = repr(e)
        row["stderr_tail"] = r.stderr[-300:]
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default="prototype/config/medium_h.json")
    ap.add_argument("--shapes", nargs="+", default=SHAPES)
    ap.add_argument("--variants", nargs="+", default=["base", "one", "two"])
    ap.add_argument("--outroot", default="prototype/outputs/tlscrane")
    ap.add_argument("extra", nargs="*", help="extra run_small args after --")
    a = ap.parse_args()
    src = json.load(open(ROOT / a.config))
    odir = (ROOT / a.out).parent
    odir.mkdir(parents=True, exist_ok=True)
    cfgs = {}
    for v, (en, ded, over) in VARIANTS.items():
        c = json.loads(json.dumps(src))
        c["crane_tls"].update(enabled=en, dedicated_unit=ded, **over)
        cfgs[v] = odir / f"crane_tls_cfg_{v}.json"
        cfgs[v].write_text(json.dumps(c, indent=1))
    rows = []
    for s in a.shapes:
        for v in a.variants:
            row = one(s, v, cfgs, ROOT / a.outroot, a.extra)
            rows.append(row)
            print(json.dumps(row), flush=True)
            (ROOT / a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
