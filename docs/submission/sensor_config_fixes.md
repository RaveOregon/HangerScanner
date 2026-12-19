# Sensor config fixes, layout H, Rule 2

Follows `docs/submission/sensor_config_audit.md`. Files changed: `docs/submission/sensor_config_draft.json` and `prototype/config/medium_h.json` (one number). No sim code, `integration.py`, `coverage_planner.py`, `planner/` or `small.json` was touched.

Sources were read 2026-12-19. `[V]` = read in the cited file. `[E]` = estimate, with the reason.

## Changes

| # | Field | New value | Tag | Source |
|---|---|---|---|---|
| 1 | AT960 vertical FOV (`medium_tracker.fov_deg.v`) | 290 deg (+/-145), h stays 360 | V | [Hexagon AT960 data sheet 2026](https://www.messe-intec.de/files/intec/products/92381a6b-a775-4533-9500-1a01563e381b.pdf). The drawing shows 360 deg and +/-145 deg. The Hexagon-hosted PDF (403 to scripts) is kept as `datasheet_url`; this copy is added as `datasheet_url_readable_copy`. |
| 1b | AT960 range note | 3D 0 to 80 m, 6D 1.2 to 30 m, 60 m diameter volume | V | same PDF, "Technical specifications" |
| 2 | T-Mac FOV (`medium_active_target.fov_deg`) | pitch +/-45, yaw +/-45, roll 360 deg | V (old source) | [Leica T-Mac launch release, 2007](https://www.globenewswire.com/news-release/2007/03/16/356715/7195/en/Leica-Geosystems-Introduces-the-Leica-T-Mac-Next-Generation-6DoF-Tracking-Device.html). [Fraunhofer IGP sheet](https://www.igp.fraunhofer.de/content/dam/agp/en/documents/equipment/Measuring_large_dimensions/T-Probe_T-Mac.pdf) agrees (360 deg h, +/-45 deg v). Not from a current Hexagon PDF. |
| 3 | T-Mac resolution | position +/-15 um + 6 um/m. Rotation resolution `null` | position V, rotation E | Fraunhofer IGP sheet. No sheet I could read gives a rotation resolution. |
| 4 | T-Mac noise | rotation 0.01 deg, position 15 um + 6 um/m | rotation E, position V | 0.01 deg is the figure already in the repo as "vendor typical". I could not find it in a readable T-Mac sheet (Hexagon page is 403). Tagged estimate until the owner confirms it. |
| 4b | T-Mac capture rate | 1000 Hz | V | Fraunhofer IGP sheet |
| 5 | T-Mac datasheet link | Fraunhofer IGP T-Mac sheet. The Hexagon page is kept as a note | V | link above |
| 6 | Ranger Mini payload (medium and small entries) | 120 kg max. RobotLAB says 100 kg, so use 100 until the buyer confirms | V | [Ranger Mini 3.0 user manual v1.0.1](https://download.westonrobot.net/robot/ranger-mini-v3/ranger-mini-v3-user-manual-en-v1.0.1.pdf) ("maximum load 120 KG") |
| 7 | Ranger Mini speed | 2.0 m/s (7.2 km/h) | V | same manual, spec table |
| 8 | Ranger Mini acceleration | 0.3 m/s2 | **E** | Not in the manual or the RobotLAB page. 0.3 is the sim's own assumption. Ask AgileX for the figure. |
| 9 | Ranger Mini reach | "n/a, no arm" | - | A base, no arm |
| 10 | Tracker angle noise, `medium_h.json` `noise.angular_pose_error_deg.base` | 0.005 -> **0.01 deg** | V | AT960/T-Mac vendor figure already used in the submission file (`noise.rotation_deg` 0.01). |

Ranger Mini 3.0 other manual values: 7.2 km/h, ground clearance 105 mm, 48 V 24 Ah LiFePO4, 7 h, IP54.

## Effect of change 10

Nothing in the code reads `angular_pose_error_deg.base`. A search of `prototype/**/*.py` found no use. The sim takes tracker orientation noise from `pose_scenarios.P2_tracker_stop_and_go.orientation_deg`, which is already 0.01. So no result changes. The value now matches the vendor figure, so a reader of the config no longer sees 0.005. The `values` list (0, 0.005, 0.01, 0.03) is unchanged, so 0.005 stays a sweep point.

## Tests

Only `prototype/tests/test_battery.py` reads `medium_h.json`. Result: 10 passed. Both JSON files parse. Nothing reads `sensor_config_draft.json` in a test.

## Still open

1. **Camera model.** The sim uses one `motioncam_like` model (M+ class, assumed range 0.5 to 1.6 m). The BOM lists S+ (crane) and M (ground). Owner's hardware call. Not changed.
2. **Ground sensor range.** The M max is 0.939 m. The sim sweeps to 1.6 m. Owner's call. Not changed.
3. **Ranger Mini acceleration** is an estimate. **Payload** differs: 100 kg (RobotLAB) vs 120 kg (manual).
4. **T-Mac rotation noise and resolution** are not confirmed from a vendor sheet. Hexagon pages and the Hexagon AT960 PDF return 403 to scripts. Open in a browser and check the T-Mac data sheet.
5. **T-Mac FOV** comes from a 2007 release. Check it against the current T-Mac sheet.
6. **Crane head** reach, payload, speed and acceleration are still absent from the submission file (4 more Rule 2 gaps if counted). No product is chosen.
7. Link mismatches across the BOM, the config and `sensor_models.json` (audit item 9), and the Hesai XT32 link that did not resolve, are not touched.
8. The AT960 and T-Mac still have no entry in `sensor_models.json`. Not added: the sim does not read them.
