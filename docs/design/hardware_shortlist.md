# Hardware shortlist: crane-plus-ground, Small and Medium

Date: 2026-12-18. Status: shortlist only. **No product is selected.** No code was edited.

Inputs: `design_decision.md`, `design/canonical_layouts.md`, `design/pose_options.md`, `design/sensor_error/sensors.csv`, and `design/external_reports/hardware_catalog.md` (HC), `world_frame_tracking.md` (WFT), `continuous_scanning.md`. There is no separate sensor-parameter catalog file besides `sensor_error/sensors.csv` (SE) and HC section 1, so those are the "catalog".

Legend: **[V]** verified in this pass from a page I fetched or searched. **[HC]** inherited from `hardware_catalog.md`, not re-checked. **[SE]** from `sensor_error/sensors.csv` (datasheet chart reads, +/-15%). **[Q]** quote-only, no public price. **[E]** my estimate, no source. "Count" is sensors toward the 20-sensor rule.

## 1. Facts re-checked that change decisions

| # | Fact | Effect |
|---|---|---|
| 1 | Leica AT960 6DoF range is by model, as a **diameter**: SR 10 m, MR 20 m, LR 40 m, XR 60 m. Hexagon pages say the T-Mac is tracked up to **30 m** from the tracker. [V] ([dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960), [Hexagon automation](https://hexagon.com/industries/general-manufacturing/laser-tracker-automation)) | Closes the open "30 vs 60 m" question: **30 m radius**. One station cannot cover the 80 x 72 m hangar (108 m diagonal). A crane-head track needs the tracker near the crane's working zone, or two stations. |
| 2 | **Leica RTC360 price is disputed.** HC used $38.3k-$41.6k (Machinio, could not re-open). Dealers now show: FLT Geosystems demo **$75,000** (list $87,291.65); Datum Tech used "starting at $73,000". [V, snippets] ([FLT](http://www.fltgeosystems.com/used-surveying-equipment/3d-laser-scanners/demo-leica-rtc360-laser-scanner-kit-demo-rtc360/), [Datum](https://datumtechsolutions.com/products/used-leica-rtc360-3d-laser-scanner)) | The TLS line may cost about $35k more than `canonical_layouts.md` assumes. All BOMs below show both. |
| 3 | AT960 list $74,900 at dotsurveying. The page does not say which model (SR/MR/LR/XR) the price is. [V] | The XR price needed for 60 m 6DoF is unknown. |
| 4 | MiR250 positioning "moving to position" is **+/-60 mm x, +/-85 mm y, +/-4 deg**. Docking to a marker is +/-3 mm. Traversable gap 20 mm. [V] ([MiR](https://mobile-industrial-robots.com/products/robots/mir250/specifications)) | No AMR gives mm pose. Pose for ground heads must come from the scan registration or a tracker, not the AMR. |
| 5 | Ranger Mini 3.0: ground clearance 105 mm, 720x500x345 mm, 100 kg, 48 V 24 Ah, 7-8 h claimed, 1.5 h charge. RobotLAB price page shows **$10,800 and $11,900** on the same page. [V] ([RobotLAB](https://www.robotlab.com/store/ranger-mini-for-research/)) | Price is $10.8k-$11.9k at RobotLAB; HC's $17.5k is another reseller. |
| 6 | Photoneo MotionCam-3D Color M scanning range **497-939 mm**; Color S is 366-558 mm (not S+). [V] ([graftek M Blue](https://graftek.com/product/motioncam-3d-color-m-blue/)) | M works only at 0.5-0.94 m. Do not confuse S with S+. |
| 7 | Photoneo `phoxi_camera` ROS package is BSD licensed. [V] ([package.xml](https://github.com/photoneo/phoxi_camera/blob/master/package.xml)) AgileX `ranger_ros2` LICENSE reads "All rights reserved". [V, snippet] ([LICENSE](https://github.com/agilexrobotics/ranger_ros2/blob/master/LICENSE)) | Driver code is usable for Photoneo. AgileX code and URDF cannot be copied into the submission without checking the license. |
| 8 | Zivid publishes CAD (with FOV) at [zivid.com/downloads](https://www.zivid.com/downloads); the page did not load text, so **no license found**. Zivid 3 CAD datum is in its docs. [V] | Treat Zivid CAD as "available, license unknown". |

Not re-verified, taken from HC: all other prices, FOV, ranges, weights.

## 2. Crane fine sensor (2-3 choices)

All are structured light, one per head. Count = 1 each.

| Item | A. Photoneo MotionCam-3D Color S+ | B. Zivid 2+ MR130 (ZVD2P-MR130) | C. Zivid 3 XL250 |
|---|---|---|---|
| Price new | $15,540 (Red) - $16,050 (Blue), graftek [HC] ([link](https://graftek.com/product/motioncam-3d-color-splus/)) | [Q]. No public price. [E] $9k-$15k, unsourced | [Q]. [E] $15k-$25k, unsourced |
| Price used | none found | none found | none found |
| FOV | 46.4 x 34.2 deg (calc) [HC] | 33.9 x 28.4 deg; 790 x 650 mm at 1.3 m [SE] | 39 x 39 deg [HC] |
| Range | 0.63-1.574 m; best 0.9 m [HC] | 0.8-2.7 m; best 1.0-1.6 m [SE] | 1.5-4.5 m; focus 2.5 m [HC] |
| Resolution | 1680x1200 static (2.0 MP); 0.52 mm spacing at 0.9 m | 2448x2048 (5.0 MP); 0.25 mm at 1.0 m, 0.50 mm at 2.0 m | 2816x2816 (8 MP); 0.37 mm at 1.5 m, 0.74 mm at 3.0 m (HC) |
| Realistic noise | 0.15 mm temporal 1 sigma; **calibration accuracy 1 mm 1 sigma** (distributor table) | Dark/750 lux 1 sigma: 0.145/0.24 mm at 1.0 m; 0.265/0.85 mm at 1.5 m; 0.55/1.8 mm at 2.0 m [SE]. Trueness <0.35% typical, 0.60% over full temperature | 0.25 mm at 2.5 m (vendor compare page); ambient-light curve not read |
| Capture | 10 ms acquisition, 20 fps, scans while moving | 15-800 ms acquisition, 25 ms-1.5 s capture; stop-and-shoot | >=25 ms; stop-and-shoot |
| Weight/power | 1.3 kg; PoE or 24 V; power not found | 1.0 kg; 24 V; 15 W idle, 45 W TDP, 100-120 W peak; 10GigE | 2.7 kg; IP65; power not read |
| Mount note | 308 mm wide | 169x124x56 mm | 336x133x70 mm |
| Datasheet | [Photoneo page](https://www.photoneo.com/motioncam-3d-color/) | [MR130 datasheet](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) | [compare page](https://www.zivid.com/en/compare-and-select-3d) |
| URDF/CAD/mesh | No URDF or CAD found. ROS driver `phoxi_camera` BSD [V] (PhoXi family; MotionCam support not checked) | STEP/STL with FOV on zivid.com/downloads, license unknown [V] | CAD with FOV listed [V], license unknown |
| Note | 1 mm calibration accuracy takes a third of the 3 mm budget; needs overlap refinement | Best noise and trueness; settle time of the crane sets throughput | Only if the crane cannot get closer than 1.5 m |

Premium-item justification: B costs more per head than A (once quoted) but has 5 MP, a published ambient-light curve and 0.145 mm noise. A is the only option with a public price and in-motion capture, which removes crane settle time. C is a fallback for standoff above 1.5 m.

## 3. Ground fine sensor (2-3 choices)

Close range under wings and fuselage. Count = 1 each.

| Item | A. Photoneo MotionCam-3D Color M | B. Zivid 2+ MR60 | C. Zivid 2+ LR110 (ZVD2P-LR110) |
|---|---|---|---|
| Price new | Red $16,270, Blue $19,404, graftek [HC] ([link](https://graftek.com/product/motioncam-3d-color-m-blue/)) | [Q]. [E] $8k-$13k, unsourced | [Q]. [E] $9k-$14k, unsourced |
| Used | none found | none found | none found |
| FOV | 49.3 x 33.6 deg; 862 mm at 0.939 m [HC] | 50.8 x 41.9 deg (calc) [HC] | 52.9 x 42.5 deg [SE] |
| Range | **0.497-0.939 m** [V] | 0.35-1.1 m [HC] | 0.7-1.7 m [SE] |
| Resolution | 1680x1200 static, 1120x800 dynamic; 0.37-0.40 mm at 0.65-0.7 m | 2448x2048; 0.28 mm at 0.7 m | 2448x2048; 0.285 mm at 0.7 m, 0.41 mm at 1.0 m |
| Realistic noise | 0.1 mm temporal 1 sigma; calibration accuracy 0.5 mm 1 sigma (distributor table) | 80 um point precision (dark, vendor) [HC] | Dark/750 lux 1 sigma: 0.105/0.16 mm at 0.7 m; 0.205/0.43 mm at 1.0 m; 0.5/1.75 mm at 1.5 m [SE] |
| Capture | 10 ms, 20 fps, in motion | 25 ms-class, stop-and-shoot | 30 ms-1.0 s, stop-and-shoot |
| Weight/power | 1.05 kg [HC]; PoE or 24 V; 428 mm wide body | about 1 kg; 10GigE | about 1 kg; 169x124x56 mm; 10GigE |
| Datasheet | [Photoneo page](https://www.photoneo.com/motioncam-3d-color/) | [M60 datasheet](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20M60%20Datasheet.pdf) (legacy; MR60 is current) | [LR110 datasheet](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20LR110%20Datasheet.pdf) |
| URDF/CAD | as S+ | STEP/STL on zivid.com/downloads, license unknown | same |
| Note | Short band; deck 0.3 m plus camera reaches only surfaces 0.8-1.3 m above the deck | Tightest clearance | Widest view per shot (about 1 x 0.8 m at 1.0 m) |

Premium-item justification: for 4 ground heads, A is the sourced-price choice and scans while the AMR moves. B is needed only if clearance or surface height forces a 0.35 m standoff. C halves the shot count on open floor beside the fuselage but has the worst noise past 1.0 m under light.

## 4. Search / TLS (kept separate from trackers)

One TLS per layout. TLS gives the search cloud and the world anchor. Count = 1 each.

| Item | A. Leica RTC360 | B. FARO Focus Premium Max 400 | C. Leica BLK360 G2 |
|---|---|---|---|
| Price new | List $87,291.65 (FLT, via demo listing) [V]. Aniwaa ~$80k [HC] | [Q]. Web $22k-$44k unverified [HC] | $28,665 list (FLT) [HC] ([link](https://secure.fltgeosystems.com/laser-scanners-3d/leica-blk360-g2-laser-scanner-w-rcs-blk360-g2/)) |
| Price used | $38.3k-$41.6k (Machinio) [HC, not re-checked] **vs** $73k+ (Datum), demo $75k (FLT) [V] | none verified | $7,200 (Greentech) [HC] |
| FOV | 360 x 300 deg | 360 x 300 deg | 360 x 270 deg |
| Range | 0.5-130 m | 0.5-400 m (90% target) | 0.5-45 m |
| Resolution | 3/6/12 mm at 10 m; 2 Mpts/s | step 0.009 deg (0.16 mm at 1 m; 0.11 mm at 0.7 m calc) | 6-50 mm at 10 m; 680k pts/s |
| Realistic noise | 3D accuracy 1.9 mm at 10 m, 2.9 at 20 m, 5.3 at 40 m; range noise 0.4 mm at 10 m. Below 10 m not published [SE] | 2 mm at 10 m, 3.5 mm at 25 m; noise 0.1 mm at 10 m (best case) | 4 mm at 10 m, 7-8 mm at 20 m |
| Capture | full dome under 2 min with HDR | about 28 s flash scans; up to 2 Mpts/s | 7-75 s |
| Weight/power | 5.35 kg; battery | 4.4 kg; IP54 | 0.85 kg; Wi-Fi/USB-C |
| Datasheet | [martojal page citing Leica](https://martojal.com/product/leica-rtc360-3d-laser-scanner/) (HC); Leica PDF not fetched | [FARO datasheet](https://www.geosense.gr/wp-content/uploads/2022/01/Faro-Focus-Premium-Max-Core-Datasheet.pdf) | [FLT page](https://secure.fltgeosystems.com/laser-scanners-3d/leica-blk360-g2-laser-scanner-w-rcs-blk360-g2/) |
| URDF/CAD | none found (static device; a box mesh is enough) | none found | none found |
| Role fit | Best accuracy per unit; may add final points within about 10 m | Cheaper, similar noise, accuracy 2-3.5 mm | Search only; 4 mm at 10 m fails 3 mm unless used under 5 m |

Premium-item justification: RTC360 is the only option with 1.9 mm at 10 m and 5.3 mm at 40 m from a published datasheet. The premium over BLK360 G2 is $10k-$60k depending on which price basis holds. Decision for the user: does the TLS only anchor and search, or must its points enter the 3 mm cloud? If anchor only, B or C may be enough.

## 5. World-pose tracker (kept separate from TLS)

Medium only (Small uses TLS anchoring per `pose_options.md`). A tracker counts as 1 sensor. The active 6DoF target is **unresolved: count 0 or 1** (organizer question).

| Item | A. Leica AT960-XR + T-Mac | B. API Radian Pro + Smart Track Sensor (STS) | C. FARO Vantage S6 Max + 6Probe |
|---|---|---|---|
| Price new | AT960 $74,900 (model unstated) [V]; $140,000 (Exact Metrology) [HC]; T-Mac [Q] | [Q] | [Q] |
| Price used | AT960 MR+LAS $29,900 [HC]; AT960-LR $16,900 [HC]; T-Mac none | none | 2012 non-6DoF $9,500 [HC] (not a fit) |
| Tracking FOV | 360 deg; 6DoF acceptance +/-55 deg [WFT] | 360 deg | 360 deg |
| Range | 6DoF 60 m diameter (XR); T-Mac tracked to 30 m [V]. 3D reflector to 160 m | STS 50 m radius claimed; ambiguous diameter vs radius [HC] | 6DoF only 2.5-15 m [HC] |
| Resolution/accuracy | Position MPE 15 um + 6 um/m; T-Mac rotation 0.01 deg typical vendor figure; independent figure 0.03 deg cited once, unverified [WFT] | STS +/-12.5 um, 0.005 deg [HC] | probing MPE 50 um + 5 um/m [HC] |
| Realistic noise | 0.01 deg is 0.35 mm at 2 m and 5.2 mm at 30 m. 0.03 deg triples it [WFT] | not independently verified | not applicable at hangar range |
| Capture rate | up to 1000 Hz 6DoF, EtherCAT, with Real-Time Feature Pack | 1000 pts/s [WFT] | 1000 pts/s |
| Weight/power | AT960 under 14 kg system [HC]; battery option | Pro 9.0 kg; STS 1.4 kg [HC] | not read |
| Mount need | T-Mac on the crane head, line of sight within 30 m | STS on the crane head | n/a |
| Datasheet | [AT960 datasheet](https://hexagon.com/-/media/project/one-web/master-site/mi/products-mi/leica-absolute-tracker-at960/hexagon-mi-at960-datasheet-a4_en.pdf) | [API Radian](https://apimetrology.com/radian-laser-tracker/), [STS](https://services.apimetrology.com/measurement/smart-track-sensor/) | [6Probe sheet](https://media.faro.com/-/media/Project/FARO/FARO/FARO/Resources/2_TECH-SHEET/TechSheet_Vantage-with-6Probe/TechSheet_Vantage_6Probe_ENG.pdf?rev=9474399463d34e088ed8b38a1820ae28) |
| URDF/CAD | none found; vendor SDK, no official ROS driver (WFT); community `leica_ros` | none found | none found |

Option C is listed because the request asks for 2-3 choices; its 15 m 6DoF limit rules it out for crane-head tracking at hangar scale. It is a weak candidate, not a recommendation.

Premium-item justification: only a tracker meets the pose budget in `pose_budget` (world anchor about 1.2 mm p95 for Medium). Whether the tracker is worth about $75k-$140k+ over TLS-only anchoring depends on the TLS-vs-tracker experiment in `pose_options.md` section 4.

## 6. Ground AMR

Payload, deck height and battery are the checks. A fine head weighs 1-1.3 kg plus mast and compute, so payload is not the limit. Height is.

| Item | A. MiR250 | B. OTTO 100 | C. AgileX Ranger Mini 3.0 |
|---|---|---|---|
| Price new | [Q] | [Q] | $10,800-$11,900 (RobotLAB) [V]; $13,696 Trossen, $17,500 Robots Intl [HC] |
| Price used | none | none | none |
| Payload | 250 kg | 150 kg | 100 kg (AgileX); 120 kg some resellers [V] |
| Size (L x W x H) | 800 x 580 x 300 mm | 740 x 550 x 308 mm | 720 x 500 x 345 mm |
| Ground clearance | 25-28 mm [HC] | not found | 105 mm [V] |
| Speed | 2.0 m/s [V] | 2.0 m/s [HC] | 2.0 m/s |
| Battery | up to 13 h at max payload, 17.5 h empty [V]; 10-90% in 52 min [HC] | 6 h; 18 min for 10-90% [HC] | 48 V 24 Ah (1.15 kWh calc); 7-8 h claimed; 1.5 h charge [V] |
| Drive | differential | differential, 62 mm lift [HC] | 4-wheel steer, crab/spin [V] |
| Positioning | +/-60/+/-85 mm, +/-4 deg; dock +/-3 mm [V] | not found | not found |
| Datasheet | [MiR250 specs](https://mobile-industrial-robots.com/products/robots/mir250/specifications) | [OTTO 100](https://ottomotors.com/100/) | [RobotLAB page](https://www.robotlab.com/store/ranger-mini-for-research/) |
| URDF/CAD | not found | not found | `ranger_ros2` "All rights reserved" [V]; community port [ranger_mini_v2_description](https://github.com/acachathuranga/ranger_mini_v2_description), license not read |
| Safety certification | industrial | industrial | research grade [HC] |

Alternate not shortlisted: Clearpath Husky A300, 100 kg, 372-381 mm tall, $19k-$29.3k [HC]. Too tall for the underside role.

Premium-item justification: MiR250 and OTTO 100 cost more (quote) and carry safety certification, which matters if people share the hangar. Ranger Mini is the only sourced price and the only omnidirectional base. The user has not stated a safety-certification rule.

## 7. Candidate BOMs (sensors plus carriers, USD)

These are candidate arithmetic only, not a selection. Layout counts follow `canonical_layouts.md`. Compute, cabling, mounts, crane head, power and labour are excluded except the crane-head allowance.

Price bases used: **Low** = HC used/distributor lows (RTC360 $38,273, AT960 $16,900). **High** = dealer RTC360 at $75,000, AT960 new $74,900, Ranger Mini $17,500. A **new RTC360** ($87,292) adds $12,292 to High.

### Small: 7 sensors (count 7, under 20)

| Qty | Item | Role | Low | High |
|---|---|---|---|---|
| 1 | Leica RTC360 | TLS | 38,273 | 75,000 |
| 2 | Photoneo MotionCam-3D Color S+ | crane fine | 31,080 | 32,100 |
| 4 | Photoneo MotionCam-3D Color M | ground fine | 65,080 | 77,616 |
| | **Sensor subtotal** | | **134,433** | **184,716** |
| 4 | AgileX Ranger Mini 3.0 | AMR | 43,200 | 70,000 |
| 1 | Crane head allowance [E, sample BOM figure, unverified] | carrier | 38,000 | 38,000 |
| | **Small total** | | **215,633** | **292,716** |

Zivid variant (swap S+ for MR130, M for MR60, [E] prices): 6 heads at [E] $8k-$15k replace $96k-$110k and give $48k-$90k. Total moves to about $167k-$273k (estimate, not quoted).

### Medium: 13 sensors (count 13, or 14 if the T-Mac counts; under 20)

| Qty | Item | Role | Low | High |
|---|---|---|---|---|
| 1 | Leica RTC360 | TLS | 38,273 | 75,000 |
| 1 | Hesai XT32 [HC] | crane safety lidar | 3,500 | 6,250 |
| 1 | Leica AT960 (XR needed for 60 m 6DoF; price unknown) | tracker | 16,900 | 74,900 |
| 1 | Leica T-Mac [Q] [E, unsourced] | 6DoF target | 20,000 | 40,000 |
| 4 | MotionCam-3D Color S+ | crane fine | 62,160 | 64,200 |
| 6 | MotionCam-3D Color M (5 AMRs, one carries 2) | ground fine | 97,620 | 116,424 |
| | **Sensor subtotal incl. T-Mac estimate** | | **238,453** | **376,774** |
| 5 | AgileX Ranger Mini 3.0 | AMR | 54,000 | 87,500 |
| 1 | Crane head allowance [E] | carrier | 38,000 | 38,000 |
| | **Medium total** | | **330,453** | **502,274** |

A second tracker station (pose_options Option 2, hangar coverage) adds $17k-$75k plus a count of 1 (Medium becomes 14-15).

Rough comparison to `design/canonical_layouts.md`: Small $215k-$306k, Medium $310k-$488k. Small here ($216k-$293k) sits inside that range. Medium here ($330k-$502k) is about $14k above the canonical top, mostly from the dealer RTC360 price (about $35k above the old figure) and the T-Mac estimate.

## 8. Key risks

1. **Clearance.** MiR250 deck 300 mm and OTTO 308 mm plus a 56-70 mm camera put the sensor at about 0.36 m. The canonical layout assumes 0.3 m clearance under the aircraft. Ranger Mini is 345 mm, so the same problem. Underside views need a mast, a raised lift (OTTO 62 mm) or lower floor access. Check the real aircraft clearance.
2. **Standoff bands.** MotionCam M works at 0.5-0.94 m only. Zivid MR130 starts at 0.8 m. A head on a 0.3 m deck sees surfaces about 0.8-1.3 m up. Lower surfaces need MR60 or Color M, and higher ones need a mast.
3. **Pose.** AMR positioning is +/-60 mm and +/-4 deg, far above the 1.2-1.5 mm anchor budget. Registration must carry all pose.
4. **Noise under light.** Zivid MR130 noise at 1.5 m rises from 0.265 mm (dark) to 0.85 mm (750 lux). Hangar lighting and glossy skin are unknown.
5. **Scale error.** Zivid trueness 0.35-0.60% is 1.75-3 mm over 0.5 m. Photoneo calibration accuracy is 0.5-1 mm. Both need overlap refinement.
6. **Tracker reach.** 30 m 6DoF radius, +/-55 deg acceptance, line of sight over the crane path. One station may not cover the hangar.
7. **Count rule.** T-Mac, TLS and lidar may or may not count. Small and Medium stay under 20 either way.
8. **Price spread.** The RTC360 range is $38k-$87k. The AT960 range is $17k-$140k.

## 9. Unknowns

- Quotes needed: Zivid MR130, MR60, LR110, XL250; T-Mac; AT960-XR; API Radian + STS; MiR250; OTTO 100; FARO Focus Premium Max.
- Power draw of MotionCam S+/M, and multi-camera triggering and projector cross-talk for any structured-light head.
- URDF/CAD license for Zivid, Photoneo, Leica, MiR, OTTO and AgileX. Plan on generic parameterized meshes in the simulator until licenses are known (consistent with `design_decision.md`).
- Whether Photoneo MotionCam models are supported by the BSD `phoxi_camera` package.
- OTTO 100 ground clearance and positioning accuracy.
- Whether used RTC360 units exist near $40k now.
- Aircraft surface finish, hangar light level, floor flatness, clearance under the aircraft.

## 10. Verification log

Fetched or searched in this pass: Hexagon/dotsurveying AT960 range and price, FLT and Datum RTC360 prices (Datum fetch hit HTTP 429, snippet only), MiR250 spec page, RobotLAB Ranger Mini page, graftek Photoneo M snippet (price block did not load, so the HC prices stand), Photoneo `phoxi_camera` license, AgileX `ranger_ros2` license (snippet), Zivid downloads (page text empty). Everything else is from the listed repo documents.
