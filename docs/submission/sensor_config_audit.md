# Sensor config audit, layout H, Rule 2

Rule 2: FOV, range, resolution and noise for each sensor, a datasheet link, and real reach, payload, speed and acceleration for robots.

Files compared (read only, nothing edited):
- BOM: `docs/submission/bom_h_draft.md`
- Submission config: `docs/submission/sensor_config_draft.json` (section `medium`)
- Sim config: `prototype/config/medium_h.json`, with `prototype/config/sensor_models.json`
- Link check: HEAD request from this machine, 2026-12-19

Legend: P = present in a file. E = present but an estimate, derived or unchecked. M = missing. N/A = not a field of that product.

## Headline

- No product is selected in any file (`selection_status: none_selected`, `selected_products` all null in `medium_h.json`). The sim uses sensor classes, not these products.
- **Missing required fields: 8 for the 7 BOM products.** AT960 vertical FOV (1), T-Mac FOV, resolution, noise, datasheet link (4), Ranger Mini payload, speed, acceleration in the config file (3).
- **12 if the crane head is counted** (reach, payload, speed, acceleration, all absent from the submission file).
- Reach is N/A for the Ranger Mini (a mobile base, no arm). It would count only if you treat the carrier as a robot with an arm.

## Per product

| Product (qty) | FOV | Range | Resolution | Noise | Datasheet link in submission file | Link loads? | Sim matches file? |
|---|---|---|---|---|---|---|---|
| Leica RTC360 (1) | P, 360 x 300 | P, 0.5 to 130 m | P (3/6/12 mm at 10 m, 2 Mpts/s) | P, 0.4 mm at 10 m, 1.9/2.9/5.3 mm 3D at 10/20/40 m | Distributor page (martojal). Leica PDF is only in `sensor_models.json` | Leica PDF 200. martojal 200 | Yes for noise (`sensor_modes.tls`: 0.4, 1.9/2.9/5.3, 6 mm at 10 m). Range and FOV not used by sim |
| Hesai XT32 (1) | P, 360 x 31 | P, 0.05 to 120 m | E, derived (32 ch, 0.18 deg) | P, 5 mm precision, 10 mm accuracy | Vendor product page (family page, no PDF) | DNS failed from here. Not confirmed | No. Sim has no XT32. `sensor_modes.search_lidar` is "Mid-360 / OS0 class": 25 mm sigma, 0.5 to 40 m. `crane.safety_lidar` is a placeholder "not read by any code" |
| Leica AT960 (1) | E, h 360. **v M** (null). 6DoF +/-55 deg, unchecked | P, 60 m diameter 6DoF (XR) | P, MPE 15 um + 6 um/m | P, T-Mac rotation 0.01 deg. 0.03 deg listed as unverified | Hexagon PDF | 403 (blocked for scripts, not proven dead) | Partly. `noise.angular_pose_error_deg` has 0.01 and 0.03, but **base is 0.005**. No station, LOS or range geometry in sim |
| Leica T-Mac (1) | **M** (null) | E, 30 m radius | **M** (null) | **M** (null) | **M** ("unverified"). BOM links a Hexagon category page, not a datasheet | Category page 403 | Tracker noise only, shared with AT960 |
| Photoneo MotionCam-3D Color S+ (4, crane) | E, derived, 46.4 x 34.2 | E, 0.63 to 1.574 m, distributor | P, 1680x1200, 0.52 mm at 0.9 m | E, 0.15 mm temporal, 1.0 mm calibration, distributor table | Photoneo family page (not a per-model datasheet) | Photoneo 200. Graftek 403 | **No.** Sim uses `motioncam_like`, an "M+ class" model: range 0.5 to 1.6 m (assumed), footprint 1.317 x 0.951 m at 1.6 m (about 44.8 x 33.1 deg), sigma 0.3/0.45/0.6 mm |
| Photoneo MotionCam-3D Color M (6, ground) | E, derived, 49.3 x 33.6 | E, 0.497 to 0.939 m, distributor | P, 1680x1200, 0.40 mm at 0.7 m | E, 0.1 mm temporal, 0.5 mm calibration, distributor table | Photoneo family page | Photoneo 200. Graftek 403 | **No.** Same `motioncam_like` model. Sim range goes to 1.6 m, but the M max is 0.939 m. Sim sigma 0.45 mm is above the 0.1 mm temporal and near the 0.5 mm calibration |
| AgileX Ranger Mini 3.0 (5) | N/A | N/A | N/A | N/A | BOM: RobotLAB page. Submission file: none | RobotLAB 200 | See robot row below |

## Robots (payload, speed, acceleration, reach)

| Item | Reach | Payload | Max speed | Acceleration | In submission file? | Sim value |
|---|---|---|---|---|---|---|
| Ranger Mini 3.0 | N/A (no arm) | 100 kg (AgileX; some resellers say 120). **M in config** | 2.0 m/s (RobotLAB page). **M in config** | **M everywhere**. Not on the RobotLAB page | No. `carriers` entry holds price only | Speed 0.3/0.5/0.8 m/s (base 0.5), accel 0.3 m/s2 (unsourced), footprint 0.8 x 0.6 m, wheel height 0.10 m |
| Crane head (1, allowance $38k, estimate) | **M** | **M** (BOM: "crane payload limit" open) | **M** in file | **M** in file | No product, no spec | Speed 0.2 to 0.67 m/s (base 0.5), accel 0.15 to 0.35 (base 0.2), hoist 0.15 m/s. All assumed |

Ranger Mini facts from the RobotLAB page (loaded): 720 x 500 x 345 mm, ground clearance 105 mm, 100 kg payload, 2.0 m/s, 48 V 24 Ah, 7 to 8 h. The sim's speeds and footprint are conservative against these.

## Mismatches: BOM vs submission config vs sim

1. **Sim does not model the BOM products.** One `motioncam_like` model (M+ class, range and footprint marked `assumed`) stands in for both the S+ and the M. Neither is the M+.
2. **Ground M range.** File max 0.939 m. Sim standoff sweep goes to 1.6 m. Ground views between 0.94 and 1.6 m are outside the product's range.
3. **Crane S+ range.** File min 0.63 m. Sim standoff sweep starts at 0.5 m.
4. **Noise meaning differs.** File: temporal 0.15 mm (S+), 0.1 mm (M), calibration 1.0 and 0.5 mm. Sim: one sigma, base 0.45 mm, scaled by distance. S+ calibration (1.0 mm) is above the sim base.
5. **Tracker angular noise.** Vendor 0.01 deg. Sim base is 0.005 deg, so the base case is twice as good as the vendor figure.
6. **XT32 is not in the sim.** The sim lists a Mid-360/OS0-class search lidar with 25 mm sigma. XT32 is 5 mm precision, 120 m. The safety lidar has no code (`_todo`).
7. **Bot count.** The sim has 5 bots and one carries 2 heads (assumed). `integration.py` reads `layout.ground_fine` only, so bot count and `sensors_per_bot_list` are not honored. The tracker (count, 20 s stop overhead) is also not read.
8. **Ground sensor height.** Sim base `pose_heights_m[0]` is 0.4 m. Ranger Mini deck is 0.345 m plus camera, about 0.36 m. The 0.36 m run is marked unrun.
9. **Links differ across files.** RTC360: BOM uses Machinio and FLT, the submission file uses martojal, `sensor_models.json` holds the Leica PDF. AT960: BOM uses dotsurveying, the file uses the Hexagon PDF. S+: BOM uses Graftek, the file uses Photoneo. The submission file has no Ranger Mini link. Pick one datasheet link per product.
10. **Links are family pages, not datasheets** for the Photoneo S+ and M and the Hesai XT32. Only the RTC360 (Leica PDF) and AT960 (Hexagon PDF, 403 from here) point to a PDF.
11. **Layout H is not named in the submission file.** Its `medium` section says "Medium, 13 sensors, 5 AMRs plus 1 crane head". Counts match the BOM (1/1/1/1/4/6/5). The T-Mac count (0 or 1 toward the 20 limit) is an open organizer question.
12. **Status labels disagree.** The M range is "verified_this_pass" in the submission file and "distributor" in `sensor_models.json`.
13. **AT960 not in `sensor_models.json`.** The AT960, T-Mac and Ranger Mini have no entry there, so their numbers exist only in the submission file or the BOM.
14. **Single-station tracker range.** One station covers 30 m radius at 6DoF. The hangar diagonal is 108 m. The BOM carries one tracker.

## Checks not done

Hesai host did not resolve from this machine, and Hexagon and Graftek returned 403 to a script. These may load in a browser. Product specs were not re-read from vendor PDFs. Values are taken from the repo files and the RobotLAB page.

## Generated check (config_report.py, 2026-12-19)

Script `prototype/experiments/config_report.py`, test `prototype/experiments/test_config_report.py` (2 passed), output `prototype/experiments/results/config_report.json`.

- Sensor count: `medium_h.json` 13, `sensor_config_draft.json` medium 13 (14 with the T-Mac target), BOM layout H 14 rows-qty (13 + T-Mac). All under the limit of 20.
- Small: `small.json` parts sum to 7 and the draft says 7, but `small.json` `layout.total_sensors` is 8 (it also counts `crane_tracker_candidate`). Small uses 9 with the target.
- BOM vs config (medium): all 6 BOM sensor rows match a config entry and quantities agree. No config entry lacks a BOM row.
- Ground carriers: BOM 5 Ranger Mini, `medium_h.json` `ground.bots` 5. Agree.
- BOM rows with no config entry: 40 printed fiducial tags and 12 to 24 surveyed targets/spheres (both in the Structures/Tracker table). The config has no fiducial entry.
- Camera mismatch (reported, not changed): the sim uses a MotionCam-3D "M+ class" model in `small.json` and `medium_h.json`; the BOM names S+ (crane, 4) and M (ground, 6). The owner has not picked. Both sides left as they are.
