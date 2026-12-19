"""Summarize run outputs (run_log.json + score.json) without loading PLY clouds.
Usage: python experiments/summarize_results.py [outputs_dir] [out_json]"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parent / "outputs"
DEFAULT_DEST = HERE / "results" / "run_summary.json"
EXPECTED = ("run_log.json", "score.json", "cloud.ply")


def _load(p):
    try:
        return json.loads(p.read_text()), None
    except (OSError, ValueError) as e:
        return None, repr(e)


def summarize_run(d):
    d = Path(d)
    files = {n: (d / n).is_file() for n in EXPECTED}
    missing = [n for n, ok in files.items() if not ok]
    row = {"run": d.name, "missing_files": missing, "other_files": sorted(
        p.name for p in d.iterdir() if p.is_file() and p.name not in EXPECTED)}
    errors = {}
    log = score = None
    if files["run_log.json"]:
        log, err = _load(d / "run_log.json")
        if err:
            errors["run_log.json"] = err
    if files["score.json"]:
        score, err = _load(d / "score.json")
        if err:
            errors["score.json"] = err
    if errors:
        row["read_errors"] = errors
    events = [e for e in log if isinstance(e, dict)] if isinstance(log, list) else []
    done = next((e.get("result") or {} for e in events if e.get("event") == "done"), None)
    plan = next((e for e in events if e.get("event") == "plan"), {})
    err_ev = next((e for e in events if e.get("event") == "error"), None)
    if score is None and done:
        score = done.get("score")  # fall back to score embedded in run_log
        row["score_source"] = "run_log.done.result.score" if score else None
    elif score is not None:
        row["score_source"] = "score.json"
    s = score or {}
    r = done or {}
    row.update({
        "has_scores": score is not None,
        "object": s.get("object") or r.get("object"),
        "mode": s.get("mode") or r.get("mode"),
        "coverage_3mm": s.get("coverage_3mm"),
        "coverage_100mm": s.get("coverage_100mm"),
        "rms_mm": s.get("rms_mm"),
        "p95_mm": s.get("p95_mm"),
        "n_points": s.get("n_points", r.get("n_cloud_points")),
        "n_captures": r.get("n_captures"),
        "n_attempted": r.get("n_attempted"),
        "path_points": plan.get("path_points"),
        "total_time_s": r.get("total_time_s"),
        "run_log_error": err_ev.get("error") if err_ev else None,
    })
    partial = r.get("partial", s.get("partial"))
    truncated = plan.get("truncated", r.get("truncated"))
    full = r.get("time_is_full_path")
    if partial is None and full is not None:
        partial = not full  # time_is_full_path=False means not every path point was attempted
    row["partial"] = partial
    row["truncated"] = truncated
    if not files["run_log.json"] and not files["score.json"]:
        row["status"] = "no_run_log_or_score"
        row["note"] = "Only cloud files present; coverage/RMS/counts unknown and not inferred."
    elif err_ev:
        row["status"] = "errored"
    elif missing or errors:
        row["status"] = "incomplete"
    else:
        row["status"] = "partial" if (partial or truncated) else "ok"
    return row


def summarize(outputs_dir=DEFAULT_OUT):
    outputs_dir = Path(outputs_dir)
    runs = [summarize_run(d) for d in sorted(outputs_dir.iterdir()) if d.is_dir()] if outputs_dir.is_dir() else []
    return {"outputs_dir": str(outputs_dir), "n_runs": len(runs),
            "runs_missing_files": [r["run"] for r in runs if r["missing_files"]], "runs": runs}


def main(argv):
    src = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUT
    dest = Path(argv[2]) if len(argv) > 2 else DEFAULT_DEST
    out = summarize(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2))
    for r in out["runs"]:
        print(f"{r['run']:22} {r['status']:20} c3={r['coverage_3mm']} c100={r['coverage_100mm']} "
              f"rms={r['rms_mm']} missing={r['missing_files']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
