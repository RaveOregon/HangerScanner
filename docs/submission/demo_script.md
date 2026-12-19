# 3-minute demo script

Status: draft. Built only from artifacts that exist on 2026-12-19. No 787 run is used. The 787 result has a marked slot in beat 7.

**Number tags.** `[M]` measured in a saved run or test. `[B]` a bound (a ceiling or floor, not an achieved result). `[E]` estimate (model output, quote, or guess). Say the tag out loud the first time a number comes up.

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
| 1 | 0:00-0:20 | Slide or README title, then the upload page | "We scan an aircraft with a crane and ground robots. You give us an STL. The same code runs from the repo and from the link." | `http://127.0.0.1:8787/` | `demo_shots/web_upload.png` |
| 2 | 0:20-0:40 | Upload page, then the finished job | "One small job: a 0.5 m cube. 9.3 seconds, 321 MB peak memory, 57,656 byte PLY [M]. The job was capped at 20 views and 3,000 rays. Nothing is deployed yet. This is local." | `.venv\Scripts\python prototype/web/measure_job.py` (about 11 s). Numbers: `docs/submission/hosting_runbook.md`, "Measured: one small job". | `demo_shots/web_upload.png` |
| 3 | 0:40-1:10 | Viewer, playback at t=6 s, models and FOV on | "This is the saved cube run. Four ground units drive to views. Each cone is a sensor field of view while it captures. The robot is a Ranger Mini model. The sensors are dimension proxies, not vendor CAD [honest label, shown on screen]." | viewer URL above, press "Load playback + models", drag the time slider | `demo_shots/cube_t6.0.png`, `cube_t3.0.png`, `cube_t10.0.png` |
| 4 | 1:10-1:35 | Heatmap and region table (left panel) | "Green is covered within 3 mm. Red is not. On this capped run: 3.9% at 3 mm and 62.1% at 100 mm [M, 200,000 surface samples, 4 views]. The region table splits it by cube face. The top and bottom faces are 0.0% at 3 mm [M]. This is a cube with 4 views. It is a check that the scoring and viewer work, not a coverage claim." | Same page, "Coverage heatmap" and "Regions" panels | `demo_shots/cube_off_collisions.png` (heatmap and table, no markers) |
| 5 | 1:35-2:00 | Collision markers on | "Red markers are unplanned contacts, grey are planned. This run logged 9 unplanned and 4 planned [M]. All 9 unplanned are unit-versus-unit, 0 against the object [M]. So the log works, and it found problems. We have not fixed them." | Tick "Collisions" in the viewer. Data: `prototype/outputs/hangar_wiring/cube/collision_log.json` (`summary`) | `demo_shots/cube_t6.0.png` (markers on) vs `cube_off_collisions.png` (off) |
| 6 | 2:00-2:25 | Models off and on | "Rule 16 asks for real product models. We have the Ranger Mini robot. MotionCam, RTC360, AT960 and T-Mac are dimension proxies from datasheets. Vendor CAD is still to get." | Untick "Models". Source: `docs/design/proxy_models_h.md`, `docs/design/model_sourcing_h.md` | `demo_shots/cube_off_models.png` |
| 7 | 2:25-3:00 | **787 slot, then close** | See the slot below. Then: "Layout H is a candidate: about $350k-$583k without compute [E, many lines are estimates, nothing is selected]. Medium-size time models say 37 to 42 min continuous and 170 min stop-and-go [E, model output, no real mission has run]. Next: a safe 787 run." | `docs/submission/writeup_draft.md`, `docs/interview-brief.md` section 3 | none |

### 787 result slot (beat 7, fill in only after a safe run exists)

```
787 RESULT  (EMPTY: no safe 787 run exists)
Run folder:        ______________________
Coverage 3 mm:     ____ %   [M]  (views captured ____ of ____, capped? Y/N)
Unplanned collisions / min clearance:   ____ / ____ m  [M]
Wall time:         ____ min  [M or E]
Screenshot:        docs/submission/demo_shots/787_____.png
```

Until it is filled, say: "No 787 result yet. The one earlier 787 attempt scored 0.28% at 3 mm and 0.52% at 100 mm [M]. It was incomplete and is not a baseline." Do not say anything else about 787 coverage, safety or runtime.

## Numbers used, and what each one is

| Number | Tag | Source | Do not say |
|---|---|---|---|
| 9.3 s, 321 MB peak, 57,656 B PLY, 0.5 m cube, 20 views, 3,000 rays | M (peak is a floor, 0.1 s sampling) | `docs/submission/hosting_runbook.md` | that this is a 787 time or a hosted time |
| 3.9% at 3 mm, 62.1% at 100 mm, 200,000 samples, 4 of 13 views | M | viewer panel; `prototype/outputs/hangar_wiring/cube/heatmap.json`, `regions.json` | that it is a coverage result for the system |
| 9 unplanned, 4 planned collisions, 0 vs object | M | `collision_log.json` `summary` | that the system avoids collisions |
| 4.8% at 3 mm, 67.0% at 100 mm in `score.json` | M | same folder. It uses 1,513 samples, so it differs from the viewer's 200,000-sample figure. Quote one set only: the viewer's. | mixing the two |
| 587 of 3,600 views kept (16.3%), 0 colliding accepted segments | M (Small, older route check) | `prototype/experiments/results/safe_paths.json` | that it applies to 787 |
| 6.65% footprint | B (ceiling for those views) | same | that it was achieved |
| 0.28% at 3 mm, 0.52% at 100 mm | M, incomplete attempt | `prototype/outputs/small_full_stop/score.json` | that it is a baseline |
| $350k-$583k (H, no compute) | E | `docs/submission/bom_h_draft.md` | that products are selected |
| 37 / 42 / 170 min | E (model output) | `docs/interview-brief.md` section 3 | that a mission ran |
| Crane speed cap 0.5 m/s | config value, not a result | `docs/submission/writeup_draft.md` | that it was measured |

## Honest limits to volunteer if asked

- The cube run is capped at 4 views. It is a plumbing check.
- The 9 unplanned collisions are unit-unit. Crane-versus-ground and cable are not modelled (`compliance_reaudit_v2.md`, R17). Several clearance fixes are not integrated.
- The sensor models in the viewer are proxies (`docs/design/proxy_models_h.md`). The AT960 is not drawn. The TLS station sits about 50 m off screen. Press "Frame all" to find it.
- The hosted link does not exist. `compliance_reaudit_v2.md` marks R6 as FAIL.
- Registration (ICP and pose graph) is tested on a synthetic scene only and is not wired into the runner (`compliance_reaudit_v2.md`, R9).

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
