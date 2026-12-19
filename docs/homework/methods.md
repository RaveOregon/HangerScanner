# Sensor-agnostic scan methods (pre-hardware)

Status: homework draft, 2026-12-18. No commercial hardware is chosen. "Sensor" means any 3D range or imaging unit. Every number marked **[A]** is an assumption to be replaced by simulator measurements.

## 0. Facts from official assets (measured from STL headers/bounds)

| Item | Value |
|---|---|
| Hangar bounds | x -40.5..40.5, y -36.5..36.5, z -0.5..31.5 m (81 x 73 x 32 m; brief says 80 x 72 x 31) |
| Hangar mesh | 34,156 triangles (page says 35,794; see docs/assumptions.md), area 43,205 m2 |
| Sample object (b787_10, development only, never read by autonomy) | 68.3 x 60.1 x 17.0 m, 107,074 triangles, surface area 2,128 m2 |
| Floor area / volume | about 5,900 m2 / about 180,000 m3 |
| Sample point cloud | scan.ply, 297,459 pts, fields x,y,z,sensor (sensor id per point) |

Derived: object plan footprint is about 15-20% of the floor, object occupies about 1% of hangar volume. The wing tips and tail leave 6-10 m margin to walls in x and about 3 m in y when centred, so fixed-pose placement is tight laterally. Object height 17 m leaves 14 m of headroom under a 31 m ceiling, which bounds overhead stand-off to about 3-12 m above the top surfaces.

## 1. Common core (shared by all methods)

These modules are method-independent and are the real implementation backbone.

1. **World model.** Voxel/TSDF or surfel map of the hangar, 5 cm for search and coarse model, 2-5 mm local for scan quality. Prior: official hangar mesh rasterized into a static occupancy + expected-range map.
2. **Object/background separation.** Render the expected depth from each sensor pose using the hangar mesh (ray cast against Hangar_model.stl at the localized pose). A returned point is *foreground* if measured range is shorter than expected by more than max(3 sigma, 5 cm) [A], and it is not on a known dynamic body (robots, cables, via forward kinematics). Cluster foreground by 3D connected components (radius 0.3 m), keep the largest as the object. Residual hangar error (mesh vs real) is handled by a one-time empty-hangar calibration scan of the hangar if allowed; otherwise by a tolerance mask near known surfaces.
3. **Coarse model.** From the search pass: object-oriented bounding box (PCA on ground-projected foreground plus z extent), a 2.5D height map (max z per 20 cm cell), and a visual-hull/free-space carve. Coarse surface = alpha-shape or Poisson of height map plus lateral samples. Output: pose-agnostic hull, free-space volume, unknown volume.
4. **Next-best-view (NBV) planner.** Surfel/voxel state in {free, occupied-seen, occupied-unseen candidate, unknown}. Candidate poses come from the reachable set of the method's carrier, offset along surface normal at standoff d. Score = expected new surface area x incidence quality (cos >= 0.5, hard cutoff 60-65 deg [A]) / (travel time + dwell), with a collision-feasibility gate and a safety margin.
5. **Occlusion handling.** Three tiers: (a) free-space ray test before each view; (b) "shadow" voxels behind a measured surface are marked unknown-occluded and generate candidate views from the occluder's other side; (c) under-wing/under-fuselage/inside-gear cavities are treated as explicit target classes with specialized low-profile or upward-looking views.
6. **Missed-surface detection.** Compare surface density against a target (e.g. >= 1 pt per 5 mm square within 4 mm range noise [A]) per coarse-hull patch. Holes = coarse-hull patches with density below target or with unknown-adjacent boundaries. Use the coarse hull *and* a closed-surface test on the reconstructed mesh (boundary edges of the Poisson mesh = holes). Rescan loop targets the largest-gain hole first.
7. **Stop condition.** Stop when any of: (i) marginal gain: new covered area per minute < 0.25% of surface per minute for 3 consecutive views [A]; (ii) coverage estimate >= 98% of coarse-hull area with no hole > 0.25 m2 [A]; (iii) time budget cap (48 min target, hard cap at what the rules allow); (iv) safety fault. Report coverage on the coarse hull since true area is unknown.
8. **Registration.** Carrier kinematics give an initial pose; refine with ICP/GICP to the growing map, with hangar-structure anchoring (known mesh) to stop drift. Per-point `sensor` id is preserved.
9. **Safety.** All motion planned against the hangar mesh + dilated object occupancy (object padding 0.5 m for carriers, 0.15 m for tool-end sensors [A]) + inter-robot swept volumes. Every move is replayed in a collision log.

## 2. Geometric cost model (for all estimates)

- Surface to cover S = 2,128 m2 for a sample-sized object; scale linearly for others (assumed test objects are 0.2x-1x aircraft scale [A]).
- Effective new area per scan view A_v = footprint x (1 - overlap). A field of view at stand-off d with FOV angles (h, v): footprint about 2d tan(h/2) x 2d tan(v/2) x cos(theta). Example [A]: structured-light/active-stereo type unit, 1.0 x 0.8 m at 1.2 m with 25% overlap and 0.7 mean incidence: A_v about 0.42 m2. Wide-area unit at 8 m: 6 x 4.5 m footprint, mean A_v about 12 m2 but with coarse accuracy (several mm to cm).
- Views needed N = S x redundancy / A_v. Redundancy r = 1.5 (occlusion/rescans) [A]. Fine unit: N about 7,600 views, wide unit: about 270 views.
- Time T = N x (dwell + move)/ n_parallel + search + rescan. Dwell for a fine unit [A]: 0.5-1.0 s capture, move 1.5-4 s with settle; so 3-5 s per view per unit.
- With 5 fine units in parallel on a crane ring and 2 arms (7 units) at 4 s each: 7,600 x 4 / 7 = 4,300 s = 72 min before parallel-efficiency losses, too slow. Hence a fine-only method cannot reach 48 min on a full aircraft; fine units must be reserved for hard/critical surface patches, with wide-area and large-footprint units covering open skin. This conclusion drives every method below.
- Rule of thumb: time ~ S x r / (A_v x n_eff / t_view). Doubling stand-off about doubles footprint x4 but halves point density x4 and roughly doubles range noise.

## 3. Method A: Fixed sensing

**Concept.** Static sensors on walls, columns, and ceiling stare at the object zone. No moving sensing assets, so there is no motion time and almost no collision risk. Object parked at unknown pose; sensors cover the whole floor volume.

**Pipeline.**
- Search: trivial. Sensors are always on. One background diff against the expected-depth map, 1-2 s per sensor, finds the foreground cluster. Cross-sensor consistency check removes spurious detections.
- Separation: expected-depth rendering from hangar mesh at each fixed (calibrated once) pose; foreground threshold as in 1.2.
- Coarse model: fuse the 20 simultaneous scans, carve free space; height map and hull at 10-20 cm.
- View planning: none online. Offline, plan the 20 placements to maximize *expected* coverage over a distribution of poses (Monte Carlo: random poses, random scale, count visibility via ray casting on a sample object; greedy submodular selection). Optional: pan/tilt units to take a few extra dwell steps (still static base).
- Occlusion: structural, not solvable by planning. Underside of fuselage, wing/engine undersides, gear bays, and areas shadowed by the tail and wings are invisible from the wall. Fixed units on the ceiling see the top; floor-level units see the lower skin; neither sees cavities.
- Missed-surface detection: after the single sweep, compute hull holes; report them but there is no recovery path (could trigger operator to reposition object; not autonomous).
- Stop: single capture (plus optional 3-5 pan/tilt repeats for averaging).
- Time drivers: sensor integration time and processing only. Estimate 1-3 min total [A].
- Failure modes: self-occlusion, long range accuracy (20-40 m: range noise and spot size grow with distance; ~25 mm lateral spot at 25 m for a 1 mrad IFOV [A]), calibration drift, wall-mounting limits for FOV, a large object nearly filling the zone blocking sightlines for opposite-side sensors.
- 20-sensor budget: all 20 fixed. Example split [A]: 8 ceiling (down-looking, spacing 18-20 m grid across 80 x 72), 8 mid-height wall (4 per long side, 8-12 m height), 4 low floor-level wall units for under-wing. Expect pose-averaged visibility of 55-75% of surface for an aircraft; under-surface < 40%.

## 4. Method B: Overhead / crane scanning

**Concept.** A gantry/crane moves a sensor payload over the object in the x-y plane with z-lift; payload views down and obliquely. Bridge-crane style rail gives x travel along the hangar and trolley gives y travel; hoist gives z. Optional sensor ring around the payload (five units at ~72 deg, tilted outward 30-60 deg) and a rotating head.

**Pipeline.**
- Search: crane at height z about 24-26 m, lane spacing set by wide-area sensor swath W. With W = 30 m [A, 20 m range, 70 deg FOV class unit], 3 lanes cover 72 m; at crane speed 1 m/s (stop-free) [A] each lane is 80 m = 80 s, total about 4 min plus turnarounds. A faster option is a single center pass plus the fixed search sensors. Foreground detection is done on the fly with the expected-depth diff.
- Separation and coarse model: height map accumulates from top-down passes; top 70% of surface (wing/fuselage upper, tail) is quickly in the model. Hull is extruded below using visual hull and carved by obliquely angled looks.
- View planning: NBV on the reachable set R = {x,y in hangar x-y limits, z in [object top + 3 m, ceiling - 1 m]}. Standoff to upper surfaces 2-6 m, so a fine unit sees a footprint of about 1.5 x 1.2 m at 2 m [A]. Lawnmower coverage as baseline, NBV on holes after.
- Occlusion: the crane cannot see below wings, inside the engine nacelles from below, the belly, or inboard of landing gear. These surfaces (roughly 40% of an aircraft's area) have zero coverage from overhead except through oblique views past wing edges (sees underside of outboard wing leading edge but not the inboard underside). Explicit coverage estimate: upper skin + edges = 50-60%, unreachable = remaining 40-50%.
- Missed-surface: hull-patch coverage map; patches labelled `unreachable_from_overhead` are exported to any other carrier or counted as lost.
- Stop: crane passes done and marginal-gain rule; hard cap by time.
- Time: for fine units over upper skin (about 1,100 m2 of S): N about 3,900 views at 4 s each, 5 parallel = 52 min [A]. With lower-resolution wide unit, 6-10 min. So crane-only is dominated by resolution choice.
- Failure modes: sway of hoist (0.02-0.05 m amplitude at 20 m cable [A]) corrupting registration; crane kinematics singularities near walls; collision with tail fin (17 m) if height map stale; cable/trolley reaching only part of the footprint near walls; limited lateral reach for the ring near wing tips.
- 20-sensor budget [A]: 5 fine in the ring, 2 wide search on the trolley, 3 fixed ceiling anchors (localization and sway monitoring), 10 spare (second hoist payload or extended ring). In practice 10 sensors are underused; recommend 7-9 on payload.
- Cost class: medium-high (large moving structure and controller), but common in industrial hangars.

## 5. Method C: Ground mobile scanning

**Concept.** One to three ground bases with arms or lift masts carry sensors and drive around the object. Search from a base-mounted wide sensor, then skirt and NBV planned scanning from ground height to 6-8 m mast reach.

**Pipeline.**
- Search: base circles at hangar perimeter or perform a row-by-row sweep; 80 x 72 m floor with sensing range R = 20 m sees the floor from 3-4 poses; a 360-degree sensor at center locates object within 30-60 s [A]. Explore until the foreground cluster is closed.
- Separation/coarse model: as common core, from 3-6 vantage points at 1.5-4 m height.
- View planning: sampling-based NBV over base pose (x,y,yaw) x arm/mast configuration; reachability map precomputed. Perimeter walk of aircraft: about 2 x (68 + 60) = 256 m with 5 m off-set; at 0.7 m/s drive with stops = 6-8 min per base [A].
- Occlusion: best in underside/gear coverage (low sight lines) and fuselage/lower skin; cannot reach top surfaces above arm reach (wing top at 5-7 m reachable by mast; fuselage crown at 17 m is not). Roughly 45-60% of area is above 5 m on a large aircraft, so the ground mobile method alone cannot see the crown except oblique from afar.
- Missed-surface: on rescan the base repositions; every rescan costs about 20-60 s in drive+settle. Mast collision with wing is the primary constraint.
- Stop: marginal-gain rule; reachability exhausted; time.
- Time: fine units on arms: area within reach about 900-1,200 m2 [A]; N about 3,000-4,000 views at 4-6 s each, 2 arms parallel = 100+ min. Too slow for a full aircraft.
- Failure modes: slip/localization drift, floor obstacles (cables, chocks), reach limits, arm-object collisions, tipping with extended mast, localization against featureless hull (use hangar mesh).
- 20-sensor budget [A]: 2-3 bases with 4 fine units each (8-12), 2 wide search units, 6 on perimeter fixed for localization/safety. Lower-density sensing for lower skin.
- Cost class: medium (commercial mobile bases), moderate software risk (navigation near object).

## 6. Method D: Hybrid (recommended baseline: fixed search + crane + 2 ground arms)

**Concept.** Split work by region of the object where each carrier has the best geometry:
- Fixed search sensors (2-4, wide-area) and a few fixed anchors find the object and provide the coarse hull in less than 60 s.
- Crane ring (5 fine units + 1-2 wide units on the payload) takes the upper surfaces: top fuselage, wing top, tail top. About 50% of area [A].
- Two ground arms (one fine unit each + 1 wide) take lower fuselage, wing undersides near root, gear, engines, and rescans. About 35% [A].
- Remaining 15% via oblique/overlap and optional drone or lift (method E).

**Pipeline.**
1. T0-T1 min: fixed sensors capture, background diff, coarse hull. Output: pose, extents, height map, risk zones (tail, wing tips).
2. T1-T3 min: crane makes an overview pass at z about 24 m (wide units), refining hull. Ground bases reposition to start points on opposite sides of the hull.
3. Partition: assign hull patches to carriers by reachability and incidence (graph/Voronoi assignment on hull surfels with carrier-reachability masks). Re-solve assignments each round.
4. Scan: crane and arms run NBV in parallel with a shared map and swept-volume reservation to avoid collisions. Crane uses fast, wide, low-resolution pass first, then fine pass only on areas flagged by curvature or edges and on quality-gated patches.
5. Occlusion/hole loop every 3-4 min: update unknown map, reassign holes, prefer the carrier with the highest incidence quality and lowest time.
6. Stop: global marginal-gain or 98% coverage or budget.
- Time estimate (area fractions and parallelism [A]): top 1,060 m2 by crane: wide unit at 4 m footprint 6 m2 x 0.6 effective = about 300 views x 6 s = 30 min single-unit; with 5-unit ring and 2 wide, about 7-10 min. Ground arms 745 m2 with 0.42 m2 per view: 2,600 views x 5 s / 2 arms = 108 min, too slow if all fine. Mitigation: use wide units for 70% of that area (at 1.5-2.5 m2 per view, ~350 views x 6 s / 2 = 18 min) and fine only for edges, fasteners, high-curvature zones (30%, 25 min). Total about 35-45 min with 2-3 min search; depends on resolution requirement set by score function.
- Failure modes: coordination deadlocks, crane/arm swept-volume conflicts, registration mismatch between carriers (inter-sensor extrinsics), assignment oscillation, runaway rescans, scheduler complexity.
- 20-sensor budget [A]: crane payload 7 (5 fine ring + 2 wide), ground arms 2 x 2 = 4 (fine+wide each), fixed search 4 wide, fixed low-level anchors 3 (localization plus under-wing coverage), reserve 2 for rescans and calibration. Fixed units double as safety monitors.
- Cost class: high (crane + 2 arms + fixed), mid-risk.

## 7. Method E (optional): Drone-based

**Concept.** One to three small aerial platforms fly inside the hangar and scan. Strength: reach any surface, including underside and crown, without heavy structures. Weakness: localization indoors, payload/endurance limits, safety margin around a high-value aircraft, regulatory/safety concerns.
- Search: drone climbs to 20 m and sweeps with a wide sensor (about 2 min) [A].
- Coarse model, NBV, occlusion: the same core; viewpoints are 6-DoF free flight; collision margin 1.5 m (propwash, tracking error 0.1-0.3 m [A]).
- Time: flight time 10-20 min per battery (small class [A]); fine-unit coverage per sortie about 150-300 m2; 5-10 sorties = too slow and too many battery swaps for a fine-only mission; best for 10-15% of area that other carriers cannot see.
- Failure modes: VIO/lidar localization drift, battery limits, downwash noise on lightweight sensors, motion blur affecting structured light (structured light typically needs near-stationary hold), collision.
- 20-sensor budget: 3 drones x 2 = 6, plus 14 fixed. Not recommended as the primary method.

## 8. Comparison (summary; full numeric table in method_comparison.csv)

| Criterion | A Fixed | B Crane | C Ground | D Hybrid | E Drone |
|---|---|---|---|---|---|
| Coverage potential | 55-75% | 50-60% (top only) | 40-60% (lower only) | 90-98% | 70-85% |
| Time (min, sample size) | 2-5 | 12-55 | 100+ | 35-48 | 60+ |
| Cost class | Low-med | Med-high | Medium | High | Medium |
| Accuracy risk | High (range) | Med (sway) | Low-med | Low-med | High |
| Collision risk | Very low | Medium | Medium | Medium-high | High |
| Implementation effort | Low | Medium | Medium-high | High | High |
| Score potential | Low-med | Med | Med | Highest | Med (niche) |

Interpretation: time and coverage trade off against each other; only the hybrid reaches both under target. Single-carrier methods win on risk and effort.

## 9. Recommendation

**Baseline-first: build the common core, then implement Method B overhead (crane) on the simulator first, plus the fixed search sensors from Method A.** Reasons: crane + fixed search yields a fast, safe, full-object pipeline that exercises search, separation, coarse model, NBV, hole detection and stop logic; it covers 50-60% quickly; it gives a score floor and a working scorer harness. Then add two ground arms for the underside (Method D). Target ladder:
1. Week-0 baseline: Method A search + B top pass with lawnmower views, no NBV. Reaches the first valid submission.
2. Add NBV and hole detection on the crane.
3. Add ground arms and the assignment layer (hybrid).
4. Tune the resolution mix (wide vs fine) against the score function.

## 10. Winning-method research path

Open questions to resolve with the simulator, in order:
1. **Score model first.** Which metrics (coverage, accuracy, time, cost, collisions) and weights? Everything else is tuned against this. Compute the Pareto front over (time, cost, coverage).
2. **Coverage ceiling.** Raycast the sample aircraft (offline, allowed for evaluation only) from the reachable sets of each carrier; report the upper-bound coverage per carrier and union. This validates the 90-98% hybrid claim and shows which surfaces (gear bays, engine inlets) limit it.
3. **Sensor trade study.** Sweep stand-off, FOV, resolution, noise in the sensor-agnostic simulator model; find the time-optimal fine/wide mix before choosing hardware.
4. **NBV algorithm comparison.** Greedy, lookahead, coverage-path planning on the coarse hull; evaluate against lawnmower. Expect 25-40% fewer views for NBV [A].
5. **Pose-robustness.** Monte Carlo of 200 random poses and 3 object scales; report percentile coverage/time (P50, P95).
6. **Coordination.** Compare static partition vs dynamic auctions; collision-free scheduling via space-time reservation.
7. **Hardware last.** Only then choose hardware to meet the sensor specs found in step 3 within the 20-sensor cap.
8. **Audit.** Verify the autonomy never opens the object STL; add a runtime guard and CI test.

## 11. Key assumptions to verify (all [A])

- Test object scale and shape resemble a transport aircraft.
- The score weights time against coverage in a way that rewards partial-coverage fast runs.
- Parallel carriers are permitted and a crane exists in the environment (the sample submission used a crane-mounted sensor).
- Stated sensor ranges, speeds, and settle times above; all to be replaced by measured simulator values.
- Hangar mesh matches the real hangar closely enough for background subtraction (to 5 cm).
