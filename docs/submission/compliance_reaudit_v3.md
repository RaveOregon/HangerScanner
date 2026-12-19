# Compliance re-audit v3 (read only)

Date: 2026-12-19. Previous: `docs/submission/compliance_reaudit_v2.md` (HEAD `1b1443b`).
Now: HEAD `aa92813`, 9 commits since v2, no git remote (`git remote -v` empty).
Method: file reads, greps, `git log`. One light test run, one process, no b787:
`pytest prototype/tests/test_collision_log.py prototype/web/tests/test_web_bad_uploads.py prototype/tests/test_battery.py` gave **44 passed** (17 s).
Other pass counts are quoted from docs (`collision_hangar_wiring.md`: boundaries 291). Rule text: `docs/homework/requirements.md`.
No code edited. Nothing written under `prototype/tests`.

## Counts (17 rules)

| PASS | PARTIAL | FAIL | NOT TESTED |
|---|---|---|---|
| 2 (R5, R15: no constraint) | 14 | 1 (R6) | 0 |

Same totals as v2. Evidence got better in R3, R16, R17, R6 and R14, but no rule changed class. No rule is PASS on evidence.

## 1. Rules

| Rule | v2 | Now | Evidence | Still missing |
|---|---|---|---|---|
| R1 Real hardware | PARTIAL | PARTIAL | `prototype/config/sensor_models.json` (`none_selected`); `docs/submission/bom_h_draft.md` (all "candidate") | Owner has not frozen H or the camera. |
| R2 Real specs | PARTIAL | PARTIAL | `docs/submission/sensor_config_fixes.md`; `sensor_config_audit.md`; commit `1b1443b` | `[E]` values for Ranger accel and T-Mac noise. One sim camera model vs S+/M in the BOM. |
| R3 Real batteries | PARTIAL | PARTIAL | `prototype/battery.py`; `prototype/tests/test_battery.py` (in my 44 passed); `medium_h.json` battery block | No `battery` hit in `integration.py`, `run_small.py` or `coverage_planner.py`. Not in the time model. No battery rows in BOM. |
| R4 At most 20 sensors | PARTIAL | PARTIAL | `small.json` 9, `medium_h.json` 14 | No generated count report or test. |
| R5 Any platform | PASS | PASS | none needed | none |
| R6 Same sim behind link and repo | FAIL | FAIL | `docs/submission/hosting_runbook.md` ("nothing is deployed"; one small job: 9.3 s, 321 MB peak); `deploy/HOSTING.md`; `prototype/web/tests/test_web_bad_uploads.py` | A live URL. Needs owner host choice. |
| R7 No STL shortcuts | PARTIAL | PARTIAL | `test_boundaries.py:46-47` `RESTRICTED_MODULES` | `integration.py` outside the list. No run-time file-open trace. No CI. |
| R8 No truth poses | PARTIAL | PARTIAL | `test_boundaries.py` stitching test; `estimation/__init__.py` | Pose error is injected noise, not a measured pose. |
| R9 One world frame | PARTIAL | PARTIAL | `estimation/registration.py`; `experiments/results/registration_report.json` (synthetic); `tests/test_registration.py` | Not wired: no `registration` hit in `integration.py`/`run_small.py`. |
| R10 Autonomous, no per-object tuning | PARTIAL | PARTIAL | `experiments/results/three_stl_proof.json` (3 of 4 shapes exit 0; 2 cm cube exit 2); `run_small.py --stl` | No 787 proof. |
| R11 Do not touch object | PARTIAL | PARTIAL (weak) | `prototype/safety_eval.py`; `_safe_paths_b787.json` (451 colliding segments in variants v2 read) | No saved 787 route with zero collisions and 0.3 m clearance. Planner owner. |
| R12 Code review | PARTIAL | PARTIAL | `README.md`, `LICENSE`, `THIRD_PARTY.md`, `docs/provenance.md` | No public repo, no CI, snapshot-style history. |
| R13 Prices | PARTIAL | PARTIAL | `bom_h_draft.md`; `bom_h_draft.pdf` rebuilt (10 pages, `bom_pdf_build.md`) | `[HC]`/`[E]` tags remain. Battery and fiducials unpriced. |
| R14 AI tools | PARTIAL | PARTIAL | `docs/provenance.md` | `writeup_draft.md:100` still says "TODO (owner)". PDF does not carry the list. |
| R15 Open services | PASS | PASS | none needed | none |
| R16 Show real system | PARTIAL | PARTIAL (better) | `docs/design/viewer_browser_check.md` (headless Edge: poses change over time in the synthetic demo, FOV while capturing, layer toggles, collisions); `prototype/experiments/edge_layers.py`, `edge_proxies.py`; `proxy_models_check.md`; `models_manifest.json` | Real models only for the AMR base (stand-in MiR250). Layout H proxies are dimension proxies, not vendor CAD. Crane head, bridge, cable, tracker, lidar: no model. The real run's poses do not move. Fiducial off-screen at default framing. |
| R17 Collisions | PARTIAL | PARTIAL (better) | `docs/design/collision_coverage.md` (5 contact types, each with a deliberate test); `collision_hangar_wiring.md` (real hangar STL 34,156 tris wired in `run_small.py`); `test_collision_log.py` (13 passed in v2 doc; in my 44) | 787 is non-watertight: 5 cm nearest-surface rule, not tested on a 787. Crane arm, tracker, cable sway not modelled. No full 787 audit time. |

## FAQ

| Item | v2 | Now | Evidence / gap |
|---|---|---|---|
| F1 Real product models | PARTIAL | PARTIAL | Same as R16. |
| F2 Joint motion | PARTIAL | PARTIAL | Only MiR250 wheel joints move (`viewer_browser_check.md`). No sensor or crane joints. |
| F3 Drone | n/a | n/a | No drone. |
| F4 Trajectories | PARTIAL | PARTIAL | Playback path shown; planned vs flown overlay in a real run not shown. |
| F5 Sensors/fiducials | PARTIAL | PARTIAL | Drawn; off-screen at default framing. Fiducials not BOM rows. |
| F6 | not assessed | NOT TESTED | I could not map F6 from requirements without a full read of the FAQ; check it. |
| F7 Collision show + log | PARTIAL | PARTIAL | See R17. |
| F8 Sim may use STL | PARTIAL | PARTIAL | `integration.py` boundary. |
| F9 Planned contact | NOT TESTED | PARTIAL | `writeup_draft.md:36` "Planned contact" paragraph (wheels on floor only), now in the PDF (`bom_pdf_build.md`). |
| F10 20-sensor limit | PARTIAL | PARTIAL | See R4. |
| F11 Time scoring | PARTIAL | PARTIAL | Target unproven. |

## Deliverables and extras

| Item | v2 | Now | Evidence | Missing |
|---|---|---|---|---|
| D1 BOM PDF | PARTIAL | PARTIAL (better) | `bom_h_draft.pdf` 10 pages, Notes column, built from H file (`build_bom_pdf.py`, `bom_pdf_build.md`) | Checked by text only, not by eye. Camera not frozen. |
| D2 Write-up in PDF | PARTIAL | PARTIAL (better) | Pages 7-10 of the PDF = `writeup_draft.md` | AI-tools TODO. "Planned" vs "built" items must match code. No 787 result. |
| D3 Sensor config | PARTIAL | PARTIAL | `sensor_config_draft.json`; `sensor_config_audit.md` | No test that it matches BOM and sim. |
| D4 Repo + local run | PARTIAL | PARTIAL | `README.md`; `clean_install_check.md` | Cube only. No Linux check. No public repo. |
| D5 Live link | PARTIAL | PARTIAL | `web/app.py`, bad-upload tests, `measure_job.py`, runbook | Not deployed. |
| Demo | none | PARTIAL (new) | `docs/submission/demo_script.md`, `demo_shots/` | Uses a capped 4-view cube run; 787 slot empty. |
| X4 30-min run | NOT TESTED | NOT TESTED | about 3.2 h at 5 s settle (`docs/design/small_round2_review.md`) | Planner. |
| Valid 787 baseline | FAIL | FAIL | none | Planner. |

## 2. What changed since v2

| Commit | Change | Effect |
|---|---|---|
| `dd37988` | BOM PDF built from `bom_h_draft.md`, write-up appended, Notes column, planned-contact paragraph | D1, D2, F9 up. v2 gap #5 closed. |
| `92e9891` | Per-contact-type collision tests, hangar mesh arg, non-watertight fallback | R17 evidence. v2 gap #7 mostly closed. |
| `3c055b9` | Real hangar mesh passed to collision audit in `run_small.py`; coarse grid (fixed a 3 GiB MemoryError); cable anchor | R17 wired. Real-hangar test ran on cubes only. |
| `34013c5` | Bad-upload tests, `measure_job.py`, hosting runbook | R6 prep. v2 gap #6 closed. Link still not live. |
| `b84db5e` | Headless Edge viewer check, stand-in list | R16 shown in a browser. v2 gap #8 half closed. |
| `4e000af`, `daf97f7`, `aa92813` | Layout H models and dimension proxies, AT960 placeholder | R16/F1 partly. Not vendor CAD. |
| (hook) | `run_small.py` now calls `playback_export` and `collision_log` | R16 pose streams are written by the run. |

Not changed: battery and registration are still not wired into the runner. Planner state is unchanged. Open v2 claims I did not recheck: R8 test bodies, `_safe_paths_b787.json` in full.

## 3. Ranked remaining gaps

Tags: (a) waits on the external planner fix (`prototype/integration.py`, `prototype/coverage_planner.py`); (b) waits on the owner; (c) nothing, start now.

| # | Gap | Rules | Tag |
|---|---|---|---|
| 1 | No valid, safe, uncapped 787 baseline; routes collide; time unproven | R11, R9, R17, X4, R10 | (a) |
| 2 | Hosted link not live | R6, D5 | (b) host, account, cost |
| 3 | Hardware not frozen (camera M+ vs S+/M); BOM, config, sim must agree | R1, R2, R13, D1, D3 | (b) |
| 4 | AI-tools line in write-up | R14, D2 | (b) owner confirms the list; text exists in `docs/provenance.md` |
| 5 | Public repo, push | R12 | (b) |
| 6 | Battery and registration not in the runner time model / stitching | R3, R9 | (a) for the in-loop wiring; the post-run battery report is (c), see C1 |
| 7 | `integration.py` not in `RESTRICTED_MODULES` | R7 | (a) (and a `prototype/tests` edit, which this task may not do) |
| 8 | Sensor count and config-vs-BOM consistency unchecked | R4, F10, D3 | (c) C2 |
| 9 | Viewer: crane, tracker, lidar, fiducial markers missing or off-screen; real run does not move | R16, F1, F2, F5 | (c) C3 |
| 10 | CI and Dockerfile never built | R12, R6 | (c) C4 (write the CI file); the push is (b) |
| 11 | Collision audit on a non-watertight 787 object untested at scale | R17 | (a), needs a 787 route |
| 12 | F6 not assessed | F6 | (c) C5 |

### (c) task specs

**C1 Post-run battery report (R3).** Add `prototype/battery_report.py` and call it from `prototype/run_small.py`, next to the existing `collision_log` and `playback_export` hooks, wrapped so a failure never fails the run. It reads the trajectory the hook already receives (per-unit timed poses and travel distance), applies `prototype/battery.py` with the battery block in `medium_h.json`/`small.json`, and writes `battery_report.json` (per unit: energy used Wh, state of charge at end, swap or recharge needed yes/no, and the time penalty it would add). Do not touch `integration.py`. Add `prototype/web/tests/` or a new `prototype/experiments/test_battery_report.py` (not under `prototype/tests`; ask the owner of that folder if a place is needed there) with a synthetic 2-unit track: one under budget, one over; assert the over-budget unit is flagged. Add battery rows (unpriced, `[E]`) to `bom_h_draft.md` and rebuild with `build_bom_pdf.py`.

**C2 Config consistency check (R4, F10, D3).** Write `prototype/experiments/config_report.py` that loads `small.json`, `medium_h.json`, `sensor_config_draft.json` and parses the sensor table in `docs/submission/bom_h_draft.md`. It prints and saves `config_report.json`: sensor count per layout (must be 20 or fewer), the model name of each sensor, and a list of BOM rows with no config entry and config entries with no BOM row, including fiducials. Run it once and add the result to `docs/submission/sensor_config_audit.md`. Test: a small pytest file next to the script that feeds a 21-sensor dict and asserts the report flags it.

**C3 Viewer markers and motion (R16, F1, F2, F5).** In `prototype/viewer/index.html`, `models.mjs` and `models_manifest.json` (not `integration.py`): draw crane bridge, hoist, cable and head from the playback crane pose as simple own-design primitives (labelled "own design"); add tracker and lidar boxes from the layout H proxies; add a "Frame fiducials" button that zooms to the nearest fiducial; default Labels off. For a moving real run, make a 2 Hz playback from a stop-and-go run with `--max-views 20` on a cube (the 4-view run does not move) and screenshot it with `prototype/experiments/edge_layers.py`. Test: extend `prototype/viewer/_playback_test.mjs` (node) with an assertion that the crane primitive exists and its position changes between two times; save screenshots to `docs/submission/demo_shots/`.

**C4 CI file (R12).** Add `.github/workflows/ci.yml` (Python 3.11, `pip install -r` the repo requirements, run `pytest prototype/tests prototype/web/tests -q` in two steps, and `node prototype/viewer/_playback_test.mjs`). Do not push. Also, if `docker` exists on the host, run `docker build -f deploy/Dockerfile .` once and record the result in `deploy/HOSTING.md`; if not, write "not built: no docker" there. Test: `python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"` plus a dry list of the test paths it names (each must exist).

**C5 FAQ F6 check.** Read FAQ F6 in `docs/homework/requirements.md` fully, add one row with evidence to a v4 of this table, and name the gap. No code. Test: none (doc only).

## 4. Not checked

I did not read `integration.py` beyond v2 greps and this session's greps for `battery|registration`. I did not open the PDF or the viewer myself; browser results are from `viewer_browser_check.md`. I did not run `test_boundaries.py` (large) or any run_small mission. F6 is unassessed.

## 5. FAQ F6 check (v4 row)

Rule text (`docs/homework/requirements.md` line 58): "Allowed (and low pose sample rate) but must be followable. Time to full scan must still come from real speeds (R2)." Test row (line 136): Man: followable at configured rate; Auto: sim clock independent of render rate. Pass: time-to-scan from real speeds. Fail: time scaled by render rate.

| Rule | v3 | v4 | Evidence | Gap |
|---|---|---|---|---|
| F6 Low frame rate | NOT TESTED | PARTIAL | Pose rate is a setting: `prototype/playback_export.py` samples poses at `hz` (default 2 Hz) along the timed trajectory, whose speed is `cfg["crane"]["speed_mps"]["base"]` (lines 101-115), so the clock comes from real speeds, not render rate. Viewer (`prototype/viewer/index.html:645-647`) advances sim time `t += dt * speed` with `dt` from `performance.now()`, so it does not depend on frames drawn. Speed selector 1x/5x/20x/60x (line 81); `t` and `t_end` are shown. `poseAt` clamps ends (`_playback_test.mjs:16`). | No test asserts the sim clock is independent of render rate (the Auto check). No manual follow check at 2 Hz on a real run. Real speeds are the R2 values: crane and Ranger acceleration are `[E]`. Not run in a browser by me. |
