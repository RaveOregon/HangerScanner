# Viewer markers and motion (spec C3)

Date: 2026-12-19. Files: `prototype/viewer/index.html`, `prototype/viewer/playback.mjs`, `prototype/viewer/_playback_test.mjs`. `integration.py`, `coverage_planner.py`, `run_small.py` and `prototype/tests` were not touched.

## What changed
- **Crane bridge, hoist, cable** (`PB.craneRig` in `playback.mjs`, drawn in `index.html`). Own-design boxes and a line, labelled "OWN DESIGN, not vendor CAD". They follow the crane head pose: the girder follows head x, the hoist follows head x/y, the cable runs from the hoist down to the head. Girder height (head z + 2 m, min 6 m) and span are assumed, because the sim has no such geometry. The stats panel says so.
- **Tracker and lidar.** The Leica AT960 proxy and the Hesai XT32 on each crane head were already drawn (`proxy_models_h.md`). The AT960 now also appears when the playback has no crane track (it is placed from all poses). Its station position is still a placeholder.
- **"Frame fiducials" button** (`r16FrameFid`). It zooms to the fiducial nearest the pose centroid (`PB.nearestFiducial`). In the cube run that is a Leica RTC360 station (about 50 m away).
- **Labels are off by default.** The `mLab` checkbox now starts unchecked and also controls the playback labels and the models loaded by playback. Collision markers keep their own labels (Collisions toggle).

## Moving 2 Hz playback
Run: `run_small.py --object small_cube_x1 --mode stop_and_go --seed 11 --max-views 20 --max-rays 3000 --output-dir prototype/outputs/c3_cube20` (small.json, about 7 s). Output is git-ignored. `playback.json` has 5.05 s and 12 poses for ground0, which moves (z 1.0 to 0.4 m). Ground1 to ground3 stay still. **That run has no crane track.** The medium_h config on the same cube gave 4 ground tracks that do not move and no crane either, so the crane rig is shown with the synthetic demo `prototype/outputs/playback_demo_h` (crane0 moves over 52 s).

## Screenshots (headless Edge, `edge_layers.py`)
- `docs/submission/demo_shots/c3_cube20_t0.0.png`, `c3_cube20_t1.5.png`, `c3_cube20_t3.0.png`, `c3_cube20_t5.0.png`, with `c3_cube20.json`
- `docs/submission/demo_shots/c3_crane_demo_t8.0.png`, `c3_crane_demo_t26.0.png`, with `c3_crane_demo.json`
Checked by eye: t3.0 cube (labels off, bots drawn) and t26 crane demo (bridge boxes and cable visible, bridge cut off at the top edge). Not checked by eye: the other shots. Layer-off shots were deleted.

## Tests
- `node prototype/viewer/_playback_test.mjs`: ALL PASSED. New: crane primitives exist and are labelled; hoist and cable position differ between t=0 and t=52; cable runs hoist to head; c3_cube20 ground0 moves; nearestFiducial. The c3_cube20 check is skipped if the run folder is missing.
- `node prototype/viewer/_models_test.mjs`: ALL OK.
- `pytest prototype/tests/test_playback_export.py`: 2 passed.

## Not done
- No crane in a real run: needs a run where the planner uses crane views (run_small/planner side, not changed).
- "Frame fiducials" and the button click were not exercised in a browser.
- Collision labels clutter the demo shot; not changed.
