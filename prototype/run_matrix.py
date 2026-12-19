"""Run a matrix of Small prototype missions and collect one summary.

Matrix JSON: a list of cases, or {"defaults": {...}, "cases": [...]}.
Case keys: object, mode, seed, output (dir; relative to --root), and optional
sensor_mode, max_views, timeout_s, extra_args (list of strings), name.

    python prototype/run_matrix.py matrix.json --root prototype/outputs/matrix
    python prototype/run_matrix.py matrix.json --dry-run
    python prototype/run_matrix.py matrix.json --max-views 3     # smoke override

Cases run by subprocess with an argument list (no shell). A case with
score.json + run_log.json that summarize as ok/partial is skipped on resume.
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_RUNNER = HERE / "run_small.py"
DEFAULT_TIMEOUT_S = 3600.0
_MODES = ("continuous", "stop_and_go")


def _summarizer():
    spec = importlib.util.spec_from_file_location(
        "_summarize_results", HERE / "experiments" / "summarize_results.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.summarize_run


def load_matrix(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    defaults, cases = {}, data
    if isinstance(data, dict):
        defaults, cases = data.get("defaults", {}), data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("matrix must be a non-empty list of cases")
    out, seen = [], set()
    for i, c in enumerate(cases):
        if not isinstance(c, dict):
            raise ValueError(f"case {i} is not an object")
        c = {**defaults, **c}
        for k in ("object", "mode", "seed", "output"):
            if k not in c:
                raise ValueError(f"case {i} missing '{k}'")
        if c["mode"] not in _MODES:
            raise ValueError(f"case {i} bad mode {c['mode']!r}")
        if isinstance(c["seed"], bool) or not isinstance(c["seed"], int):
            raise ValueError(f"case {i} seed must be int")
        extra = c.get("extra_args", [])
        if not isinstance(extra, list) or not all(isinstance(a, str) for a in extra):
            raise ValueError(f"case {i} extra_args must be a list of strings")
        key = str(c["output"])
        if key in seen:
            raise ValueError(f"case {i} duplicate output {key!r}")
        seen.add(key)
        c.setdefault("name", Path(key).name)
        out.append(c)
    return out


def output_dir(case, root):
    return (Path(root) / case["output"]) if root else Path(case["output"])


def build_command(case, out_dir, runner=DEFAULT_RUNNER, python=None, max_views=None):
    cmd = [python or sys.executable, str(runner), "--object", str(case["object"]),
           "--mode", case["mode"], "--seed", str(case["seed"]), "--output-dir", str(out_dir)]
    if case.get("sensor_mode"):
        cmd += ["--sensor-mode", str(case["sensor_mode"])]
    mv = max_views if max_views is not None else case.get("max_views")
    if mv is not None:
        cmd += ["--max-views", str(int(mv))]
    return cmd + list(case.get("extra_args", []))


def is_complete(out_dir, summarize_run):
    d = Path(out_dir)
    if not (d / "score.json").is_file() or not (d / "run_log.json").is_file():
        return False, None
    row = summarize_run(d)
    return row["status"] in ("ok", "partial") and row.get("has_scores", False), row


def run_case(case, root, runner, timeout_s, max_views, dry_run, resume, summarize_run):
    out_dir = output_dir(case, root)
    cmd = build_command(case, out_dir, runner, max_views=max_views)
    rec = {"name": case["name"], "object": case["object"], "mode": case["mode"],
           "seed": case["seed"], "output_dir": str(out_dir), "command": cmd}
    if dry_run:
        rec["state"] = "dry_run"
        return rec
    done, row = is_complete(out_dir, summarize_run) if resume else (False, None)
    if done:
        rec.update(state="skipped_complete", summary=row)
        rec["partial"] = bool(row.get("partial") or row.get("truncated"))
        rec["failed"] = False
        return rec
    timeout = float(case.get("timeout_s") or timeout_s)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    try:
        # list argv, shell=False: case values are never interpolated into a shell.
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False)
        rec["returncode"] = p.returncode
        rec["stderr_tail"] = (p.stderr or "")[-500:]
        rec["state"] = "ran"
    except subprocess.TimeoutExpired:
        rec["state"] = "timeout"
        rec["timeout_s"] = timeout
    except OSError as e:
        rec["state"] = "launch_error"
        rec["error"] = repr(e)
    rec["wall_s"] = round(time.monotonic() - t0, 3)
    row = summarize_run(out_dir) if out_dir.is_dir() else {"status": "no_run_log_or_score"}
    rec["summary"] = row
    rec["partial"] = bool(row.get("partial") or row.get("truncated") or rec["state"] == "timeout")
    rec["failed"] = (rec["state"] != "ran" or rec.get("returncode") != 0
                     or row["status"] not in ("ok", "partial"))
    return rec


def run_matrix(cases, root=None, runner=DEFAULT_RUNNER, timeout_s=DEFAULT_TIMEOUT_S,
               max_views=None, dry_run=False, resume=True):
    summarize_run = _summarizer()
    recs = [run_case(c, root, runner, timeout_s, max_views, dry_run, resume, summarize_run)
            for c in cases]
    return {"n_cases": len(recs), "dry_run": dry_run, "max_views_override": max_views,
            "n_skipped_complete": sum(r["state"] == "skipped_complete" for r in recs),
            "n_partial": sum(bool(r.get("partial")) for r in recs),
            "n_failed": sum(bool(r.get("failed")) for r in recs),
            "failed": [r["name"] for r in recs if r.get("failed")],
            "cases": recs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("matrix")
    ap.add_argument("--root", default=None, help="base dir for case outputs")
    ap.add_argument("--summary", default=None, help="summary JSON path (default <root>/matrix_summary.json)")
    ap.add_argument("--runner", default=str(DEFAULT_RUNNER))
    ap.add_argument("--timeout-s", type=float, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--max-views", type=int, default=None, help="override every case (smoke)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-resume", dest="resume", action="store_false")
    a = ap.parse_args(argv)
    cases = load_matrix(a.matrix)
    res = run_matrix(cases, a.root, Path(a.runner), a.timeout_s, a.max_views, a.dry_run, a.resume)
    if not a.dry_run:
        dest = Path(a.summary) if a.summary else Path(a.root or ".") / "matrix_summary.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(f"summary: {dest}")
    for r in res["cases"]:
        print(f"{r['name']:24} {r['state']:16} partial={r.get('partial')} failed={r.get('failed')}")
    return 1 if res["n_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
