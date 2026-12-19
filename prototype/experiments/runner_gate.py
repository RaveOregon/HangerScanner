"""Round-2 gate report for the Small runner: smoke runs (search off/on, capped/uncapped, continuous) + tests.

Run: .venv/Scripts/python -m prototype.experiments.runner_gate   (writes results/runner_integration.json)
No 787 run. Every run is a small synthetic oracle object. Truth-side numbers come from the runner's own
evaluation (score.json / result), never from planner inputs.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from prototype import integration as I

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "results" / "runner_integration.json"
RUNS = ROOT / "prototype" / "outputs" / "gate"
BASE = dict(sensor_mode="motioncam", seed=11, max_rays=3000, tls_rays=150000, score_samples=20000)
KEYS = ("n_views_planned", "n_views_captured", "n_views_not_attempted", "n_views_skipped_collision", "n_views_with_points",
        "n_planned_path_points", "n_path_points", "n_attempted", "n_captures", "n_skipped_collision",
        "n_planned_crane", "n_planned_ground", "n_captured_crane", "n_captured_ground", "n_path_points_per_view",
        "n_cloud_points", "partial", "partial_reasons", "path_time_s", "total_time_s", "time_terms_s",
        "second_search_partial", "second_search_partial_reasons", "second_search_stats", "second_search_rays_cast",
        "second_search_frontier_candidates", "peak_working_set_mb", "runtime_s", "crop", "safety_truth")
SCORE_KEYS = ("coverage_3mm", "coverage_100mm", "coverage_3mm_up", "coverage_100mm_up", "coverage_3mm_down",
              "rms_sample_to_cloud_mm", "rms_point_to_mesh_mm", "n_up_samples", "covered_frac_planner", "partial")


def smoke(name, **kw):
    out = RUNS / name
    t0 = time.time()
    r = I.run(output_dir=out, **{**BASE, **kw})
    row = {k: r.get(k) for k in KEYS}
    row["score"] = {k: r["score"].get(k) for k in SCORE_KEYS}
    row["settings"] = {k: v for k, v in {**BASE, **kw}.items()}
    row["files"] = {f: (out / f).exists() for f in ("run_log.json", "score.json", "cloud.ply")}
    row["wall_s"] = round(time.time() - t0, 1)
    return row


def pytest_run(files):
    t0 = time.time()
    p = subprocess.run([sys.executable, "-m", "pytest", *files, "-q", "-p", "no:cacheprovider"], cwd=ROOT,
                       capture_output=True, text=True, timeout=1500)
    tail = [l for l in p.stdout.strip().splitlines() if l.strip()][-3:]
    return {"files": files, "returncode": p.returncode, "summary": tail[-1] if tail else "", "seconds": round(time.time() - t0, 1)}


def main():
    res = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "placeholders": {
        "head_clearance": "radius 0.5, up 0.6, down 0.3, raise_max 0.6 m are PLACEHOLDERS, not hardware",
        "second_search_sensor": "fov 60x60, range 30 m, sigma 25 mm, 400 rays/frame, 10 Hz, 0.5 m/s are PLACEHOLDERS"},
        "commands": {}, "smoke": {}, "tests": {}}
    res["commands"] = {
        "search_off": ".venv/Scripts/python prototype/run_small.py --object small_cube_x1 --mode stop_and_go --sensor-mode motioncam --seed 11 --max-rays 3000 --score-samples 20000 --output-dir <dir>",
        "search_on": "... --second-search --search-ray-budget 200000",
        "capped": "... --max-views 2",
        "continuous": ".venv/Scripts/python prototype/run_small.py --object L_shape_x2 --mode continuous --sensor-mode motioncam --seed 11 --max-rays 3000 --score-samples 20000",
        "legacy_rule": "... --crane-rule legacy"}
    plan = [("cube_off_uncapped", dict(object_id="small_cube_x1", mode="stop_and_go")),
            ("cube_on_uncapped", dict(object_id="small_cube_x1", mode="stop_and_go", second_search=True, search_ray_budget=200000)),
            ("cube_off_capped", dict(object_id="small_cube_x1", mode="stop_and_go", max_views=2)),
            ("cube_on_capped", dict(object_id="small_cube_x1", mode="stop_and_go", second_search=True, search_ray_budget=200000, max_views=2)),
            ("cube_on_partial_search", dict(object_id="small_cube_x1", mode="stop_and_go", second_search=True, search_ray_budget=100)),
            ("pole_off", dict(object_id="tall_pole_x2", mode="stop_and_go")),
            ("pole_on", dict(object_id="tall_pole_x2", mode="stop_and_go", second_search=True, search_ray_budget=2000000)),
            ("pole_off_legacy", dict(object_id="tall_pole_x2", mode="stop_and_go", rule={"crane_rule": "legacy"})),
            ("L_stop_off", dict(object_id="L_shape_x2", mode="stop_and_go")),
            ("L_continuous_off", dict(object_id="L_shape_x2", mode="continuous")),
            ("L_stop_on", dict(object_id="L_shape_x2", mode="stop_and_go", second_search=True, search_ray_budget=2000000))]
    for name, kw in plan:
        try:
            res["smoke"][name] = smoke(name, **kw)
        except Exception as e:  # keep going; the failure is part of the report
            res["smoke"][name] = {"error": repr(e)}
        OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(name, "done", flush=True)
    try:
        smoke("zivid_continuous_rejected", object_id="small_cube_x1", mode="continuous", sensor_mode="zivid")
        res["smoke"]["zivid_continuous_rejected"] = {"error": "NOT REJECTED"}
    except ValueError as e:
        res["smoke"]["zivid_continuous_rejected"] = {"rejected": True, "error": str(e)}
    for name, files in (("test_integration", ["prototype/tests/test_integration.py"]),
                        ("test_coverage_planner", ["prototype/tests/test_coverage_planner.py"]),
                        ("test_search_diagnosis", ["prototype/tests/test_search_diagnosis.py"]),
                        ("test_planner", ["prototype/tests/test_planner.py"]),
                        ("test_boundaries", ["prototype/tests/test_boundaries.py"])):
        res["tests"][name] = pytest_run(files)
        OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(name, res["tests"][name]["summary"], flush=True)
    OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
