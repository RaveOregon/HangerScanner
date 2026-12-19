# Compliance re-audit v2 (read only)

Date: 2026-12-19. Previous audit: `docs/submission/compliance_reaudit.md` (HEAD `1b6ec1f`).
Now: HEAD `1b1443b`, 9 commits, no git remote. Working tree clean except this audit and `docs/submission/sensor_config_audit.md` (untracked).
Method: file reads and greps only. I ran no test, mission or build. "Tests pass" is quoted from `docs/submission/clean_install_check.md` (web 37, boundary 270) and result files, not re-run.
Rule text: `docs/homework/requirements.md` (R1-R17 from line 32, FAQ F1-F11 from line 49).

## Counts (17 rules)

| PASS | PARTIAL | FAIL | NOT TESTED |
|---|---|---|---|
| 2 (R5, R15, both "no constraint") | 14 | 1 (R6) | 0 |

Before: PASS 2, PARTIAL 12, FAIL 2 (R3, R6), NOT TESTED 1 (R14).
Moved: R3 FAIL to PARTIAL (model built, not wired in). R14 NOT TESTED to PARTIAL (`docs/provenance.md` exists).
No rule is PASS on evidence yet. R6 is the only hard FAIL.

## 1. Rules and FAQ

| Item | Before | Now | Evidence (path:line) | What is still missing |
|---|---|---|---|---|
| R1 Real hardware | PARTIAL | PARTIAL | `prototype/config/sensor_models.json:4` `none_selected`, `:33,66,101` `selected: false`; `docs/submission/bom_h_draft.md:3` "No hardware is selected" | Owner has not frozen layout H. |
| R2 Real specs | PARTIAL | PARTIAL (better) | `docs/submission/sensor_config_fixes.md` (AT960 FOV 290 deg, T-Mac, Ranger Mini speed/payload from manuals); commit `1b1443b` | Ranger accel, T-Mac rotation noise are `[E]`. Sim uses one `motioncam_like` model, BOM lists S+ and M. Ground sensor sweeps to 1.6 m, M max is 0.939 m (`sensor_config_fixes.md` "Still open" 1-2). |
| R3 Real batteries | FAIL | PARTIAL | `prototype/battery.py:1-3,35,87`; `prototype/config/medium_h.json:1270`; `prototype/tests/test_battery.py` (10 pass, `sensor_config_fixes.md`); `experiments/results/battery_integration.patch` | No hit for "battery" in `integration.py`, `run_small.py` or `coverage_planner.py`. Not in the time model. `writeup_draft.md:36,92` says "not validated". No battery hardware in BOM totals. |
| R4 At most 20 sensors | PARTIAL | PARTIAL | `prototype/config/small.json:27` 9; `prototype/config/medium_h.json:49` 14 (both under 20) | No generated count report from the frozen config. |
| R5 Any platform | PASS (n/a) | PASS (n/a) | none | none |
| R6 Same sim behind link and repo | FAIL | FAIL | `deploy/HOSTING.md:3` "plan only. Nothing deployed"; `README.md:134` "Dockerfile and hosted link are not built or tested" | A live deployment, the commit it runs, RAM and run time of one job. |
| R7 No STL shortcuts | PARTIAL | PARTIAL (better) | `prototype/tests/test_boundaries.py:46-47` `RESTRICTED_MODULES` now includes `search_pipeline.py`, `search_scan.py`; `collision_log.py:2` autonomy never imports it | `integration.py` is still outside the list (it loads the object STL and mixes sim and planner). No runtime file-open trace. No CI. |
| R8 No truth poses | PARTIAL | PARTIAL | `test_boundaries.py:173,180,198` (`test_stitching_ignores_actual_pose` exists, per `writeup_factcheck.md` row 4.8); `estimation/__init__.py:1-4,44-47` | Pose error is injected noise (`integration.py:1530`), not a measured tracker/TLS pose. Test body not read by me. |
| R9 One world frame | PARTIAL | PARTIAL (better) | `prototype/estimation/registration.py` (ICP + pose graph); `experiments/results/registration_report.json` (synthetic: point RMS 10.7 mm to 4.8 mm); `tests/test_registration.py`; `registration_integration.patch` | Not wired: no "registration" hit in `integration.py` or `run_small.py`. Synthetic scene only. No crane-vs-ground overlap error from a full run. |
| R10 Autonomous, no per-object tuning | PARTIAL | PARTIAL (better) | `run_small.py --stl`; `experiments/results/three_stl_proof.json` (same config, 3 of 4 exit 0: table, pole, L-shape; `tiny_cube_0.02m` exit 2, `search_found: false`); `web/app.py:38` | No 787 proof. Tiny object fails by design with exit 2. Stale docstring from last audit is gone. |
| R11 Do not touch object | PARTIAL | PARTIAL (weak) | `prototype/safety_eval.py`; `experiments/results/_safe_paths_b787.json` shows `n_colliding: 451`, `min_clearance_m: 0.0` in the variants I read | No saved 787 route with zero colliding segments and clearance >= 0.3 m. Route repair is in Claude's files. |
| R12 Code review | PARTIAL | PARTIAL | `README.md` (8,444 B), `LICENSE`, `THIRD_PARTY.md`, `docs/provenance.md`; 9 commits (`git log`) | `git remote -v` is empty: no public repo. History is snapshot-style (`1b6ec1f` "Snapshot", `2802c1c` "WIP snapshot"). No CI. |
| R13 Prices | PARTIAL | PARTIAL | `bom_h_draft.md:20-22` (low/high, basis, URL) | `[HC]` and `[E]` tags remain (`:8-10`). Totals not final. Battery hardware unpriced. |
| R14 AI tools recorded | NOT TESTED | PARTIAL | `docs/provenance.md:1-12` lists Kiro, Claude Code, ChatGPT, Claude reports | Same text is not in the write-up. Not linked from the BOM PDF. |
| R15 Open services | PASS (n/a) | PASS (n/a) | none | none |
| R16 Show real system | PARTIAL | PARTIAL (better) | `prototype/playback_export.py:3-7` (2 Hz poses per track, captures, fiducials, "gaps" list); hook at `run_small.py:117-121`; `viewer/index.html:77-96,499` (playback, fiducial toggle, FOV while capturing, real models); `viewer/models_manifest.json` | Not opened in a browser by any report I read. No real model for crane, TLS, tracker, safety lidar. Joint motion only where a URDF exists. |
| R17 Collisions | PARTIAL | PARTIAL | `prototype/collision_log.py:17,21` (object needs watertight mesh; hangar is a bounding box); `run_small.py` writes `collision_log.json`; viewer layer in `index.html` | 787 is not watertight. `writeup_draft.md:36` says robot-vs-robot and crane-vs-ground are not modelled. No deliberate-collision test per contact type confirmed. |
| F1 Real product models | PARTIAL | PARTIAL | See R16 | Crane, TLS, tracker, lidar. |
| F2 Joint motion | FAIL | PARTIAL | `playback_export.py:3` pose streams; `index.html:499` | Unverified in a browser. Gantry has no model. |
| F3 Drone | n/a | n/a | No drone in layout. | none |
| F4 Trajectories | PARTIAL | PARTIAL (better) | `playback_export.py` planned path + timed poses | Planned vs flown overlay unverified. |
| F5 Sensors/fiducials | PARTIAL | PARTIAL (better) | `index.html:85` fiducials checkbox; `playback_export.py:5` | Same: no browser check. Fiducials not priced as BOM rows (F10 says price them). |
| F7 Collision show + log | PARTIAL | PARTIAL | See R17 | See R17. |
| F8 Sim may use STL | PARTIAL | PARTIAL | `test_boundaries.py:46,150`; `README_draft.md` section 6 | `integration.py` boundary. |
| F9 Planned contact | not read | NOT TESTED | `collision_log.py` has a `planned` flag (per last audit) | Write-up must name planned-contact parts. `writeup_draft.md` has none. |
| F10 20-sensor limit | PARTIAL | PARTIAL | See R4 | Count report; price fiducials. |
| F11 Time scoring | not read | PARTIAL | `writeup_draft.md` section 2 | Time target unproven (X4). |

Deliverables and extras:

| Item | Before | Now | Evidence | Missing |
|---|---|---|---|---|
| D1 BOM PDF | PARTIAL | PARTIAL | `bom_h_draft.pdf` built Dec 18 23:27; `bom_h_draft.md:3` | Not rebuilt. `build_bom_pdf.py:12` defaults to `bom_draft.md`, not the H file. |
| D2 Write-up in PDF | FAIL | PARTIAL | `docs/submission/writeup_draft.md` (6 sections, 13.8 KB); `writeup_factcheck.md`; `writeup_registration_update.md` | Not appended to the PDF (`build_bom_pdf.py` has no write-up input). Draft claims on ICP were fixed to match `registration.py`, but "hook pending". |
| D3 Sensor config | PARTIAL | PARTIAL | `sensor_config_draft.json:6` `none_selected`; `sensor_config_audit.md` | Must match final BOM and sim. No test checks that. |
| D4 Repo + local run | PARTIAL | PARTIAL (better) | Root `README.md`, `LICENSE`, `THIRD_PARTY.md`; `clean_install_check.md` (fresh venv, cube smoke run, exit 0, 18 s, PLY 256 KB) | Only a 1 m cube. No clean Linux check (`README.md` TODO). No public repo. |
| D5 Live link | PARTIAL | PARTIAL | `web/app.py`; 37 web tests (`clean_install_check.md`) | Nothing deployed. |
| Floor crop | PARTIAL | PARTIAL | `integration.py:1277,1616` (its own crop is wired); `floor_crop.py` is a separate module, not imported (`writeup_factcheck.md` 4.4) | No 787 cloud check. |
| X4 30-min run | NOT TESTED | NOT TESTED | None new. Last number: about 3.2 h at 5 s settle (`docs/design/small_round2_review.md`) | Wall time, RAM. |
| Valid 787 baseline | FAIL | FAIL | Only the 0.28% at 3 mm run from the first audit | One uncapped, safe 787 run. |

## 2. Top 8 gaps, ranked by score risk retired per hour

Hours are my rough estimates.

| # | Gap | Rules | Hours | Owner |
|---|---|---|---|---|
| 1 | Hosted link not live | R6, D5 | 1-2 | owner decision (host, account, cost) |
| 2 | Hardware not frozen; BOM, sensor config and sim must match | R1, R2, R13, D1, D3 | 1-2 | owner decision |
| 3 | No valid 787 baseline; routes collide (451 colliding segments in `_safe_paths_b787.json`) | R11, R9, X4 | 3-6 | external Claude (integration.py/coverage_planner.py/planner) |
| 4 | Built modules not wired in: battery, registration (ICP + graph), collision hook | R3, R9, R17 | 1-2 | external Claude (integration.py/coverage_planner.py/planner) |
| 5 | Write-up not in the BOM PDF; BOM Notes and planned-contact text missing | D1, D2, F9, R14 | 1-2 | new task |
| 6 | Hosting readiness untested: upload validation, runbook, RAM on a small job | R6, D5, X1 | 1-2 | new task |
| 7 | Collision coverage gaps: hangar is a box, 787 not watertight, no robot-robot test | R17, F7 | 2-3 | new task |
| 8 | Playback and models never checked in a browser; no crane/TLS/tracker/lidar model | R16, F1, F2, F5 | 2-4 | new task |

Not in the top 8: no public repo or CI (R12, owner: pick GitHub and push, 0.5 h); `integration.py` not in `RESTRICTED_MODULES` (Claude's file); clean Linux install; fiducials as BOM rows (fold into #2).

## 3. Task specs for "new task" gaps

None of these touch `prototype/integration.py`, `prototype/coverage_planner.py` or `prototype/planner/`.

- **#5** Edit `docs/submission/build_bom_pdf.py` to take `bom_h_draft.md` and append `writeup_draft.md` as the last pages; add a Notes row for TLS, tracker, crane and ground sensors and a planned-contact paragraph; rebuild `bom_h_draft.pdf`; check page text with a PDF reader.
- **#6** Add tests in `prototype/web/tests/` for bad uploads (non-STL, empty file, over size, huge face count, path-trick filename, binary-vs-ASCII STL); write `docs/submission/hosting_runbook.md`; measure peak RAM and wall time of one `--max-views 20` cube job through `web/app.py`; no 787.
- **#7** In `prototype/collision_log.py` and `prototype/tests/test_collision_log.py` only: add a deliberate-collision test for each contact type (part vs object, hangar wall, unit vs unit, crane head vs ground unit), and a fallback for non-watertight meshes (nearest-surface distance); list limits in the file header.
- **#8** Open `prototype/viewer/index.html` with a small playback.json from a cube run in a headless browser (Playwright); screenshot the models, FOV, fiducials and path layers; list in `docs/design/model_assets.md` which units use a stand-in box; add one fallback model per missing unit only if a free URDF exists.

## 4. Not checked

I did not run any test, so the pass counts are quoted. I did not open the PDFs or the viewer. I did not read `integration.py` beyond greps, `test_boundaries.py` bodies, or `_safe_paths_b787.json` in full; the 451 colliding segments are from the first variants shown and may not describe the repaired route. FAQ items F6 was not assessed.
