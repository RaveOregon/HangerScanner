# Compliance re-audit (read only)

Date: 2026-12-19. Baseline: `docs/design/submission_readiness.md` (6 FAIL, 8 PARTIAL, 1 NOT TESTED, 2 n/a).
Method: light reads and greps only. I ran no test, no mission, no build. I did not edit code. "Tests pass" below is quoted from the brief or from result files, not re-run by me.
Tree state: HEAD `1b6ec1f`. The working tree has uncommitted edits (`git status`: `coverage_planner.py`, `run_small.py`, `web/app.py`, `web/ui.html`, `viewer/index.html` modified; `collision_log.py`, `tests/test_collision_log.py` untracked). The snapshot commit does not hold the latest collision work.
Rule texts: `docs/homework/requirements.md` (R1-R17 line 32 onward, FAQ F1-F11 from line 49).
Status words: PASS, PARTIAL, FAIL, NOT TESTED (nothing found that shows it).

## Bottom line

Moved since the first audit: R10 (FAIL to PARTIAL), R17 (PARTIAL, much better), R16 (FAIL to PARTIAL), R13 (FAIL to PARTIAL), D1, D3, D5 (FAIL to PARTIAL), D4 (FAIL to PARTIAL). Boundary BOM bug and restricted-file list are fixed.
Unchanged and the biggest score risks: no valid full-787 baseline (R-quality, X4), no battery model (R3, no hit anywhere in `prototype/*.py`), no hardware selected (`selection_status: none_selected` in `prototype/config/sensor_models.json:4` and `docs/submission/sensor_config_draft.json:6`), nothing deployed (`deploy/HOSTING.md` says "plan only"), no README/LICENSE/THIRD_PARTY at repo root, no provenance file (R14).
Counts now (17 rules): PASS 2 (n/a rules R5, R15), PARTIAL 12, FAIL 2 (R3, R6), NOT TESTED 1 (R14).

## 1. Rules and FAQ must-show items

| Item | Status | Evidence | Missing |
|---|---|---|---|
| R1 Real hardware only | PARTIAL | Candidates with datasheet URLs: `prototype/config/sensor_models.json`, `docs/submission/sensor_config_draft.json:54,70`. BOM H priced lines: `docs/submission/bom_h_draft.md:18-21`. | Nothing selected (`sensor_models.json:33,66,101` `selected: false`). Crane, ground bot and mounts need a chosen make/model. |
| R2 Real specs in sim | PARTIAL | FOV/range/noise with `field_status` in `sensor_models.json` and the sensor config draft. | Motioncam range/footprint still marked assumed. No robot spec file (reach, speed, accel, joint limits). Sim resolution is capped by `max_rays` (native is about 2 Mpx). |
| R3 Real batteries | FAIL | Grep for `battery\|charge` over `prototype/*.py` and `config/small.json`: no hit. | Battery life, charge time and return-to-charge, in the time model and the viewer. |
| R4 At most 20 sensors | PARTIAL | `prototype/config/small.json:27` `total_if_active_target_counts: 9` (8 without). | No generated count report from the final config. Fiducial and safety-lidar counting is an open question (`docs/design/gmr_questions.md`), but 8-9 is under 20 either way. |
| R5 Any platform | PASS (n/a) | No constraint. | None. |
| R6 Same sim behind link and in repo | FAIL | `deploy/HOSTING.md:3` "plan only. Nothing deployed". `deploy/Dockerfile` exists. | A live deployment of the committed code, and a note of which commit it runs. |
| R7 No STL shortcuts | PARTIAL | `prototype/tests/test_boundaries.py:44-46,148-149` now covers `estimation`, `planner`, `coverage_planner.py`, `search_stage.py`, `paths.py`, `continuous_adapter.py`, `floor_crop.py`. 247 pass (brief). `collision_log.py:2` says autonomy must never import it. | `search_pipeline.py`, `search_scan.py` and `integration.py` are not in `RESTRICTED_MODULES`. `integration.py` loads the object STL (first audit: lines 143,156) and mixes sim and planner. No runtime file-access trace. No CI. |
| R8 No ground-truth poses | PARTIAL | Static test as above. First audit: `integration.py:730` drops `actual_pose` before the stitcher. | No "stitch without truth gives same cloud" test. Pose error is injected noise (`estimation.inject_pose_noise`, scenario `P1_tls_targets` at `small.json:201`), not a real tracker. |
| R9 Stitch and merge in one world frame | PARTIAL | `estimation.Stitcher`, `tests/test_estimation.py`, one `cloud.ply` per run. | No crane-vs-ground overlap error (mm) from a full 787 run. |
| R10 Fully autonomous, no per-object settings | PARTIAL | `prototype/run_small.py:5,7,48-57` `--stl <path>` derives the config. `prototype/web/app.py:38` runs it with `--stl {stl}`. | The `web/app.py:7` docstring still says "the runner has no STL input flag" (stale). No 3-STL run log with one config. 787-class exit code 2 "target not found" (`app.py:42`) is the failure path and is untested on odd shapes. |
| R11 Do not touch the object | PARTIAL | `prototype/safety_eval.py`, `experiments/results/safety_eval_tests.json`. Exit code 10 "unsafe route" (`web/app.py:42`). | Round-2 gate failed on swept path and head clearance. First audit: b787 route collisions found by the safety checker, route repair open. No full 787 run with `min_clearance_m` >= 0.3 and zero colliding segments. |
| R12 Code review | PARTIAL | One commit `1b6ec1f` ("Snapshot ... pre-merge"). `docs/design/` explains the boundary. `docs/submission/README_draft.md` section 6 "The truth boundary". | No public repo, no history, no CI. Working-tree edits uncommitted. |
| R13 Prices for all hardware | PARTIAL | `docs/submission/bom_h_draft.md:18-21` has Low/High price, basis, source URL (8 URLs found in the file). `docs/design/structure_costs.md` prices structures. Premium notes at `bom_h_draft.md:101`. | Prices are candidate arithmetic, marked [HC]/[E] (estimate, no source) on some lines. Hardware not frozen. Totals not final. |
| R14 AI tools recorded | NOT TESTED | No `THIRD_PARTY.md`, no `docs/provenance.md` found. | List of AI tools and where used; same text in the write-up. |
| R15 Open services allowed | PASS (n/a) | No constraint. | None. |
| R16 Show the real system | PARTIAL | URDF-derived models in `prototype/viewer/models_manifest.json` (Zivid 2+ M130/M60/L110, Zivid 3 XL250, PhoXi S/M, MiR250). Assets under `assets/models/{zivid-ros,phoxi_camera,mir_robot}`, each with licence (`manifest` `license` block). `viewer/models.mjs:34` forward kinematics from joint values. `models.mjs:80,97` draws a translucent FOV mesh. | No model for the crane, crane head, TLS, tracker or safety lidar (`docs/design/model_assets.md` section 3-4 lists gaps; OTTO 100 is box-only). Joint playback for a moving robot is not shown: path playback needs positions the run_log does not hold (`viewer/index.html:286`). FOV is drawn on a model, not tied to capture time. |
| R17 Detect, show, log collisions | PARTIAL | `prototype/collision_log.py:4-8` per-event log: sim time, unit, part, other body (object, hangar wall, unit), clearance, position, `planned`. `run_small.py:10,102` writes `collision_log.json`. `viewer/index.html:41,48,62` loads and shows it (red unplanned, grey planned). `tests/test_collision_log.py` (untracked). | `collision_log.py:17,21`: object penetration needs a watertight mesh (787 is not), hangar is a bounding box only. Hooked from `run_small.py`, not `integration.py` (by design). Not committed. Deliberate-collision test per contact type not confirmed by me. |
| F1 Real product models | PARTIAL | As R16: URDF meshes for 7 sensor/ground products. | Crane, TLS, tracker, lidar. |
| F2 Joint motion (walk/arm/rover/gantry/pan-tilt) | FAIL | `models.mjs:34` can pose joints, but no scenario drives joint values; a ground bot is a moving body only. | A pose stream per unit in `run_log` and a viewer that plays it. A rover "sliding" is allowed only if the product has no moving joints. Crane gantry motion needs a model. |
| Drone attitude | PASS (n/a for Small) | Small has no drone (`small.json` layout: crane plus ground bots). | If any drone is added: roll/pitch/yaw, flight and charge-return. Not tested. |
| Trajectories and planned paths | PARTIAL | `collision_log.py:43-72` builds timed per-unit trajectories. `viewer/index.html:277-286` path playback. | `run_log` has counts, not positions, for existing runs. Planned vs flown path overlay not shown. |
| Sensor models + FOV while recording | PARTIAL | `models.mjs:80,97` FOV mesh. `sensor_models.json` holds FOV/range. | FOV is not animated with capture events. Needs run_log capture positions. |
| Fiducial positions | PARTIAL | `small.json:201,281` target scenario and TLS station check. | Targets/fiducials are not drawn in the viewer (no marker code beyond the path marker, `index.html:251`). Not priced as a separate BOM row unless added. |
| Collision show + log | PARTIAL | See R17. | See R17. |
| F10 20-sensor limit | PARTIAL | See R4. | Count report. |

Not read in detail: F3-F9, F11 (see `requirements.md:49-62`). X1-X7 are covered in section 2.

## 2. Deliverables

| Deliverable | Status | Evidence | Missing |
|---|---|---|---|
| D1 BOM PDF with sources and Notes | PARTIAL | `docs/submission/bom_h_draft.pdf` (15,904 bytes), `bom_h_draft.md:18` columns incl. Source URL and price basis; `bom_h_draft.md:101` Notes for premium items. Build script `docs/submission/build_bom_pdf.py`. | Draft, "No hardware is selected" (`bom_h_draft.md:3`). Some prices [E]/[HC]. Needs a Notes column per row for TLS, tracker, crane, ground sensors (check PDF, I did not render it). |
| D2 Write-up at the end of the BOM PDF | FAIL | Not on disk in the PDF. Source notes only (`docs/design/*`, `docs/assumptions.md`). | Four sections: architecture, scan strategy, pose method and registration, cost vs time, assumptions. |
| D3 Sensor config with datasheet links | PARTIAL | `docs/submission/sensor_config_draft.json` (datasheet URLs at lines 54, 70). `prototype/config/sensor_models.json`. | `selection_status: none_selected`. Must equal the final BOM and the sim config. No schema or BOM-match test confirmed. |
| D4 Repo + local run, PLY output | PARTIAL | `docs/submission/README_draft.md` sections 2-5 (install, hangar STL, run any STL). `run_small.py --stl`. `deploy/requirements.txt`. | No root README, LICENSE, THIRD_PARTY.md. No clean-clone run. Uncommitted work. |
| D5 Live link 120 h: upload, download, mode | PARTIAL | `prototype/web/app.py` (upload, job id, 409 when busy, 24 h TTL, size cap, token; `deploy/HOSTING.md` env table). `web/ui.html:70` polls status. Mode is background run plus download (HOSTING.md "Download"). | Nothing deployed. No fast-forward and no email in the UI (only background mode, which D5 allows). Peak RAM and run time of a full job not measured (`HOSTING.md` "Not measured"). No uptime monitor or runbook. |
| Floor crop | PARTIAL | `prototype/floor_crop.py:1,17,67` sensed-only floor plane fit and mask (listed as a restricted module in the boundary test). | Patch pending (per brief). Not confirmed wired into the run or tested on a 787 cloud. |
| X1 Upload handling | PARTIAL | Size cap, face cap, TTL, job-id pattern in `web/app.py`/`HOSTING.md`. | Upload-validation tests (malformed, wrong type, path tricks) not confirmed. |
| X2-X3 Secrets, licences | PARTIAL | `.gitignore`; `docs/homework/verification/license_audit.md`; model licences in the manifest. | No secret scan. No THIRD_PARTY.md. |
| X4 30-min laptop run | NOT TESTED / likely FAIL | `docs/design/small_round2_review.md`: about 3.2 h at 5 s crane settle (first audit). Latest timing: crane units about 755 views each set a makespan near 4,800 s simulated (worker report). | Wall time, peak memory, time target. |
| Valid 787 baseline | FAIL | Only `prototype/outputs/small_full_stop/score.json`: 0.28% at 3 mm (first audit, 59 views, 20k rays). | Uncapped native-resolution full run with safe routes, and a score. |
| D6 video, D7 checklist | NOT TESTED | None. | Optional video; end-of-job checklist. |

## 3. Top 8 gaps, ranked by score risk retired per hour

Ranking is my judgement. Hours are rough estimates, not measured.

| # | Gap | Why it ranks here | One-line fix | Files | Rough hours |
|---|---|---|---|---|---|
| 1 | Hosted link not live (R6, D5) | Hard gate. Without it the judges cannot run anything. Plan and Dockerfile already exist. | Deploy `deploy/Dockerfile` to the chosen host with `--workers 1`, measure RAM on a 100-view job, set a monitor. | `deploy/HOSTING.md`, `deploy/Dockerfile`, new `docs/submission/hosting_runbook.md` | 1-2 |
| 2 | Write-up missing (D2) | Required deliverable, FAIL today, text sources exist. | Write the four sections from `docs/design/*` and `docs/assumptions.md`, append to the BOM PDF in `build_bom_pdf.py`. | `docs/submission/writeup.md` (new), `docs/submission/build_bom_pdf.py` | 1-2 |
| 3 | Hardware not frozen (R1, R13, D1, D3) | Three items depend on one decision. BOM, sensor config and sim must match. | Freeze layout H, set `selected: true`, copy prices/URLs into `sensor_config_draft.json` and `bom_h_draft.md`, add one test that the three files agree. | `prototype/config/sensor_models.json`, `docs/submission/sensor_config_draft.json`, `docs/submission/bom_h_draft.md`, new `prototype/tests/test_bom_match.py` | 1-2 |
| 4 | Repo basics (D4, R12, R14, X3) | Cheap, binary, easy to lose points. | Add root `README.md` (from `README_draft.md`), `LICENSE`, `THIRD_PARTY.md`, `docs/provenance.md` (AI tools). Commit the working tree. Fix the stale docstring `web/app.py:7`. | `README.md`, `LICENSE`, `THIRD_PARTY.md`, `docs/provenance.md`, `prototype/web/app.py` | 1 |
| 5 | No valid 787 run and no safe route (R11, R9, X4, quality) | Largest score risk (3 mm coverage, collisions, run time) but needs a long run and route repair. EXTERNAL AGENT: route repair and head clearance sit in `prototype/integration.py` and `prototype/coverage_planner.py`. | Run one uncapped 787 job after route repair; record wall time, RAM, `min_clearance_m`, `collision_log.json` event count and score. | `prototype/integration.py` (external), `prototype/coverage_planner.py` (external), `prototype/run_small.py` | 3-6 (waits on the owner) |
| 6 | No battery model (R3) | A rule with a plain FAIL and no code at all. Affects time-to-scan. | Add battery capacity, runtime and charge time per ground bot/crane head to the robot spec; add a time-model term and a test. Time term touches the planner: EXTERNAL AGENT for the planner part. | `prototype/config/small.json`, new `prototype/battery.py`, `prototype/integration.py` (external) | 2-3 |
| 7 | Viewer lacks crane/TLS/tracker models, joint play, fiducials, FOV timing (R16, F1, F2) | Visible in the demo. Large work if every model is real. | Add capture positions and per-unit pose streams to `run_log.json`/`collision_log.json`; draw fiducials; use the box-only fallback only where no URDF exists and say so. | `prototype/viewer/index.html`, `prototype/viewer/models.mjs`, `prototype/collision_log.py`, `prototype/run_small.py` | 3-5 |
| 8 | Unknown-STL robustness, 3-STL proof (R10, R7) | Judges upload unseen STLs. One failure path ("target not found") can look like a bug. | Run `--stl` on three different STLs with one config, save logs; add `search_pipeline.py`, `search_scan.py` to `RESTRICTED_MODULES`; add the "stitch without truth" test. | `prototype/run_small.py`, `prototype/tests/test_boundaries.py`, `prototype/experiments/results/` | 1-2 |

Gaps not in the top 8: floor-crop wiring and its 787 test (`prototype/floor_crop.py`), upload-validation tests (`prototype/web/tests/`), runtime trace of STL opens, CI job, demo video, PLY open check in MeshLab.

## 4. Not checked

I did not run any test, so the 247 boundary pass and the collision tests are from your brief. I did not open the PDFs, so Notes content in `bom_h_draft.pdf` is judged from the markdown. I did not read F3-F9 and F11 in full, `integration.py` or `coverage_planner.py` line by line, or the 787 route-repair state. Uncommitted edits may change several rows above.
