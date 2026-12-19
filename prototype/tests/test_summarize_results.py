import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
import summarize_results as sr  # noqa: E402

SCORE = {"n_points": 10, "coverage_3mm": 0.5, "coverage_100mm": 0.8, "rms_mm": 1.1, "p95_mm": 2.0,
         "object": "x", "mode": "stop_and_go"}


def _run(root, name, done=None, plan=None, score=SCORE, cloud=True, log=True):
    d = root / name
    d.mkdir()
    if cloud:
        (d / "cloud.ply").write_bytes(b"not read")
    if score is not None:
        (d / "score.json").write_text(json.dumps(score))
    if log:
        ev = [{"event": "plan", **(plan or {})}, {"event": "done", "result": done or {}}]
        (d / "run_log.json").write_text(json.dumps(ev))


def test_ok_and_partial_and_missing(tmp_path):
    _run(tmp_path, "ok", done={"n_captures": 5, "n_attempted": 5, "time_is_full_path": True})
    _run(tmp_path, "part", done={"n_captures": 2, "time_is_full_path": False}, plan={"truncated": True})
    _run(tmp_path, "old", score=None, log=False)
    _run(tmp_path, "noscore", score=None, done={"score": SCORE})
    out = sr.summarize(tmp_path)
    r = {x["run"]: x for x in out["runs"]}
    assert r["ok"]["status"] == "ok" and r["ok"]["coverage_3mm"] == 0.5 and r["ok"]["n_captures"] == 5
    assert r["part"]["status"] == "partial" and r["part"]["partial"] and r["part"]["truncated"]
    assert r["old"]["status"] == "no_run_log_or_score"
    assert r["old"]["coverage_3mm"] is None and not r["old"]["has_scores"]
    assert set(r["old"]["missing_files"]) == {"run_log.json", "score.json"}
    assert r["noscore"]["missing_files"] == ["score.json"] and r["noscore"]["coverage_100mm"] == 0.8
    assert out["n_runs"] == 4 and "old" in out["runs_missing_files"]


def test_bad_json_and_error_event(tmp_path):
    _run(tmp_path, "bad", score=None)
    (tmp_path / "bad" / "score.json").write_text("{oops")
    d = tmp_path / "err"
    d.mkdir()
    (d / "run_log.json").write_text(json.dumps([{"event": "error", "error": "boom"}]))
    r = {x["run"]: x for x in sr.summarize(tmp_path)["runs"]}
    assert "score.json" in r["bad"]["read_errors"] and r["bad"]["status"] == "incomplete"
    assert r["err"]["status"] == "errored" and r["err"]["run_log_error"] == "boom"


def test_main_writes_json(tmp_path):
    _run(tmp_path, "a")
    dest = tmp_path / "res" / "s.json"
    assert sr.main(["x", str(tmp_path), str(dest)]) == 0
    assert json.loads(dest.read_text())["n_runs"] == 1
