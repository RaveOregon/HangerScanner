# Hangar Scan: Draft BOM Pack (Small and Medium)

Status: DRAFT. Candidate arithmetic only. **No hardware is selected.** Generated 2026-12-18 from `docs/design/hardware_shortlist.md` and the layout of the organizer's `data/official/sample-bom.pdf` (item, price, source, Notes). Prices are USD.

Price labels used in every table:

- **[V]** public price seen on a vendor or dealer page.
- **[HC]** public price taken from `docs/design/external_reports/hardware_catalog.md`, not re-checked.
- **[Q]** quote only. No public price exists.
- **[E]** our estimate, no source. Do not treat as a price.

Each line shows a Low and a High unit price. Low uses used or lowest reseller prices. High uses the dealer or highest reseller prices. Totals are Low and High sums, not quotes.

## 1. Small layout: 7 perception sensors

Sensor count 7 (limit 20).

| Group | Qty | Make / model | Unit low | Unit high | Price basis | Source URL | Line low | Line high |
|---|---|---|---|---|---|---|---|---|
| Search / anchor | 1 | Leica RTC360 TLS | 38,273 | 75,000 | Low [HC] used (Machinio, could not re-open). High [V] FLT demo (list 87,291.65) | https://www.machinio.com/models/leica/rtc360 ; http://www.fltgeosystems.com/used-surveying-equipment/3d-laser-scanners/demo-leica-rtc360-laser-scanner-kit-demo-rtc360/ | 38,273 | 75,000 |
| Crane fine | 2 | Photoneo MotionCam-3D Color S+ | 15,540 | 16,050 | [HC] graftek, Red (low) / Blue (high) | https://graftek.com/product/motioncam-3d-color-splus/ | 31,080 | 32,100 |
| Ground fine | 4 | Photoneo MotionCam-3D Color M | 16,270 | 19,404 | [HC] graftek, Red (low) / Blue (high) | https://graftek.com/product/motioncam-3d-color-m-blue/ | 65,080 | 77,616 |

Group subtotals (Small sensors):

| Group | Low | High |
|---|---|---|
| Search / anchor (TLS) | 38,273 | 75,000 |
| Crane fine sensors | 31,080 | 32,100 |
| Ground fine sensors | 65,080 | 77,616 |
| **Sensor-count subtotal (7 sensors)** | **134,433** | **184,716** |

Carriers and allowances (not perception sensors):

| Group | Qty | Make / model | Unit low | Unit high | Price basis | Source URL | Line low | Line high |
|---|---|---|---|---|---|---|---|---|
| Ground carrier | 4 | AgileX Ranger Mini 3.0 | 10,800 | 17,500 | [V] RobotLAB 10,800-11,900. High is [HC] Robots International | https://www.robotlab.com/store/ranger-mini-for-research/ | 43,200 | 70,000 |
| Crane head allowance | 1 | Crane head / carrier (not a product) | 38,000 | 38,000 | [E] figure from the sample BOM, unverified for this design | data/official/sample-bom.pdf | 38,000 | 38,000 |
| Structures allowance | 1 | Masts, mounts, brackets, junction boxes | TBD | TBD | Not priced. $0 counted in totals | none | 0 | 0 |

| Small group subtotals | Low | High |
|---|---|---|
| Sensors (7) | 134,433 | 184,716 |
| Ground carriers (4) | 43,200 | 70,000 |
| Crane head allowance | 38,000 | 38,000 |
| Structures allowance | 0 (TBD) | 0 (TBD) |
| **Small candidate total** | **215,633** | **292,716** |

Small variant, not priced here: swap the Photoneo heads for Zivid 2+ MR130 (crane) and MR60 (ground). Zivid prices are [Q]. Our [E] range of 8k-15k per head gives a total near 167k-273k. This is an estimate only.

## 2. Medium layout: 13 perception sensors (14 if the T-Mac counts)

Sensor count 13, or 14 if the active T-Mac target counts. Both are under the limit of 20. The organizer has not said how a tracker target counts.

| Group | Qty | Make / model | Unit low | Unit high | Price basis | Source URL | Line low | Line high |
|---|---|---|---|---|---|---|---|---|
| Search / anchor | 1 | Leica RTC360 TLS | 38,273 | 75,000 | Low [HC] used. High [V] dealer demo | http://www.fltgeosystems.com/used-surveying-equipment/3d-laser-scanners/demo-leica-rtc360-laser-scanner-kit-demo-rtc360/ | 38,273 | 75,000 |
| Crane safety | 1 | Hesai XT32 lidar | 3,500 | 6,250 | [HC] Kartaview (low), Cratus M1X (high) | https://www2.hesaitech.com/product/xt32-xt32m-xt16/ | 3,500 | 6,250 |
| World pose | 1 | Leica AT960 laser tracker (XR model needed for 60 m 6DoF) | 16,900 | 74,900 | Low [HC] used AT960-LR. High [V] dealer list, model unstated. XR price unknown | https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960 | 16,900 | 74,900 |
| World pose | 1 | Leica T-Mac 6DoF target | 20,000 | 40,000 | [Q] quote only. Range is [E], unsourced | https://hexagon.com/industries/general-manufacturing/laser-tracker-automation | 20,000 | 40,000 |
| Crane fine | 4 | Photoneo MotionCam-3D Color S+ | 15,540 | 16,050 | [HC] graftek | https://graftek.com/product/motioncam-3d-color-splus/ | 62,160 | 64,200 |
| Ground fine | 6 | Photoneo MotionCam-3D Color M (5 AMRs, one carries 2) | 16,270 | 19,404 | [HC] graftek | https://graftek.com/product/motioncam-3d-color-m-blue/ | 97,620 | 116,424 |

| Medium group subtotals | Low | High |
|---|---|---|
| Search / anchor (TLS) | 38,273 | 75,000 |
| Crane safety lidar | 3,500 | 6,250 |
| World pose (tracker + T-Mac, T-Mac is [E]) | 36,900 | 114,900 |
| Crane fine sensors | 62,160 | 64,200 |
| Ground fine sensors | 97,620 | 116,424 |
| **Sensor-count subtotal (13, or 14 with T-Mac)** | **238,453** | **376,774** |

Carriers and allowances:

| Group | Qty | Make / model | Unit low | Unit high | Price basis | Source URL | Line low | Line high |
|---|---|---|---|---|---|---|---|---|
| Ground carrier | 5 | AgileX Ranger Mini 3.0 | 10,800 | 17,500 | [V] RobotLAB low. [HC] Robots International high | https://www.robotlab.com/store/ranger-mini-for-research/ | 54,000 | 87,500 |
| Crane head allowance | 1 | Crane head / carrier (not a product) | 38,000 | 38,000 | [E] sample BOM figure, unverified | data/official/sample-bom.pdf | 38,000 | 38,000 |
| Structures allowance | 1 | Masts, mounts, tracker stand, brackets | TBD | TBD | Not priced. $0 counted in totals | none | 0 | 0 |

| Medium group subtotals | Low | High |
|---|---|---|
| Sensors (13-14) | 238,453 | 376,774 |
| Ground carriers (5) | 54,000 | 87,500 |
| Crane head allowance | 38,000 | 38,000 |
| Structures allowance | 0 (TBD) | 0 (TBD) |
| **Medium candidate total** | **330,453** | **502,274** |

A second tracker station (needed if one station cannot cover the 80 x 72 m hangar) adds about 17k-75k and one sensor count. It is not in the totals.

## 3. Notes for premium items

| Item | Why it costs more | What would remove it |
|---|---|---|
| Leica RTC360 (38k to 87k) | Only option with a published datasheet accuracy of 1.9 mm at 10 m and 5.3 mm at 40 m. The dealer price is about 35k above the older used price, so the spread is large. | If the TLS only anchors and searches, a BLK360 G2 (28,665 list [HC], used 7,200 [HC]) or FARO Focus ([Q]) may do. |
| Leica AT960 + T-Mac (36.9k to 114.9k) | Only a tracker meets the world-anchor budget of about 1.2 mm p95 for Medium. T-Mac range is 30 m radius, so one station may not cover the hangar. | A TLS-anchored registration test. If it passes, Medium needs no tracker. |
| Photoneo MotionCam-3D S+ / M (15.5k to 19.4k each) | Only option with a public price. Captures while moving, so no crane settle time. | Zivid 2+ (MR130, MR60) has lower noise and 5 MP, but is [Q] only and stops to shoot. |
| Ground carriers (10.8k to 17.5k each) | Ranger Mini is the only sourced price, 105 mm ground clearance, and omnidirectional. | MiR250 or OTTO 100 add safety certification but are [Q] only. |
| Crane head allowance (38k [E]) | One figure copied from the sample BOM. No design-specific source. | A quote or a build estimate for the real head. |

## 4. Exclusions

Not in any total above:

- Compute (GPU workstations, switches, 10GigE cards), cabling, power, batteries and chargers beyond what the carrier includes.
- Masts, mounts, brackets, calibration targets, and any structures allowance beyond the crane head figure (marked TBD).
- Integration labour, commissioning, software, installation, training.
- Site survey, safety certification, insurance, shipping, tax, spares.
- The second tracker station, and any added Zivid or other hardware not listed.
- Sensors beyond the counts shown. The competition limit is 20 perception sensors.

## 5. Assumptions

- Layout counts follow `docs/design/canonical_layouts.md`: Small 7 sensors, Medium 13 sensors.
- Low and High price bases differ per line. A sum of Lows is not a quote.
- Photoneo prices are from graftek via the catalog. The price block did not load in the last check, so they are [HC].
- AMR pose is about +/-60 mm and +/-4 degrees. Fine pose must come from registration or a tracker, not the AMR.
- Ground clearance under the aircraft is assumed about 0.3 m. Real value is not known.
- Currency is USD. No discounts or volume pricing are assumed.
- AgileX driver and URDF files are "All rights reserved". We do not copy them.

## 6. Hangar triangle discrepancy

The official Environment page says the hangar mesh has **35,794** triangles. The official file `data/official/Hangar_model.stl` has **34,156** triangles (a difference of 1,638). We treat the file as the source of truth, and record the mismatch in `docs/assumptions.md`. We have not asked the organizer. The file is binary STL (84 header bytes + 50 bytes per triangle), so the count follows from the file size.

## 7. System write-up skeleton (DRAFT)

Marks: **[UNMEASURED]** means no test has produced this value yet. Values without a mark come from vendor datasheets or design documents, not from our runs.

### 7.1 Architecture

A crane-mounted head carries fine structured-light sensors (S+) and a safety lidar. Ground AMRs carry fine sensors (M) for the underside. One TLS gives a coarse search cloud and a world anchor. Medium adds a laser tracker for crane-head pose. A simulation harness runs all of this against `Hangar_model.stl` and `b787_10.stl` and outputs a PLY. Coverage at 3 mm: **[UNMEASURED]**. Total scan time: **[UNMEASURED]**. Target under 30 minutes is unproven.

### 7.2 Search

The TLS makes a coarse cloud of the aircraft and hangar. Coarse surface patches become the list of fine-scan views. Search time: **[UNMEASURED]**. Coverage after search: **[UNMEASURED]**.

### 7.3 Pose estimation

Small: pose is anchored by the TLS, because AMR odometry is far too coarse. Medium: a laser tracker with a T-Mac gives world pose of the crane head. Pose error budget is about 1.2 mm p95 for the anchor. Achieved pose error: **[UNMEASURED]**. T-Mac rotation error is 0.01 deg typical (vendor), 0.03 deg once cited and unverified.

### 7.4 Registration

Fine scans are placed with the pose estimate, then refined by overlap registration (ICP-style) against neighbours and the TLS cloud. Sensor scale error (0.35-0.6% Zivid, 0.5-1 mm Photoneo) must be refined by overlap. Registration residual: **[UNMEASURED]**.

### 7.5 Collision handling

Each head moves inside a swept volume checked against the hangar and aircraft meshes. The crane lidar gives a safety stop. AMR deck height (about 0.35 m with sensor) may block the underside. Clearance margin: **[UNMEASURED]**. Collision count in simulation: **[UNMEASURED]**.

### 7.6 Run modes

- Stop-and-shoot: heads stop, then capture. Zivid heads work this way. Cycle time: **[UNMEASURED]**.
- Continuous snapshot: Photoneo captures in 10 ms while moving, which may remove most stop time. Motion blur and pose error at speed: **[UNMEASURED]**.
- Mixed: crane and AMRs run in parallel with a shared plan. Throughput: **[UNMEASURED]**.

## 8. Open items before this becomes a final BOM

- Quotes: Zivid MR130, MR60, LR110; T-Mac; AT960-XR; MiR250; OTTO 100; FARO Focus.
- Confirm whether the RTC360 can be bought near 40k now.
- Confirm sensor count rules for the TLS, lidar and T-Mac.
- A real crane head and structures cost.
- Confirm hangar triangle count with the organizer.
