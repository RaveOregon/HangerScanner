# Fill the 787 numbers in one command

Script: `prototype/tools/fill_submission.py`. Test: `prototype/tests/test_fill_submission.py`. Standard library only. The real docs are not filled yet.

## Run it (repo root, repo .venv Python)

```
# 1. look first, writes nothing
.\.venv\Scripts\python.exe prototype\tools\fill_submission.py --download <job_id> --dry-run
# 2. fill every doc and rebuild the BOM PDF
.\.venv\Scripts\python.exe prototype\tools\fill_submission.py --download <job_id> --screenshot <path> --pdf
```

- `--download <job_id>`: fetches job.json, run_log, score, collision_log, regions, acceptance, playback from `http://34.122.83.14` (`--server` to change) into `prototype/outputs/server_b787_final_<id8>` (`--out` to change). The PLY size comes from a HEAD request. `--with-ply` also downloads the 3 GB file.
- `--job-dir <folder>`: use files already downloaded. Needs run_log.json and score.json.
- `--dry-run`: before/after table, nothing written. `--pdf`: runs `docs/submission/build_bom_pdf.py` (reportlab, already in .venv) after filling.
- `--allow-gaps`: fill what has a value even if some placeholders do not. Without it, nothing is written when any placeholder has a gap.
- `--screenshot`, `--run-folder`, `--local-wall-min`, `--local-peak-gib`: values the run files do not hold.
- Exit codes: 0 ok, 2 refused or gaps, 3 bad input or download error.

Files scanned: `README.md`, `docs/`, `prototype/web/`. Skipped: `docs/handoff/`, `docs/design/` (notes that only describe the placeholders) and this file. In the `submission_packet.md` glossary table the name stays beside the value (`coverage_3mm = 41.20%`).

## Refusal rule

Nothing is written unless all hold: job.json shows status done and returncode 0; `mission_failed` false; no `failure_reasons`; not partial (result, score, capture summary); collision_log.json present with `n_unplanned` = 0; unit, ground and separation verdicts ok; acceptance.json (if served) says qualifying.

## Placeholder to field map

| Placeholder | Source field | Format |
|---|---|---|
| coverage_3mm, coverage_100mm | score.json `coverage_3mm`, `coverage_100mm` | percent, 2 decimals |
| floor_denominator | score `n_samples`, `n_floor_contact_samples`, `*_excl_floor_contact`, `floor_crop` | counts + excl-floor coverage |
| rms_mm | score `rms_point_to_mesh_mm`, `n_point_to_mesh_samples`, `rms_sample_to_cloud_mm` | mm |
| views_captured / views_planned | run_log `capture_summary`: `n_views_captured`, `n_captures` / `n_views_planned`, `n_views_not_attempted`, `n_views_skipped_collision` | counts |
| mission_time | done.result `total_time_s`, `serial_overhead_s`, `path_time_s` | h and min |
| wall_time, server_wall_time | job.json `wall_time_s` | min |
| peak_ram, server_peak_ram | `capture_summary.peak_working_set_mb` | GiB |
| registration | done.result `crop.registration` (None = off) | text |
| unplanned_collisions | collision_log `summary.n_unplanned`, `n_planned`, `unmodeled_parts` | text |
| min_clearance | done.result `safety_truth.min_head_clearance_m` | m |
| min_separation | done.result `unit_separation.worst` and `rule.gap_m` | m, pair, time |
| cable_travel | collision_log `settings.step_m`, `cable_anchor_m`, unplanned events with part `crane_cable` | text |
| ply_size | cloud.ply size (or ply_size.json from HEAD) + score `n_points` | bytes, points |
| mode | done.result `mode`, `sensor_mode`, `pose_scenario`, `seed` | text |
| run_folder, screenshot | `--run-folder` (default the job folder), `--screenshot` | text |
| contacts_by_type, battery, region_table, cloud_points | collision_log `n_object/n_hangar/n_unit_unit`; battery_report.json or result.battery; regions.json; score `n_points` | ready; no doc uses them today |

## Gaps

- **overlap_error** (3 docs): no run field holds the crane-to-ground overlap error. It stays a placeholder and blocks the fill unless `--allow-gaps`. Either add a run field or reword those sentences by hand.
- **wall_time, peak_ram** (README, demo_script) say *local*. A server job gives hosted values. Pass `--local-wall-min` and `--local-peak-gib` from a local run, or change the wording to hosted.
- **cable_travel**: no worst-margin field exists. The text says so.
- **min_clearance**: the only clearance field is crane head to object mesh (sampled, object only). It is not a whole-equipment minimum.
- **peak_ram**: the run's process peak working set. It is not the VM total.
- **screenshot, run_folder**: need the flags.
- **battery_report.json** and the full **cloud.ply** are not in the web file list (`ARTIFACTS` in `prototype/web/app.py`). The battery placeholder reads `result.battery` instead.
- The PDF still has "37-47 min (estimate)" on BOM page 2 (from `bom_h_draft.md`). The script does not touch it.
- Not run: a real download (no network call) and a real qualifying run. The test uses the diag run with its failure fields cleared (synthetic fallback if the diag folder is absent). The fake collision_log and job.json are test inputs only. Nothing from the failed run is written to any doc.
- `--pdf` was checked by building to a temp file with the stock builder (34,306 bytes, same as the committed PDF), not through the script.

## Dry run on the diag folder (failed run, refused)

```
REFUSED: run does not qualify, nothing written:
  - job.json missing: exit code not verifiable
  - mission_failed is true
  - failure_reasons: ['search_move_unsafe', 'truth_violation', 'simulator_collision_stop']
  - partial run: ['execution_stopped']
  - collision_log.json missing: contact audit did not run
```

## Dry run on a fake qualifying run (diag with failure fields cleared, temp folder, real docs read only)

```
placeholder            files  value
cable_travel               2  crane_cable audited over the full planned path at step 0.08 m, 1.0 m anchor zone skipped; 0 unplanned cable contacts. No worst-margin field is recorded
coverage_100mm             5  0.19%
coverage_3mm               5  0.10%
floor_denominator          2  200,000 area-weighted surface samples, 0 floor-contact samples, 200,000 included (coverage excluding floor contact: 3 mm 0.10%, 100 mm 0.19%); floor crop: applied, world frame (z up, floor plane fitted)
min_clearance              2  0.015 m crane head to object mesh (required 0.3 m; 3 eyes below; sampled-surface estimate, object mesh only)
min_separation             2  0.30 m envelope gap (ground2-ground3 at t=989 s; required 0.2 m; sampled audit, checks between samples not covered)
mission_time               5  3.63 h (218 min) including 300 s serial overhead (path 11675 s)
mode                       5  continuous, sensor motioncam, pose P1_tls_targets+P5_tracker_continuous, seed 11
overlap_error              3  <<GAP: missing field result.overlap_error_mm (no run field records crane-to-ground overlap error)>>
peak_ram                   2  2.12 GiB (process peak working set sampled by run_small)
ply_size                   1  123,456,789 bytes, 220,701 points
registration               4  on: 405 blocks, 248 sequential refined, 274 final refined, 0 failed
rms_mm                     2  0.62 mm point-to-mesh over a seeded sample of 20,000 cloud points (sample-to-cloud RMS 37.40 mm over surface samples within 100 mm)
run_folder                 2  run_x
screenshot                 2  shot.png
server_peak_ram            1  2.12 GiB (process peak working set sampled by run_small)
server_wall_time           1  100.0 min
unplanned_collisions       2  0 unplanned (0 planned) over the full planned path; parts audited: sensor head, cable, chassis, wheels, mast; unmodeled: arm
views_captured             2  122 viewpoints (405 sensor frames)
views_planned              3  3483 viewpoints (3361 not attempted, 0 skipped for collision)
wall_time                  3  100.0 min

files with placeholders: README.md, docs/interview-brief.md, docs/submission/demo_script.md, docs/submission/submission_packet.md, docs/submission/writeup_draft.md
mapped but not used in any doc: battery, cloud_points, contacts_by_type, region_table

GAPS (1): overlap_error -> missing field result.overlap_error_mm (no run field records crane-to-ground overlap error)

dry run: nothing written
```
