# Proxy model check (Edge) and AT960 placement

Date: 2026-12-19. Follow-up to `proxy_models_h.md`. All proxies are **dimension proxies, not vendor CAD**.

## 1. AT960 station (now drawn)
- Nothing defines a station position. `prototype/config/medium_h.json` `tracker` block: "station, LOS and SMR geometry unmodeled"; the power note says the unit "sits fixed on the hangar floor". `docs/design/hardware_shortlist.md` gives the T-Mac a 30 m tracked range.
- So the station is a **PLACEHOLDER**: on the floor (z = 0), 8 m +x and 6 m -y of the centroid of the crane-track poses (10 m from it, inside 30 m), yawed to face that centroid. Code: `prototype/viewer/index.html` (`trkPl`). The label reads "Leica AT960 (DIMENSION PROXY, not vendor CAD; STATION POSITION IS A PLACEHOLDER)" and a line is added to the "MODEL GAPS" list. It toggles with "Fiducials / anchors".

## 2. Eyeball check (headless Edge, one process)
Run: `prototype/outputs/playback_demo_h_near` (the H demo with the RTC360 station moved to (-6, 4, 0) so it is in view; git-ignored). Script: `prototype/experiments/edge_proxies.py` (new; uses a small test hook `window.__view` added to the viewer). Screenshots (git-ignored, `prototype/outputs/viewer_h/`): `check_*.png` (view from above) and `low_*.png` (view from below the crane head / near the ground bot); list in `check.json` and `low.json`.

| Proxy | Result |
|---|---|
| RTC360 (`check_10_tls0_...png`) | Box, upright, sits on the floor point; scale reads right beside the 0.5 m Ranger bases. No features, so orientation cannot be judged. OK |
| AT960 (`check_11_Leica_AT960_...png`) | Base box with a horizontal round head, 0.48 m tall, on the floor 10 m from the crane. Scale is right next to the ground bots. OK |
| T-Mac (`check_3_...png`, `low_3_...png`) | Box with the reflector disc on the head top plate, next to the XT32; no overlap with the lidar or the post. OK |
| MotionCam M/M+ on crane (`low_0_...png`) | Long box at the head origin, about 0.43 m against the 0.74 m frame. OK |
| MotionCam on ground bot (`low_4_...png`, `check_4_...png`) | Box stands above the Ranger deck, tilted, because the synthetic demo pose is pitched and 0.4 m high. It overlaps the deck edge in that demo only. Not changed. |
| MotionCam S | Not in the demo (it has only M+ tracks). Same builder as M+ (308 mm); checked in the manifest test only, not by eye. |

Fixes: none needed. No proxy was clearly wrong. Not checked by eye: which end of the MotionCam is the camera, the T-Mac facing (it has no tracker line of sight yet), and RTC360 orientation.

## 3. S+ housing size
Photoneo S+ page ([photoneo.com](https://www.photoneo.com/products/motioncam-3d-s-plus/)): 86 x 68 x 308 mm, baseline 230 mm, 1000 g. Same housing as the S (308 mm) in the datasheet page used earlier, so `MOTIONCAM_3D_S_PROXY` covers S and S+. Its label and sources now say "S / S+". (An older Photoneo Spanish page shows 80 x 68 x 307 mm for the S; the current 86 x 68 x 308 is used.)

## 4. Tests (one process at a time)
- `node prototype/viewer/_playback_test.mjs`: ALL PASSED. `node prototype/viewer/_models_test.mjs`: ALL OK.
- `pytest test_model_assets.py test_playback_export.py web/tests/test_web_ui.py test_web_shell.py`: 25 passed.
- Nothing written under `prototype/tests`; no b787 runs; `integration.py` and `coverage_planner.py` untouched.

Open: the AT960 station needs a real position from the layout; the T-Mac has no published size.