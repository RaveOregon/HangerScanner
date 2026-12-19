# Pose and error budget for Small and Medium

Date: 2026-12-18. Status: design research only. No submission code. Numbers are in `pose_budget.csv` (IDs in brackets). "Calc" means arithmetic from stated inputs. "Estimate" or "unverified" means not tested here. Vendor figures were written from recall of datasheet classes and were not re-fetched in this session; verify before citing in the write-up.

Assumption: the repo does not define Small and Medium (U01). Working definition: Small is an object up to about 3 m, scanned by ground carriers or arms within about 10 m of anchors. Medium is about 3-15 m and adds the crane head. The 30-60 m lever arms below are hangar-scale distances from an anchor (80 x 72 m floor) to a moving sensor.

## 1. What the 3 mm score actually measures

Coverage counts a surface point as covered if a cloud point lies within 3 mm of it. The scorer uses the truth object pose in the world frame, so:

- A rigid offset of a whole scan patch (per-scan pose, crane, anchoring) removes that patch's coverage once the offset exceeds about 3 mm. Random range noise is more forgiving, because dense points leave some near the surface.
- Only the normal component of error matters on smooth surfaces. Tangential error matters at edges and curvature.
- If error were pure Gaussian noise, 80% coverage needs sigma <= 2.34 mm; sigma 1.5 mm gives 95%; sigma 3 mm gives 68% [C01-C06].
- A relative-only registration can be perfect and still score zero if the whole cloud sits 4 mm from the world. World anchoring is therefore a first-class term.

## 2. Error budget allocation

Target p95 |e| <= 2 mm means normal-direction sigma of about 1.0 mm (p95 = 1.96 sigma), combined by root-sum-square. Values are 1-sigma, in mm [B01-B12].

| Term | Small p95<=2 | Medium p95<=2 | Small p95<=3 | Medium p95<=3 |
|---|---|---|---|---|
| Sensor noise | 0.55 | 0.50 | 0.85 | 0.80 |
| Point spacing / discretization | 0.30 | 0.30 | 0.40 | 0.40 |
| Per-scan pose (after ICP) | 0.50 | 0.45 | 0.80 | 0.70 |
| Carrier motion (Medium: crane sway, flex, latency) | 0.30 | 0.50 | 0.45 | 0.80 |
| World anchoring | 0.55 | 0.40 | 0.75 | 0.60 |
| RSS total sigma | 1.02 | 0.98 | 1.51 | 1.51 |
| p95 | 2.0 | 1.9 | 2.96 | 2.97 |

Notes:
- Spacing is mostly a coverage constraint: a hexagonal grid with pitch d leaves at most d/sqrt(3) to the nearest point, so d <= about 4 mm keeps gaps near 2.3 mm. The table row is only the residual error.
- RSS assumes independent, zero-mean terms. Biases (anchor offset, range bias) add linearly and eat the budget faster.
- The Medium crane term of 0.5 mm is the least likely to hold (section 4). It is an allocation to test, not a prediction.
- Fine sensors must work at short range. At 1-2 m, structured-light or fine laser classes are the only classes that plausibly reach the noise rows. Long-range scanners (for example the RTC360 class at roughly 2-3 mm at 10-20 m, vendor figures, unverified) cannot spend 0.5 mm on noise.

## 3. Rotation error over 30-60 m

Position error = lever arm x angle error [R01-R09].

| Allowed error | 5 m | 10 m | 30 m | 45 m | 60 m |
|---|---|---|---|---|---|
| 1 mm, µrad | 200 | 100 | 33 | 22 | 17 |
| 1 mm, arcsec | 41 | 21 | 6.9 | 4.6 | 3.4 |
| 1 mm, degrees | 0.0115 | 0.0057 | 0.0019 | 0.0013 | 0.00095 |

For 0.5 mm halve the angles; for 2 mm double them. A 0.1-1 degree MEMS heading error is 17-170 mm at 10 m, so odometry and IMU cannot hold the budget alone. A 30-60 m anchor lever arm needs 3-7 arcsec orientation, which is metrology-grade, not tag-grade. The same arithmetic applies at the sensor: a 1 mm error at 2 m range needs head twist below 0.029 degrees.

Consequence: do not let a distant anchor set orientation. Anchors must be within about 10 m of the scan, or orientation must come from a rigid local reference (for example a tracked head with a baseline on the head itself).

## 4. Limits of each pose source

Tags and surveyed targets [T01-T06]. Using f = 2856 px (4000 px wide, 70 degree HFOV) and an assumed corner noise of 0.2 px (U04, unverified):

| Distance | Lateral error | Depth, one 0.5 m tag | Depth, tags spread over 4 m |
|---|---|---|---|
| 5 m | 0.35 mm | 3.5 mm | 0.44 mm |
| 10 m | 0.7 mm | 14 mm | 1.8 mm |
| 20 m | 1.4 mm | 56 mm | 7 mm |
| 30 m | 2.1 mm | 126 mm | 16 mm |

Depth grows with D squared and shrinks with the tag spread. A single tag cannot give 1 mm beyond about 3 m. Wide tag spread helps, but beyond about 10 m even a good spread misses 2 mm. Also: tags need about 20 px per side for useful pose (rule of thumb, unverified), views under about 60 degrees incidence, and a surveyed position. A total-station-class survey gives about 1.1 mm at 50 m (1 mm + 1.5 ppm), plus 0.3-1 mm for target centering. The survey tolerance in the simulation is our own declared choice (U02).

Floor plane [F01-F04]. The floor fixes z, roll and pitch of a ground carrier. It does not fix x, y or yaw. A 3 mm dip over 3 m is 1 mrad, 5 mm at a 5 m lever. A 1% drainage slope would be 10 mrad and must be mapped. The hangar STL floor may be an ideal plane; real floors are not (U-list). The floor helps the Small layout and does nothing for the crane.

Crane [K01-K04]. A hanging head swings with a 6-9 s period for 10-20 m of cable (about 50 µrad per mm at 20 m). Bridge deflection limits of span/800 to span/1000 allow 60-75 mm at 60 m, and it varies with trolley position. Steel moves 0.72 mm per kelvin over 60 m. Encoder kinematics therefore cannot give the head pose to 0.5 mm. The crane needs measurement of head pose (tracking), stop-and-settle scanning, or a stiff carrier.

ICP, relative versus world [I01-I05]:
- ICP and a pose graph make overlapping scans consistent with each other, plausibly 0.2-0.7 mm on geometry-rich overlap (estimate).
- Any rigid transform of the whole merged cloud is unobservable. ICP cannot correct the world offset. Only an anchor that measures the world can.
- Planes, cylinders and spheres leave sliding and rotation unconstrained (Gelfand 2003), and large fuselage skins are exactly that.
- Different sensors or incidence angles can have different range bias; ICP then averages to a compromise surface, which can hide a 0.2-1 mm bias in coverage rather than expose it.
- Drift over a chain of scans needs loop closures through anchors.
- ICP against the hangar STL (the map, allowed) can give a world anchor from walls and floor. Plane-dominated geometry constrains only the normals, and fidelity of the 34k-triangle mesh is unknown. Test it.
- Never register to the object STL (R7).

## 5. Three anchor options compared

| Aspect | A: surveyed targets + kinematics/floor/ICP | B: fixed sensors track each moving sensor | C: external tracker class |
|---|---|---|---|
| What anchors the world | Targets seen by on-board cameras; floor for ground carriers; encoders for crane; ICP between scans | Fixed cameras/lidars (our stack) see markers on each moving sensor head | Metrology tracker or total station measures reflectors on heads |
| Small p95 <= 2 mm | Plausible with a dense ring of targets within about 10 m. Test required. | Plausible | Plausible with margin |
| Medium p95 <= 2 mm | Not credible for crane scans far from targets or without head measurement | Plausible only if trackers are within about 15 m of the head or use wide baselines | Only option with margin at crane scale |
| Main failure | Depth error and orientation at range; crane flex and sway | Tracking geometry and marker size; occlusion by object and robots | Single-target tracking, line of sight, cost, 6DoF target |
| Sensor slots | Targets are not sensors (F10) but must be shown and priced | Trackers count against the 20 | Likely count against the 20 (U03) |
| Cost | Lowest | Moderate | Highest (unknown) |

Real tracker classes, listed as options and not a selection [V01-V05]: laser trackers (AT960 class, about 15 µm + 6 µm/m, position only unless 6DoF target), robotic total stations (about 1 mm + 1.5 ppm), IR optical motion capture (sub-mm in a calibrated volume, not shown at hangar scale), photogrammetric target systems (static, not tracking). UWB and GNSS are cm-class and excluded. One laser tracker follows one target, so several moving heads need several trackers or sequential scanning.

## 6. What can and cannot reach p95 <= 2 mm

- Relative consistency within overlapped, feature-rich scans: can, with fine short-range sensors and ICP. Unverified.
- World-frame, Small, option A: can only if targets are dense and near, and the floor is modelled. Marginal. Option B or C: can.
- World-frame, Medium: cannot with kinematics and tags alone. The crane head needs measurement (B or C) or a rigid stop-and-scan carrier.
- Tags at 20-30 m used for pose: cannot.
- Smooth, featureless surfaces without anchors or fiducials near them: cannot rely on ICP.
- If the design cannot hold 2 mm, the p95 <= 3 mm column still supports the score target, because coverage at sigma 1.5 mm is about 95% in the Gaussian case. Dropping from 2 to 3 mm is a cost trade, not a failure.

## 7. Do more sensors help?

- More fine sensors on the same head share the head's pose error, so they do not reduce it. They help coverage and time. Per-scan noise averages as 1/sqrt(n) only for independent noise.
- More fixed tracking or anchor sensors help geometry (wider baselines, fewer occlusions) and reduce independent errors, up to the systematic floor (survey, calibration, thermal). Every added sensor costs one of 20 slots, money and integration risk.
- Inter-sensor extrinsic calibration on a head is a term of its own and is not in the budget table. Treat as a test item.
- Design decision doc already states more sensors do not solve world-frame pose error. This analysis agrees.

## 8. Tests required before hardware selection

1. Scorer replica: sweep injected common-mode offset (0-5 mm) and noise (0-3 mm) per patch against coverage and RMS on the sample aircraft, to turn section 1 into a measured curve (U05).
2. Tag pose in the real simulated camera model at 5, 10, 20, 30 m, with measured corner noise (U04).
3. ICP degeneracy on a plane, cylinder and a complex part; deliberately shift the whole cloud and confirm ICP cannot recover it.
4. Floor model: roughness and slope applied to the ground carrier, ablate with and without floor constraint.
5. Crane model: sway, bridge deflection, thermal and latency, with and without head tracking; measure settle time cost.
6. Tracker Monte Carlo for option B and C: 6DoF error versus distance, marker size, occlusion.
7. One-term-at-a-time ablation of the five budget terms, at least 10 object poses x several seeds, reporting p95 and coverage.
8. Check that no truth pose reaches stitching (R8) and the object STL stays out of registration (R7).

## 9. Explicit unknowns

U01-U05 in the CSV: Small/Medium definitions; the simulator's pose-noise model; whether trackers count toward the 20-sensor limit; tag corner noise; scorer behavior with dense multi-pass coverage. Also unknown: the real hangar floor flatness, the real crane type and stiffness, tracker pricing, and the vendor figures noted above.

## Sources

S01 Vendor datasheets for fine structured-light and laser line sensors (not yet selected). Not fetched.
S02 Leica RTC360 and FARO Focus datasheets (accuracy at 10-40 m). Not fetched.
S03 Olson, "AprilTag: A robust and flexible visual fiducial system", ICRA 2011; Wang and Olson, "AprilTag 2", IROS 2016.
S04 Kallwies et al., "Determining and improving the localization accuracy of AprilTag detection", ICRA 2020. Not re-read; check corner noise.
S05 Besl and McKay, "A method for registration of 3-D shapes", PAMI 1992; Chen and Medioni 1992.
S06 Rusinkiewicz and Levoy, "Efficient variants of the ICP algorithm", 3DIM 2001; Pomerleau et al., "A review of point cloud registration algorithms for mobile robotics", 2015.
S07 Pinhole camera error propagation (standard); Schweighofer and Pinz 2006 on planar pose ambiguity.
S08 AprilTag documentation on minimum tag size (rule of thumb).
S09 Leica Geosystems MS60 / TS-class total station datasheet. Not fetched.
S10 Gelfand, Rusinkiewicz et al., "Geometrically stable sampling for the ICP algorithm", 3DIM 2003.
S11 Lu and Milios 1997; Kuemmerle et al., "g2o", ICRA 2011.
S12 Hexagon Leica Absolute Tracker AT960 datasheet. Not fetched.
S13 API Radian and similar 6DoF trackers. Not reviewed.
S14 OptiTrack, Vicon and Qualisys product pages. Not fetched.
S15 Hexagon/GSI V-STARS. Not fetched.
E01 Hex grid geometry, d/sqrt(3) (calc).
E02 Pendulum period 2 pi sqrt(L/g) (calc).
E03 Crane design deflection limits span/800-1000 (general code range; target crane unknown).
E04 Normal CDF (calc).
E05 Small-angle arithmetic (calc).
Repo context: `docs/design_decision.md`, `docs/homework/requirements.md` (R7, R8, F10, scoring), `docs/assumptions.md`.
