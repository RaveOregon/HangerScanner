# Crane RTC360 review

**FIX FIRST.** Keep the crane TLS disabled for qualifying runs. The initial crane search bypasses the motion safety checks and its chosen corners fail the configured cable margin. Fine-scan predictions suppress fallback views even when a stop cannot deliver 3 mm coverage. I found no direct object-truth leak in station selection, credit or stitching.

## Scope and evidence

The files were untracked when review began. I reviewed code and results commit `205ab66`, design commit `2ec03c6` and wording change `19f7711`. **Patch** references below give line numbers in `prototype/experiments/results/crane_tls_integration.patch` itself. Other code references use `205ab66` unless marked otherwise. The integration is still a patch, disabled by default. I reconstructed its three files in memory, verified all three Git blob IDs against the patch and ran the guarded planning probes there. Only this handoff was written.

Measurements below are from small in-memory probes or identified worker logs. Manufacturer figures, calculations and modeling assumptions are separated. No aircraft or full mission run was started.

## Critical — crane search is outside the checked path

**`crane_tls_integration.patch:136–170,362–365`, `prototype/integration.py:258–263,2091–2096,2107–2136`**, `prototype/run_small.py:74–93,114–126`. The initial crane search selects corners using only empty-map point clearance, raycasts there, then adds seconds. The sweep check slices away the initial TLS stations. The scheduler, frozen-path collision check and final audit see the later plan. They cannot validate the first approach, inter-corner travel, handoff to the sweep or onward travel to fine staging. A successful detection or clean audit cannot clear those moves.

**Measured on the official empty hangar.** The floor is at z = 0, while `bounds_min[2]` is −0.5 m. The script passes height relative to this lower bound. The 2.5 m inset puts candidates at (±38, ±34). Distances below are exact nearest triangles on the hangar only. The last column uses the existing five-ray `map_cable_clear` with H's inflated 0.525 m radius (`prototype/integration.py:186–205,258–263,786–793`).

| Height label | Actual z | Nearest surface across corners | Point test passes before count cap | Cable passes |
|---|---:|---:|---:|---:|
| 1.5 m | 1.0 m | 0.85–1.00 m | 3/4 | 0/4 |
| 4 m | 3.5 m | 0.85–2.00 m | 3/4 | 0/4 |
| 8 m | 7.5 m | 0.587 m | 0/4 | 0/4 |
| 12 m | 11.5 m | 0.610 m | 0/4 | 0/4 |
| 16 m | 15.5 m | 2.00 m | 4/4 | 4/4 |

**Interpretation.** Nearby structure really does reject the two sampled high positions. “8 m+” is too broad. At a 5 m inset, the same 8 and 12 labels gave minimum distances 2.795 and 2.961 m, with 4/4 cable passes at both. These are candidate checks only. At the three selected 4 m corners a bare 0.05 m cable passed, so the failure concerns the required margin. Merely fixing the height origin is insufficient. At true z = 8 m the 64-ray estimator returned 1.44–2.02 m against exact 0.9974 m at all four corners (`prototype/simcore/__init__.py:80–89`).

**Fine path.** `crane_tls_integration.patch:195–205,221–227,243–263,291–299` with `prototype/integration.py:958–976,1049–1074,1432–1455` puts fine stops on crane0, applies sensed head/point/column tests, map cable and optional grid veto, and uses ordinary routing and separation when enabled. Arrival and departure hold the stop in place (`prototype/unit_schedule.py:76–112,253–279,371–393`). Ordinary routed legs check bounds and sensed obstacles, but the router has no map cable callback for intermediate samples. The sweep also checks map cable at eyes only (`prototype/integration.py:1310–1313`). Stop-and-go still permits routing off.

**Required change.** Use floor-relative heights and check the entire crane trajectory, including transitions, for swept head and cable clearance against the map and available observations, with all units represented during travel and dwell. Require a safe approach before entering unseen space. Reject unsafe paths before execution. Keep truth checks downstream. I rechecked the cable results with the local roof fix in `2d55340` (`prototype/collision_log.py:301–310,380–382`). The assumed M+ head envelope still needs validation for the inverted mount (`docs/design/crane_tls.md:51–54`).

## High — a predicted cell can erase needed fine views

**`prototype/crane_tls.py:11–23,56–61,191–215,234–247,293–302,345–352`**, `crane_tls_integration.patch:38–50,235,243–248,273–280`, `docs/design/crane_tls.md:143–144`. A single visible centroid marks an entire 0.25 m cell covered. All camera candidates lose those cells before routing. A later rejection removes the credit from the report but never restores the candidates. In a guarded 4 m square planning probe, one TLS stop took 256/256 cells. Forcing that stop out at the routing boundary left **zero views and zero post-gate coverage**. This was an injected rejection.

**Measured sampling error.** I called `credit_sets` and `capture_stop` at 6 mm with a horizontal plane, 0.25 m cell centres, exact normals, 0.4 mm radial noise and perfect pose. I queried nearest returns for 100,000 uniform surface samples (noise seed 11, sample seed 12). This isolates sampling before stitching, cropping or registration.

| Square | Centre range / incidence | Credited | Rays cast / requested | Within 3 mm |
|---|---|---:|---:|---:|
| 1 m | 8 m / 60° | 16/16 | 54,057 / 54,057 | 58.95% |
| 1 m | 8.6 m / 0° | 16/16 | 60,585 / 60,585 | 93.33% |
| 4 m | 4 m / 0° | 256/256 | 400,000 / 3,293,694 | 47.27% |

**Why.** Half a pitch bounds one coordinate. A square lattice's farthest point is pitch/√2 away. At each computed gate the nominal pitch is 5.2 mm, giving a 3.68 mm half-diagonal before noise. The simulator uses Fibonacci rays, so the square model is illustrative. At 8 m and 60° the 4.8 mm pitch stretches to about 9.6 mm along the slope. The 0.5 m near gate and inverted 30° blind half-angle follow the spec. The default 70° incidence cutoff is a heuristic. Optional `strict_slant` helps but leaves two-dimensional spacing, pose and ray thinning unbudgeted. A retained ray fraction f increases characteristic pitch by about 1/√f. A cap is a simulation limitation and cannot establish physical scanner performance.

**Self-occlusion.** `prototype/crane_tls.py:159–188,214` skips the first 0.5 m, ignores hits within 0.3 m of the tangent plane and treats unknown space as clear. With upward normals, cells at (0,0,0) and (0,0,0.30) and eye (0,0,4), both got credit. A front sheet can hide the rear cell. The actual simulator takes first hits (`prototype/simcore/__init__.py:52–70`). Capture also lacks the 0.5 m minimum-return filter and uses gate + 1 m as its cutoff (`prototype/crane_tls.py:350–352`, `prototype/integration.py:207–211`).

**Required change.** Use estimated gain for ranking. Reserve hard skips for conservatively supported area using projected spacing, pose uncertainty, density and visibility. Exclude only the source surface from occlusion, retain fallback views for uncertain cells and recompute residual demand after routing, before freezing the plan. Never use truth scores to recover coverage.

## High — pose is simulated, with no target solution or mount motion

**`crane_tls_integration.patch:9–16,187–192,312–314,322–344`**, `prototype/integration.py:91–117`, `prototype/config/medium_h.json:54,461–468,616–641`, `docs/design/crane_tls.md:41–42,152`, `prototype/estimation/__init__.py:22–31`. Neither search nor fine capture solves a pose from observations of identified targets. Survey nests and spheres have no configured coordinates. P1 assumes a nearest anchor at 20 m regardless of the station, target count, geometry or visibility. The formulas give 1.15 mm normal and 1.70 mm lateral, reduced to **1.539 mm per translation axis** and **0.005° per rotation axis**. One Gaussian rigid perturbation is shared across a fine stop. At 8 m one rotation component contributes about 0.70 mm laterally. TLS is flushed separately, so no block registration refines it. Credit ignores this pose uncertainty.

`prototype/crane_tls.py:270–273,330–351` assumes exactly vertical inversion through a stationary scan. A 10 s wait models elapsed time only. No residual sway, within-scan movement, mounting tilt or drift is applied. Initial search assumes exact repeatable world stations for live/reference scans (`prototype/integration.py:328–362`). Require measured target geometry and a failure path for weak registration, or explicitly bound the pose and motion assumptions before using the 3 mm claim.

## High — the timing comparison changes with resolution and route

**Manufacturer figures.** [Leica RTC360 specifications, p. 2](https://entertainment.leica-geosystems.com/wp-content/uploads/2024/09/Leica-RTC360-DS-872750-0422-en-LR.pdf#page=2) give 360° × 300° view, 0.5–130 m nominal range and up to 2 million points/s. At 10/20 m radial noise is 0.4/0.5 mm and 3D point accuracy is 1.9/2.9 mm under the specified conditions. These describe different errors. Inverted tilt accuracy is specified within ±10° inclination. The sheet's sub-two-minute figure includes HDR at 6 mm. The [RTC360 manual, p. 46](https://www.manualslib.com/manual/2569203/Leica-Rtc360.html) estimates the following scan-only durations.

| Setting at 10 m | Pitch at 8 m | Code gate | Manual dome | Code dome / stop | Manual dome + assumed 18 s |
|---|---:|---:|---:|---:|---:|
| 12 mm | 9.6 mm | 4.33 m | 25 s | 60 / 78 s | 43 s |
| 6 mm | 4.8 mm | 8.67 m | 50 s | 60 / 78 s | 68 s |
| 3 mm | 2.4 mm | 17.33 m | 100 s | 60 / 78 s | 118 s |

**Model assumptions.** `prototype/crane_tls.py:68–101,235–243,305–315` validates against an estimated 30–120 s band (`prototype/config/sensor_models.json:237–264`). It rejects 25 s and reports 6 mm reference spacing at every setting. At 3 mm even the code's own idealized 130.27 M points take ≥65.1 s at peak rate. Use per-setting times and separately label the 10 s hung settle and 8 s overhead.

ONE uses the crane for both phases. TWO keeps a separate ground search unit. The three search stations cost **679.96 s** in ONE, comprising 3 × (10 + 30 + 60 + 8) and 177.98 m at 0.5 m/s. Ground search is a flat 120 s. The coarse pass visits all stations before ROI passes, which can number zero to four (`prototype/integration.py:39,373–400`). The model assumes one traversal and one ROI per station. Specify whether ROI is a new acquisition requiring revisits or processing of retained data. No initial lift or handoff is charged. Fine greedy uses straight chords and zero first travel by default. The integrated model (`prototype/integration.py:1224–1264`, `crane_tls_integration.patch:291–299,362–365`) charges routed lengths and dwell, still at one speed. A 3 m pure lift takes 6 s there versus 20 s at the configured 0.15 m/s hoist speed (`prototype/config/medium_h.json:417–455,912–917`). Use comparable routed schedules before drawing a speed conclusion.

**Decision evidence.** `docs/design/crane_tls.md:12–17,94–102` uses the 560 s search difference to choose TWO. That is a fixed model difference. Actual simulated total deltas for ONE 4 m versus TWO were 571.5, 587.6, 534.2 and 560.0 s for cube, table, L and pole (`prototype/experiments/results/crane_tls_measure_base_one_two.json:24–69,120–167,191–238,263–310`). Every small-shape row with a fine TLS stop exited 11, including ONE low (`prototype/experiments/results/crane_tls_measure_onelow.json:25–97`). The older roof audit was in use for the original measurements. Rerun qualifying small controls before relying on the contact counts or the TWO recommendation. The projected 58 stops exceed the shipped cap of 40 (`crane_tls_integration.patch:14`, `docs/design/crane_tls.md:119–126`). The saved large-scene JSON contains two exit-4 memory failures and no plan statistics (`prototype/experiments/results/crane_tls_measure_aircraft.json:1–22`). The projection cannot be reproduced from that file.

## Medium — detection agrees only in the tested low positions

`prototype/experiments/results/crane_tls_search.json:3–80,83–133,136–213,216–293,296–373,376–453` shows the same **5/6** found flags for ground 1.5, inverted 1.5 and inverted 4, three stations each. All 15 successes report 0.999–1.000 truth-box overlap. The overlap denominator is truth volume, so oversize boxes escape penalty. Counts differ, e.g. cube 4,415 versus 4,544. All twelve 8/12 rows are station errors before detection. The script uses one seed with variant-specific streams, a full-sphere ground baseline and an inverted mask for crane (`prototype/experiments/crane_tls_search_check.py:24–50,58–69`). This establishes limited agreement. It cannot validate coverage or robustness. The height cap claimed in `docs/design/crane_tls.md:66–69` is contradicted by the 16 m probe.

**Shared flat-plate failure.** Replaying the coarse stage in memory with the script's seed 11 and 150,000 rays gave **one foreground return in each case**, below the three-point minimum. At 600,000 rays counts were 2/2/4 respectively and inverted 4 triggered coarse detection. The 2 cm plate survives the ray-change filter on these hits. The floor cutoff here is −0.45 m, so it does not explain these misses (`prototype/integration.py:139,351–362,381–386`, `prototype/planner/__init__.py:107,127,157–158`). Test an adaptive second pass for sparse changes against empty-floor controls. Report failed station setup separately from search misses.

## Medium — integration and reporting defects

- **Working-tree conflict.** The exported patch passes `git apply --check --cached` on the committed index and preserves gain-per-second planning. Against the live tree, `git apply --check` failed at `prototype/integration.py:920` (`crane_tls_integration.patch:216–248`). Merge with the ongoing `space_ok` and `unseen_space_legs` work. The measurement script requires the patched config block (`prototype/experiments/crane_tls_measure.py:79–87`).
- **Counts mix sensor types.** `crane_tls_integration.patch:277–280` subtracts all retained views from camera-only views and gives TLS poses to camera frontier credit (`prototype/coverage_planner.py:774–789`). The plane probe reported −1 dropped. `prototype/experiments/results/crane_tls_measure_base_one_two.json:263–285` records 96/96 credited cells, densities 0.23/0.11, c3 = 0.0831, exit 11 and two unplanned contacts. This failed diagnostic mixes capped sensors and cannot isolate hardware accuracy. Count planned, routed, attempted and nonempty TLS stops separately. `prototype/experiments/crane_tls_measure.py:45–66` subtracts planned stops from routed captures and reports a normal no-plan miss as `StopIteration`.
- **Configurable early stop.** `prototype/crane_tls.py:231–240` breaks when the highest rate fails the cell minimum. With minimum 8 cells and 0.05 cells/s, 7 cells here beat 8 cells 10 m away at 0.5 m/s. The returned order was empty although the farther stop qualifies. Filter by gain before ranking. At default 0.5 cells/s and 78 s the rate threshold already needs at least 39 cells.

## Truth boundary and test coverage

**Pass for the reviewed data flow.** `prototype/crane_tls.py:105–155,191–215,276–302` uses sensed centroids, normals, station observations and map predicates. `crane_tls_integration.patch:154–155,195–205,322–344` with `prototype/integration.py:2127–2136` uses empty-map clearance, checks truth after freeze and converts ray returns to scanner coordinates before stitching with a perturbed pose. No object STL, live clearance, oracle or `actual_pose` feeds placement, credit or cloud transforms. The search script (`prototype/experiments/crane_tls_search_check.py:38–50`) reads object bounds only after detection for scoring. Search still assumes perfect localization.

**Verification.** Repo .venv, bytecode and pytest cache disabled, 7/7 passed in `prototype/tests/test_crane_tls.py` with 7.41 GiB free at launch. The first six check real behavior including gates, a distant occluder, plate coverage, candidate veto, travel, stopping and fake-plane density (lines 34–141). The noise upper bound accepts zero noise, the five-cell greedy set is already covered, and lines 144–149 only scan source strings. The default truth suite uses Small and observes `sim.capture` (`prototype/tests/test_truth_independence.py:52–75,87–139`). I reused its truth-denial guard for the TLS-enabled in-memory plan. I did not run that full suite.

**Highest-value missing regression.** Force an actual TLS stop with fixed sensed observations, a close occluder and an unsafe cable crossing between clear endpoints. Replay with moved hidden geometry and truth forbidden during planning. Verify identical decisions, safe rejection or detour, restored fallback coverage after a dropped stop, and no emission from rejected stops. For a retained stop compare predicted support to sampled 3 mm coverage under slant, ray caps and a known pose perturbation. Verify that changing only logged truth poses leaves the output cloud unchanged. Include the initial search route in the safety assertion.

STATUS: DONE
