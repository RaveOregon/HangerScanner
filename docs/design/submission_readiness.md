# Small prototype: submission readiness audit

Date: 2026-12-18 (evening). Evidence audit only. No code was edited and no simulation was run.
The one thing I ran: `pytest prototype/tests/test_boundaries.py` (result below).
Rules come from `docs/homework/requirements.md` (R1-R17, F1-F11, D1-D7, X1-X7) and the gate list in `docs/homework/definition_of_done.md`.

Status words: **PASS** = evidence on disk shows it. **PARTIAL** = some evidence, a named piece missing. **FAIL** = evidence shows it is not met, or the artifact does not exist. **NOT TESTED** = nothing was run that could show it.

## 1. Bottom line

The Small prototype is a design simulator. It is not a submission. Of the 17 rules: 0 PASS on evidence in this tree, 8 PARTIAL, 6 FAIL, 1 NOT TESTED, 2 no-constraint rules (R5, R15). Of the 7 deliverables: 0 PASS.

The largest blockers, in order:

1. **No valid 787 baseline.** The only uncapped full-787 score on disk is `prototype/outputs/small_full_stop/score.json`: 0.28% at 3 mm, 0.52% at 100 mm, from 59 views and `max_rays` 20000 (5 mm pixel pitch). Not a result for the plan. Only the small cube scored well (`prototype/outputs/smoke_cube/score.json`: 68.3% / 85.5%).
2. **No arbitrary-STL path (R10, D5).** `prototype/run_small.py` takes `--object <id>` from a fixed list in `prototype/config/small.json` (the 787 plus six synthetic shapes). `prototype/web/app.py` says in its docstring that the runner has no STL input flag.
3. **No real robot or sensor models (R16).** No URDF, MJCF or USD file exists in the repo.
4. **No BOM, no write-up, no priced hardware (D1, D2, R13).** `prototype/config/sensor_models.json` has `selected: false` for every sensor and `price_usd` null for the Zivid entries I read.
5. **No hosted link, no repo history (D4, D5).** `git log` says the branch has no commits. There is no root README, LICENSE, THIRD_PARTY.md or requirements file.
6. **Collision evidence is thin (R11, R17).** Truth-side clearance tests exist. A time-and-parts collision log for hangar and robot-robot contact does not. The round-2 review (`docs/design/small_round2_review.md`) lists swept-path and head-clearance safety as open.

## 2. Boundary checks (the disqualification gate)

### Object STL (R7, R12, F8)

| Check | Status | Evidence | Missing |
|---|---|---|---|
| `estimation/` and `planner/` never import `simcore` or name an STL | PASS (static) | `prototype/tests/test_boundaries.py` (AST based). `boundary_final.json`: 37 passed. | Rerun on final code. |
| Real planner code is covered by that test | **PARTIAL** | The real planner lives in top-level files: `prototype/coverage_planner.py`, `search_pipeline.py`, `search_stage.py`, `search_scan.py`, `paths.py`, `continuous_adapter.py`. The test's `RESTRICTED_PKGS` is only `estimation` and `planner`. My grep of the first four finds no `.stl`, `trimesh` or `simcore` text. | Extend the restricted list to those files, or move them into `planner/`. |
| `integration.py` mixes simulator, planner calls and stitching | PARTIAL | It loads the object STL at `integration.py:143,156` (allowed: simulator role). Autonomy and simulator share one module. | A reviewer must trust the call order. Split or document the call boundary. |
| Runtime trace: zero object-STL opens by autonomy | NOT TESTED | Not found. | A file-access trace of one run (for example Process Monitor or a patched `open`) filtered to the object path. |
| CI import-graph guard | FAIL | No CI, no commits. | A CI job that runs `test_boundaries.py`. |
| Every PLY point comes from a simulated measurement | PARTIAL | Points come from `sensors/__init__.py` captures via raycast. `estimation.write_ply(path, points, sensor_ids)` stores a sensor id. Scorer samples mesh surface only for scoring (`estimation.sample_surface`, `score_run.py`). | No evidence of a per-point timestamp in the PLY. No test that PLY point count equals the sum of capture hits. |

Today's rerun of `test_boundaries.py`: **36 passed, 1 failed** (`test_actual_pose_only_in_allowed_modules`). Cause: `SyntaxError: invalid non-printable character U+FEFF`. The new file `prototype/web/app.py` starts with a UTF-8 byte-order mark and the AST parser rejects it. This is a test-harness fault, not a rule breach, but the gate is red until the BOM is removed. The same bug was fixed once before in `tests/test_planner.py` (see `boundary_final.json`).

### actual_pose (R8)

| Check | Status | Evidence | Missing |
|---|---|---|---|
| Truth pose not named in `estimation/` or `planner/` | PASS (static) | `test_no_actual_pose_in_estimation_planner`, 37-pass run in `boundary_final.json`. | Rerun (see BOM failure above). |
| Truth pose only in allowed simulator and evaluation modules | PARTIAL | Allow list in the test: `simcore`, `sensors`, `integration.py`, `run_small.py`, `streaming.py`. My grep shows `actual_pose` in `coverage_planner.py` and `search_pipeline.py` only inside docstrings that say they do not use it. | Test did not complete today (BOM). |
| Stitcher gets estimated poses only | PARTIAL | `integration.py:730` docstring and code: "actual_pose is dropped before the stitcher sees a capture". `tests/test_estimation.py`. | A test that deletes `actual_pose` from every capture and gets the same cloud. |
| World-frame pose is estimated by a real method | PARTIAL | Pose error is injected noise (`estimation.inject_pose_noise`, scenario `P1_tls_targets`). Not a real SLAM or tracker. `prototype/experiments/results/pose_anchor_summary.json` exists. | The injected sigmas need a source tied to a priced device (see R2, R9). |

## 3. The 17 rules

| Rule | Status | Evidence | Missing evidence | Artifact that closes it |
|---|---|---|---|---|
| R1 Real hardware only | PARTIAL | `prototype/config/sensor_models.json`: sourced candidate sensors with `datasheet_url`, all `selected: false`. `docs/hardware/stack_comparison.csv`. | No chosen sensor, crane, tracker or ground bot. No make/model for the crane or the 4 low bots. | Frozen hardware list, then BOM rows (D1). |
| R2 Real specs in sim | PARTIAL | `sensor_models.json` has FOV, range, noise, `field_status` per field. `small.json` `sensor_modes` use Zivid LR110 chart values. Run logs flag `"assumption": true` on the motioncam sensor spec. | Motioncam range, footprint and spacing are marked `assumed`. Robot reach, speed, accel and joint limits are not from a product (crane settle 5 s and speed are config numbers). Sim resolution is cut to 166x120 by `max_rays` 20000 (native is about 2 Mpx). | Sensor config file (D3) with only chosen sensors and sourced numbers. A robot spec file. A native-resolution run. |
| R3 Real batteries | FAIL | No battery or charge model found in `prototype/*.py` (file search; no URDF or battery config either). | Battery life and charge time in the time-to-scan. | Battery table in the sensor/robot config and a time-model term, with a test. |
| R4 At most 20 perception sensors | PARTIAL | `small.json` `layout`: 8 sensors, 9 if the active target counts. | No generated count report. Question 1 and 2 in `docs/design/gmr_questions.md` (do targets and safety lidars count) are unanswered. | `sensor_count` report generated from the final config. Organizer answer or a layout that stays under 20 either way (8-9 does). |
| R5 Any platform | PASS (n/a) | No constraint. | None. | None. |
| R6 Same sim behind link and in repo | FAIL | `prototype/web/app.py` is a local FastAPI shell (docstring: run with uvicorn on port 8787). No hosted deployment. | Hosted deployment of the same code. | Deployed service plus a note of the commit it runs. |
| R7 No STL shortcuts | PARTIAL | See section 2. Static test passes on `estimation/` and `planner/`. | Runtime trace. Planner files outside the tested packages. Timestamp per point. | CI guard on all planner files, trace log, PLY with sensor id and time. |
| R8 No ground-truth poses | PARTIAL | See section 2. | Truth-removed run. Real pose method. | `test_stitch_without_truth` and a documented pose method (write-up D2). |
| R9 We stitch and merge in one world frame | PARTIAL | `estimation.Stitcher.stitch`, `tests/test_estimation.py`, `prototype/outputs/*/cloud.ply` (one cloud per run). Pose-anchor experiments in `prototype/experiments/results/pose_anchor_*.csv`. | Crane and ground captures are merged only with injected noise, not a real registration. No cross-platform alignment test on the 787. | Alignment test: crane vs ground overlap error in mm, from a full run. |
| R10 Fully autonomous, no per-object settings | **FAIL** | `run_small.py --object <id>` picks from `small.json` `objects`. `web/app.py` docstring: "the current runner has no STL input flag". | One command: STL in, PLY out. Run on at least 3 different STLs with identical config. | `run_small.py --stl <path>` (or equivalent) and a 3-STL run log. |
| R11 Do not touch the object | PARTIAL | `safety_eval.py` and `experiments/results/safety_eval_tests.json` (known-cube clearances, raised-eye check, path through cube detected, path around cube clear). `run_log.json` has `n_skipped_collision`. | Round-2 review lists swept-path and head-clearance as open. The head cylinder (0.5 m radius, 0.6 up, 0.3 down) is a placeholder. No 787 run reports minimum clearance and zero colliding segments. | `run_log.json` from a full 787 run with `min_clearance_m` >= 0.3 and `n_colliding` = 0. |
| R12 Code review | FAIL | No commits, no repo. `docs/homework/verification/license_audit.md` covers licences of ideas and libraries. | A clean, readable repo with a stated boundary. | GitHub repo (D4). |
| R13 Prices for all hardware | **FAIL** | Only the organizer's `data/official/sample-bom.pdf` exists. `sensor_models.json` has `price_usd` null (Zivid MR130: "No public price found"). | Price and source per item, including crane, tracker, bots, mounts. | BOM PDF (D1). |
| R14 AI tools recorded | NOT TESTED | No provenance file found (no `THIRD_PARTY.md`, no `docs/provenance.md`). | List of AI tools and where used. | `docs/provenance.md` and the same text in the write-up. |
| R15 Open services allowed | PASS (n/a) | No constraint. | None. | None. |
| R16 Show the real system | FAIL | No URDF, MJCF or USD. `prototype/viewer/index.html` is a local static point-cloud viewer (README in `prototype/viewer/`). | Real product models, joint motion, paths, FOV frustums, fiducial positions. | Model assets with licences, a playback page (hosted too). |
| R17 Detect, show, log collisions | PARTIAL | Truth-side checks in `safety_eval.py`. `capture_summary` and `n_skipped_collision` in `run_log.json`. | A collision log with time and touching parts for object, hangar and robot-robot. A 3D display. A deliberate-collision test per contact type. | Collision event log in `run_log.json` and a test per type. |

Count: PASS (n/a) 2 (R5, R15), PARTIAL 8 (R1, R2, R4, R7, R8, R9, R11, R17), FAIL 6 (R3, R6, R10, R12, R13, R16), NOT TESTED 1 (R14).

## 4. Deliverables

| ID | Deliverable | Status | Evidence | Missing | Artifact that closes it |
|---|---|---|---|---|---|
| D1 | BOM PDF with prices, sources, Notes column | FAIL | Not on disk. Reference only: `data/official/sample-bom.pdf`. | Everything. Hardware is unselected. | `docs/submission/bom.pdf` after hardware freeze. |
| D2 | Write-up appended to the BOM PDF | FAIL | Not on disk. Source notes exist in `docs/design_decision.md` and `docs/design/*`. | Architecture, scan strategy, pose method, registration, planned-contact parts, cost vs time, triangle assumption. | Write-up pages in the same PDF. |
| D3 | Sensor config file with datasheet links | PARTIAL | `prototype/config/sensor_models.json` (datasheet URLs, FOV, range, noise, field status). `tests/test_sensor_models.py` (not rerun by me). | All entries unselected, some prices and rates null. Must match BOM and sim models. A schema test for the final file. | Final `sensors.json` plus a schema test and a BOM-match test. |
| D4 | GitHub repo with local-run README, PLY output | FAIL | `git log`: no commits. No root README, LICENSE, THIRD_PARTY.md, dependency file. Only `.venv` is the dependency record. | Clean-clone run on a second machine. | Repo with README, LICENSE, THIRD_PARTY.md, pinned dependencies, and a clean-clone log. |
| D5 | Shareable link: upload STL, download PLY, live 120 h | FAIL | `prototype/web/app.py`, `ui.html`, `web/tests/test_web_shell.py`, `test_web_ui.py` exist (local only, not run by me). | A host. An STL-input runner. Upload limits, expiry and deletion (X1). 120-hour lifetime plan. | Deployed URL, upload-validation tests, uptime monitor, restart runbook, host credit check through submission + 120 h + margin. |
| D6 | Demo video (optional) | NOT TESTED | None. | Recording. | Video file or link. |
| D7 | Upload checklist | NOT TESTED | None. | Walk each item at the end. | Ticked copy of the checklist. |

### Local run, PLY output and run needs

| Item | Status | Evidence | Missing |
|---|---|---|---|
| Local run writes a PLY, a score and a log | PASS (for named synthetic objects and the 787 sample) | `prototype/outputs/smoke_cube/`, `smoke_787/`, `small_full_stop/` each have `cloud.ply`, `score.json`, `run_log.json`. | Outputs are from earlier code states. Regenerate on final code. |
| PLY readable by an outside tool | NOT TESTED | `estimation.read_ply` exists. | Open one PLY in MeshLab or CloudCompare. |
| Runtime limit (X4, 30 min on a laptop) | NOT TESTED | `small_full_stop` run log: `total_time_s` 480.5 is simulated time for 59 views. Wall time is not recorded for a full plan. A capped run left a 591 MB PLY (`prototype/outputs/small_coverage_stop/cloud.ply`). | Wall time and peak memory of a full uncapped run. Round-2 review recommends a 100-view timing smoke first. |
| Hosted run needs | NOT TESTED | No host chosen. | Host limits (CPU, memory, job time), graceful partial PLY on timeout. |
| Cleanup (X5) | NOT TESTED | None. | Test showing no leftover uploads or processes. Many python processes are running now; not checked whether they are stale. |

### Retention of the hosted link (D5 lifetime)

Nothing exists. Needed: a host with credit for submission + 120 h + margin; the deadline re-checked on the gate page (estimate in `requirements.md`: about 2026-12-20 19:20 UTC); an uptime monitor; test runs at +24 h, +72 h, +119 h; a teardown plan after the window (delete uploads, rotate secrets). Artifact: `docs/submission/hosting_runbook.md`.

## 5. Other rules and gates

| Item | Status | Evidence | Missing |
|---|---|---|---|
| Hangar triangle mismatch recorded (35,794 vs 34,156) | PARTIAL | `docs/assumptions.md`. | Also in README and write-up. A test for 84 + 50 x N bytes. |
| Official assets in `data/official/` | PASS | `b787_10.stl`, `Hangar_model.stl`, `sample-bom.pdf`, `scan.ply` present. `scripts/fetch_official.py`. | Decision on whether gated assets may be redistributed in the repo. |
| Secrets not in repo (X2) | NOT TESTED | `.gitignore` exists. No secret scan run. | Secret scan on the final history. |
| Licence and provenance (X3) | PARTIAL | `docs/homework/verification/license_audit.md`. | `THIRD_PARTY.md`, repo LICENSE. |
| Upload handling (X1) | NOT TESTED | `web/app.py` has a 32-hex job id pattern. I did not audit size cap, expiry or deletion. | Upload-validation tests (oversized, malformed, wrong type, path tricks). |
| Quality of results on the 787 | FAIL | See bottom line, item 1. `docs/design/small_round2_review.md`: planner ceiling is 65.5% of truth samples, not 96.5%; 5,395 views at 5 s crane settle is about 3.2 h. | A valid uncapped baseline, then continuous mode. |
| Unknown-object search | PARTIAL | `search_coarse` and `search` events in run logs find the 787 (bbox in `small_full_stop/run_log.json`). `tests/test_search_*.py`. | Runs on at least 3 unseen shapes with one config. |
| Test suite state | PARTIAL | `regression_final.json`: 19 of 19 files pass, but it excluded `test_integration.py`, `test_coverage_planner.py`, `test_search_diagnosis.py`. Later reports mention 81 tests; I found no file for that run. Today: boundary file 36 pass, 1 fail. | A full run of all 23 test files, one at a time. A run of three test files together timed out at 200 s for me, so run per file. |

## 6. What closes the most, in order

1. Fix the BOM in `prototype/web/app.py` so the boundary gate is green again. Extend the restricted list to the top-level planner files.
2. Add the STL-input flag, then run 3 different STLs with one config (R10, D5).
3. Run a valid uncapped 787 baseline at native resolution; record wall time, memory, `min_clearance_m` and colliding segments.
4. Freeze hardware; write the BOM, sensor config and write-up from one source so they match.
5. Add the collision event log (time, parts) and one test per contact type.
6. Add real robot models and a playback page (R16).
7. Make the repo (commit, README, LICENSE, THIRD_PARTY.md, CI), deploy, set the monitor.

## 7. Not checked

I did not rerun any simulation or test other than `test_boundaries.py`. Result files cited were read, not regenerated. I did not read the three external reports, `docs/homework/risk_register.md` or the pose-anchor CSVs in detail. Processes started by other workers were running during this audit and may change the files named here.
