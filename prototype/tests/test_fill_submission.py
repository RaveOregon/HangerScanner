"""fill_submission: refuses a failed run, fills a qualifying one. Works on temp copies; the real docs are never written."""
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "prototype" / "tools"))
import fill_submission as FS  # noqa: E402

DIAG = ROOT / "prototype" / "outputs" / "server_b787_diag"  # failed diagnostic run (untracked); synthetic fallback below
KEYS = ["run_folder", "mode", "coverage_3mm", "coverage_100mm", "floor_denominator", "rms_mm", "views_captured", "views_planned",
        "mission_time", "wall_time", "peak_ram", "registration", "overlap_error", "unplanned_collisions", "min_clearance",
        "min_separation", "cable_travel", "ply_size", "server_wall_time", "server_peak_ram", "screenshot"]


def _base(dst: Path):
    if (DIAG / "run_log.json").is_file():
        shutil.copy(DIAG / "run_log.json", dst / "run_log.json")
        shutil.copy(DIAG / "score.json", dst / "score.json")
        return
    sep = {"ok": True, "worst": {"units": ["a", "b"], "t": 1.0, "gap_m": 0.5}, "rule": {"gap_m": 0.2}}
    res = {"mode": "continuous", "sensor_mode": "m", "pose_scenario": "P", "seed": 1, "mission_failed": True, "failure_reasons": ["x"],
           "partial": True, "unit_separation": sep, "crop": {"registration": None}, "total_time_s": 7200, "serial_overhead_s": 300, "path_time_s": 6900,
           "safety_truth": {"min_head_clearance_m": 0.5, "min_clearance_required_m": 0.3, "n_eyes_below_min_clearance": 0}}
    cap = {"n_views_captured": 5, "n_captures": 9, "n_views_planned": 5, "n_views_not_attempted": 0, "n_views_skipped_collision": 0,
           "peak_working_set_mb": 2048.0, "partial": True}
    score = {"coverage_3mm": 0.5, "coverage_100mm": 0.9, "n_samples": 10, "n_floor_contact_samples": 1, "partial": True,
             "coverage_3mm_excl_floor_contact": 0.5, "coverage_100mm_excl_floor_contact": 0.9, "rms_point_to_mesh_mm": 0.6,
             "n_point_to_mesh_samples": 5, "rms_sample_to_cloud_mm": 1.0, "n_points": 100}
    (dst / "run_log.json").write_text(json.dumps([{"event": "capture_summary", **cap}, {"event": "done", "result": res}]))
    (dst / "score.json").write_text(json.dumps(score))


def make_run(dst: Path, qualifying=True) -> Path:
    dst.mkdir(parents=True)
    _base(dst)
    if qualifying:  # clear the failure fields of the diag run
        log = json.loads((dst / "run_log.json").read_text(encoding="utf-8-sig"))
        for e in log:
            if e["event"] == "done":
                r = e["result"]
                r.update(mission_failed=False, partial=False, partial_reasons=[])
                r.pop("failure_reasons", None)
            if e["event"] == "capture_summary":
                e.update(partial=False, partial_reasons=[])
        (dst / "run_log.json").write_text(json.dumps(log))
        sc = json.loads((dst / "score.json").read_text(encoding="utf-8-sig"))
        sc.update(partial=False, partial_reasons=[])
        (dst / "score.json").write_text(json.dumps(sc))
    (dst / "collision_log.json").write_text(json.dumps({"events": [], "summary": {
        "n_events": 0, "n_unplanned": 0, "n_planned": 0, "n_object": 0, "n_hangar": 0, "n_unit_unit": 0, "unmodeled_parts": ["arm"]},
        "settings": {"step_m": 0.08, "cable_anchor_m": 1.0}}))
    (dst / "job.json").write_text(json.dumps({"status": "done", "returncode": 0, "wall_time_s": 6000.0}))
    (dst / "ply_size.json").write_text(json.dumps({"bytes": 123456789}))
    return dst


def make_docs(root: Path):
    for rel in ("README.md", "docs/interview-brief.md", "docs/submission/writeup_draft.md", "docs/submission/demo_script.md",
                "docs/submission/submission_packet.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)


def test_refuses_failed_run(tmp_path):
    run = make_run(tmp_path / "bad", qualifying=False)
    make_docs(tmp_path / "root")
    before = (tmp_path / "root" / "README.md").read_bytes()
    assert FS.main(["--job-dir", str(run), "--root", str(tmp_path / "root")]) == 2
    assert (tmp_path / "root" / "README.md").read_bytes() == before


def test_fills_qualifying_run_in_temp_copy(tmp_path, capsys):
    run = make_run(tmp_path / "good")
    root = tmp_path / "root"
    make_docs(root)
    real = (ROOT / "README.md").read_bytes()
    args = ["--job-dir", str(run), "--root", str(root), "--screenshot", "shot.png", "--run-folder", "run_x"]
    assert FS.main(args + ["--dry-run"]) == 0
    assert "[[787_QUALIFYING" in (root / "README.md").read_text(encoding="utf-8")  # dry run wrote nothing
    gaps = FS.main(args)  # overlap_error has no run field: refused without --allow-gaps
    assert gaps == 2
    assert FS.main(args + ["--allow-gaps"]) == 0
    text = (root / "README.md").read_text(encoding="utf-8")
    assert "[[787_QUALIFYING: coverage_3mm]]" not in text and "[[787_QUALIFYING: mission_time]]" not in text
    left = {m.group(1) for t in FS.scan(root).values() for m in FS.PH.finditer(t)}
    assert left == {"overlap_error"}
    assert (ROOT / "README.md").read_bytes() == real  # real docs untouched
