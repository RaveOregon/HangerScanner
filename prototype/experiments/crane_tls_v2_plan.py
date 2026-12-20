"""Crane TLS v2 variants, PLAN ONLY on a real-scale scene (integration --plan-only: stops after the plan event, never
captures or scores, so the stage that died with MemoryError is not reached). One process at a time; starts only with
>= 2.5 GB free and kills the run if free memory falls under 2.0 GB.

    python prototype/experiments/crane_tls_v2_plan.py --out prototype/experiments/results/crane_tls_v2_plan.json
        [--stl prototype/experiments/aircraft_scene.stl] [--variants base tls6 tls3 ...]

Variants (TWO units: the ground search is unchanged; the crane RTC360 only does the fine scan):
  base            crane_tls off
  tls6 / tls3     crane TLS at 6 / 3 mm @ 10 m, cells from the search only (v1 design with the v2 fixes)
  re6 / re3       + TLS first, then rebuild cells and occupancy from search + TLS clouds (2 rounds)
  only6 / only3   + TLS-only crane: crane camera views only above a gain-per-second floor (cbc4081 rate stop)
"""
import argparse
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLOOR = 0.5          # cells/s: the same floor a TLS stop must beat (crane_tls.min_gain_per_s)
V = {
    "base": {"crane_tls": {"enabled": False}},
    "tls6": {"crane_tls": {"enabled": True, "dedicated_unit": True, "setting_mm_at_10m": 6}},
    "tls3": {"crane_tls": {"enabled": True, "dedicated_unit": True, "setting_mm_at_10m": 3}},
    "re6": {"crane_tls": {"enabled": True, "dedicated_unit": True, "setting_mm_at_10m": 6, "replan": True, "rounds": 2, "sense_ang_rad": 0.012}},
    "re3": {"crane_tls": {"enabled": True, "dedicated_unit": True, "setting_mm_at_10m": 3, "replan": True, "rounds": 2, "sense_ang_rad": 0.012}},
}
for s in ("6", "3"):
    V["only" + s] = {**V["re" + s], "coverage_planner": {"gain_per_second": {
        "enabled": True, "travel_m": {"crane": 1.0, "ground": 1.0}, "detour_factor": 2.2,
        "rate_stop_cells_per_s": {"crane": FLOOR, "ground": 0}}}}
V["re3l"] = {"crane_tls": {"enabled": True, "dedicated_unit": True, "setting_mm_at_10m": 3, "replan": True, "rounds": 1,
                          "sense_ang_rad": 0.02, "sense_thin_m": 0.3}}          # lighter TLS-first stage, to fit the 2.5 GB cap
V["only3l"] = {**V["re3l"], "coverage_planner": V["only3"]["coverage_planner"]}
V["gps3"] = {**V["re3"], "coverage_planner": {"gain_per_second": {   # control: same pick rule, no crane floor
    "enabled": True, "travel_m": {"crane": 1.0, "ground": 1.0}, "detour_factor": 2.2, "rate_stop_cells_per_s": {"crane": 0, "ground": 0}}}}


def free_gb():
    class MS(ctypes.Structure):
        _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                    ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong),
                    ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
    m = MS()
    m.l = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ap / 2 ** 30


def _procs():
    """[(pid, working set MB, command line)] of every python process."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object "
          "{ '' + $_.ProcessId + '|' + [int]($_.WorkingSetSize / 1MB) + '|' + $_.CommandLine }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.splitlines()
    rows = []
    for l in out:
        parts = l.split("|", 2)
        if len(parts) == 3 and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    return rows


def other_prototype_jobs():
    """Other repo Python jobs above 300 MB (any python whose command line mentions prototype, except this driver and its
    child). The planner chat goes first: no variant starts while one is alive."""
    return [r for r in _procs() if "prototype" in r[2] and r[1] > 300 and "crane_tls_v2_plan" not in r[2] and "integration.main" not in r[2]]


def my_ws_gb():
    return sum(r[1] for r in _procs() if "integration.main" in r[2]) / 1024

def merge(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            merge(a[k], v)
        else:
            a[k] = v


def run(name, stl, base_cfg, outroot, mode):
    while free_gb() < 3.0 or other_prototype_jobs():    # owner rule: 3 GB free and no other prototype Python job alive
        print(f"waiting: {free_gb():.2f} GB free, {len(other_prototype_jobs())} other prototype jobs", flush=True)
        time.sleep(30)
    d = outroot / name
    d.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(json.dumps(base_cfg))
    merge(cfg, V[name])
    base = next(o for o in cfg["objects"] if o["source"] == "official_stl")
    cfg["objects"] = [o for o in cfg["objects"] if o["id"] != "uploaded_stl"] + [{**base, "id": "uploaded_stl"}]
    cfg["paths"]["object_stl"] = str(Path(stl).resolve())
    (d / "config_used.json").write_text(json.dumps(cfg, indent=1))
    if free_gb() < 3.0 or other_prototype_jobs():             # recheck right before the start
        return {"variant": name, "not_started": "slot taken at start"}
    while any("integration.main" in r[2] for r in _procs()):   # a killed run must be gone before the next one is measured
        time.sleep(2)
    t = time.time()
    proc = subprocess.Popen([sys.executable, "-c", "import sys; from prototype import integration; sys.exit(integration.main(sys.argv[1:]))", "--object", "uploaded_stl", "--config", str(d / "config_used.json"),
                             "--mode", mode, "--max-rays", "3000", "--seed", "11", "--plan-only", "--output-dir", str(d)],
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    low, row, peak = free_gb(), {"variant": name}, 0.0
    while proc.poll() is None:
        low = min(low, free_gb())
        peak = max(peak, my_ws_gb())
        if peak > 2.5:                                        # cap per variant: skip it and say so
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            row["skipped_over_2_5GB"] = True
            row["peak_ws_gb_at_kill"] = round(peak, 2)
            break
        if free_gb() < 1.0:                                   # last-resort stop on SYSTEM free memory (other jobs count too); own cap is 2.5 GB above
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            row["memory_stop"] = True
            break
        time.sleep(2)
    out, err = proc.communicate()
    row.update(exit=proc.returncode, wall_s=round(time.time() - t), min_free_gb=round(low, 2), peak_ws_gb=round(peak, 2))
    try:
        log = json.load(open(d / "run_log.json"))
        pl = next(e for e in log if e["event"] == "plan")
        c = pl["units"].get("crane0", {})
        ct = pl.get("crane_tls") or {}
        first = next((e for e in log if e["event"] == "crane_tls_first"), None)
        n_tls = ct.get("n_stops", 0)
        n_tls_kept = pl["coverage_after_gate"].get("n_tls_stops", 0)
        row.update(
            tls_stops=n_tls_kept, tls_stops_planned=n_tls, crane_mplus_views=c.get("n_views", 0) - n_tls_kept,
            crane_routed_m=c.get("routed_length_m"), crane_time_model_s=c.get("time_s"), crane_hoist_extra_s=c.get("hoist_extra_s"),
            crane_time_hoist_s=c.get("time_hoist_s"), ground_views=pl["n_ground_views"], dwell_s=pl["dwell_s"],
            cells=(first or ct or {}).get("n_cells") or pl["coverage"]["n_cells"], cells_skipped_by_tls=pl["coverage"].get("n_cells_skipped_crane_tls", 0),
            planner_cov=round(pl["coverage_after_gate"]["covered_frac"], 4), planner_cov_pre_gate=round(pl["coverage"]["covered_frac"], 4),
            tls_time_s=ct.get("time_s"), tls_cells_supported=ct.get("n_covered"),
            n_dropped_events=sum(e["event"] == "crane_tls_stops_dropped" for e in log), rounds=(first or {}).get("rounds"),
            gain_time=(pl["coverage"].get("gain_time") or {}).get("crane") if isinstance(pl["coverage"].get("gain_time"), dict) else None)
        row["tls_scan_s"] = ct.get("stop_s")
    except Exception as e:
        row["error"] = repr(e)
        row["stderr_tail"] = err[-400:]
    return row


def run_tests(files, outpath):
    """Patch regression: one pytest file at a time, each only in a free slot (3 GB, no other prototype job)."""
    res = {}
    for f in files:
        while free_gb() < 3.0 or other_prototype_jobs():
            time.sleep(30)
        r = subprocess.run([sys.executable, "-m", "pytest", f, "-q", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True)
        res[f] = {"exit": r.returncode, "tail": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]}
        print(f, res[f], flush=True)
        outpath.write_text(json.dumps(res, indent=1))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", nargs="*", default=None, help="run these pytest files first (patch regression)")
    ap.add_argument("--tests-out", default="prototype/experiments/results/crane_tls_v2_tests.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stl", default="prototype/experiments/aircraft_scene.stl")
    ap.add_argument("--config", default="prototype/config/medium_h.json")
    ap.add_argument("--variants", nargs="+", default=["tls3", "tls6", "re3", "re6", "only3", "only6", "base"])
    ap.add_argument("--outroot", default="prototype/outputs/tlsv2")
    ap.add_argument("--mode", default="stop_and_go")
    a = ap.parse_args()
    if a.tests:
        run_tests(a.tests, ROOT / a.tests_out)
    base_cfg = json.load(open(ROOT / a.config))
    rows = []
    for v in a.variants:
        r = run(v, ROOT / a.stl, base_cfg, ROOT / a.outroot, a.mode)
        while "not_started" in r:
            time.sleep(30)
            r = run(v, ROOT / a.stl, base_cfg, ROOT / a.outroot, a.mode)
        rows.append(r)
        print(json.dumps(r), flush=True)
        (ROOT / a.out).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
