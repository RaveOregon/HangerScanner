# Hangar Scan: Draft BOM Pack, Candidate Layout H

Status: DRAFT. Candidate arithmetic only. **No hardware is selected.** Camera choice (all 10 fine sensors are Photoneo MotionCam-3D Color M+) is **provisional, pending spec check** (owner decision 2026-12-19; datasheet and Graftek values verified that day). Built from `docs/submission/bom_draft.md` (hardware lines), `docs/design/structure_costs.md` (structures) and `prototype/experiments/results/medium_layout_options.json` (option H counts). Format follows the organizer's `data/official/sample-bom.pdf` (item, price, source, Notes). Prices are USD.

Price labels used in every table:

- **[V]** public price seen on a vendor or dealer page.
- **[HC]** public price taken from `docs/design/external_reports/hardware_catalog.md`, not re-checked.
- **[Q]** quote only. No public price exists.
- **[E]** our estimate, no source. Do not treat as a price.

Each line shows a Low and a High unit price. Low uses used or lowest reseller prices. High uses dealer or highest reseller prices. Totals are Low and High sums, not quotes.

## 1. Layout H with scanner points in the cloud: 15 perception sensors (16 if the 6DoF target counts)

Option H (margin-first baseline) with scanner points in the cloud (run 9b): 3 TLS (1 search, 2 more on ground carriers), 1 safety lidar, 1 laser tracker with 6DoF target, 4 crane fine sensors on one rigid head, 6 ground fine sensors on 5 AMRs (one AMR carries 2). Sensor count 15, or 16 if the T-Mac target counts. Both are under the limit of 20. The organizer has not said how a tracker target counts. Hardware lines are the Medium draft lines plus 2 RTC360 on ground carriers (the third RTC360 carrier is the search unit).

| Group | Qty | Make / model | Unit low | Unit high | Price basis | Source URL | Line low | Line high | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Search / anchor | 1 | Leica RTC360 TLS | 38,273 | 75,000 | Candidate. Finds the aircraft and anchors the ground robots with one unit. Costs more than a BLK360 or FARO class scanner, but it is the only one with published 1.9 mm at 10 m and 5.3 mm at 40 m. A cheaper scanner is untested. | Low [HC] used (Machinio, could not re-open). High [V] FLT demo (list 87,291.65) | https://www.machinio.com/models/leica/rtc360 ; http://www.fltgeosystems.com/used-surveying-equipment/3d-laser-scanners/demo-leica-rtc360-laser-scanner-kit-demo-rtc360/ | 38,273 | 75,000 |
| Ground scanner | 2 | Leica RTC360 TLS, on 2 ground carriers (lift column about 2.5 m) | 38,273 | 75,000 | Low [HC] used (Machinio, could not re-open). High [V] FLT demo (list 87,291.65) | https://www.machinio.com/models/leica/rtc360 ; http://www.fltgeosystems.com/used-surveying-equipment/3d-laser-scanners/demo-leica-rtc360-laser-scanner-kit-demo-rtc360/ | 76,546 | 150,000 | Candidate. Run 9b: 9 extra stations at 1.3 m and 2.5 m height under and beside the aircraft, 50 s dome, 3 carriers in parallel, 368 s added to the mission. Their points go into the cloud and give most of the 3 mm coverage (run 9b 43.45% at 3 mm and 81.51% at 100 mm, against 16.55% and 20.56% for run 8, cameras only). Lift column and mount not priced [E]. |
| Crane safety | 1 | Hesai XT32 lidar | 3,500 | 6,250 | Candidate. Low cost next to the crane head. Watches for obstacles near the head, so a collision is seen before it happens. | [HC] Kartaview (low), Cratus M1X (high) | https://www2.hesaitech.com/product/xt32-xt32m-xt16/ | 3,500 | 6,250 |
| World pose | 1 | Leica AT960 laser tracker (XR model needed for 60 m 6DoF) | 16,900 | 74,900 | Candidate, with the T-Mac. Only a laser tracker is expected to give about 1 mm crane pose at 20 m. It lets the crane scan while moving (run 9b mission time 89.1 min, measured in simulation, continuous mode). Widest price spread. TLS-only pose is cheaper but fails the budget at 30-60 m. | Low [HC] used AT960-LR. High [V] dealer list, model unstated. XR price unknown | https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960 | 16,900 | 74,900 |
| World pose | 1 | Leica T-Mac 6DoF target | 20,000 | 40,000 | Candidate. Needed so the tracker can read the 6DoF pose of the head. Price is a quote-only estimate. | [Q] quote only. Range is [E], unsourced | https://hexagon.com/industries/general-manufacturing/laser-tracker-automation | 20,000 | 40,000 |
| Crane fine | 4 | Photoneo MotionCam-3D Color M+ (provisional, pending spec check) | 17,566.50 | 19,425.00 | [V] graftek, Red (low) / Blue (high), checked 2026-12-19 | https://graftek.com/product/motioncam-3d-color-m-plus/ | 70,266 | 77,700 | Candidate. Captures a whole scene in one shot while moving, so the crane does not stop to settle. Range 0.63-1.574 m, 1680x1200, 0.52 mm spacing at 0.907 m, dynamic noise 0.09 mm at 0.907 m. Same model as the ground sensors, one spare part type. Cross-talk: overlapping crane heads use a Red/Blue mix or sequential hardware triggers. Photoneo shows only 2 overlapping projectors, so 3 or more is unverified. Power draw not published [E]. |
| Ground fine | 6 | Photoneo MotionCam-3D Color M+ (provisional, pending spec check) (5 AMRs, one carries 2) | 17,566.50 | 19,425.00 | [V] graftek, Red (low) / Blue (high), checked 2026-12-19 | https://graftek.com/product/motioncam-3d-color-m-plus/ | 105,399 | 116,550 | Candidate. Same camera as the crane, so the 0.63 m minimum range and 1.574 m maximum apply. This replaces the M (0.497-0.939 m), which had a shorter reach. Low and underside views still need a reach check against the 0.3 m clearance. Same cross-talk note as the crane row. |

Group subtotals (H sensors):

| Group | Low | High |
|---|---|---|
| Search / anchor (TLS) | 38,273 | 75,000 |
| Ground scanners (2 x RTC360) | 76,546 | 150,000 |
| Crane safety lidar | 3,500 | 6,250 |
| World pose (tracker + target, target is [Q]/[E]) | 36,900 | 114,900 |
| Crane fine sensors (4 x M+) | 70,266 | 77,700 |
| Ground fine sensors (6 x M+) | 105,399 | 116,550 |
| **Sensor subtotal (15, or 16 with target)** | **330,884** | **540,400** |

## 2. Carriers and crane head

| Group | Qty | Make / model | Unit low | Unit high | Price basis | Source URL | Line low | Line high | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Ground carrier | 5 | AgileX Ranger Mini 3.0 | 10,800 | 17,500 | [V] RobotLAB 10,800-11,900. High is [HC] Robots International | https://www.robotlab.com/store/ranger-mini-for-research/ | 54,000 | 87,500 |
| Crane head allowance | 1 | Crane head / carrier (not a product) | 38,000 | 38,000 | [E] figure from the sample BOM, unverified for this design | data/official/sample-bom.pdf | 38,000 | 38,000 |

| Group | Low | High |
|---|---|---|
| Ground carriers (5) | 54,000 | 87,500 |
| Crane head allowance | 38,000 | 38,000 |
| **Carrier subtotal** | **92,000** | **125,500** |

## 3. Structures (all [E], from `docs/design/structure_costs.md`)

Vendor pages for these parts did not load when the estimate was made. No structure price is [V]. Every line below is our estimate, not a quote.

| Group | Qty | Item | Unit low | Unit high | Price basis | Source URL | Line low | Line high | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Crane head | 1 | Sensor-head frame: aluminium extrusion (low) or carbon tube and machined plates (high), 4 sensor mounts | 3,000 | 9,000 | [E] rigid frame, few metres of span | none | 3,000 | 9,000 |
| Crane head | 1 | Hoist / cable interface: swivel, quick-release, load cell, hook adapter | 1,500 | 5,000 | [E] standard rigging; high is a certified lifting fixture | none | 1,500 | 5,000 |
| Crane head | 1 | Anti-sway: passive tag lines (low) or active gyro unit (high) | 0 | 15,000 | [E] low assumes none is bought | none | 0 | 15,000 |
| Tracker | 1 | Tracker tripod / stand and mount plate | 1,500 | 5,000 | [E] heavy metrology stand; AT960 under 14 kg | none | 1,500 | 5,000 |
| Tracker | 12 to 24 | Surveyed targets: 1.5 in magnetic nests and spheres | 150 | 200 | [E] low 12 at 150, high 24 at 200 | none | 1,800 | 4,800 |
| Tracker | 40 | Printed fiducial tags and mounts | 5 | 15 | [E] | none | 200 | 600 |
| Ground | 5 | AMR sensor masts and mounts | 600 | 2,000 | [E] one per AMR | none | 3,000 | 10,000 |
| Ground | 5 | AMR charging docks | 800 | 2,500 | [E] Ranger Mini charges in about 1.5 h | none | 4,000 | 12,500 |
| Network | 1 | Industrial PoE / PTP switch (managed, 10GigE uplink) | 1,500 | 6,000 | [E] needed for sensor timing | none | 1,500 | 6,000 |
| Network | 1 | Cabling: crane festoon or drag chain, shielded Ethernet, power, strain relief | 2,000 | 8,000 | [E] crane run length unknown | none | 2,000 | 8,000 |
| Network | 4 | Junction boxes and enclosures | 150 | 500 | [E] head, tracker, TLS, charging area | none | 600 | 2,000 |
| Crane head | 1 | Safety lidar mount (Hesai XT32) | 300 | 1,000 | [E] bracket on head frame | none | 300 | 1,000 |
| Ground | 5 | DC-DC converters and fusing for AMR sensors | 100 | 300 | [E] 24 V feed from AMR battery | none | 500 | 1,500 |

| Structures group | Low | High |
|---|---|---|
| **Structures subtotal (compute outside)** | **19,900** | **80,400** |

Battery rows below are not priced. The packs ship inside the AMR and the crane head runs on hangar power, so they add no line cost. Spare packs would be extra.

| Group | Qty | Item | Unit low | Unit high | Price basis | Source URL | Line low | Line high | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Battery | 5 | AMR traction pack, 48 V 24 Ah LiFePO4 (1,152 Wh), inside the AMR price | 0 | 0 | [E] unpriced, included in the AMR | https://www.robotlab.com/store/ranger-mini-for-research/ | 0 | 0 | Rule 3. battery_report.json flags any unit that passes its 20% reserve. |
| Battery | 0 to 5 | Spare AMR pack for a swap (not bought in the base plan) | 0 | 0 | [E] unpriced; no swap option found, so the AMR returns to its dock | none | 0 | 0 | Charge about 1.5 h, linear [E]. |
| Battery | 1 | Crane head power: mains via festoon or cable reel (no battery) | 0 | 0 | [E] unpriced; cabling is in the Network group | none | 0 | 0 | Assumes a powered trolley. Not checked against a hangar document. |

Compute is listed apart because the BOM excludes it by default (all [E]):

| Group | Qty | Item | Unit low | Unit high | Price basis | Source URL | Line low | Line high | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Compute | 1 | Crane-head edge compute (industrial PC or Jetson-class) | 2,000 | 6,000 | [E] | none | 2,000 | 6,000 |
| Compute | 5 | AMR edge PCs | 800 | 2,000 | [E] | none | 4,000 | 10,000 |
| Compute | 1 | Base-station GPU workstation | 4,000 | 10,000 | [E] | none | 4,000 | 10,000 |

| Compute group | Low | High |
|---|---|---|
| **Compute subtotal (optional line)** | **10,000** | **26,000** |

## 4. Layout H totals

| Group | Low | High |
|---|---|---|
| Sensors (15-16) | 330,884 | 540,400 |
| Ground carriers (5) | 54,000 | 87,500 |
| Crane head allowance | 38,000 | 38,000 |
| Structures (compute outside) | 19,900 | 80,400 |
| **Layout H candidate total (compute outside)** | **442,784** | **746,300** |
| Compute (optional) | 10,000 | 26,000 |
| **Layout H total with compute** | **452,784** | **772,300** |

For comparison, the Medium draft total with structures at $0 is 346,338 to 515,900 (it also uses the M+). The difference is the structures line.

## 5. Notes for premium items

| Item | Why it costs more | What would remove it |
|---|---|---|
| Leica RTC360 TLS, 3 units (38k to 87k each; the 2 ground units add 77k to 150k) | Only option with a published datasheet accuracy of 1.9 mm at 10 m and 5.3 mm at 40 m. The dealer price is about 35k above the older used price, so the spread is large. The scanner points do most of the 3 mm work in run 9b, so the 2 extra units buy about 27 points of 3 mm coverage. | If the TLS only anchors and searches, a BLK360 G2 (28,665 list [HC], used 7,200 [HC]) or FARO Focus ([Q]) may do. |
| Leica AT960 tracker + T-Mac target (36.9k to 114.9k) | H relies on the tracker for world pose of the crane head. Only a tracker meets the world-anchor budget of about 1.2 mm p95. The 6DoF range is 10, 20, 40, 60 m for SR, MR, LR, XR ([dotsurveying](https://www.dotsurveying.com/laser-tracker/leica-absolute-tracker-at960)), so the 80 x 72 m hangar may need the XR or a second station. | A TLS-anchored registration test. If it passes, no tracker is needed. |
| Photoneo MotionCam-3D Color M+ (all 10 fine sensors, 17.6k to 19.4k each; provisional, pending spec check) | One model for crane and ground. Public Graftek price. Captures while moving, so no crane settle time. Costs about 1.5k-3k more per unit than the S+ or M, and has less noise and about half the calibration error (dynamic 0.6 mm against 1.0 mm for the S+). Overlap of 3 or more projectors on the crane head is unverified. | Zivid 2+ MR130 / MR60 have lower noise but are [Q] only and stop to shoot. S+ is cheaper (16.3k-16.9k) but noisier. |
| Ground carriers (10.8k to 17.5k each) | Ranger Mini is the only sourced price, has 105 mm ground clearance, and is omnidirectional. | MiR250 or OTTO 100 add safety certification but are [Q] only. |
| Crane head allowance (38k [E]) | One figure copied from the sample BOM. No design-specific source. | A quote or build estimate for the real head. |
| Anti-sway (0 to 15k [E]) | Largest swing among structures. H may not need it if tracker pose is good enough. | Decide after the pose test. |
| AMR docks and masts (up to 12.5k and 10k [E]) | Both scale with the AMR count. | Fewer AMRs, or a shared charging dock. |

## 6. Exclusions

Not in any total above:

- Compute, unless the "with compute" line is used.
- Lift columns and mounts for the RTC360 on the ground carriers (not priced).
- Integration labour, installation, survey of the target network, mount calibration, commissioning, software, training.
- Site survey, safety certification, insurance, shipping, tax, spares.
- A second tracker station (about 17k-75k, plus a stand and nests, and one sensor count).
- Any added Zivid or other hardware not listed.

## 7. Assumptions

- Option H counts come from `medium_layout_options.json` (its rough cost still names the old cameras): 13 units (1 TLS, 1 lidar, 1 tracker, 4 crane fine, 6 ground fine), 5 bots, 1 crane head; run 9b adds 2 RTC360 on ground carriers, so 15 units. The JSON rough cost for H (311k to 488k) is the 13-unit option and does not include the 2 extra RTC360 or structures.
- Low and High price bases differ per line. A sum of Lows is not a quote.
- Photoneo M+ prices are from graftek product pages checked 2026-12-19 ([V]). Camera choice is provisional, pending spec check.
- Structure prices are all [E]. No structure price was seen on a vendor page.
- AMR pose is about +/-60 mm and +/-4 degrees. Fine pose must come from registration or the tracker.
- Ground clearance under the aircraft is assumed about 0.3 m. The 0.36 m deck-plus-sensor height conflicts with it. The mast design (AMR masts line) must fix this, or the clearance must be measured.
- Crane head load: structures and sensors weigh about 15 to 30 kg [E], before the lidar and target, on top of the crane head allowance. The crane rating is unknown.
- **Hangar triangle count:** the official Environment page says the hangar mesh has 35,794 triangles. The file `data/official/Hangar_model.stl` has 34,156 (a difference of 1,638). We treat the file as the source of truth. We have not asked the organizer.
- Currency is USD. No discounts or volume pricing.
- AgileX driver and URDF files are "All rights reserved". We do not copy them.
- Layout H performance is measured in simulation only, in run 9b: 43.45% at 3 mm, 81.51% at 100 mm, mission time 89.1 min (continuous, 0 unplanned contacts). Run 8 (cameras only) was 16.55% and 20.56%. Whether scanner points may count in the scored cloud is an open organizer question. No hardware was tested.

## 8. Open items

- Quotes: Zivid MR130 and MR60, T-Mac, AT960-XR, MiR250, OTTO 100, FARO Focus.
- Real crane head and structures cost, and crane payload limit.
- Sensor count rule for the TLS (3 units), lidar and target.
- Confirm hangar triangle count with the organizer.

## 9. System write-up

The system write-up follows on the next pages. The build script appends it from `docs/submission/writeup_draft.md`.
