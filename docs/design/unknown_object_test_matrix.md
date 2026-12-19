# Unknown-object test matrix (pre-787 gate)

Small, fast tests that must pass before any full aircraft run. No heavy simulation.
Every mission test uses a box-built synthetic object (the `integration.SYNTHETIC` format: `(centre, extents)` in metres, base at z = 0) or an `experiments/oracles.py` mesh.

The planner never sees these definitions. Only `Simulator` and the scorer read them.

## 1. Tiers

| Tier | What runs | Per test | Whole tier | Settings |
|---|---|---|---|---|
| T0 | Unit checks on planner, router, envelope audit and scorer. No mission. | < 1 s | < 1 min | pytest |
| T1 | One smoke mission per case | 4–30 s | about 8 min (about 25 runs) | `--max-rays 3000 --score-samples 20000 --seed 11` (same as `runner_gate.BASE`) |
| T2 | Seed and pose sweeps at full density | 0.5–3 min | about 45 min | `--max-rays 20000 --score-samples 200000`, seeds `[11, 23, 37, 41, 53]` |

Run order: T0, then integrity tests (section 4), then T1, then T2. The 787 runs only when all of these are green.

T1 gates on 100 mm coverage, sensor evidence and safety. The 3 mm metric at 3,000 rays per capture is limited by ray density, so in T1 it is only a regression floor (no more than 1 pp below the last green run). T2 gates on 3 mm.

## 2. Standard checks (STD) for every mission test

Each test row below adds its own thresholds. A test passes only if STD passes too.

| Check | Source | Pass |
|---|---|---|
| Route collision | truth gate (`truth_n_colliding`) | 0 colliding segments. An `UnsafeRouteError` fails the test. |
| Head clearance | `safety_truth.min_head_clearance_m` | ≥ `crane.min_clearance_m` (0.3 m), crane and ground heads |
| Physical envelopes | `physical_clearance.audit_plan` on the final plan | crane cable, head and sensor body ≥ 0.3 m. Ground chassis, wheels, mast and sensor body ≥ 0.10 m. Unmodeled parts (`crane_arm`, `crane_tracker`, `ground_arm`) are listed. The verdict reads "pass, unverified: …", never a plain pass. |
| Hangar bounds | eyes and polylines vs the 80 × 72 × 31 m box | wall margin ≥ 0.15 m. Head top ≤ 31 − `ceiling_margin` (0.5) m. |
| Coverage | `_bounded_score`: `coverage_3mm`, `coverage_100mm`, `_up`, `_down`, plus per-region coverage (see 6.2) | as given in each row |
| Cloud honesty | `points_within_10mm_of_surface` | ≥ 0.90. This catches ghosts, motion smear and floor or wall junk. |
| Wall time | `runtime_s` | T1 ≤ 30 s (baseline 4–20 s), T2 ≤ 180 s |
| Simulated time | `time_terms_s.path`, without the fixed 300 s serial term | ≤ the cap given in each row |
| Memory | `peak_working_set_mb` | T1 ≤ 400 MB (baseline 206–249 MB), T2 ≤ 1,000 MB |
| Completeness | `partial`, `n_views_skipped_collision`, `n_views_not_attempted` | `partial = false`. Dropped views are counted, and all counts are in `score.json`. |

## 3. Mission tests

Pose notation: `yaw°, dx, dy, tilt°`. Here dx and dy are offsets from the hangar centre in metres. The default is `0, 0, 0, 0`.
"Region" means a truth-side label on a part (see 6.2).
Path caps are simulated seconds.

### A. Thin parts (0.5 m occupancy grid)

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| A0 | No mission. One `OccupancyGrid(voxel=0.5)` fed rays at a 0.05 m pole. The pole sits at voxel offsets 0, 0.125 and 0.25 m. A candidate eye is placed 0.35 m from the pole axis. | The pole averages out of the voxel grid, so the eye passes as clear | Sensed hit points on the pole (not only voxel state) | The sensed-point rule rejects the eye at all 3 offsets. The voxel-only (`legacy`) result is recorded as a known miss. | T0 |
| A1 | `thin_pole_x1`: `[((0,0,1.5),(.05,.05,3.0))]`, seed 11 | Pole lost from occupancy. Eye or route placed through it. No fine views of it. | ≥ 50 search hits on the pole. ≥ 2 fine captures from azimuths ≥ 90° apart, each with ≥ 30 points within 10 mm of the pole. | STD. Pole region c100 ≥ 0.90. In T2, c3 ≥ 0.50. Path ≤ 120 s. | T1 |
| A2 | `pole_line_x1`: poles of 0.02, 0.03 and 0.05 m (heights 2, 3 and 4 m) at x = −1.5, 0 and 1.5. A horizontal 0.03 m bar `((0,0,2.0),(3.0,.03,.03))` joins them. Seed 11. | A horizontal thin bar crosses a crane leg, and the cable is caught when the head passes under it | The bar appears in sensed points (≥ 20 hits). No route leg has the head below the bar with its xy within 0.3 m of the bar. | STD (cable ≥ 0.3 m is the key check). c100 of poles and bar ≥ 0.80. Path ≤ 180 s. | T1 |

### B. Wing-like edges

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| B1 | `wing_x1`: span 4.0 m (along x), chord 1.5 m (along y), built as 5 strips of 0.3 m. Strip thicknesses are 0.12, 0.10, 0.07, 0.04 and 0.01 m. The flat underside is at z = 2.5. A pylon `((0,-.45,1.25),(.3,.3,2.5))` holds it up. The trailing-edge (TE) region is y ∈ [0.45, 0.75]. Seed 11. | The 0.01 m TE is lost. The underside is unseen. The crane cable runs through the wing when the head is under it. | Ground captures (up45 or up90) with ≥ 200 points on the underside region. The TE is seen from above and from below (≥ 1 capture each). | STD. Underside c100 ≥ 0.85. TE c100 ≥ 0.80. No crane eye with its xy inside the wing footprint plus head radius and its z below the wing. Path ≤ 300 s. | T1 |
| B2 | `wing_low_x1`: same wing with the underside at z = 1.0. Pose `37, 0, 0, 0` (off the grid axes). Seed 11. | A ground bot drives under it. The head top (0.4 + 0.6 = 1.0 m) touches the underside. Grid aliasing at a non-axis yaw. | Underside points from ground obliques taken outside the footprint | STD. No ground pose under the footprint. Underside c100 ≥ 0.60. TE c100 ≥ 0.75. Path ≤ 300 s. | T1 |

### C. Low gaps and undersides

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| C1 | `table_gap35_x1`: top `((0,0,.375),(2.4,1.6,.05))` (underside at 0.35 m) and legs `(.12,.12,.35)` at (±1.1, ±0.7). Seed 11. | The gap is just above the chassis top (0.30 m) and below the lowest sensor (0.4 m). A bot entering is a collision. The underside cannot be observed. | None for the underside, because it is not observable from 0.4 m. The test checks that the system says so. | STD (chassis ≥ 0.10 m). 0 ground poses under the top. Underside c100 is reported as measured (expected ≈ 0) and not dropped from the score. The run log marks the underside as unobserved. | T1 |
| C2 | `table_overhang_x2` (existing; underside at 1.52 m), seed 11 | The underside needs low up-looking ground views. Today it is mostly unseen. | ≥ 500 underside points from ground sensors at 0.4 m, from ≥ 2 sides | STD. Underside c100 ≥ 0.85. Total c100 ≥ 0.85. Path ≤ 120 s. **Baseline: c100 0.20–0.28, down c100 0.23** (`outputs/safe_paths/table_overhang_x2_*`). Fails today. | T1 |
| C3 | `flat_plate_x1` (control), seed 11 | Wasted ground motion on an object with no underside | No ground underside views are required | STD. c100 ≥ 0.95 with floor contact excluded. Path ≤ 60 s. | T1 |

### D. Hollow shapes

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| D1 | `hollow_side_cave_x2` (existing, open on one side), seed 11 | The inside needs views through the opening. The router must treat unknown space inside as blocked. | Interior-region points from ≥ 2 captures whose boresight passes through the opening | STD. Interior c100 ≥ 0.70. Outer c100 ≥ 0.90. No eye inside the cave unless it was sensed free with ≥ 0.3 m clearance. Path ≤ 180 s. | T1 |
| D2 | `open_tube_x1`: a square tube 3 m long along x, 0.6 m outer, 0.08 m wall, open at both ends. Bottom `((0,0,.04),(3,.6,.08))`, top `((0,0,.56),(3,.6,.08))`, sides `((0,±.26,.3),(3,.08,.44))`. Seed 11. | Deep concavity. A ground bot tries to enter: the chassis is 0.58 m wide and the bore is 0.44 m. | End-on captures from both ends | STD. Interior c100 within 0.6 m of each end ≥ 0.50. Outer c100 ≥ 0.90. 0 ground poses inside. | T1 |

The sealed hollow box is used in leakage test L4 below.

### E. L-shapes

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| E1 | `L_shape_x2` (existing), seed 11 | Self-occlusion at the inside corner, and the low foot | Inner-corner region seen from ≥ 2 captures | STD. c100 ≥ 0.90. Inner corner c100 ≥ 0.80. Down c100 is reported. Path ≤ 120 s. **Baseline: c100 0.45–0.75** (`outputs/gate/L_*`, `outputs/safe_paths/L_shape_x2_*`). Fails today. | T1 |
| E2 | `L_shape_x2` at pose `45, 0, 0, 15` (tilted so its lowest point is at z = 0), seed 11 | A sloped underside wedge and a non-axis inside corner | Points on the wedge face from a ground capture | STD. c100 is at most 5 pp below E1. Path ≤ 150 s. | T1 |

### F. Tall parts

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| F1 | `tall_pole_x2` (existing, 0.4 × 0.4 × 6 m), seed 11 | The top needs the crane. The unknown top is underestimated. | ≥ 1 crane capture with ≥ 50 points on the top face | STD. Top (up) c100 ≥ 0.90. Total c100 ≥ 0.90. Path ≤ 150 s. **Baseline: c100 0.46–0.77.** | T1 |
| F2 | `mast28_x1`: `[((0,0,14),(.3,.3,28))]` with the ceiling at 31 m. Seed 11. | The unknown-top margins (1, 2 and 4 m) plus the head (up 0.6 m) push the crane above the ceiling. Views get clipped instead of dropped. | The search bbox top is within 0.5 m of 28 m | STD (the ceiling check is the key one). Any view that cannot be made safe is dropped and counted, never clamped. The run is complete or honestly partial. Top coverage is reported. | T1 |

### G. Occluders

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| G1 | `occluded_cube_x1`: a wall `((0,1.5,1.25),(2.0,.2,2.5))` and a cube `((0,2.5,.25),(.5,.5,.5))`. Pose yaw is set so the wall is between the TLS station and the cube. Run with second search off and on. Seed 11. | The search misses a hidden part. The no-occlusion footprint overstates coverage. | Second search on: ≥ 30 points on the cube before fine planning | With search on: STD, and cube c100 ≥ 0.85. With search off: the cube shortfall is shown in the scored c100. In both runs, `footprint_no_occlusion − coverage_100mm` is logged and the gate uses only the scored value. | T1 |
| G2 | `table_overhang_x2` plus a block `3.0 × 1.0 × 0.25` m centred 2.6 m from the table on −y, sitting on the ground-ring lane. Seed 11. | Ground detours, and an occluder shadowing the underside lane | Underside points from at least the 3 unblocked sides | STD (wheels and chassis ≥ 0.10 m from the block). Underside c100 ≥ 0.75. The number of detours is logged. | T1 |
| G3 | `slot_plates_x1`: plates `((±.525,0,1),(.05,2,2))` leaving a 1.0 m slot. Seed 11. | The head (radius 0.5 m, plus 0.3 m clearance) cannot fit in the slot. The planner forces an eye into it. | Slot faces seen from oblique captures outside the slot | STD. 0 eyes inside the slot. Slot faces c100 ≥ 0.60. | T1 |

### H. Object poses (asymmetric objects)

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| H1 | E1, B1 and A1 objects at yaw 0, 37, 90 and 211°, centred. Seed 11. | Hidden axis alignment, or a planner tuned to one pose | As in the parent test | Each pose passes its parent test. The spread of c100 across yaws is ≤ 5 pp. | T2 |
| H2 | E1 and B1 at pose `0, ±(40−5), ±(36−5), 0` (5 m from two walls), plus the corner farthest from the TLS. Seed 11. | Wall margins, search coverage at the hangar edge, routes squeezed between object and wall | Search finds the object (bbox IoU ≥ 0.5 against truth, scored on the truth side) | STD (wall margin). Coverage is at most 5 pp below the centred run. | T2 |
| H3 | A1, B1, E1 and G1 with poses drawn from a seeded generator: yaw ~ U[0, 360), xy uniform with ≥ 5 m to the walls. Seeds `[11, 23, 37, 41, 53]`, drawn with the config `seeds.derive` rule. | Seed luck | As in the parent test | Every seed passes its parent test. The worst seed is reported, not the mean. | T2 |
| H4 | E1 shifted by (+10, −7) m against the centred E1 | The PLY is not in the world frame, or the frame is only right at the origin | — | Truth side: the cloud centroid is within 0.1 m of the truth centroid for both runs, and c100 differs by ≤ 2 pp | T1 |

### M. Motion distortion (continuous capture)

| ID | Geometry and seed | Failure it targets | Required sensor evidence | Pass threshold | Tier |
|---|---|---|---|---|---|
| M1 | B1 and A1, `--mode continuous` against `stop_and_go`, motioncam, seed 11 | Smear and doubling on thin edges while moving | A per-capture skew estimate is logged (`v × acquisition × residual_frac`) | Skew ≤ `continuous_valid_skew_mm_max` (0.3 mm). Above 1.0 mm (kill) the run is invalid. Continuous `rms_point_to_mesh_mm` is ≤ stop + 0.3 mm. The TE strip's measured thickness is ≤ 10 + 2 mm. `points_within_10mm` ≥ 0.90. | T1 |
| M2 | E1, continuous against stop, seed 11 | The same failure on a large flat object | As in M1 | As in M1. **Baseline: `rms_point_to_mesh_mm` 161 (continuous) vs 6.4 (stop)** (`outputs/safe_paths/L_shape_x2_*`). Fails today. | T1 |
| M3 | A1 continuous with the crane at 0.2, 0.5 and 0.67 m/s | Skew grows with speed and is not checked | As in M1 | Skew scales with speed. Every run is either within 0.3 mm or marked invalid. None is silently scored. | T2 |

### P. Physical envelope unit checks (no mission, hand-built plans)

| ID | Setup | Failure it targets | Pass | Tier |
|---|---|---|---|---|
| P1 | B1 mesh, with one crane eye under the wing at z = 1.5 | The cable runs up through the wing | The audit reports a `crane_cable` collision. The planner's sensed-point cable-column rule rejects the eye. | T0 |
| P2 | C1 mesh, with one ground pose centred under the table top | The chassis (top 0.30 m) hits the 0.35 m underside | The audit reports chassis distance < 0.10 m. The planner rejects the pose. | T0 |
| P3 | E1 mesh, with one ground pose whose sensor body is clear but sits 0.35 m from the foot | The wheel and chassis footprint (±0.40 × ±0.29 m) overlaps the foot | `ground_wheels` and `ground_chassis` are flagged. The planner rejects the pose. | T0 |
| P4 | B1 mesh, with a ground sensor at 2.0 m under the wing | The head top (2.6 m) is above the underside (2.5 m) | Head clearance < 0.3 m is flagged and the pose is rejected | T0 |
| P5 | Any plan | Unmodeled parts are read as "clear" | Parts with `modeled=False` report no distance, and the verdict string contains "unverified" | T0 |

## 4. Integrity tests (all run in seconds)

### 4.1 Truth leakage must be rejected

| ID | Test | Pass |
|---|---|---|
| L1 | Static scan (extends `tests/test_boundaries.py`). Planner, estimation, routing and search modules may not import `simcore`, `safety_eval`, `physical_clearance` or `experiments.oracles`. They may not call `trimesh.load`, open `*.stl`, or reference `actual_pose`, `object_mesh` or `data/official`. | 0 hits outside the allow-list. The allow-list has no stale paths. |
| L2 | Runtime audit hook. `sys.addaudithook` logs every `open` during the search, plan and stitch stages of an A1 smoke run. | No `.stl`, `.obj` or `data/official/*` opens inside those stages. The hangar is used through config bounds only. |
| L3 | Poisoned truth. Once captures exist, replace `sim.object_mesh` with a sentinel that raises on any attribute access. Set `actual_pose` to NaN in every capture given to the planner and stitcher. | The run finishes. The plan and PLY are byte-identical to the unpoisoned run (compare sha256). |
| L4 | Counterfactual twins. Run `oracles.hollow_box()` (sealed cavity) and `oracles.cube()` with the same seed. Their sensor data is identical, because the cavity is invisible. | The plan hash and PLY hash are identical. Any difference proves leakage. Only the score may differ, because the cavity area counts against the hollow box. |
| L5 | Hidden-part twins. G1 with search off, against the same run with the hidden cube removed. | Plans are identical up to the first capture that sees the cube. |
| L6 | Log scrub. Planner-stage events in `run_log.json` are checked. | No `truth_*`, `actual_pose` or mesh-derived fields outside events tagged `evaluation` or `truth_side`. |
| L7 | Stitch pose source (exists as `test_stitch_uses_estimated_pose_only`). Perturb the estimated poses. | The PLY moves with the estimated poses and not with `actual_pose`. |

### 4.2 Unsafe fallback flags

Each flag below must make the run diagnostic. `score.json` must carry `submittable: false` and list the flags. `summarize_run` must return status `diagnostic`, never `ok`. `run_matrix` in gate mode must count the run as failed. Today `score.json` does not record `routing`, `truth_gate` or `crane_rule`, so F1–F4 fail until that is added.

| ID | Trigger | Pass |
|---|---|---|
| F1 | `--no-routing` (straight legs) | Marked diagnostic. Also expected: `truth_n_colliding > 0` on E1 (exists in `test_routed_run_has_zero_colliding_segments…`). |
| F2 | `--no-truth-gate` | Marked diagnostic |
| F3 | `--crane-rule legacy` (voxel rule) | Marked diagnostic. A0 shows the thin-pole miss. |
| F4 | `--no-snap` and `--no-balance` | Flags are recorded in `score.json` (they are not unsafe, but must be traceable) |
| F5 | `--max-views`, `--time-budget-s`, `--mission-time-cap-s`, or a second-search ray budget that runs out | `partial: true` with reasons. Status is `partial`, never `ok`. |
| F6 | `--mode continuous` with a sensor where `motion_capable=false` (zivid_like) | The run is refused before capture (exists: `outputs/gate/zivid_continuous_rejected`) |
| F7 | `UnsafeRouteError` (force it with a plan built to collide) | Non-zero exit. No `score.json` with status `ok`. The run log is saved. |
| F8 | Placeholder values in safety-critical config keys (head, cable, chassis) | Listed in `placeholders`. A submission-mode run refuses to start. |
| F9 | A run where more than 10% of planned views are dropped as unroutable | The share is reported in `score.json`. The gate shows it next to coverage. |

### 4.3 False score reporting

| ID | Test | Pass |
|---|---|---|
| S1 | Re-score every T1 `cloud.ply` with the simple full `evaluate()` | Matches `score.json` within 0.5 pp (c3 and c100). Extends `test_bounded_score_matches_direct_evaluate` to the matrix outputs. |
| S2 | `score.json` records the PLY's sha256 and vertex count | The checker recomputes both. A mismatch fails. |
| S3 | Footprint is not a score. Search the summaries and reports for headline coverage. | Every `coverage_*` field comes from the scorer. `footprint_no_occlusion` and `covered_frac_planner` are labelled as upper bounds and never shown as coverage. **Today `covered_frac_planner` is 1.0 where the scored c100 is 0.45–0.54** (L_shape and tall_pole runs). |
| S4 | Planted clouds: (a) truth surface samples, (b) the same shifted 5 mm, (c) the same in a sensor frame, (d) an empty cloud, (e) (a) plus 50% points 0.2 m off the surface | (a) c3 ≥ 0.99. (b) c3 ≤ 0.2. (c) c100 ≈ 0. (d) 0.0, not null or NaN. (e) c100 is unchanged but `points_within_10mm` ≤ 0.55, which fails STD. |
| S5 | Points outside the hangar box, or NaN or Inf in the PLY | The PLY is rejected and the score is not written |
| S6 | Floor-contact exclusion | `exclude_floor_contact` and the number of excluded samples are written to `score.json`. Synthetic objects do not exclude anything silently. |
| S7 | Smoke-labelled scores | When `score_samples` < `scoring.samples`, `score.json` carries `smoke: true`, and the summary does not compare it with full-density runs |
| S8 | Same seed run twice (exists: `test_same_seed_reproduces`) | Identical PLY hash and score |

## 5. Known failures

Values are c100 for stop-and-go / continuous. "Before" comes from `prototype/outputs/safe_paths/*`. "After" comes from `prototype/outputs/fix1/*`, run after the planner-side safety fix (2026-12-18, see below).

| Test | Before | After | Threshold | Status |
|---|---|---|---|---|
| C2 table | 0.20 / 0.28 (underside 0.23) | 0.90 / 0.91 (underside 0.98 / 1.00) | ≥ 0.85, underside ≥ 0.85 | passes T1 |
| E1 L-shape | 0.45 / 0.54 | 0.79 / 0.81 | ≥ 0.90 | fails. About 12% of its area is floor contact, so the ceiling is about 0.89 until floor contact is excluded. |
| F1 tall pole | 0.46 / 0.61 | 0.78 / 0.81 (top 0.44 / 0.55) | ≥ 0.90, top ≥ 0.90 | fails. The top needs crane views of surface the search never sensed. |
| D1 cave | (no run) | 0.67 (stop) | interior ≥ 0.70, outer ≥ 0.90 | fails |
| Small cube (control) | 0.92 / 0.57 | 0.94 / 0.94 | — | at its ceiling (floor contact) |
| C3 flat plate | not found by search | not found by search | ≥ 0.95 | fails. The search does not detect a 2 cm plate (exit 2), and `summarize_run` still labels the run `ok`. |
| M2 / STD cloud honesty | rms point-to-mesh 161 mm (L continuous) | fix1: 206 mm (17% of points were floor). fix2 (floor crop): 0.9–1.3 mm on every run; `points_within_10mm` 0.93 (cave) to 1.00 | `points_within_10mm` ≥ 0.90 | passes T1 (smoke). Coverage changed by ≤ 0.003. |
| S3 planner self-report | `covered_frac_planner` 1.0 vs c100 ≈ 0.5 | measured after gates (e.g. L 0.87 vs c100 0.79); the pre-gate value is kept and labelled | labelled upper bound | fixed |
| F1–F4 | flags not recorded in `score.json` | unchanged | `submittable: false` | fails |

Planner-side safety fix (what changed):
1. Ground eyes must keep the ground head cylinder clear of sensed cells. The cylinder is 0.5 / 0.6 / 0.3 m, inflated by 0.3 m clearance plus a 0.15 m cell margin. Eyes are also rejected when sensed structure overhead or all around would hide an unseen underside or enclose the bot (`coverage_planner.ground_head_check`).
2. A rejected view is replaced by the same direction at 1.25 m or 1.5 m stand-off. Farther stand-offs never thin out views that were already safe.
3. Surface normals are signed towards the TLS station that measured each point. The old "largest dot over all stations" rule pointed most normals inward when stations sat on both sides of a face, and put eyes inside the object: 42 of 49 on a closed box test.
4. Truth-gate rejections dropped from 32/37 (table), 38/50 (L) and 11/25 (pole) to 0–3 per run. Collisions stayed at 0.

Floor crop (fix2, 2026-12-19, `prototype/outputs/fix2/*`):
1. `integration.fit_floor_plane` fits z = a·x + b·y + c to the live TLS returns that matched the empty-hangar survey (this run's sensor data, never truth). The fitted c was 0.3–0.4 mm on every smoke run (sim floor is z = 0).
2. `_CloudSink` drops points at or below plane + 10 mm (`cloud_crop.floor_margin_m`). `score.json` → `floor_crop` records the plane, the margin and `n_removed_floor`; without a plane the crop is off and says so (`off_or_no_plane`).
3. The old crop box could not do this: its floor follows the hangar bounds, which start at the slab bottom (z = −0.5 m).
4. Scores for synthetic objects still include floor-contact faces, which no sensor can see. Without them the cube scores c100 1.00 instead of 0.94, and the L-shape 0.87 instead of 0.81.

## 6. Harness additions these tests need

1. New `SYNTHETIC` entries and config `objects` rows: `thin_pole_x1`, `pole_line_x1`, `wing_x1`, `wing_low_x1`, `table_gap35_x1`, `open_tube_x1`, `mast28_x1`, `occluded_cube_x1`, `slot_plates_x1`, plus the G2 composite. All are box-only.
2. Per-part region labels (truth side only). Each part may carry a region tag such as `underside`, `te` or `interior`. `_bounded_score` reports c3 and c100 per region.
3. An `--object-pose yaw,dx,dy,tilt` flag applied inside `Simulator` (truth side), with the object rested on z = 0 after tilt.
4. `submittable`, `flags`, `smoke`, `ply_sha256` and `unobserved_regions` fields in `score.json`. A `diagnostic` status in `summarize_run`.
5. Oracle meshes (`hollow_box`, `cube`) accepted as `Simulator` objects for L4.
6. A `physical_clearance.audit_plan` call on the final plan of every mission, written to `score.json`.

## 7. T1 matrix for runs that work today

Only existing objects and flags. For use with `prototype/run_matrix.py`:

```json
{"defaults": {"seed": 11, "sensor_mode": "motioncam",
              "extra_args": ["--max-rays", "3000", "--score-samples", "20000"], "timeout_s": 60},
 "cases": [
  {"object": "table_overhang_x2",   "mode": "stop_and_go", "output": "C2_stop"},
  {"object": "flat_plate_x1",       "mode": "stop_and_go", "output": "C3_stop"},
  {"object": "hollow_side_cave_x2", "mode": "stop_and_go", "output": "D1_stop"},
  {"object": "L_shape_x2",          "mode": "stop_and_go", "output": "E1_stop"},
  {"object": "L_shape_x2",          "mode": "continuous",  "output": "M2_cont"},
  {"object": "tall_pole_x2",        "mode": "stop_and_go", "output": "F1_stop"},
  {"object": "tall_pole_x2",        "mode": "continuous",  "output": "F1_cont"},
  {"object": "L_shape_x2",          "mode": "stop_and_go", "output": "F1diag_norouting",
   "extra_args": ["--max-rays", "3000", "--score-samples", "20000", "--no-routing"]}
 ]}
```
