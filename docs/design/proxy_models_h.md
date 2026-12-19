# Layout H dimension proxies (Rule 16 follow-up)

Date: 2026-12-19. These are **dimension proxies, not vendor CAD**. Each is a box/cylinder composite sized from published outer dimensions. They do not satisfy Rule 16 as real product models. They replace "NO MODEL" with a correctly sized, honestly labelled stand-in until vendor CAD is obtained. Generator: `prototype/model_assets_h.py` (`proxies()`). Files: `assets/models/h/`. Manifest: `prototype/viewer/models_manifest.json` (each proxy has `proxy: true`, `proxy_tag`, `dimension_sources`, `estimates`; label ends "(DIMENSION PROXY, not vendor CAD)").

| Product (manifest key) | File | Published dimension | Source | Estimates (guessed) |
|---|---|---|---|---|
| Photoneo MotionCam-3D M+ and M (`MOTIONCAM_3D_M_PLUS_PROXY`) | `motioncam_3d_m_plus_proxy.stl` | 428 x 68 x 86 mm (length x height x depth, version A), baseline 350 mm, 1050 g. M and M+ list the same housing. | [Photoneo datasheets](https://docs.photoneo.com/docs/3d_sensors/1.17/hardware/devices/Datasheets/datasheets.html), [M+ page](https://www.photoneo.com/products/motioncam-3d-m-plus/) (Basler lists 428 x 68 x 80 mm for M+, a 6 mm depth conflict; Photoneo's 86 is used) | lens boss r 22 mm x 4 mm; body overhang past the lenses 39 mm each side; which end is camera vs projector |
| Photoneo MotionCam-3D S (`MOTIONCAM_3D_S_PROXY`) | `motioncam_3d_s_proxy.stl` | 308 x 68 x 86 mm, baseline 230 mm, 1000 g | same datasheet page | same as above (overhang 39 mm) |
| Leica RTC360 (`LEICA_RTC360_PROXY`) | `leica_rtc360_proxy.stl` | 120 x 240 x 230 mm, 5.35 kg | [Leica RTC360 data sheet as mirrored on DirectIndustry](https://pdf.directindustry.com/pdf/leica-geosystems/leica-rtc360-3d-reality-capture-solution-data-sheet/14324-761555.html) | which number is width, height, depth (taken as 120 wide, 240 high, 230 deep); plain box, no head or mirror |
| Leica AT960 tracker (`LEICA_AT960_PROXY`) | `leica_at960_proxy.stl` | 477 x 258 x 238 mm, 14.2 kg | Hexagon AT960 data sheet ([PDF](https://www.messe-intec.de/files/intec/products/92381a6b-a775-4533-9500-1a01563e381b.pdf)) | 477 = height; base box 250 mm high; head as cylinder 238 mm dia |
| Leica T-Mac (`LEICA_TMAC_PROXY`) | `leica_tmac_proxy.stl` | **none found** (Hexagon page, Fraunhofer IGP sheet, 2019 Hexagon tracker catalog: no size) | n/a | **all**: body 120 x 90 x 90 mm, reflector dia 38 mm |

Frames: MotionCam origin = camera lens centre on the front face, +z boresight, +x toward projector (so the sim sensor pose lands on the lens; `optical_frame` = identity). RTC360 and AT960: z up, origin at the underside. T-Mac: origin at body centre, +z toward the tracker.

## Viewer wiring (`layout_h` keys: `motioncam`, `motioncam_s`, `tls`, `tracker`, `tmac`)
- `playback.mjs` `planParts`: a track whose sensor product is null and whose note names Photoneo/MotionCam uses `layout_h.motioncam`. Old playback files work. Label gets "(DIMENSION PROXY, not vendor CAD)". New `PROXY_LABEL` export.
- Each crane unit gets a T-Mac proxy on the head top plate beside the lidar (offset 0.12, 0, -0.39 m; a layout assumption, not a sourced mount).
- `index.html`: `tls_station` fiducials draw the RTC360 proxy at the station position (z as given by the run; the station height is not modelled). The green marker remains only if the proxy is missing.
- AT960 proxy is in the manifest but **not drawn**: the sim has no tracker station position, and none was invented. It stays in the gap list.
- Unchanged: loader `models.mjs`, `integration.py`, `coverage_planner.py`. No b787 runs.

## Tests (one process at a time)
- `node prototype/viewer/_playback_test.mjs`: ALL PASSED (2 new checks: proxy fallback and label, T-Mac on head).
- `node prototype/viewer/_models_test.mjs`: ALL OK.
- `pytest prototype/tests/test_model_assets.py test_playback_export.py prototype/web/tests/test_web_ui.py test_web_shell.py`: 25 passed (new `test_layout_h_dimension_proxies` checks bounding extents vs datasheet, labels, sources, T-Mac estimate flag).
- Headless Edge: `prototype/experiments/edge_layers.py` on `prototype/outputs/playback_demo_h` (git-ignored: `prototype/outputs/viewer_h/proxy_t26.0.png`). Seen: T-Mac proxy labels on both crane heads, ground sensors labelled "DIMENSION PROXY, not vendor CAD". Not checked by eye: the RTC360 box (its station is about 50 m off screen) and the MotionCam shape.

## Open
1. Rule 16 still needs vendor CAD for MotionCam, RTC360, AT960, T-Mac. Ask Photoneo and Leica/Hexagon.
2. T-Mac size needs a vendor figure.
3. Sim uses M+ for crane and ground; parts list names S+ and M. The proxy covers M/M+ (428 mm) and S (308 mm); the S+ housing size was not checked.