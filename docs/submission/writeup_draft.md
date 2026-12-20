
# System Write-up (DRAFT) - Candidate Layout H

**Draft for the BOM PDF.** All products remain candidates. The qualifying 787 submit run is run 9b (continuous mode, 0 unplanned contacts, 0 truth flags, 43.45% at 3 mm, 81.51% at 100 mm, mission 89.1 min measured). The laser scanner points go into the cloud and do most of the 3 mm work; the cameras fill gaps. Runs 8 (16.55% and 20.56%, cameras only) and 6b are earlier runs. See the limits paragraph at the end of section 6. An older saved stop-and-go run used the object mesh to select views and routes; it is diagnostic only and is not the entry.

Labels: [V] vendor page or datasheet, [HC] catalog price not re-checked, [Q] quote only, [E] our estimate. **In progress** = being built now, not in the code yet. **Planned** = design only, no code.

## 1. Architecture

**Hardware roles (candidate layout H with scanner points in the cloud, 15 perception sensors, 16 if the tracker target counts; the limit is 20).**

| Role | Candidate | Qty | Job |
|---|---|---|---|
| Search / anchor | Leica RTC360 laser scanner (TLS) | 1 | Finds the aircraft. Gives the fixed anchor points for the ground robots. Its returns from 3 stations also go into the cloud (run 9b). |
| Ground scanner | Leica RTC360 laser scanner (TLS) | 2 | Two more scanners on ground carriers with a 2.5 m lift column (3 carriers hold an RTC360 in all). They scan 9 extra stations at 1.3 m and 2.5 m height, under and beside the aircraft, and do most of the 3 mm work. |
| Safety | Hesai XT32 lidar | 1 | Proposed obstacle detection near the crane head. H simulated no lidar rays or exclusion zone. |
| World pose | Leica AT960 laser tracker + T-Mac 6DoF target | 1 + 1 | Proposed source of hangar-frame crane poses. H modeled pose noise and tracker stops. |
| Crane fine scan | Photoneo MotionCam-3D Color M+ (provisional, pending spec check) | 4 | Detailed scan of tops and sides, on one rigid head. |
| Ground fine scan | Photoneo MotionCam-3D Color M+ (provisional, pending spec check) | 6 | Detailed scan of low areas and undersides, on 5 robots (one carries 2). |
| Ground carrier | AgileX Ranger Mini 3.0 | 5 | Drives the ground sensors. |
| Crane head | Frame, hoist link, anti-sway, cables | 1 | Carries the 4 fine sensors, the lidar and the target. Cost is [E]. |

Products are class examples. The sensor config marks every product as not selected.

**Software stack.** Python 3.12. A simulator replays the sensors with their range, field of view and noise. A planner picks views. A stitcher places each scan using its pose estimate, thins the points and writes the PLY. A FastAPI web service takes an STL upload and returns a PLY. A browser viewer shows the units, paths, sensor fields of view and collisions. Real product models are shown where a robot description exists.

**Truth boundary.** The simulator may use the object STL to generate returns. Independent collision and scoring checks may inspect a frozen plan and its output. Autonomy must choose views, routes and poses from observations, estimates and the known hangar map. An older saved stop-and-go H run (`prototype/outputs/step5_b787_medium_h/run_log.json`) records `oracle: true`. Mesh checks rejected 480 views for head clearance and one for a route collision. Those decisions changed the plan, so the run does not qualify. The import checks in `tests/test_boundaries.py` cannot establish runtime independence.

## 2. Scan strategy

1. **Search.** The TLS scans the hangar first. Its returns populate an occupancy grid for finding the object. From run 9b on, they also go into the output cloud (3 stations, hangar returns removed against the empty-hangar survey), and 9 more ground stations are chosen from sensed points only. The older saved H run also used mesh information later in planning.
2. **Coverage planner.** Generate candidate views over the sensed surface and rank them by added area and reach. Run 9b (same camera plan as run 8, same plan digest) planned 3,636 views (1,455 for the crane). 531 crane views fell outside the crane reach box and 250 were unroutable over unseen space. 2,853 views were routed and captured, 672 of them by the crane (`docs/design/run9_coverage_fix.md`).
3. **Crane and ground split.** The crane sees tops and sides from above. The ground robots go in low (sensor about 0.4 m high in the planner; 0.36 m with deck and camera [E]) for undersides and low areas. The design calls for overlap to tie the two sets of views together. Their alignment error on run 8 was measured after the run (section 6).
4. **Capture mode.** Run 9b used continuous capture with the simulated tracker pose model (P5). MotionCam supports moving capture. The 0.5 m/s cap assumes timed 6DoF tracking and hardware sync (section 3). Measured in run 9b: **89.1 min** of simulated mission time (5,347 s: path 2,258 s, sweep and probe 2,402 s, 300 s serial overhead, 19 s replan, 368 s for the 9 ground scanner stops with 3 carriers in parallel). Run 8 had 4,986 s by the same sum. This is simulated mission time, not computer wall time (106.2 min on a 4-vCPU, 16 GB VM; run 8: 129.7 min on the 2-vCPU link VM).
5. **Clearance checks.** The design checks head clearance (0.30 m target), travel legs, the cable column and robot bodies, then drops or re-aims infeasible views. Run 9b audited the full planned camera path in `collision_log.json`: 0 unplanned contacts (0 with the object, hangar or another unit) and 10 planned. The minimum head-to-object clearance was 0.478 m (object mesh only, sampled). The 9 ground scanner stops are not in that path and are not checked against other units. The audit does not model the crane arm, the tracker, ground arms or cable sway.

**Planned contact.** Only wheel contact with the floor is intentional. Any other contact, including contact with the aircraft, counts as a collision. The available checks cannot establish that all equipment stayed clear.

Separation remains open.** Run 9b reported a minimum unit envelope gap of 0.48 m (ground1 to ground3 at t = 1,342 s; the rule is 0.2 m). This is a sampled proxy check. Verify simultaneous unit trajectories between samples and cable clearance along every travel leg. Robot arms and tracker and TLS stands remain outside this check. The battery model (`prototype/battery.py`) is unvalidated.

## 3. Pose estimation

**Status.** The simulator injects pose error from the models below (planned pose plus random noise). Real tracker and TLS-target pose measurement is **planned**. No tracker driver, target detection or robot odometry is in the code.

- **Crane head: laser tracker with hardware time sync (planned).** The AT960 follows a T-Mac 6DoF target on the head. The vendor states up to 1000 Hz with timestamps [V]; this is not implemented here. The camera trigger and the tracker clock would share one hardware time source. The 0.4 ms skew limit comes from our design note (`docs/design/tracker_in_motion.md`), not from code. At 0.5 m/s, 0.4 ms is 0.2 mm of position error, and 1 us is 0.0005 mm. The config has sync classes (hardware 1 us, software 1 ms, NTP 10 ms). Design rule, not enforced in code: with software sync the crane would drop to 0.2 m/s, and with NTP continuous capture is not allowed.
- **Ground robots: TLS targets (planned).** The model assumes surveyed targets seen by the TLS, about 10 m from an anchor. No target detection or survey code exists. The robot's own wheel pose is about +/-60 mm and +/-4 degrees. We plan to use it only as a starting guess. Odometry is not used today.
- **Error budget (estimates, used by the simulator's noise model).** Tracker position error 0.35 mm + 0.01 mm per metre. At 20 m this is 0.55 mm. The target angle error is 0.01 degrees, which adds 0.44 mm at 2.5 m stand-off. Combined about **0.70 mm static**. Our design documents use a 1.05 mm pose budget; the config key `budget_total_sigma` is 1.32 mm. If moving error is 1.5 times the static error [E], the total is about 1.05 mm: no margin. At 2 times, about 1.4 mm: over budget. Moving accuracy of the T-Mac is not published in what we found, so it needs a bench test before we rely on it. The TLS-target route for the ground has slope 0.04 mm per metre.
- **Open risks.** The tracker needs line of sight. Under a wing or behind the tail it can lose the target, and that swept segment must be rescanned (not modeled). One tracker follows one target, so ground robots stay on TLS targets (a design choice, not enforced in code). The AT960 6DoF range is 30 m on one page and 60 m on another; the XR model may be needed for the 80 x 72 m hangar, or a second station.

## 4. Registration and merge

**Status.** Registration was **on in run 9b** for the camera scans (18,675 blocks, 4 failed to refine). The scanner blocks are placed with their estimated station pose and are not registered. The stitcher placed scans using estimated poses, cropped the floor, thinned the cloud and wrote one PLY.

1. **Pose prior.** Each capture carries a pose estimate and its sigma (translation in metres, rotation in radians). In the simulation this is the planned pose plus random noise sized to the tracker or TLS error model (section 3). Real tracker and TLS-target measurement is **planned**.
2. **Point-to-plane ICP (tested separately, off in H).** Blocks are registered one after another. Each block starts at its prior pose and is matched against the merged cloud of earlier blocks and the known floor plane. Matches use nearest neighbours within 3 cm and a normal-angle gate (cos > 0.8). The solve carries a Gaussian prior of 1/sigma^2 per axis on the pose, so directions the geometry cannot see (a flat patch slides) stay at the prior.
3. **3-sigma gate.** A refinement is rejected, and the prior pose kept, if it moves any axis by more than 3 sigma, if overlap with the merged cloud is under 15 percent, or if there are fewer than 50 matches.
4. **Joint pose graph (tested separately, off in H).** After the sequential pass, one Gauss-Newton solve covers all overlapping block pairs (point-to-plane residuals) plus one prior edge per block, set to the original estimate and its sigma. Floor residuals are included. It relinearises 3 times. Any block that ends past the gate is reverted to its sequential pose, or to the prior. The solver is designed to use estimated poses and observed geometry. The floor plane is passed in by the caller (hangar survey or a sensed fit).
5. **Libraries.** numpy and scipy only. Open3D is not installed in the project environment. Known limit: no robust kernel, so heavy outliers in real scans would need one.
6. **Synthetic test results (not 787 results).** Scene: floor, box, sphere and wall. 12 blocks per run, 3 seeds, 0.5 mm sensor noise, prior pose noise 3.0 mm and 0.2 degrees per axis. Mean point RMS against truth, scored in the test only: 10.7 mm before, 8.3 mm after the sequential ICP, 4.8 mm after the graph. The sequential pass alone is not reliably better. In seed 3 (no floor plane) it went from 10.5 to 10.7 mm, and in seed 1 the translation RMS rose from 5.0 to 6.3 mm. The graph pass brought every seed down (to 5.5, 4.5 and 4.3 mm). Between 2 and 8 of 12 blocks per run kept their prior. These do not show real-scan accuracy. Report: `prototype/experiments/results/registration_report.json`.
7. **Floor crop.** Fit the floor from sensed TLS returns matched to the empty-hangar survey. Run 9b applied the floor crop in the world frame. The scorer counted 0 floor-contact samples of 200,000, so the inclusive and floor-excluded scores are the same (43.45% and 81.51%). The floor classification is not independently verified.
8. **Voxel downsample.** The cloud is thinned on a voxel grid (default 1 mm) so the file is a size a judge can open. The runner thins per batch. A global streaming downsampler (`streaming.py`) exists as a separate tool and the runner does not use it yet. A raw 3 mm cloud on the 787 is estimated at about 700 M points [E], which cannot be held whole.
9. **Output.** One `cloud.ply` per run.

The stitcher must use estimated poses. `test_stitching_ignores_actual_pose` checks that specific behavior. It cannot rule out mesh access in the planner. The saved H score records the floor crop. Crane-to-ground alignment was measured after run 8, not re-measured on 9b (section 6); the sidecar method is not the repo scorer.

## 5. Notes-column justifications (candidate products)

**Leica RTC360 (TLS), $38k-$87k.** It is the only candidate with a published accuracy of 1.9 mm at 10 m and 5.3 mm at 40 m [V]. It supports search, its returns go into the cloud (run 9b uses 3 of them: the search unit and 2 more on ground carriers, so $115k-$225k for the line), and it could also anchor ground poses once TLS target measurement is implemented. If the anchor needs less accuracy, a Leica BLK360 G2 or FARO Focus could cost less. We have not tested that.

**Leica AT960 + T-Mac (tracker), $36.9k-$114.9k.** Only a laser tracker is expected to give the crane pose accuracy (about 1 mm) at 20 m. It could support moving capture with verified timing and line of sight. Run 9b measured 89.1 min of simulated mission time in continuous mode (section 2; run 8 was 83.1 min without the ground scanner stops). It is the largest price spread: the T-Mac price is [Q] and our range is [E]. A TLS-target-only crane pose is cheaper but fails the budget at 30-60 m (1.5-2.8 mm, estimate).

**Photoneo MotionCam-3D Color M+ (crane 4, ground 6), $17.6k-$19.4k each; provisional, pending spec check.** It supports moving scans if the pose and exposure timing are adequate. H stopped for tracker measurements and settling. It is the only fine sensor in our set with a public price [V], and one model for both roles. Range is 0.63-1.574 m. Overlap of 3 or more projectors on the crane head is unverified (Photoneo shows 2); we plan a Red/Blue mix or sequential triggers. A Zivid 2+ MR130 may have lower noise but has no public price and needs the head to stop.

**Ground use of the same M+.** Six units give the low and underside views. A faster sensor does not help a view the robot cannot reach, so this price is worth it only if the reach checks keep enough views. We have not shown that on the 787.

## 6. Assumptions and exclusions

**Assumptions**
- The layout H count (15 sensors with 3 RTC360, 5 robots, 1 crane head) comes from our option study. Its cost and time figures are arithmetic only.
- Moving tracker error, crane vibration (0.02 degrees), the 3 m lever arm and the 1.5x factor are [E].
- Ground clearance under the aircraft is assumed to be about 0.3 m. The 0.36 m deck-plus-sensor height conflicts. The mast design or a measurement must settle it.
- Crane head and sensors weigh about 15-30 kg [E]. The crane rating is unknown.
- Prices in USD, no discounts. Low uses used or lowest resale. High uses dealer prices. A sum of Lows is not a quote.
- Structure prices are all [E]. The crane head allowance of $38k is [E], copied from the sample BOM.
- The organizer has not said how a tracker target counts toward the 20-sensor limit.
- The Boeing 787 file is approximate sample geometry. Autonomy must never use it to guide decisions. An older saved stop-and-go run violated that rule (section 1). Run 9b passed the qualification check (`acceptance.json`: qualifying true; it ran on its own VM, not the public link).

**Hangar triangle count mismatch.** The Environment page says the hangar mesh has **35,794** triangles. The file `Hangar_model.stl` has **34,156** when we read the binary header (1,638 fewer). We use the file as the source of truth. We have not asked the organizer.

**Exclusions (not in the BOM totals)**
- Compute, unless the "with compute" line is used.
- Labor, installation, target survey, calibration, commissioning, software, training.
- Site survey, safety certification, insurance, shipping, tax, spares.
- A second tracker station (about $17k-$75k).
- Battery and charging model: the model exists but is not validated, and no battery hardware is in the BOM totals.

**Older saved run (not the entry).** The older stop-and-go H run sampled 199,694 surface points and reported 60.6% within 3 mm and 75.2% within 100 mm. It is **not qualifying** because the planner used the truth oracle, and those numbers are not used. The older incomplete Small attempt (0.28% and 0.52%) supplies no baseline either.

**Qualifying submit run: run 9b** (exit 0, 0 unplanned contacts, 0 truth flags, 672 crane views, 2,853 camera viewpoints, config `medium_h_tls.json`). Coverage within 3 mm 43.45% and within 100 mm 81.51%. Down-facing: 49.6% and 92.2%. Up-facing: 24.2% and 57.6%. Sample counts and floor rule: 200,000 area-weighted surface samples, 0 floor-contact samples, 200,000 included (excluding floor contact: 43.45% and 81.51%). Floor crop applied, world frame. Point-to-mesh RMS 0.99 mm over a seeded sample of 20,000 cloud points (sample-to-cloud RMS 16.52 mm over surface samples within 100 mm). Mission time 89.1 min (5,347 s: path 2,258 s + sweep and probe 2,402 s + 300 s serial + 19 s replan + 368 s ground scanner stops). Wall time 106.2 min on a 4-vCPU, 16 GB VM (not the public link), peak RAM 5.67 GiB. `cloud.ply` is 1,593,089,647 bytes (113,792,107 scored points). How the scanner points were added: 3 search stations (6 mm at 10 m) and 9 ground stations (50 s dome, 3 carriers, 1.3 m and 2.5 m heights, chosen from sensed points only), estimated station poses, hangar returns removed against the empty-hangar survey; see [tls_in_cloud.md](../design/tls_in_cloud.md). Earlier run 8 (cameras only, same plan): 16.55% and 20.56%, point-to-mesh RMS 0.68 mm. Crane-to-ground overlap error (measured on run 8's cloud, which has the same camera scans; not re-measured on 9b): ground-to-crane point-to-plane error over 58,825 overlap points: median 1.52 mm, mean 1.62 mm, RMS 1.84 mm, p95 3.00 mm, max 6.03 mm. Sidecar script `prototype/experiments/overlap_error_run8.py`, not the repo scorer ([server_b787_run9.md](../design/server_b787_run9.md)). A reverse check with 711 crane-to-ground points gave median 2.39 mm.

**Limits (what run 9b does not do).** Coverage is 43.45% at 3 mm and 81.51% at 100 mm. (1) The crane cameras still cannot reach aft of x = -9.5 m. The hangar roof beams at about 21.5 m block the cable there, so 548 m2 of the aircraft (about 26%: aft fuselage, fin, horizontal tail) is out of camera reach. Only the laser scanner sees it: 36.3% covered at 3 mm and 83.3% at 100 mm (92 m2 uncovered at 100 mm; run 8 had 0.4%). This is the open limit. (2) In the crane reach box, 250 crane views were unroutable over unseen space; the forward part of the aircraft is 46.3% covered at 3 mm and 80.9% at 100 mm. (3) The weakest regions are htail_upper (0.9% at 3 mm, 22.7% at 100 mm), fin (22.9% at 3 mm) and wing_upper (55.0% at 100 mm). (4) The 9 ground scanner stops are planned from sensed points only and are not checked against the other units' paths. (5) Scanner points rely on an open organizer question: whether scanner points may count in the scored cloud. Run 8 is the camera-only fallback. The floor denominator and cable sway are unverified. Future work, none of it in this entry: [crane TLS v2](../design/crane_tls_v2.md), [corner search](../design/corner_search.md), [run 9 coverage fix](../design/run9_coverage_fix.md), [run 9 probe study](../design/run9_probe_nn.md).

**Estimated totals (candidate, from the BOM draft).** H without compute: $443k-$746k. With compute: $453k-$772k. Many lines are [E].

**AI tools used.** Research: Claude and ChatGPT deep-research reports (hardware catalog, continuous vs stop-and-go scanning, world-frame registration), saved in docs/design/external_reports/. Build: a mix of three models, Amazon Ergo, Claude Opus and Astra. Ergo drove the Kiro Crew build at first. The owner switched to Claude Opus to drive Kiro Crew (main conductor chat and parallel worker agents), because Ergo underperformed on this work despite strong benchmarks and low cost. Side tools: Claude Code and Codex, running Opus and Astra, for code fixes and reviews. The owner (Steve Burns) set the goals, reviewed the work and made the design decisions. AI output was accepted only after tests or review.
