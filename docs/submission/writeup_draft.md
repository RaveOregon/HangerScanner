
# System Write-up (DRAFT) - Candidate Layout H

Status: DRAFT for the end of the BOM PDF. No hardware is frozen by the owner, so every product below is a **candidate**. Prices and times are estimates unless marked. **No full Boeing 787 mission has run.** Every time and coverage number here comes from arithmetic or from small partial runs, and none is a measured 787 result.

Labels: [V] vendor page or datasheet, [HC] catalog price not re-checked, [Q] quote only, [E] our estimate. **In progress** = being built now, not in the code yet. **Planned** = design only, no code.

## 1. Architecture

**Hardware roles (candidate layout H, 13 perception sensors, 14 if the tracker target counts; the limit is 20).**

| Role | Candidate | Qty | Job |
|---|---|---|---|
| Search / anchor | Leica RTC360 laser scanner (TLS) | 1 | Finds the aircraft. Gives the fixed anchor points for the ground robots. |
| Safety | Hesai XT32 lidar | 1 | Watches for obstacles near the crane head. |
| World pose | Leica AT960 laser tracker + T-Mac 6DoF target | 1 + 1 | Tells us where the crane head is in the hangar frame. |
| Crane fine scan | Photoneo MotionCam-3D Color M+ (provisional, pending spec check) | 4 | Detailed scan of tops and sides, on one rigid head. |
| Ground fine scan | Photoneo MotionCam-3D Color M+ (provisional, pending spec check) | 6 | Detailed scan of low areas and undersides, on 5 robots (one carries 2). |
| Ground carrier | AgileX Ranger Mini 3.0 | 5 | Drives the ground sensors. |
| Crane head | Frame, hoist link, anti-sway, cables | 1 | Carries the 4 fine sensors, the lidar and the target. Cost is [E]. |

Products are class examples. The sensor config marks every product as not selected.

**Software stack.** Python 3.12. A simulator replays the sensors with their range, field of view and noise. A planner picks views. A stitcher places each scan using its pose estimate, thins the points and writes the PLY. A FastAPI web service takes an STL upload and returns a PLY. A browser viewer shows the units, paths, sensor fields of view and collisions. Real product models are shown where a robot description exists.

**Truth boundary.** The object STL is used by the **simulator only**, to make the sensor readings. The autonomy code (search, planner, pose, registration) must never read it. It sees only what the simulated sensors return. A test (`tests/test_boundaries.py`) checks the main autonomy modules for STL imports. It does not yet cover every module (see section 6). A separate truth-side checker may use the STL to score coverage and log collisions. If a reference check removes or changes a view, we label the result "filtered using ground truth".

## 2. Scan strategy

1. **Search.** The TLS scans the hangar first. A sensed occupancy grid marks where the object is. The planner uses this sensed grid, not the STL.
2. **Coverage planner.** It builds candidate views over the sensed surface and picks views that add new area. Each view is checked for reach before it is kept.
3. **Crane and ground split.** The crane sees tops and sides from above. The ground robots go in low (sensor about 0.4 m high in the planner; 0.36 m with deck and camera [E]) for undersides and low areas. Crane and ground views overlap, so the merge can tie them together.
4. **Continuous capture.** MotionCam sensors capture while moving, so the crane need not stop. This is simulated. The crane speed is capped at **0.5 m/s** in the config. Continuous capture on the crane needs the tracker target to give a timed 6DoF pose (section 3). Arithmetic estimate for H on the 787: **37-47 min continuous** (dark to 750 lux). With stop-and-go and the tracker overhead the same model gives about 170 min. These are estimates from our time models, not measurements, and no 787 run backs them.
5. **Safety checks.** Before a route is used, a check tests head clearance (0.3 m goal), swept paths, the crane cable column above the head, the ground-robot body outline and leg margins. Views whose route fails are dropped or re-aimed. Every collision is logged with time, unit, part, other body, clearance and position. "Planned contact" means ground-robot wheels on the floor only; everything else is unplanned.

**Planned contact.** By plan, only the ground-robot wheels touch the floor. Nothing touches the object. The crane head, its cable, the sensors, the tracker, the TLS and their stands stay clear of the object and of each other. Any other contact is a collision and is logged.

Not yet modeled: robot arms, tracker and TLS stands, ground robot vs ground robot, crane vs ground robot. A battery model exists (`prototype/battery.py`) but is not validated.

## 3. Pose estimation

**Status.** The simulator injects pose error from the models below (planned pose plus random noise). Real tracker and TLS-target pose measurement is **planned**. No tracker driver, target detection or robot odometry is in the code.

- **Crane head: laser tracker with hardware time sync (planned).** The AT960 follows a T-Mac 6DoF target on the head. The vendor states up to 1000 Hz with timestamps [V]; this is not implemented here. The camera trigger and the tracker clock would share one hardware time source. The 0.4 ms skew limit comes from our design note (`docs/design/tracker_in_motion.md`), not from code. At 0.5 m/s, 0.4 ms is 0.2 mm of position error, and 1 us is 0.0005 mm. The config has sync classes (hardware 1 us, software 1 ms, NTP 10 ms). Design rule, not enforced in code: with software sync the crane would drop to 0.2 m/s, and with NTP continuous capture is not allowed.
- **Ground robots: TLS targets (planned).** The model assumes surveyed targets seen by the TLS, about 10 m from an anchor. No target detection or survey code exists. The robot's own wheel pose is about +/-60 mm and +/-4 degrees. We plan to use it only as a starting guess. Odometry is not used today.
- **Error budget (estimates, used by the simulator's noise model).** Tracker position error 0.35 mm + 0.01 mm per metre. At 20 m this is 0.55 mm. The target angle error is 0.01 degrees, which adds 0.44 mm at 2.5 m stand-off. Combined about **0.70 mm static**. Our design documents use a 1.05 mm pose budget; the config key `budget_total_sigma` is 1.32 mm. If moving error is 1.5 times the static error [E], the total is about 1.05 mm: no margin. At 2 times, about 1.4 mm: over budget. Moving accuracy of the T-Mac is not published in what we found, so it needs a bench test before we rely on it. The TLS-target route for the ground has slope 0.04 mm per metre.
- **Open risks.** The tracker needs line of sight. Under a wing or behind the tail it can lose the target, and that swept segment must be rescanned (not modeled). One tracker follows one target, so ground robots stay on TLS targets (a design choice, not enforced in code). The AT960 6DoF range is 30 m on one page and 60 m on another; the XR model may be needed for the 80 x 72 m hangar, or a second station.

## 4. Registration and merge

**Status.** `prototype/estimation/registration.py` is built and tested on synthetic scenes. It is **not yet wired into the run**: the hook in `integration.py` is a pending patch. Today the stitcher still places each scan with its pose estimate alone, crops the floor, thins the cloud and writes one PLY. No 787 result here depends on registration.

1. **Pose prior.** Each capture carries a pose estimate and its sigma (translation in metres, rotation in radians). In the simulation this is the planned pose plus random noise sized to the tracker or TLS error model (section 3). Real tracker and TLS-target measurement is **planned**.
2. **Point-to-plane ICP (built, not wired in).** Blocks are registered one after another. Each block starts at its prior pose and is matched against the merged cloud of earlier blocks and the known floor plane. Matches use nearest neighbours within 3 cm and a normal-angle gate (cos > 0.8). The solve carries a Gaussian prior of 1/sigma^2 per axis on the pose, so directions the geometry cannot see (a flat patch slides) stay at the prior.
3. **3-sigma gate.** A refinement is rejected, and the prior pose kept, if it moves any axis by more than 3 sigma, if overlap with the merged cloud is under 15 percent, or if there are fewer than 50 matches.
4. **Joint pose graph (built, not wired in).** After the sequential pass, one Gauss-Newton solve covers all overlapping block pairs (point-to-plane residuals) plus one prior edge per block, set to the original estimate and its sigma. Floor residuals are included. It relinearises 3 times. Any block that ends past the gate is reverted to its sequential pose, or to the prior. The module reads no true poses and no mesh. The floor plane is passed in by the caller (hangar survey or a sensed fit).
5. **Libraries.** numpy and scipy only. Open3D is not installed in the project environment. Known limit: no robust kernel, so heavy outliers in real scans would need one.
6. **Synthetic test results (not 787 results).** Scene: floor, box, sphere and wall. 12 blocks per run, 3 seeds, 0.5 mm sensor noise, prior pose noise 3.0 mm and 0.2 degrees per axis. Mean point RMS against truth, scored in the test only: 10.7 mm before, 8.3 mm after the sequential ICP, 4.8 mm after the graph. The sequential pass alone is not reliably better. In seed 3 (no floor plane) it went from 10.5 to 10.7 mm, and in seed 1 the translation RMS rose from 5.0 to 6.3 mm. The graph pass brought every seed down (to 5.5, 4.5 and 4.3 mm). Between 2 and 8 of 12 blocks per run kept their prior. These do not show real-scan accuracy. Report: `prototype/experiments/results/registration_report.json`.
7. **Floor crop.** A floor plane is fitted **from sensed points only**, using live TLS returns that match the empty-hangar survey. Points on and below the floor are removed. The crop is applied only when the TLS floor fit succeeds.
8. **Voxel downsample.** The cloud is thinned on a voxel grid (default 1 mm) so the file is a size a judge can open. The runner thins per batch. A global streaming downsampler (`streaming.py`) exists as a separate tool and the runner does not use it yet. A raw 3 mm cloud on the 787 is estimated at about 700 M points [E], which cannot be held whole.
9. **Output.** One `cloud.ply` per run.

The stitcher is not allowed to read true poses. The test `test_stitching_ignores_actual_pose` in `tests/test_boundaries.py` covers this. Floor crop is built but not yet confirmed on a full 787 cloud. Registration has not been run on the 787.

## 5. Notes-column justifications (candidate products)

**Leica RTC360 (TLS), $38k-$87k.** It is the only candidate with a published accuracy of 1.9 mm at 10 m and 5.3 mm at 40 m [V]. It both finds the aircraft and anchors the ground robots, so one unit does two jobs. If the anchor needs less accuracy, a Leica BLK360 G2 or FARO Focus could cost less. We have not tested that.

**Leica AT960 + T-Mac (tracker), $36.9k-$114.9k.** Only a laser tracker is expected to give the crane pose accuracy (about 1 mm) at 20 m. It also lets the crane scan while moving, which the model says cuts time from about 170 min to 37-47 min (estimate). It is the largest price spread: the T-Mac price is [Q] and our range is [E]. A TLS-target-only crane pose is cheaper but fails the budget at 30-60 m (1.5-2.8 mm, estimate).

**Photoneo MotionCam-3D Color M+ (crane 4, ground 6), $17.6k-$19.4k each; provisional, pending spec check.** It captures a whole scene in one shot while moving, so the crane does not stop to settle. It is the only fine sensor in our set with a public price [V], and one model for both roles. Range is 0.63-1.574 m. Overlap of 3 or more projectors on the crane head is unverified (Photoneo shows 2); we plan a Red/Blue mix or sequential triggers. A Zivid 2+ MR130 may have lower noise but has no public price and needs the head to stop.

**Ground use of the same M+.** Six units give the low and underside views. A faster sensor does not help a view the robot cannot reach, so this price is worth it only if the reach checks keep enough views. We have not shown that on the 787.

## 6. Assumptions and exclusions

**Assumptions**
- The layout H count (13 sensors, 5 robots, 1 crane head) comes from our option study. Its cost and time figures are arithmetic only.
- Moving tracker error, crane vibration (0.02 degrees), the 3 m lever arm and the 1.5x factor are [E].
- Ground clearance under the aircraft is assumed to be about 0.3 m. The 0.36 m deck-plus-sensor height conflicts. The mast design or a measurement must settle it.
- Crane head and sensors weigh about 15-30 kg [E]. The crane rating is unknown.
- Prices in USD, no discounts. Low uses used or lowest resale. High uses dealer prices. A sum of Lows is not a quote.
- Structure prices are all [E]. The crane head allowance of $38k is [E], copied from the sample BOM.
- The organizer has not said how a tracker target counts toward the 20-sensor limit.
- The Boeing 787 file is approximate sample geometry. The autonomy code must never read it at test time.

**Hangar triangle count mismatch.** The Environment page says the hangar mesh has **35,794** triangles. The file `Hangar_model.stl` has **34,156** when we read the binary header (1,638 fewer). We use the file as the source of truth. We have not asked the organizer.

**Exclusions (not in the BOM totals)**
- Compute, unless the "with compute" line is used.
- Labor, installation, target survey, calibration, commissioning, software, training.
- Site survey, safety certification, insurance, shipping, tax, spares.
- A second tracker station (about $17k-$75k).
- Battery and charging model: the model exists but is not validated, and no battery hardware is in the BOM totals.

**Results we do not have.** No full 787 run. No measured coverage, time or crane-vs-ground overlap error for layout H. The older incomplete Small run scored 0.28% at 3 mm and 0.52% at 100 mm, and is not a valid baseline. The 37-47 min figure holds only with hardware sync and a working moving tracker.

**Estimated totals (candidate, from the BOM draft).** H without compute: $350k-$583k. With compute: $360k-$609k. Many lines are [E].

**AI tools used.** Research: Claude and ChatGPT deep-research reports (hardware catalog, continuous vs stop-and-go scanning, world-frame registration), saved in docs/design/external_reports/. Build: a mix of three models, Amazon Ergo, Claude Opus and Astra. Ergo drove the Kiro Crew build at first. The owner switched to Claude Opus to drive Kiro Crew (main conductor chat and parallel worker agents), because Ergo underperformed on this work despite strong benchmarks and low cost. Side tools: Claude Code and Codex, running Opus and Astra, for code fixes and reviews. The owner (Steve Burns) set the goals, reviewed the work and made the design decisions. AI output was accepted only after tests or review.
