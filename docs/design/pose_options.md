# Pose options: TLS anchoring vs tracker architectures (Small and Medium)

Date: 2026-12-18. Status: draft design research. No submission code, no hardware selection. Vendor figures are claims, not measurements; "est." means my estimate, "calc" means arithmetic from stated inputs. Machine-readable version: `pose_options.csv`.

Sources read: `docs/design/pose_budget/README.md` (PB), `docs/design/external_reports/world_frame_tracking.md` (WFT), `docs/design/external_reports/hardware_catalog.md` (HC), `docs/design/visibility/README.md` (VIS). The task named `external_reports/`, `hardware_catalog.md` and `visibility/` at other paths; they were found under `docs/design/external_reports/` and `docs/design/visibility/`.

Small and Medium are not defined in the repo (PB U01). Working definition from PB: Small is up to about 3 m, ground carriers or arms within about 10 m of anchors. Medium is about 3-15 m and adds the crane head.

## 1. Bar each option must meet

From PB: world anchoring is a first-class term because a rigid offset of a whole patch above about 3 mm removes that patch's coverage, and ICP cannot observe a whole-cloud offset. The anchoring allocation is sigma 0.55 mm (Small) / 0.40 mm (Medium) for total p95 <= 2 mm, and 0.75 / 0.60 mm for total p95 <= 3 mm. So a world-anchor p95 of about 1.5 mm (Small) or 1.2 mm (Medium) is the most that keeps total p95 <= 3 mm. Orientation error is multiplied by lever arm (PB sec. 3): 0.01 deg is 0.35 mm at 2 m stand-off and 5.2 mm at 30 m (WFT).

## 2. Comparison

Sensor count has two interpretations. **A (infrastructure excluded):** only scanners on moving carriers count toward the 20. **B (infrastructure included):** trackers, TLS and active targets also count; passive targets do not. S = number of moving fine scanners; WFT's full-scale example is S = 7 (6 carriers + crane), and Small and Medium will use fewer. The third figure adds 6 robot navigation/safety lidars (WFT).

### Option 1. TLS-anchored registration with passive targets

- **Reference:** static terrestrial laser scan of hangar and object, plus spheres or coded targets on stands and floor. Each fine patch is registered to that cloud.
- **Expected world-anchor accuracy:** est. 1-2.5 mm p95 normal offset. Basis: vendor 3D accuracy about 1.9 mm at 10 m (RTC360 class), 2 mm at 10 m and 3.5 mm at 25 m (Focus class), 4 mm at 10 m (BLK360 class) (HC). Targets and overlap chains may do better; untested.
- **Assumptions:** targets within about 10 m of each scan; geometry-rich overlap between patches; TLS cloud is mm-consistent across stations; patch-to-target fit is sub-mm.
- **Sensor count (S = 7):** A 7; B 8 (9 with two TLS); with 6 lidars 13.
- **Cost:** about $45k-$100k (est.). Used TLS $38k-$42k (HC claim; new is quote-only) plus $5k-$20k for targets, stands and survey time (est.).
- **Scan time:** smallest. Carriers do not wait for a tracker. Adds TLS setups (vendor claim under 2 min per dome) and offline registration compute. Risk is rework when registration fails on featureless skin.
- **Line of sight:** no pose line between carrier and instrument. Needs target visibility from the scanner and TLS view of the surfaces matched. The aircraft shadows the TLS; VIS gives 58% visible to crane+fixed and 81% with ground carriers, and a floor-level TLS should see a similar fraction.
- **Integration risk:** low-moderate. Registration software only, no vendor driver. Algorithmic risk: ICP slides on planes and cylinders (PB sec. 4).
- **Kill criteria:**
  - p95 normal offset above 2.5 mm at 10 m or less on a featureless panel, or above 1.5 mm even with targets.
  - Whole-cloud offset above 2 mm against tracker truth after bundling all TLS stations.
  - More than 10% of patches slide by more than 1 mm with only planar or cylindrical overlap.
  - Crane-head scans need anchors further than about 10 m and miss the Medium budget (1.2 mm).

### Option 2. Two trackers, stop-and-go, 3-SMR frames

- **Reference:** floor/wall drift-nest network bundled from tracker stations. Each platform carries 3 SMRs (0.8 m baseline) measured at every stop.
- **Expected accuracy:** WFT estimate p95 about 1.3 mm at 30 m range and 2 m stand-off; about 2.5 mm at 60 m, which fails. Tracker MPE (15 um + 6 um/m, vendor) excludes air-temperature variation.
- **Assumptions:** lines of 30 m or less; stand-off 2-3 m; warm-up and interim checks; measured temperature gradient (refraction 0.13 mm at 30 m with 0.3 K/m, est.); the platform does not move between SMR measurement and scan.
- **Sensor count (S = 7):** A 7; B 9; with 6 lidars 15.
- **Cost:** $0.2M-$0.35M (WFT est.).
- **Scan time:** largest. Each stop adds SMR measurement and settle, est. 10-30 s per pose against 0.03-1.5 s capture. Trackers relocate to keep lines under 30 m (est. minutes per move). Two trackers serialize platforms.
- **Line of sight:** strict tracker-to-SMR line. The aircraft body blocks lock; carriers under wings are likely hidden from both trackers.
- **Integration risk:** moderate-high. No official ROS driver found for any tracker (WFT). Needs SDK bridge, SMR-frame calibration and a survey network.
- **Kill criteria:**
  - SMR-frame surface error above 1.0 mm p95 at 2-3 m stand-off.
  - Added time above 30 s per pose (screen only; set the real limit from the time model).
  - More than 20% of required poses without line of sight from either tracker at an allowed station.
  - Refraction residual above 0.5 mm on 30 m lines with the measured gradient.

### Option 3. Four trackers, 6DoF, stop-and-scan

- **Reference:** network from photogrammetry plus tracker distances. Each platform has a 6DoF target and a 3-SMR frame, cross-checked at each stop.
- **Expected accuracy:** WFT estimate p95 about 1.2 mm. If the unverified independent 0.03 deg orientation figure holds, about 3.0 mm unless 3-SMR orientation replaces the 6DoF orientation.
- **Assumptions:** 6DoF acceptance cone (AT960 +/-55 deg, vendor); a rule for 6DoF vs 3-SMR disagreement; 6DoF range of 30 m or 60 m depending on source (unresolved).
- **Sensor count (S = 7):** A 7; B 11 (12 with the setup-only photogrammetry camera); with 6 lidars 18.
- **Cost:** $0.5M-$1.0M (WFT est.).
- **Scan time:** moderate. Stop overhead remains, but four trackers serve several platforms at once and relocate less.
- **Line of sight:** strict. Four positions help, but some under-wing poses may be seen by none.
- **Integration risk:** high. 6DoF data stream, photogrammetry, arbitration rule, temperature network.
- **Kill criteria:**
  - 6DoF vs 3-SMR orientation disagreement above 0.02 deg at 10-30 m with no resolving rule.
  - More than 10% of poses unseen by all four trackers, or average lock re-acquisition above 20 s.
  - No score gain over option 2 in the sim at a cost above $1.0M.

### Option 4. Seven trackers, continuous 6DoF

- **Reference:** one tracker per moving sensor, 1 kHz hardware-timestamped 6DoF (vendor claim), scanners hardware-triggered.
- **Expected accuracy:** WFT estimate p95 about 1.3 mm; about 2.9 mm if 0.03 deg. Dynamic accuracy is not independently verified.
- **Assumptions:** each robot keeps line of sight to its own tracker; time skew 0.5 ms or less (0.1 mm at 0.2 m/s, calc); rigid scanner-target mount.
- **Sensor count (S = 7):** A 7; B 14; with 6 lidars 20 (no margin).
- **Cost:** $1.0M-$2.0M (WFT est.).
- **Scan time:** smallest of the tracker options. Scans while moving; scans taken without lock are flagged and repeated.
- **Line of sight:** strict for every platform at once; most exposed to aircraft occlusion.
- **Integration risk:** highest. 1 kHz EtherCAT stream, hardware triggering, possible interference between tracker search cameras (unverified).
- **Kill criteria:**
  - Dynamic 6DoF error above 1 mm p95 at 0.2 m/s against a stopped reference.
  - Lock loss above 10% of scan time.
  - Counting interpretation B applies and no sensor margin remains.
  - Time saving under 20% versus option 3 in the time model.

## 3. Recommendation

The score uses a 3 mm coverage test, so the baseline should keep world anchoring under about 1.5 mm p95 (Small) and 1.2 mm (Medium) at the lowest cost and scan time. WFT and PB agree that only trackers are credible at 2 mm. Nothing measured yet shows whether TLS meets the 3 mm column.

**Small: option 1 (TLS + passive targets), gated by the experiment in section 4.**
- Reason: anchors can stay within about 10 m (PB sec. 3), cost is roughly a tenth of option 2, and it adds no tracker sensors under interpretation A.
- Fallback if it hits a kill criterion: option 2, with the TLS cloud kept as a secondary check. Where the object blocks tracker lines, track visible carriers and anchor the rest with TLS-measured spheres.

**Medium: option 2 (2-tracker stop-and-go, 3-SMR frames), with the TLS as dense reference.**
- Reason: kinematics cannot give crane-head pose to 0.5 mm (PB sec. 4), so the head must be measured, and two trackers are the cheapest way. 3-SMR frames give independently checkable orientation, which matters because the 0.01 vs 0.03 deg claims conflict.
- Fallback if it hits a kill criterion (throughput or line of sight): option 3, reusing the SMR frames and network. Go to option 4 only if the time model shows scan time is the binding constraint and stop overhead is the cause.

**Baseline overall:** TLS + passive targets for Small; 2-tracker stop-and-go for Medium; one TLS shared by both. Both keep an upgrade path by adding trackers. No hardware model is chosen here.

## 4. Experiment: TLS anchoring vs stop-and-go trackers

**The measurement that matters most:** the p95 rigid normal-direction offset, in mm, of a fine-scanner patch of a featureless flat panel registered to the world by TLS + targets only, compared with the same patch posed by a tracker-measured SMR frame as truth, at 5, 10, 20 and 30 m from the nearest anchor. This is the world-anchor term in PB sec. 2.

**Setup (about 2 days on site, est.)**
- Rent or borrow one laser tracker with 6 SMRs (and a 6DoF target if available), one TLS, and one fine structured-light sensor of the class the design would use. Rental cost is unknown; est. $1k-$4k per day per instrument plus operator, unverified.
- Artifacts: a matte featureless flat panel (about 1 x 1 m), a curved panel, 4-6 spheres on stands, 8-12 floor and wall targets, and a 3-SMR frame (0.8 m baseline) rigidly fixed to the fine scanner.
- Truth: tracker-measured SMR-frame pose and sphere centres (vendor MPE claim, under 0.2 mm at 30 m). Warm up and run the interim test first.

**Runs**
1. Tracker survey of spheres, targets and panels. TLS scans from 2-3 stations, bundled. Record the offset of TLS-measured sphere centres against tracker truth.
2. Fine-scanner patches of the panel at 1.5-3 m stand-off, panel placed 5, 10, 20 and 30 m from the nearest target or TLS station. At least 10 patches per distance.
3. Register each patch to the TLS cloud using targets plus ICP, with no tracker data. Compute normal offset against the tracker-posed patch. Repeat with nearby targets partly blocked.
4. Tracker side: derived SMR-frame orientation vs a fixed artifact at 10, 20 and 30 m; time per stop (settle + SMR read + scan); lock loss behind a 3 x 2 m occluding board.
5. Log air temperature at floor, 2 m, 10 m and 20 m heights during the runs.

**Decision rule (proposed)**
- TLS for Small if p95 offset is 1.5 mm or less at 10 m or less and no run exceeds 2.5 mm.
- TLS for Medium crane-range scans only if p95 is 1.2 mm or less at crane stand-off; otherwise trackers.
- Trackers if TLS p95 exceeds 2 mm anywhere in the working range, provided tracker stops cost 30 s or less and SMR-frame surface error is 1 mm or less.
- If both fail: option 3 for Medium and a re-scoped Small.

## 5. Unknowns

- Small and Medium definitions; whether trackers, TLS or active targets count toward the 20 (WFT and HC both flag this).
- AT960 6DoF range (30 m vs 60 m) and independent long-range orientation (0.01 vs 0.03 deg claims).
- New TLS price, tracker rental rates, per-stop time, real hangar floor flatness and temperature gradient.
- Whether TLS points may enter the final cloud (HC lists this as an organizer question).
