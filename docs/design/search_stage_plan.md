# Small second search stage: coarse crane upper-surface search, then replan

Status: design only. No code changed. Hardware-independent: every number below is a parameter read from `prototype/config/small.json` or a sensor spec, never a product choice.

Inputs read: `prototype/coverage_planner.py`, `prototype/planner/__init__.py`, `prototype/integration.py` (`search`, `plan`, `run`), `prototype/experiments/oracles.py`, `docs/design/small_round1_review.md`, `docs/design/visibility_small/README.md` and its JSON.

## 1. Problem

`plan_coverage_views` builds candidates only from cells the TLS search sensed (`cells[nv] + normal * standoff`). TLS stations sit at z = 1.5 m (`tls_stations`, `height=1.5`) in the four hangar corners. From there the tops of the fuselage and wings face away from every station, so they produce no cells and no candidates. Fewer or better views from the same cells cannot fix this. Visibility ceilings agree: top faces of the 787 gain only +0.7 pp from the ground layer, and crane+fixed sees 59% of the 787 at most.

The 24.7% / 33.2% baseline is also not a final result. The capture loop hit its 420 s wall-clock cap (`truncated`), and the pixel grid was capped by `max_rays=20000` (about 5 mm pitch, so 3 mm coverage is capped by sampling, not planning). Treat both numbers as "truncated, reduced-resolution" only.

## 2. Assumptions (flag if wrong)

1. The crane head carries the fine sensors (2 units) on a rigid trolley mount. It can hold a sensor pointed straight down (nadir) and tilted. A coarse search uses one of the fine sensors in a wide, low-density mode, OR a head-mounted ranging unit. This doc names it "crane search sensor" and sizes it with parameters: `range_max`, `fov`, `rays_per_s`. If the fine sensor is used, its range (1.6-1.7 m) is far too short for search from above the aircraft. So the design assumes a long-range ranging mode on the crane head (parameter `crane_search.range_m`, default 30 m, `sigma_mm` default 25, same class as `search_lidar`). If Small has no such unit, section 9 is the fallback.
2. The crane can move at `crane.speed_mps.base` = 0.5 m/s (0.2 to 0.67 sweep), hoist 0.15 m/s, and needs `settle_s.rigid.base` = 5 s only for a fine stop. A continuous coarse sweep does not stop.
3. The hangar bounds and ceiling height are known (`known_hangar`). The object bounding box and sparse cloud come from the TLS search (`found`).
4. Crane pose during the coarse sweep is the commanded/estimated pose. Coarse search tolerates error of several cm. No `actual_pose` is read.
5. The simulator already raycasts (`sim.tls_scan`). A crane search scan can reuse that path with a different origin per ray block. This is the only simulator change needed, and it is truth-side.
6. Aircraft top is below the crane head travel envelope. The crane can fly above it with `min_clearance_m` = 0.3 m plus the keep-clear margin in section 6.

## 3. Pipeline

```
TLS search (existing) -> found.points, bbox
   -> Stage 2a: build search occupancy grid from TLS points + hangar
   -> Stage 2b: plan coarse crane sweep over bbox (lawnmower at height H_s)
   -> Stage 2c: run sweep, ray-cast, update occupancy, merge into search cloud
   -> Stage 2d: classify unknown/up-facing frontier cells, generate candidates
   -> existing plan_coverage_views on the merged cloud (+ new candidate source)
   -> existing balance/path/capture/stitch/score
```

New code sits in two places only: a new module `prototype/search_stage.py` (planner side, estimated data only) and a call in `integration.run` between `search` and `plan`. `coverage_planner.plan_coverage_views` gets one optional argument (`frontier_cells`), nothing else changes.

## 4. Stage 2a: occupancy grid

- Voxel grid over `found.bbox` padded by `pad_m` = 3 m horizontally and up to the ceiling minus 1 m vertically. Voxel size `v_occ` = 0.5 m (parameter; 0.25 m if memory allows). The 787-class box is about 70 x 65 x 20 m at 0.5 m = about 5.7M voxels, 1 byte each. Fine.
- States: UNKNOWN (0), FREE (1), OCCUPIED (2), plus a per-voxel up-facing flag.
- Seed from TLS: each TLS return marks its voxel OCCUPIED. Voxels along each TLS ray from station to return are FREE (3D DDA, same walk as the update below). Rays that hit nothing within range mark FREE to range.
- Hangar walls/floor/ceiling are known: voxels outside bounds are BLOCKED and never become candidates.

## 5. Stage 2b: coarse sweep, poses and path

Goal: expose every upward-facing and wing-top surface with a downward or oblique look, at low point density.

Poses (parameters in brackets):
- Search height `H_s` = max(z of found.bbox_max) + `clear_above_m` (2.0 m) but below ceiling minus 0.5 m. Because `found` is the TLS foreground and TLS never sees the top, `bbox_max.z` is an underestimate. Use `z_top_est = max(found.bbox_max.z, TLS_top_slope_extrapolation)`. Simplest safe rule: `H_s = min(ceiling - 0.5, bbox_max.z + 4.0)`. Then verify with step 2c: any OCCUPIED voxel found above `H_s - clear_above_m` aborts the sweep leg and raises the plan (see section 6 rule K3).
- Lawnmower lines along the longer bbox axis (fuselage axis). Line spacing `s = 2 * (H_s - z_ref) * tan(fov_half) * (1 - overlap_search)`. Use `overlap_search` = 0.3, `z_ref` = estimated surface height. Example with `fov_half` = 30 deg, 8 m above surface: swath about 9.2 m, spacing about 6.5 m. Add one extra line at each wingtip side (bbox pad) so wing edges are crossed.
- Two orientations per pose: nadir, and one fore/aft oblique (tilt 35 deg) on the return leg, so vertical surfaces and trailing edges seen at grazing angle in nadir are also hit. Optional third leg over the tail fin if `bbox z span` is large.
- Speed: continuous at `crane.speed_mps.base` (0.5 m/s); no settle. Capture rate `f_search` = 10 Hz (parameter), so along-track spacing is 0.05 m at 0.5 m/s, finer than needed. Thin to 2 Hz block rate if the ray budget (below) binds.
- Pre-flight: the crane starts from its home, runs the lines in boustrophedon order, and returns. Both fine crane units do not sweep together by default: unit crane0 sweeps the first half of the lines, crane1 the second half (disjoint bbox halves, x-split like `_order`), to halve time. If only one head carries the search sensor, use one.

## 6. Collision and keep-clear constraints

K1. Crane eye >= `min_clearance_m` (0.3 m) from every OCCUPIED voxel, plus `search_clear_m` (2.0 m) vertical keep-clear above the highest known occupied voxel within 3 m horizontal. Larger than the fine value because the sensed top is incomplete.
K2. Never descend below `H_s` during the coarse sweep. All motion is horizontal at constant height. Hoist moves only at the start and end, outside the bbox footprint.
K3. Reactive abort: before each segment, check the swept volume (head box + `search_clear_m`) against OCCUPIED voxels from stage 2a plus voxels added in 2c. If a new occupied voxel lies within the volume, stop the leg, raise `H_s` by 1 m (up to ceiling - 0.5), and resume. If `H_s` hits the ceiling limit, skip the leg and log `leg_skipped_ceiling`.
K4. Wall margin: reuse `p.wall_margin` (0.15 m) and `wall_margin` + 0.5 m for the search lines.
K5. Ground bots stay parked at the start positions (outside bbox + 2 m) during the sweep. No ground motion in this stage. Crane search and ground fine capture do not overlap in time in the first version.
K6. The crane column rule in `plan_coverage_views` ("no sensed point above the eye") stays, but now runs on the merged cloud, so it is no longer decided by missing data (it rejected sensed cells under unsensed tops).

## 7. Coarse ray budget

Total rays `R = f_search * T_sweep * rays_per_frame`.
- T_sweep example: bbox 70 m x 65 m, spacing 6.5 m -> 10 lines x 70 m = 700 m plus 9 cross-legs of 6.5 m = 760 m. At 0.5 m/s that is 1,520 s (25 min) for one head. Too long (see section 8).
- Reduce: raise speed (`speed_mps` sweep value 0.67), widen swath (higher `H_s`, wider fov), split between two heads, and shrink the bbox to the aircraft footprint plus 2 m. Example: aircraft 57 m x 60 m bbox at 0.67 m/s, two heads, swath 12 m: 5 lines x 57 m = 285 m + cross = 330 m per head-pair = 330/2/0.67 = about 250 s. Parameters decide; the implementation prints the real number.
- Per frame: `rays_per_frame` = 2,000 (parameter; start at 2k, test 500 to 10k). Surface sample spacing at nadir from 8 m with a 60 deg full cone is about 8 * 2*tan(30)/sqrt(2000) = 0.2 m. That is coarse on purpose: the goal is occupancy and normals at 0.25-0.5 m, not accuracy.
- Hard cap: `search_ray_budget` = 5M rays per mission (parameter), and per-sweep wall clock cap `search_wall_s` = 120 s in the simulator. If the cap hits, log `search_partial=True` and stop at a full line boundary, never mid-line. A partial search must mark the final score partial (reuse `result["partial"]`, add reason `search_budget`).
- Memory: ray-cast in blocks of 50k rays, and discard points once voxel-updated (keep only hit points downsampled to `v_occ/2` for normals).

## 8. Time cost

Add to `serial` overhead and to path time:

| term | formula | note |
|---|---|---|
| sweep time | `L_path / speed` | 250 to 1,500 s; target under 300 s with two heads |
| hoist | 2 * (H_s - z_home) / 0.15 | 20 m up and 20 m down = 270 s worst case; reduce by keeping home near H_s |
| occupancy update + replan | measured wall clock, counted as `plan` serial cost | target under 60 s |
| fine capture | existing path time, hopefully less than 80.6 min because views now cover tops with fewer wasted views | measure |

Time cap: Small has a mission budget (48 min target in project notes). The search stage must be logged as its own term `t_search2_s` in `result`, added to `total_time_s`. If `t_search2_s` > 10% of total, flag to the user.

## 9. Stage 2c: occupancy update from the sweep

For each ray block from sweep pose `T_i` (estimated pose):
1. World ray endpoints from `capture_world_points`-style transform (estimated pose only).
2. 3D DDA walk from origin to hit: voxels before hit -> FREE (only if currently UNKNOWN or FREE), hit voxel -> OCCUPIED.
3. No-hit rays: walk to `range_max`, all FREE.
4. Log-odds with clamping (`l_hit` +0.85, `l_miss` -0.4, clamp +/-3) so a single noisy return does not flip a voxel. Occupied threshold 0.5.
5. Store per OCCUPIED voxel the mean hit point, hit count, and accumulate a normal from PCA over 3x3x3 neighbours (reuse `estimate_normals`, with `viewpoints` = the sweep poses so normals face the sensor, the same sign rule as now).
6. Mark `up_facing` where `normal.z > cos(up_angle_max)` (default 60 deg, so `normal.z > 0.5`).

Merged cloud for the planner = TLS foreground + sweep hit points, deduplicated at `v_occ/2`.

## 10. How upper surfaces become candidates

New function `frontier_candidates(occ, found_bbox, standoff, ...)` in `search_stage.py`. Two sources, both from estimated data only:

A. Observed-but-unrefined cells: the merged cloud now holds top and wing cells. The existing candidate code (eye = cell + normal * standoff, aimed at the cell) works unchanged on them. For up-facing cells the eye is above the surface, so the crane branch applies. The column rule (K6) now sees the top itself as sensed, so it only rejects an eye that has sensed points above it, which is correct.

B. Unknown frontier: UNKNOWN voxels adjacent to OCCUPIED voxels and to FREE voxels in the upward direction. These are surfaces the sweep may have missed (shadowed by a wing, under the fuselage-wing join). For each frontier voxel:
   - Candidate eye = voxel centre + z * standoff, aim straight down (nadir), and 4 obliques at 35 deg off nadir (N/E/S/W). The crane branch only.
   - Accepted if inside hangar, >= min_clearance from OCCUPIED, K1 vertical keep-clear, and the line of sight from eye to aim is FREE in the occupancy grid (DDA test). UNKNOWN voxels on the line count as blocked for the first version (conservative).
   - These candidates carry a `prior_gain` credit of one cell, so they are only chosen if an actual capture there is plausible; the greedy still maximizes new covered cells.

C. After the fine captures: a replan pass is not in the first version. Optional later: after the first N fine captures, update occupancy again and recover remaining frontiers (loop with `max_replans` = 1).

Output: `CoveragePlan.views` as now (ViewPose with unit "crane"), plus stats: `n_cells_from_sweep`, `n_frontier_cells`, `n_frontier_candidates`, `n_up_facing_cells`, `up_facing_covered_frac`.

## 11. Implementation steps (order matters)

1. **Baseline first (no new code).** Run the current planner on the 787 with a full, un-truncated capture: `time_budget_s=None`, `mission_time_cap_s=None`, seeds 11, 23, 37. Record planned vs captured counts (`n_planned_*`, `n_captured_*`), `capture_truncated`, `partial`. This is the valid "before" number.
2. **Native resolution diagnostic P0** (section 12).
3. Add `prototype/search_stage.py` with `OccupancyGrid` (seed, ray update, normals, frontier), `plan_sweep(found, hangar, cfg)` (lines, heights), and `frontier_candidates`. Pure numpy/scipy. It reads `found`, `known_hangar`, captures and config only. No mesh, no `actual_pose`.
4. Add a simulator call `Simulator.search_scan(origin, dirs, rng, sigma, range)` that wraps the existing `tls_scan` (truth side only). No other simcore change.
5. In `integration.run`: after `search`, call `search_stage.run(...)`, append `{"event": "search2", ...}` to `log` with the metrics in section 13, and pass the merged points as `found.points` plus `frontier` to `plan`.
6. In `coverage_planner.plan_coverage_views`: add `frontier_views=None`; concatenate those eyes/aims before the feasibility filter. Behaviour with `None` is identical to today (regression test).
7. Add the config block `search_stage` to `small.json` (every number in sections 5 to 8 as a key; no hard-coding).
8. Extend `test_boundaries.py` coverage to `search_stage.py` (no STL import, no `actual_pose`).
9. Run the oracle tests (section 14), then the 787 runs (section 15).

## 12. P0 / native-resolution diagnostic plan

Purpose: split the loss into planner loss, search loss, resolution loss and pose loss before judging the new stage.

Runs (787, seeds 11/23/37, un-truncated, stop-and-go to avoid motion terms):

| id | pose scenario | max_rays | search stage | what it isolates |
|---|---|---|---|---|
| D0 | P0_perfect | native (~2M px) | off | planner ceiling with no pose or pixel error |
| D1 | P0_perfect | 20000 | off | pixel-grid cap effect (D0 minus D1) |
| D2 | P1_tls_targets | native | off | pose error effect (D0 minus D2) |
| D3 | P0_perfect | native | on | search-stage gain, no noise |
| D4 | P1_tls_targets | native | on | realistic gain |

If native raycast is too slow for the whole 787, run D0 and D3 on a view subset: top 200 views by planner gain, plus a separate native-resolution run on a 5 m x 5 m patch of fuselage top, and extrapolate with the patch result clearly labelled.

Report per run: coverage at 3 mm / 100 mm, `partial`, planned vs captured views, `covered_frac` (planner-predicted) next to scored coverage, up-facing coverage (section 13). Differences under 1-2 points across seeds are noise; require 3 seeds.

Also report the "45% of sensed cells have no feasible view" split: reject counts per rule (bounds, clearance, crane column, incidence) from `plan_coverage_views`. Add these counters to `stats`. Only counters; no behaviour change.

## 13. What the implementation must measure

Per run, in `log` / `result`:
- `search2`: sweep path length m, time s, number of lines, rays used, voxels seeded/updated/occupied/free/unknown, wall clock, abort and raise events, `search_partial`.
- Upper-surface knowledge (planner side, no truth): count of up-facing occupied cells before and after the sweep.
- Truth-side (evaluate only): coverage of mesh faces with `normal.z > 0.5` at 3 mm and 100 mm, split from side and underside faces. Also report the fraction of those faces within 0.25 m of any search-cloud point ("search recall"), and the fraction of top faces that have at least one planned view covering them ("plan recall").
- Candidates: `n_candidates_raw` -> after each feasibility rule, from sweep cells vs frontier.
- Views: n_crane, n_ground, unit time per unit, makespan, `t_search2_s`, total time.
- Collisions: `n_skipped_collision`, sweep abort count, min clearance seen during the sweep (truth-side, from simcore clearance).
- Planned vs scored: `covered_frac` vs scored coverage.

## 14. Oracle acceptance tests

Run on `experiments/oracles.py` objects placed in the hangar (scale as the synthetic cases), P0_perfect, native resolution, seed 11. Truth side only for scoring.

| test | object | pass criterion |
|---|---|---|
| O1 top recovery | `cube` (needs a top the TLS at 1.5 m cannot see if scaled to 3 m) and `tall_pole` | With search off: top face coverage at 100 mm below 20%. With search on: at least 95% at 100 mm. Proves the stage fixes the stated gap. |
| O2 flat control | `flat_plate` | Search on does not lower coverage; at least 99% at 100 mm; fine view count not more than 1.2x search-off. |
| O3 wing-like overhang | `table_with_underside` (scaled x2) | Top plate at least 95% (100 mm); underside not lower than search-off (the stage must not hurt ground planning); K3 never fires incorrectly. |
| O4 curved | `cylinder` | Side and top coverage at 100 mm at least 95%; normals on the top cap within 15 deg of +z (check `up_facing` flags). |
| O5 no-go cavity | `hollow_box` | Cavity not counted; no candidate eye inside it; no crash; coverage of outer surface at least 99%. |
| O6 keep-clear | `tall_pole` taller than `bbox_max.z` estimate | Sweep aborts or raises `H_s`; min truth clearance >= 0.3 m in 100% of sweep poses; zero collisions. |
| O7 budget | any | A sweep with `search_ray_budget` set to 1% of normal returns `search_partial=True` and the final result is marked `partial` with reason `search_budget`. |
| O8 boundary | all | `test_boundaries.py`: `search_stage.py` has no mesh/STL import and never reads `actual_pose`. |
| O9 regression | all | `frontier_views=None` and search off gives views identical to the current planner (same seed). |

Gate: O1, O6, O8, O9 must pass before any 787 run counts.

## 15. 787 acceptance (after oracles pass)

Seeds 11, 23, 37, un-truncated, D4 setting versus the valid baseline from step 1:
- 100 mm coverage rises by at least 15 points, or the top-face coverage rises by at least 40 points (sign of the fix).
- Zero collisions in the sweep; `t_search2_s` at most 10% of total time or flagged.
- No score is reported as final if `partial` is true.
- State the result with the 3-seed spread. A gain under 2 points is noise.

## 16. Failure cases

| failure | symptom | handling |
|---|---|---|
| `H_s` too low, tall tail | abort K3 fires repeatedly | raise to ceiling - 0.5; if still blocked, skip that leg and log |
| Search sensor range too short at `H_s` | tops not hit (`up_facing` count unchanged) | lower `H_s` as far as K1 allows; else fallback |
| Dark/specular top, dropout | holes in sweep cloud | frontier rule B makes candidates over holes; count `n_frontier_cells` |
| Low-density sweep misses thin parts (antenna, tail edge) | thin items absent | oblique leg and frontier candidates; report as known limit |
| Pose error of several cm on the crane | smeared occupancy | `v_occ` 0.5 m absorbs it; log pose error |
| Grazing wing tops at >60 deg incidence | cells rejected at the planner | frontier candidates use nadir and 35 deg obliques; report incidence rejects |
| Sweep time too long | `t_search2_s` over 10% | wider swath, higher speed, two heads, smaller bbox |
| Bad bbox from TLS (underestimated) | sweep misses a wing tip | pad bbox by 25% (as the ROI pass does) and add pad lines |
| Frontier flood (UNKNOWN everywhere) | thousands of candidates | cap `max_frontier_candidates` (default 5,000), keep those with highest unknown-neighbour count |

## 17. Fallback if coarse search does not improve coverage

Decision rule: if D4 does not meet section 15 on 2 of 3 seeds, do not tune further in Small. In order:
1. Check the cause with the section 13 recalls. If search recall is low, the sensor or height is the issue; if search recall is high but plan recall is low, the candidate/feasibility rule is the issue.
2. Plan-recall issue: relax the crane column rule (K6) only, and rerun D4. Log the reject counters.
3. Search-recall issue: replace the crane sweep with a bbox-driven synthetic top pass: views on a regular grid over the bbox at `z_top_est + standoff`, nadir, no sensed-cell input (the old grid planner idea), run with the sweep abort rule. This is blind but cheap; its coverage is the lower bound.
4. If both fail: flag to the user that Small cannot reach the top surfaces with the current layout. Options to put to the user (not decided here): a raised/overhead search position, a longer-range crane-head search unit in the layout, or move the top surfaces to Medium scope.

## 18. Not done / unchecked

I did not run any code, scorer or simulation. Time and swath numbers are worked examples from config defaults and assumed hangar/aircraft sizes (the 70 x 65 m bbox is an assumption; use `found.bbox`). The existence of a long-range crane-head search unit in Small is an assumption (section 2.1) that needs a user decision.
