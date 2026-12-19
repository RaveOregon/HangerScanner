# Fact-check of writeup_draft.md against the code

Scope: read-only. Nothing was run. Paths are relative to `C:\Users\steve\Documents\HangerScanner`.
Verdicts: **backed**, **partly**, **not in code**, **planned only**.

Main finding: the code has **no ICP and no pose graph**. Pose "estimation" in the code is the true pose plus
random noise. The stitcher only applies that pose, voxel-thins, crops and writes PLY.

## Section 4. Registration and merge

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 4.1 | Each scan starts with a pose prior (tracker for crane, TLS targets + odometry for ground) | partly | The prior is the planned pose plus Gaussian noise sized from the config: `prototype/integration.py:1530` (`inject_pose_noise`), sigmas from `integration.py:88-112`. No tracker or TLS-target measurement is computed. Odometry is not used. P3 (dead reckoning) raises `ValueError` at `integration.py:104-105`. |
| 4.2 | Point-to-plane ICP nudges each scan against neighbours | **not in code** | `estimation/__init__.py:48-51,59-60` has only an optional `refine` hook, default `None`. Nothing passes it: `integration.py:1106,1228` call `Stitcher(voxel=...)` only. A repo-wide search for icp/point-to-plane finds only config text (`config/small.json:229-232`, a labelled noise model "pairwise ICP ... accumulates drift"). |
| 4.2b | The pose prior limits how far ICP may move a scan | **not in code** | No ICP, so no limit. |
| 4.3 | Pose graph of scan-to-scan links and anchor poses, one solve | **not in code** | No pose-graph or solver code anywhere in `prototype/`. |
| 4.3b | Crane and ground scans end in one hangar frame | partly | True only because every capture is placed with `pose @ points` into the world frame (`estimation/__init__.py:62-63`). No solve aligns them. |
| 4.4 | Floor plane fitted from sensed points only; points on and below it removed | backed | Plane fit from live TLS returns that match the empty-hangar survey: `integration.py:224-249`. Crop at `integration.py:1237-1241`. Enabled by `config/small.json:57`. Applied only when a plane was found (`integration.py:1515`, report `:1277`). Test: `tests/test_integration.py:871-890`. Note: `prototype/floor_crop.py` (RANSAC on the cloud) is a separate module that the pipeline does not import. |
| 4.4b | Floor crop "not yet confirmed on a full 787 cloud" | backed (honest) | No full 787 result is in the code or reports I read. |
| 4.5 | Voxel downsample of the cloud | backed | `estimation/__init__.py:51,71-73` (first point per voxel); batch merge `integration.py:1111-1116`; streaming version `streaming.py:132-203`. Default voxel 0.001 m: `integration.py:1412`. |
| 4.5b | Streaming is needed (about 700 M raw points on the 787) | partly | Streaming exists (`streaming.py:1-14`, `integration.py:1253-1255` writes batch parts). The 700 M figure is an estimate with no code or report line I could find. |
| 4.5c | In the runner, downsampling is global and streamed | partly | Dedupe is per batch only. `integration.py:1202-1204` says so in a shortcut note. `StreamingVoxelDownsampler` (global) is not used by `_CloudSink`. |
| 4.6 | One `cloud.ply` per run | backed | `integration.py:1557`, `run_small.py:134`; web artifact `web/app.py:34`. Binary little-endian PLY: `estimation/__init__.py:85`, `streaming.py:3`. |
| 4.7 | Stitcher is not allowed to read true poses | backed | `estimation/__init__.py:1-4,44-47`; `integration.py:1102,1108` pass `pose_est` only; test `tests/test_boundaries.py:173,180,198`. |
| 4.8 | "Stitch without truth gives the same cloud" test is still to be written | partly (outdated) | `tests/test_boundaries.py:180` `test_stitching_ignores_actual_pose` exists. I did not run it or read its body in full, so check that it asserts cloud equality before reusing the sentence. |

## Section 3. Pose estimation

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 3.1 | Tracker follows a 6DoF target and streams pose at up to 1000 Hz | planned only | Vendor spec [V]. The code has no tracker driver or stream. The pose is simulated (`integration.py:1530`). |
| 3.2 | Camera trigger and tracker share a hardware clock; skew limit 0.4 ms | partly | Config has sync classes (`config/small.json:186`: hardware 1e-6 s, software 1e-3, NTP 1e-2). The 0.4 ms limit is in `docs/design/tracker_in_motion.md:63`, not in code. |
| 3.3 | At 0.5 m/s, 0.4 ms is 0.2 mm; 1 us is 0.0005 mm | backed | Arithmetic. Matches the skew test comment `tests/test_continuous_accuracy.py:2-3` (0.005 mm at 1e-5 s exposure). |
| 3.4 | Software sync (1 ms) forces 0.2 m/s; NTP (10 ms) disallows continuous | partly | 1 ms and 10 ms values are in `config/small.json:186`. The 0.2 m/s rule and the NTP ban are not in code. Check `docs/design/tracker_in_motion.md`. |
| 3.5 | Crane speed capped at 0.5 m/s | backed | `config/small.json:148` (base 0.5), `experiments/scan_modes.py:25`, `continuous_adapter.py:117,136-138`. Default in `paths.py:297` is 1.0, so the cap comes from config/caller. |
| 3.6 | Ground robots: surveyed TLS targets about 10 m from an anchor | partly | P1 model uses `dist_to_nearest_anchor_m` (`integration.py:109`). No target detection or survey code exists. |
| 3.7 | Robot wheel pose about +/-60 mm and +/-4 deg, only a starting guess | partly | Values are in `config/small.json:231` under P3. P3 is unsupported at run time (`integration.py:104-105`), and nothing uses the odometry as a start guess. |
| 3.8 | Tracker error 0.35 mm + 0.01 mm/m (0.55 mm at 20 m) | backed | `integration.py:107`, `config/small.json:217-219`. |
| 3.9 | Target angle error 0.01 deg, 0.44 mm at 2.5 m | backed | `config/small.json:220`; 0.01 deg x 2.5 m = 0.44 mm arithmetic. |
| 3.10 | Combined 0.70 mm static; 1.05 mm budget; 1.5x and 2x cases | partly | Budget key in config is `budget_total_sigma` 1.32 (`config/small.json:189`), not 1.05. The 1.05 mm figure and the 0.70 / 1.05 / 1.4 sums are not in code. |
| 3.11 | TLS-target route has slope 0.04 mm per metre | backed | `integration.py:110`, `config/small.json` P1 model. |
| 3.12 | Tracker needs line of sight; loss means rescan (not modeled) | backed | Config flag `needs_los` (`config/small.json:222`). Draft correctly says not modeled. |
| 3.13 | 1 tracker follows 1 target; ground stays on TLS | partly | `tracker_count: 1` (`config/small.json:225`). The role split is a design choice, not enforced in code. |
| 3.14 | AT960 range 30 m vs 60 m | planned only | Vendor spec question. No code. |

## Sections 1, 2, 5, 6 (spot checks)

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1.1 | Hardware roles and 13/14 sensors (limit 20) | partly | Config has `total_sensors` and sensor counts (`config/small.json:476`, `config/medium_h.json`). Products are only class examples: `config/medium_h.json:1193` "None selected". Test `tests/test_boundaries.py:266` guards this. |
| 1.2 | Simulator replays range, FOV and noise | backed | `config/small.json:46,93-130`; `integration.py:183-198`. |
| 1.3 | Planner picks views; estimator joins scans | backed (joins = apply pose, merge) | `coverage_planner.py`, `estimation/__init__.py:42-83`. The word "estimator" over-sells it (see rewording). |
| 1.4 | FastAPI takes an STL upload and returns a PLY | backed | `web/app.py:25,236,265-266,34`. |
| 1.5 | Browser viewer shows units, paths, FOV, collisions | partly | `playback_export.py:4` and web artifacts exist. I did not open the viewer. |
| 1.6 | "Real product models are shown where a robot description exists" | partly | `model_assets.py` exists. Not read in detail. |
| 1.7 | Truth boundary: STL used by simulator and scorer only | backed | `estimation/__init__.py:1-4`; `tests/test_boundaries.py:165`. Draft also says coverage is incomplete. `RESTRICTED_MODULES` list: `tests/test_boundaries.py:46`. |
| 2.1 | TLS search with sensed occupancy grid, planner uses it | backed | `integration.py:251-300`, `search_stage.py` (OccupancyGrid), `integration.py:1000-1036`. |
| 2.2 | Planner picks views that add area; reach check | backed | `coverage_planner.py:17-21`; `integration.py:489-560`. |
| 2.3 | Ground sensor about 0.4 m high | partly | Default `ground_z=(0.4, 2.0)`: `coverage_planner.py:315`, `integration.py:508`. The 0.36 m figure is not in code. |
| 2.4 | Continuous capture; crane need not stop | backed (sim) | `continuous_adapter.py`, `paths.py:297-340`. |
| 2.5 | 37-47 min continuous, about 170 min stop-and-go | partly | Draft says estimate. Models are in `experiments/scan_modes.py` and `medium_readiness.py`; no 787 run exists. |
| 2.6 | Safety checks: head clearance 0.3 m, swept paths, cable column, robot outline | backed | `integration.py:565-910,1292-1360`; `physical_clearance.py`; `coverage_planner.py` head rules. |
| 2.7 | Every collision logged with time, unit, part, other body, clearance, position | backed | `collision_log.py:4-8,214-258`. Unmodeled parts are listed in the summary (`collision_log.py:16`). |
| 2.8 | Planned contact separated from unplanned | backed | `collision_log.py:8,222,253-258`. "Planned" means wheels on floor only. |
| 2.9 | On Small, 587 of 3,600 views survived the checks | **not in code** | The string 587 does not appear in code or reports I searched. Find the source run or drop it. |
| 2.10 | "Not yet modeled: ... battery life" and "Battery and charging model: not built" | **not in code** (wrong) | `prototype/battery.py` exists (`battery.py:20-119`, `unit_battery`, `mission_battery`). Reword to "model exists, not validated". I did not check whether the pipeline calls it. |
| 5.x | RTC360 1.9 mm at 10 m; prices; sensor pricing | planned only | Vendor and quote data. Not code. Config says class-level only (`config/medium_h.json:1193`). |
| 6.1 | Older Small run 0.28% at 3 mm, 0.52% at 100 mm | not checked | Result file not located in this pass. |
| 6.2 | Hangar STL has 34,156 triangles vs 35,794 stated | not checked | Needs the STL header. Not read. |
| 6.3 | Python 3.12 | backed | `estimation/__pycache__/__init__.cpython-312.pyc` exists. Confirm `requirements.txt`. |

## Count

- **Not in code: 4** (4.2 ICP, 4.2b ICP limit, 4.3 pose graph, 2.9 the 587/3,600 figure).
- **Wrong or stale: 2** (2.10 battery "not built"; 4.8 "test still to be written").
- **Planned only (hardware or vendor, no code): 3** (3.1, 3.14, 5.x).
- **Partly backed: 18** (4.1, 4.3b, 4.5b, 4.5c, 3.2, 3.4, 3.6, 3.7, 3.10, 3.13, 1.1, 1.5, 1.6, 2.3, 2.5, 2.4 label, and the 4.8 note).
- Unbacked claims that matter most to a judge: **ICP, pose graph, ICP pose limit, 587/3,600**.

## Suggested rewording

Section 4 (replace steps 1-3):

1. **Pose prior.** Each capture carries a pose estimate. In the simulation this is the planned pose plus random noise sized to the tracker or TLS error model. Real tracker and TLS-target measurement is **planned**.
2. **Point-to-plane ICP.** *Planned.* The stitcher has a hook for a refine step. No ICP runs today.
3. **Pose graph.** *Planned.* Today there is no global solve. Every scan is placed in the hangar frame by its pose estimate alone.
4. Floor crop: keep. Add "applied only when the TLS floor fit succeeds". Say the fit uses live TLS returns that match the empty-hangar survey.
5. Voxel downsample: keep. Say the runner thins per batch and the global streaming downsampler (`streaming.py`) is a separate tool.
6. Final paragraph: "Stitch without truth" has a test (`tests/test_boundaries.py:180`). Cite it, after reading its assertion.

Section 3: open with "The simulator injects pose error from these models. Tracker and TLS-target pose measurement is planned." Replace "streams at up to 1000 Hz" with "[V] vendor spec, not implemented". Replace "1.05 mm pose budget" with the config value (1.32 mm total sigma) or cite the document that states 1.05. Say the 0.4 ms limit comes from `docs/design/tracker_in_motion.md`, not code. Move +/-60 mm odometry to "planned start guess".

Section 1: change "An estimator joins the scans" to "A stitcher places scans using their pose estimates". Keep the truth-boundary text.

Section 2: delete "587 of 3,600" unless you can cite the run. Replace "battery life not modeled" with "battery model exists (`prototype/battery.py`), not validated". Note that "planned contact" means wheels on the floor only.

Last line of this check: not checked: viewer in a browser, `model_assets.py` body, the body of `test_stitching_ignores_actual_pose`, whether `battery.py` is called by the run, the 0.28%/0.52% run file, the STL triangle counts. Risk: line numbers are from today's files and other agents are editing `integration.py`.
