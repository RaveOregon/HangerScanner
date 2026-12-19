"""Run layout H through run_small.py as a child process; log peak RSS, wall time, coverage and collisions.

    .venv/Scripts/python prototype/experiments/run_h_mission.py --stl data/official/b787_10.stl \
        --output-dir prototype/outputs/h_787 --seed 11 [-- extra run_small.py args]

Refuses to start when free RAM < --min-free-gb (default 3). Peak RSS is sampled every --poll-s from the
child (psutil if installed, else a ctypes process-tree walk; tasklist cannot sum the launcher + child). shortcut: sampled, so a spike shorter than the poll interval
can be missed (underestimate); upgrade by polling faster or reading PeakWorkingSetSize via ctypes.
Does not touch integration.py, coverage_planner.py or run_small.py.
"""
import argparse
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTO = ROOT / "prototype"
DEFAULT_CONFIG = PROTO / "config" / "medium_h.json"
DEFAULT_SUMMARY = PROTO / "experiments" / "results" / "h_mission_summary.json"
EXIT_LOW_MEMORY = 20

try:
    import psutil
except ImportError:  # fall back to tasklist
    psutil = None


def free_memory_gb():
    if psutil:
        return psutil.virtual_memory().available / 2**30

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "aev")]
    ms = MS()
    ms.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    return ms.ap / 2**30


def _tree_rss_ctypes(root_pid):
    """Sum working set of root_pid and its descendants (the venv python.exe is a launcher that spawns the real
    interpreter, so the root alone reads ~4 MB). Windows only; no psutil needed."""
    from ctypes import wintypes
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    k32.OpenProcess.restype = wintypes.HANDLE

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_void_p), ("mod", wintypes.DWORD), ("thr", wintypes.DWORD),
                    ("ppid", wintypes.DWORD), ("pri", ctypes.c_long), ("fl", wintypes.DWORD), ("exe", ctypes.c_wchar * 260)]

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("pf", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in
                    ("PeakWorkingSetSize", "WorkingSetSize", "a", "b", "c", "d", "PagefileUsage", "PeakPagefileUsage")]
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    parent = {}
    pe = PE()
    pe.dwSize = ctypes.sizeof(PE)
    ok = k32.Process32FirstW(snap, ctypes.byref(pe))
    while ok:
        parent[pe.pid] = pe.ppid
        ok = k32.Process32NextW(snap, ctypes.byref(pe))
    k32.CloseHandle(snap)
    tree, grew = {root_pid}, True
    while grew:
        new = {p for p, pp in parent.items() if pp in tree and p not in tree}
        grew = bool(new)
        tree |= new
    if root_pid not in parent:
        return None
    total = 0
    for pid in tree:
        h = k32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
        if h:
            c = PMC()
            c.cb = ctypes.sizeof(PMC)
            if psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
                total += c.WorkingSetSize
            k32.CloseHandle(h)
    return total


def rss_bytes(proc):
    """RSS of the child process tree, bytes; None when it is gone."""
    if psutil:
        try:
            p = psutil.Process(proc.pid)
            return sum(q.memory_info().rss for q in [p] + p.children(recursive=True))
        except psutil.Error:
            return None
    return _tree_rss_ctypes(proc.pid)  # shortcut: not tasklist; tasklist cannot sum child processes

def _load(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def summarize(out_dir):
    score, log = _load(out_dir / "score.json") or {}, _load(out_dir / "run_log.json") or {}
    keys = ("coverage_3mm", "coverage_100mm", "coverage_3mm_excl_floor_contact", "coverage_100mm_excl_floor_contact",
            "rms_sample_to_cloud_mm", "rms_point_to_mesh_mm", "partial", "partial_reasons", "n_captures")
    st = score.get("safety_truth") or {}
    return {"score_file_found": bool(score), "run_log_found": bool(log),
            "score": {k: score.get(k) for k in keys},
            "collisions": {"safety_truth_safe": st.get("safe"), "n_eyes_below_min_clearance": st.get("n_eyes_below_min_clearance"),
                           "n_skipped_collision": score.get("n_skipped_collision"),
                           "safety_truth": st or None}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stl", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--mode", default="stop_and_go", choices=["continuous", "stop_and_go"],
                    help="config assigns the crane head P2 (tracker), which integration rejects in continuous mode; pass --mode continuous -- --pose-scenario P1_tls_targets for continuous")
    ap.add_argument("--max-rays", type=int, default=None)
    ap.add_argument("--max-views", type=int, default=None)
    ap.add_argument("--summary", default=str(DEFAULT_SUMMARY))
    ap.add_argument("--min-free-gb", type=float, default=3.0)
    ap.add_argument("--poll-s", type=float, default=0.5)
    ap.add_argument("rest", nargs=argparse.REMAINDER, help="after --: extra run_small.py args")
    a = ap.parse_args(argv)
    extra = [x for x in a.rest if x != "--"]
    summary_path = Path(a.summary)
    free = free_memory_gb()
    base = {"config": a.config, "stl": a.stl, "seed": a.seed, "output_dir": a.output_dir, "free_gb_at_start": round(free, 2),
            "min_free_gb": a.min_free_gb, "rss_method": "psutil process tree" if psutil else "ctypes toolhelp process tree"}

    def write(d):
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(d, indent=1), encoding="utf-8")

    if free < a.min_free_gb:
        write({**base, "status": "refused_low_memory"})
        print(f"REFUSED: {free:.2f} GB free < {a.min_free_gb} GB", file=sys.stderr)
        return EXIT_LOW_MEMORY

    out_dir = Path(a.output_dir)
    cmd = [sys.executable, str(PROTO / "run_small.py"), "--stl", a.stl, "--config", a.config,
           "--output-dir", str(out_dir), "--seed", str(a.seed), "--mode", a.mode]
    if a.max_rays is not None:
        cmd += ["--max-rays", str(a.max_rays)]
    if a.max_views is not None:
        cmd += ["--max-views", str(a.max_views)]
    cmd += extra
    t0, peak, n = time.time(), 0, 0
    proc = subprocess.Popen(cmd, cwd=str(ROOT))
    while proc.poll() is None:
        r = rss_bytes(proc)
        if r:
            peak, n = max(peak, r), n + 1
        time.sleep(a.poll_s)
    wall = time.time() - t0
    write({**base, "status": "ok" if proc.returncode == 0 else "failed", "exit_code": proc.returncode,
           "command": cmd, "wall_time_s": round(wall, 2), "peak_rss_gb": round(peak / 2**30, 3), "rss_samples": n,
           **summarize(out_dir)})
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())


