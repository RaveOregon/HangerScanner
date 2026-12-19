# Layout H model sourcing (Rule 16 / FAQ)

Date: 2026-12-19. Viewer: `prototype/viewer/` (manifest `models_manifest.json`, built by `prototype/model_assets_h.py`).
Decimated models: `assets/models/h/` (8 binary STL, 1.1 MB total). Raw upstream meshes (11 MB) are git-ignored; re-download from the URLs below at the pinned commits.

| Unit | Model file(s) | Source | License | Loaded in viewer |
|---|---|---|---|---|
| AgileX Ranger Mini (ground bot) | `assets/models/h/ranger_mini_v2_body.stl`, `ranger_mini_v2_wheel_{fl,fr,rl,rr}.stl` (product `RANGER_MINI_V2`, 4 spinning wheel joints) | [BruceChanJianLe/ranger_mini_v2_description](https://github.com/BruceChanJianLe/ranger_mini_v2_description) @ `dbbf46e60967522bb9067c5c24cea9b5cb5bcf99`. Community port of the **V2** body, not published by AgileX. Official AgileX repos ([ranger_ros](https://github.com/agilexrobotics/ranger_ros), [ranger_ros2](https://github.com/agilexrobotics/ranger_ros2)) have no URDF or mesh. | MIT (LICENSE copied to `assets/models/ranger_mini_v2_description/`). Other community Ranger repos found (ken4647, lhw2002426, thu-vlnlab, fjc6666) have **no license**: not downloaded. | Yes (replaces the MiR250 stand-in for ground bases) |
| Hesai XT32 (safety lidar) | `assets/models/h/hesai_xt32.stl` (`HESAI_XT32`, 103 x 103 x 76 mm) | [ori-drs/hesai_description](https://github.com/ori-drs/hesai_description) @ `834ed126aef58bba51853c6fe900c808c5f6310a`. README: meshes taken from the original Hesai CAD; repo not maintained by Hesai. | Apache-2.0 (LICENSE copied to `assets/models/hesai_description/`). Whether Hesai allows redistribution of its CAD is not stated: risk. | Yes (on the crane head top plate) |
| Crane sensor head frame | `assets/models/h/crane_head_h.stl` (`CRANE_HEAD_H`, 0.74 x 0.64 x 0.43 m) | Our own design, built in code from `medium_h.json` crane.head_offsets (4 sensor mount pads at +-0.25, +-0.20 m, extrusion frame, hoist post, top plate). Dimensions are placeholders. | Own | Yes |
| Fiducials (AprilTag-style) | `assets/models/h/fiducial_apriltag_plate.stl` (`FIDUCIAL_APRILTAG_PLATE`, 0.20 m plate, 0.16 m tag) | Our own; pattern is a fixed pseudo-random 8x8 grid, not a decodable tag36h11 id. | Own | Yes, for fiducials whose kind is not `tls_station` (tested with a synthetic playback; real runs have none yet) |
| Photoneo MotionCam-3D (M+, S+, M) | none | [Photoneo products page](https://www.photoneo.com/products/motioncam-3d/) lists S/M/M+/L variants. The downloads page returned HTTP 403 to a script. No public URDF or mesh on GitHub (searches: photoneo urdf, motioncam). The PhoXi S/M mesh in the pack is a different product, not used for it. Vendor CAD likely needs a form or login: not bypassed. | n/a | **No** (shows "NO MODEL") |
| Leica RTC360 (TLS) | none | No public URDF or mesh found. Leica CAD sits behind registration: not downloaded. | n/a | **No** (green marker, label "NO MODEL: Leica RTC360") |
| Leica AT960 + T-Mac | none | Same: no public asset, vendor registration. | n/a | **No** (not drawn) |

## Viewer changes
- `playback.mjs` `planParts(pb, products, layoutH)`: the manifest key `layout_h` maps ground base, crane head, lidar and fiducial to these products. Old playback files still work.
- `index.html`: crane head and XT32 drawn per crane unit (head at the sensor pose; lidar on the top plate, up = head -z); plates for non-TLS fiducials; "Frame all" button.
- Off-screen fiducial: not a placement bug. `tls0..2` come from `search_coarse` in hangar coordinates (-38, -34, 1 m and similar) while the uploaded-STL run's poses stay within about 1.7 m, so the marker is about 51 m away. The stats panel now says so, and "Frame all" fits poses plus fiducials.

## Check
Headless Edge, `prototype/experiments/edge_layers.py` on `prototype/outputs/playback_demo_h` (the demo plus 1 TLS marker and 2 plates): screenshots `prototype/outputs/viewer_h/h_t*.png` and `h_off_*.png` (git-ignored). Ranger Mini bases, crane head, XT32 and both plates show; MotionCam markers read NO MODEL. Not checked: a real mission run with the new head (head is centred on the first sensor pose, not on the head origin), wheel spin direction by eye, other browsers.

## Open
1. Ask Photoneo and Leica for CAD (or use the vendor download after a login the team does). Until then Rule 16 fails for MotionCam, RTC360 and AT960.
2. Is a community Ranger Mini V2 mesh acceptable? The layout names "Ranger Mini" without a version.
3. Regenerate after `prototype/model_assets` rewrites the manifest: `python -m prototype.model_assets out.json` then `python -m prototype.model_assets_h out.json` (needs `uv pip install fast-simplification`).