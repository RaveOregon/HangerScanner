# Photoneo MotionCam meshes (Rule 16, layout H)

Date: 2026-12-19. Replaces the MotionCam dimension proxy in the viewer with Photoneo's own mesh. The proxy stays as a fallback.

## Source
- Repo: https://github.com/photoneo-3d/PhoXi-ROS-API, commit `614aba7d66461ebc13c8e8a66b6cec19a0a54459` (shallow clone in a scratch folder outside the repo).
- License: MIT, "Copyright (c) 2019 Photoneo s. r. o.". Text copied to `assets/models/h/PHOXI_ROS_API_LICENSE.txt`.
- Mesh used: `phoxi_camera_description/meshes/visual/MotionCam-3D-Color-M.stl`.
- Photoneo's separate CAD download ZIPs were not used (license unverified).

## Which mesh
The repo has MotionCam-3D Color S, M, L and gen2/gen3 M, S, L. It has **no M+ and no Color M+ mesh**. Color M is the nearest.

| Mesh (mm, native) | x | y | z |
|---|---|---|---|
| MotionCam-3D-Color-M.stl | 428.0 | 67.9 | 85.0 |
| Color M+ target | 439 | 68 | 85 |

- Units: the upstream xacro applies `scale="0.001"`, so the STL is in mm. After x0.001 the size is 0.428 x 0.068 x 0.085 m.
- Length is 11 mm (2.5 %) short of 439 mm. Height and depth match. **I did not stretch it**: that would invent geometry. Same 428 mm as the Photoneo M datasheet figure used for the old proxy.
- Frame: the mesh was rotated 180 deg about z, so +x points to the projector and +z out of the front (lens-cover) face. The front face is at z = 0. The origin is the URDF origin, 8 mm from the camera cover centre (cover centres measured at x = 8 mm and x = -346 mm, a 354 mm baseline, which agrees with the 350 mm datasheet baseline).
- Front face, projector side and the optical frame are inferred from geometry, not published. The optical frame is set equal to the link origin.
- Decimated from 20,000 to 6,000 triangles (300 KB). Original is 1 MB.

## Wiring
- Generator: `prototype/model_assets_h.py`, `motioncam_color_m()`. Needs env `PHOXI_ROS_API_DIR` pointing at the clone; without it the product is skipped and the existing manifest entry is kept.
- Manifest: new product `MOTIONCAM_3D_COLOR_M` with a license block (MIT, source URL, commit, maker_official). `layout_h.motioncam` now points to it; `layout_h.motioncam_proxy` keeps `MOTIONCAM_3D_M_PLUS_PROXY`.
- `prototype/viewer/playback.mjs` `planParts`: uses `layout_h.motioncam` if the manifest has it, else `motioncam_proxy`. Checked on `playback_demo_h_near`: all 3 sensors (crane0, ground0, ground1) get `MOTIONCAM_3D_COLOR_M`. With the product removed, all 3 fall back to the labelled proxy.
- The S/S+ proxy, RTC360, AT960 and T-Mac are unchanged and still proxies.
- `THIRD_PARTY.md`: row added.

## Checks
- `node _models_test.mjs`: ALL OK. `node _playback_test.mjs`: ALL PASSED (run from `prototype/viewer`).
- Edge screenshot: `prototype/experiments/edge_proxies.py` on `playback_demo_h_near` (git-ignored: `prototype/outputs/viewer_h/photoneo_*.png`). The KEEP filter was widened to `crane0`, `ground0`, `ground1` because sensor labels no longer carry a proxy suffix. **The camera is not clearly identifiable in the shots** (small, partly hidden by the cloud points). The plan check above is the evidence that the mesh is chosen. Not checked by eye: the mesh shape and orientation.
- No new test was added for the fallback (not under `prototype/tests`, and `_playback_test.mjs` was left alone).

## Open
1. Part is Color M+ (439 mm); mesh is Color M (428 mm). Ask Photoneo for the M+ mesh, or accept the 11 mm gap.
2. Rule 16 still needs vendor models for RTC360, AT960 and T-Mac.
3. Per-file licenses inside the Photoneo repo were not checked beyond the top-level MIT LICENSE.
