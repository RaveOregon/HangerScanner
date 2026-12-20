# 3-minute demo script

Status: draft. The live example is a capped cube run. **Layout H on the 787 is NO-GO.** The reviewed stop-and-go simulation used the object mesh to filter views and routes. Beat 7 may cite server run 8 as the qualifying submit run (672 crane views; crane routing through unseen space is the open limit, 250 of 3,105 views unroutable).

**Number tags.** [M] records a run or test observation. [S] marks sampled evidence. [B] marks an upper or lower bound. [E] marks an estimate. Say “not qualifying” whenever citing the mesh-assisted H run, even for recorded numbers.

**Demo run.** One saved small run: a cube STL uploaded to the runner, `prototype/outputs/hangar_wiring/cube/` (stop-and-go, seed 11, 4 captures of 13 planned views, `max_views` 4, 4 ground units). It is a **capped partial run**. The viewer shows a PARTIAL RUN banner. Say so. That folder is git-ignored. The exact command that made it was not recorded. To remake a similar run, upload a cube STL on the web page or use `run_small.py --stl <cube.stl> --max-views 4` (check `--help` first), then point the viewer at the new folder.

## Setup before the call (2 minutes, do not do live)

Run both from `C:\Users\steve\Documents\HangerScanner`, one terminal each.

```
.venv\Scripts\python -m http.server 8765 --bind 127.0.0.1
.venv\Scripts\python -m uvicorn prototype.web.app:app --host 127.0.0.1 --port 8787
```

Open two tabs: `http://127.0.0.1:8787/` and `http://127.0.0.1:8765/prototype/viewer/index.html?run=../outputs/hangar_wiring/cube&pb=1`. The viewer loads Three.js from a CDN, so it needs internet once. If the network is down, use the screenshots in `docs/submission/demo_shots/`.

## Storyboard (180 s)

| # | Time | Show | Say | Command or URL | Screenshot |
|---|---|---|---|---|---|
| 1 | 0:00-0:20 | Slide or README title, then the upload page | "Our design combines a crane with ground robots. Today I’ll show the STL upload and a limited cube simulation. The aircraft plan still needs independent validation." | `http://127.0.0.1:8787/` | `demo_shots/web_upload.png` |
| 2 | 0:20-0:40 | Upload page, then the finished job | "One small job: a 0.5 m cube. 9.3 seconds of local wall time [M], at least 321 MB peak memory [B, sampled], 57,656 byte PLY [M]. The job was capped at 20 views and 3,000 rays. This measures the local job only." | `.venv\Scripts\python prototype/web/measure_job.py` (about 11 s). Numbers: `docs/submission/hosting_runbook.md`, "Measured: one small job". | `demo_shots/web_upload.png` |
| 3 | 0:40-1:10 | Viewer, playback at t=6 s, models and FOV on | "This is the saved cube run. Four ground units drive to views. Each cone is a sensor field of view while it captures. The robot is a Ranger Mini model. The sensors are dimension proxies, not vendor CAD [honest label, shown on screen]." | viewer URL above, press "Load playback + models", drag the time slider | `demo_shots/cube_t6.0.png`, `cube_t3.0.png`, `cube_t10.0.png` |
| 4 | 1:10-1:35 | Heatmap and region table (left panel) | "Green is covered within 3 mm. Red is not. On this capped run: 3.9% at 3 mm and 62.1% at 100 mm [S, 200,000 surface samples, 4 views]. The region table splits it by cube face. The top and bottom faces are 0.0% at 3 mm [S]. This is a cube with 4 views. It is a check that the scoring and viewer work, not a coverage claim." | Same page, "Coverage heatmap" and "Regions" panels | `demo_shots/cube_off_collisions.png` (heatmap and table, no markers) |
| 5 | 1:35-2:00 | Collision markers on | "Red markers are unplanned contacts, grey are planned. This run logged 9 unplanned and 4 planned [M]. All nine were between units. The log recorded zero object contacts [M]. This check can miss contacts and says nothing about 787 safety." | Tick "Collisions" in the viewer. Data: `prototype/outputs/hangar_wiring/cube/collision_log.json` (`summary`) | `demo_shots/cube_t6.0.png` (markers on) vs `cube_off_collisions.png` (off) |
| 6 | 2:00-2:25 | Models off and on | "Rule 16 asks for real product models. We have the Ranger Mini robot. MotionCam, RTC360, AT960 and T-Mac are dimension proxies from datasheets. Vendor CAD is still to get." | Untick "Models". Source: `docs/design/proxy_models_h.md`, `docs/design/model_sourcing_h.md` | `demo_shots/cube_off_models.png` |
| 7 | 2:25-3:00 | **787 status, then close** | Use the fallback below until the evidence is ready. Then say “Layout H is a candidate at about $350k–$583k without compute [E]. The early model estimated 37–47 minutes moving and about 170 minutes stopped. Neither is a qualifying scan time.” | `docs/submission/writeup_draft.md`, `docs/interview-brief.md` section 3 | none |

### 787 result slot (beat 7)

Fill from one uncapped run after confirming that the planner used observations without mesh feedback. Check the scoring denominator, registration setting, separation throughout motion and cable travel before presenting results.

```
787 QUALIFYING RUN
Run folder and mode        prototype\outputs\server_b787_run8 / continuous, sensor motioncam, pose P1_tls_targets+P5_tracker_continuous, seed 11
Views captured / planned   2853 viewpoints (18675 sensor frames) / 2853 viewpoints (0 not attempted, 0 skipped for collision)
Coverage within 3 mm       16.55%
Coverage within 100 mm     20.56%
Modeled mission duration   1.39 h (83 min) including 300 s serial overhead (path 2258 s)
Hosted wall time           129.7 min
Unplanned contacts         0 unplanned (10 planned) over the full planned path; parts audited: sensor head, cable, chassis, wheels, mast; unmodeled: crane_arm, crane_tracker, ground_arm, cable sway, MotionCam CAD, ground sensor offset/heading
Minimum clearance          0.478 m crane head to object mesh (required 0.3 m; 0 eyes below; sampled-surface estimate, object mesh only)
Minimum unit separation    0.48 m envelope gap (ground1-ground3 at t=1342 s; required 0.2 m; sampled audit, checks between samples not covered)
Cable travel audit         crane_cable audited over the full planned path at step 0.08 m, 1.0 m anchor zone skipped; 0 unplanned cable contacts. No worst-margin field is recorded
Registration setting       on: 18675 blocks, 9480 sequential refined, 10417 final refined, 4 failed
Screenshot                 none captured for run 8
```

Until then, say “The 787 planner used the aircraft mesh to reject views and routes. That disqualifies the run. Its stop-and-go path modeled about 26 hours. Registration was off. We still need to verify unit separation, cable travel and which surfaces count toward coverage.”

## Numbers used, and what each one is

| Number | Tag | Source | Do not say |
|---|---|---|---|
| 9.3 s, at least 321 MB peak, 57,656 B PLY, 0.5 m cube, 20 views, 3,000 rays | M for local job, B for peak memory sampled every 0.1 s | `docs/submission/hosting_runbook.md` | that this is a 787 time or a hosted time |
| 3.9% at 3 mm, 62.1% at 100 mm, 200,000 samples, 4 of 13 views | S, capped cube | viewer panel; `prototype/outputs/hangar_wiring/cube/heatmap.json`, `regions.json` | that it is a coverage result for the system |
| 9 unplanned, 4 planned, 0 object events logged | M, capped cube only | `collision_log.json` `summary` | that the system avoids collisions |
| 4.8% at 3 mm, 67.0% at 100 mm in `score.json` | S, capped cube | same folder. It uses 1,513 samples, so it differs from the viewer's 200,000-sample figure. Quote one set only: the viewer's. | mixing the two |
| 587 of 3,600 views kept (16.3%), 0 hits detected on 694 retained segments | S, Small, truth-filtered and not qualifying | `prototype/experiments/results/safe_paths.json` | that the full route was safe or autonomous |
| 6.65% footprint | B, 50,000 sampled surface points, ignores occlusion | same | that it was achieved |
| 0.28% at 3 mm, 0.52% at 100 mm | S, incomplete Small attempt, not qualifying | `prototype/outputs/small_full_stop/score.json` | that it is a baseline |
| 60.6% at 3 mm, 75.2% at 100 mm | S, H, 199,694 surface samples, **not qualifying** | `prototype/outputs/step5_b787_medium_h/score.json` and `run_log.json` (`oracle: true`) | that these are autonomous scores or that the floor denominator is settled |
| 0 hits on 18,054 segments, 0.309 m minimum at crane viewpoints, 0.999 m closest sampled crane–ground gap | S, H, after mesh filtering, **not qualifying** | Same score and log, object rays and 0.25 s unit samples | that no collision occurred or the cable cleared the aircraft during travel |
| 26.1 h path, 26.3 h including overhead | Modeled stop-and-go time in H, **not qualifying** | `docs/design/b787_time_breakdown.md` | that either is computer wall time or a moving scan |
| $350k-$583k (H, no compute) | E | `docs/submission/bom_h_draft.md` | that products are selected |
| 37–47 min moving, about 170 min stopped in early models. Separately, 170–174 min moving on the H view list | E, different model assumptions | `docs/design/tracker_in_motion.md`, `docs/design/b787_time_breakdown.md` | that any forecast was achieved |
| Crane speed cap 0.5 m/s | config value, not a result | `docs/submission/writeup_draft.md` | that it was measured |

## Honest limits to volunteer if asked

- The cube run is capped at 4 views. It is a plumbing check.
- The cube log recorded nine unplanned unit-to-unit events. H sampled unit separation. Continuous separation, cable travel and full equipment clearance remain unverified.
- The sensor models in the viewer are proxies (`docs/design/proxy_models_h.md`). The AT960 is not drawn. The TLS station sits about 50 m off screen. Press "Frame all" to find it.
- The local cube timing does not establish hosted performance. The [deployment check](../design/gcp_deploy_check.md) covers a cube. Qualifying 787 server timing is from run 8: wall 129.7 min.
- Registration was off in the reviewed H run. The separate synthetic ICP and pose-graph tests cannot establish 787 alignment accuracy.

## Screenshots

Captured with headless Edge (`prototype/experiments/edge_layers.py`, one process, cube run only). Data file: `docs/submission/demo_shots/cube.json`.

| File | Shows |
|---|---|
| `demo_shots/web_upload.png` | upload page |
| `demo_shots/cube_t3.0.png`, `cube_t6.0.png`, `cube_t10.0.png` | playback, models, FOV, heatmap, region table, collision markers |
| `demo_shots/cube_off_collisions.png` | same, collisions off |
| `demo_shots/cube_off_models.png` | models off |
| `demo_shots/cube_off_heatmap.png`, `cube_off_fov.png`, `cube_off_paths.png`, `cube_off_fiducials.png` | one layer off each |

Not captured: a job result page after upload (no file was uploaded in the browser). Beat 2 uses the page plus the measured numbers.
