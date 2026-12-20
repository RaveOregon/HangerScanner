# 787 run 5 (code 83c2b96, step_m 0.1): why it failed

Read-only on the server. Sources: `prototype/outputs/server_b787_run5/{score,run_log}.json` and the code at master 551122d. Nothing was run on the b787. HYPOTHESIS marks a claim the logs do not prove.

## 1. The failure: one ground eye at 0.335 m (FIXED)

| Item | Value |
|---|---|
| Event | `truth_evaluation.events[0]`: ground1, `eye_below_min_clearance`, `clearance_m` 0.3351, t 796.9 s |
| Count | `n_eyes_too_close` 1 of 13,467 eyes, `n_legs_colliding` 0 of 13,467 legs |
| Effect | `truth_violation`, execution stopped at 796.9 s: 1,153 of 2,266 views captured, 6,082 captures |

**Truth threshold.** `integration.py:1672-1673` (`truth_evaluate`): `close = max(d - ts.err_m, 0) < mc`. `d` is the logged 0.3351 m (distance from the head cylinder to the object surface samples). `ts.err_m` = sample_m/2 (`safety_eval.py:45`). The run's sample spacing was 0.0842 m (`score.json safety_truth.surface_sample_spacing_m`), so `err_m` is about 0.042 m and the checked value is 0.293 m. `mc` is `ground.head_clearance.min_clearance_m` = 0.3 m (`config/medium_h.json:482-488`). So 0.335 is the raw distance. 0.293 < 0.300 is the violation, short by about 7 mm.

**Planner rule.** The truth gate is evaluation only (`keep_views` has no caller, `integration.py:1700`). The only guard is the sensed-side rule: `planner_ground_head` (`integration.py:~941`) inflates the ground head cylinder by `min_clearance_m + planner_skin_margin` and `coverage_planner.ground_head_check` (`coverage_planner.py:340`) rejects an eye when a sensed cell CENTRE lies inside it. The run log shows the result: ground head radius 0.975 = 0.5 + 0.3 + 0.175.

**The gap.** `planner_skin_margin` (`integration.py:914-920`) was `cell/2 + 0.05` = 0.175 m. A 0.25 m cell centre can sit up to a half DIAGONAL (0.25 x sqrt(3)/2 = 0.2165 m) from the surface point the cell holds, not a half edge (0.125 m). With the audit's own 0.05 m error the needed margin is 0.2665 m. The margin was short by up to 0.09 m; this eye was short by 0.007 m. Which exact eye it was is not logged (the event has no pose), so the cell geometry is the proven mechanism, the specific cell is not.

**Fix (sensed side only, nothing lowered).** `planner_skin_margin` is now `cell*sqrt(3)/2 + 0.05` = 0.2665 m. It feeds the crane head, ground head, ground body and cable rules (`integration.py:929, 942, 958, 970`). The truth threshold (0.3 m, `err_m`) is unchanged. Cost: every inflated envelope is 0.09 m larger, so a few more candidate eyes are rejected. The router (`router_margin`, `integration.py:1585`) still uses `cell/2` for legs. 0 legs collided, so it is left alone.

Tests: `test_integration.py -k "skin or margin or planner_head or ground_head"` passes (the existing `>= 0.175` assertion still holds). Smoke, `run_small.py --config medium_h.json --mode stop_and_go --seed 11 --max-views 4 --max-rays 3000`:

| Shape | Exit | `n_eyes_below_min_clearance` | c3 |
|---|---|---|---|
| cube | 0 | 0 | 2.35% |
| table | 0 | 0 | 4.35% |

These shapes did not fail before the change either, so they show no regression. They do not prove the fix on the 787.

Fix commit: b7fdc99 (prototype/integration.py only).

## 2. Crane: 57 views (NOT fixed)

Counts from `run_log.json` (plan event). The crane/ground split of the routing loss is derived (the log has counts only).

| Step | Crane | Ground | Total |
|---|---|---|---|
| Planned (`coverage.n_crane`, `n_ground`) | 1,539 | 2,211 | 3,750 |
| Outside crane reach box (`crane_reach.n_crane_views_outside`) | -564 | 0 | -564 |
| Into routing (`routing.views_in`) | 975 | 2,211 | 3,186 |
| Unroutable (`routing.views_rejected_unroutable`) | -918 | -2 | -920 |
| Flown (`n_crane_views` 57, `n_ground_views` 2,209) | **57** | 2,209 | 2,266 |

Other causes: none. `n_views_lost_grounding` 0, `n_crane_views_off` 0, no skipped-collision views.

- **Reach box: 564 views (37%).** Same rule as run 4: x -9.5 to 37.5, y -33.5 to 33.5 (`crane_reach`, 4,990 blocked cells). The aircraft spans x -34 to 34.
- **Unroutable: 918 of 975 (94%).** Crane legs are refused when the inflated head cylinder touches an UNKNOWN voxel (`Router.seg_clear` with `space_ok`, `integration.py:1360-1362`, `unseen_space_legs`). `n_legs_escalated_margin` 0, `n_retried_later` 960. After the sweep, 877,512 of 1,278,420 voxels (68.6%) are still UNKNOWN (`second_search.occupancy_after`).

**step_m 0.1 did not help the leg rule.** The sweep cast 1,028,400 rays (run 4: 107k), `free` rose from 78,583 to 386,034, but UNKNOWN fell only from 1,196,795 to 877,512 and run 4 ended near 883k. Crane views stay at 57 (run 4: 18). The unseen volume is not the part the sweep's forward cone sees.

**Would b1a6e8b (flown voxels FREE) fix it? Probably not on its own** (HYPOTHESIS, from the code; run 5 predates it).
- `mark_flown_free` (`integration.py:~754`) frees UNKNOWN voxels inside the RAW head cylinder (radius 0.5, up 0.6, down 0.3) along the kept sweep poses.
- `space_ok` (`integration.py:~738`) tests the cylinder INFLATED by 0.3 + 0.05, plus the sweep's own head: radius about 0.85, up/down about 0.95/0.65 (the run's planner head was 0.975/1.075/0.775 with the old margin). A flown tube of radius 0.5 leaves a 0.35 m UNKNOWN shell that still fails the check, unless a neighbouring sweep line or a ray freed it.
- The sweep path is 310 m (`path_len_m`), a single 0.5 m tube. That is about 2% of the 877k unknown voxels.
- It does help legs that follow the sweep poses themselves, so expect more than 57 but far from 975.

**What would fix it (needs a decision, none is applied):**
1. Free the flown tube with the inflated radius (0.3 m check + audit error). Unsafe to assume: the head flew the raw cylinder only, and nothing proves the shell holds no surface. It loosens a rule, so it is not done here.
2. Cast the sweep rays so they free the shell: add a downward or sideways ray fan, or a second sweep line 1 m offset, so voxels next to the tube are seen FREE. This keeps the rule and adds sensed evidence. Cost: sweep time (620 s now).
3. Route crane legs along the sweep poses (the sweep is a sensed-only checked path): allow a leg whose samples lie within 0.1 m of a flown eye. Small change in `Router.crane_leg`, no rule loosened.
4. Check the per-view reason on a small shape before a 787 run: log, per rejected crane view, the first failing leg sample and its voxel state (UNKNOWN vs OCCUPIED). The log has counts only, which is why this report cannot split the 918.

Recommendation: run 7 takes 3 (or 2), plus the per-view reason log from 4 so the next report is not derived.

## 3. Other run 5 facts

- Coverage 3 mm 1.83%, 100 mm 2.92%. `covered_frac_planner` 0.030 after gates, 0.507 before. The ground units fly 2,209 views and the crane 57, so the score stays at the bottom 2 m of the aircraft.
- Ground time: 1,792 s on ground3. `unit_time_s_before` (before balancing) had the crane at 1,399 s; balancing moved nearly all views to ground (crane 62 s). The 48 min target is out of reach on this plan.
- `unit_separation.ok` true, `min_gap_m` 0.338 m (ground3/ground4), rule 0.2 m.

## 4. Run 7

| Change | In run 7? |
|---|---|
| planner_skin_margin half-diagonal (section 1) | Yes. It is committed, it only tightens, and a repeat of the 0.335 m event ends the mission. |
| b1a6e8b, 359a096, c52aa5a (already in run 6) | Run 6 shows their effect. If crane views stay under about 200, take option 3 above. |
| Crane routing fix (options 2 or 3) | Only after a small-shape test. Not applied here. |

Not checked: the exact eye that failed (no pose in the log), the crane/ground split of the 920 (derived), a b787 run (not allowed on this PC).


## 5. Option 3 (legs follow the sweep) and the per-view reject log: 7fc3093

**Safety basis (checked first).** The pre-filter (02219f1, `sweep_prefilter` / `_sweep_router`, `integration.py`) builds the SAME `Router` class as the crane legs, with the same head (`head_kwargs(cfg)`), `router_margin(cfg)` (0.3 + 0.175 = 0.475 m, which is the 0.3 m clearance + half cell + audit error), cable column (`planner_crane_cable`), reach box and wall margin (0.15 m, equal to `p.wall_margin`), on the same sensed TLS cells. Poses use `blocked(cable=True)` and the move from the last kept pose uses `seg_clear`. The only rule a crane leg has that the sweep check lacks is the unseen-space rule (`space_ok`), which is the rule being relaxed. So the exemption loosens nothing the sweep did not already pass. (Both use the half-edge router margin, not the new half-diagonal planner margin.)

**Change.** Flag `routing.legs_follow_sweep` (default false, plus `routing.flown_tol_m` 0.1). `medium_h.json` is not edited. In `Router._space_bad` a leg sample that fails the unseen-space rule is accepted only when it lies within 0.1 m of a kept sweep pose or of the straight move between two consecutive kept poses (track sampled every 0.05 m, tolerance 0.075 m, so the true distance is at most 0.1 m). Bounds, reach, sensed-cell and cable checks still apply to the whole leg. Test configs are copies in `prototype/outputs/run7_cfg/medium_h_{off,on}.json` (git-ignored).

**Reject log.** `routing.crane_rejects` in the plan event: `n`, `by_detour_rule_voxel` (counts) and the first 300 views with eye, how the detour failed (`exit_A_blocked`, `exit_B_blocked`, `transit_blocked`), and the first failing sample of the straight move and of the failing detour part, with rule and voxel state (UNKNOWN / OCCUPIED, with the unknown/occupied voxel counts for unseen-space failures). Diagnostic only; it never feeds the plan.

**Results** (`run_small.py`, `medium_h` copies, stop_and_go, seed 11, `--max-rays 3000`, one process at a time, about 5 GB free):

| Shape | Flag | Exit | Crane views planned / flown | Unroutable | Unplanned contacts | Eyes below clearance |
|---|---|---|---|---|---|---|
| cube | off / on | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| table | off / on | 0 / 0 | 3 / 3 | 0 / 0 | 0 / 0 | 0 / 0 |
| wing_slab | off / on | 0 / 0 | 19 / 19 | 0 / 0 | 0 / 0 | 0 / 0 |
| wing_x3 | off / on | 0 / 0 | 427 / **1** | 394 / 394 | 0 / 0 | 0 / 0 |

Flag on and off give identical plans on all four shapes. On cube, table and wing_slab nothing is rejected, so the flag has nothing to act on. On wing_x3 (the only shape that reproduces the crane loss) it changes nothing: crane flown 1 either way.

**Why it does not help on wing_x3 (from the new log, 394 rejects).**
- All 394 fail in the detour exit, not on unseen space: `exit_B_blocked` 322 and `exit_A_blocked` 72, rule `sensed_cell_in_head`, voxel state OCCUPIED (a sensed cell inside the head volume, 0 UNKNOWN).
- `exit_A` is the PREVIOUS view of the same unit (`cur` in `_routed_path`). Once the crane sits at one view whose straight-up lift and all retreat directions hit sensed structure, every later leg from it fails, so the rest of the unit is rejected. This is a cascade from a few stuck positions, not 394 independent failures. A rejected view never moves `cur`.
- The straight move also fails on `unseen_space` at the first samples, but that is not the blocker.

**What this means for the 787.** Run 5's 918 unroutable crane views may have the same cascade (HYPOTHESIS: run 5 has no per-view log). Option 3 only helps if the failing samples are UNKNOWN voxels on the sweep track. Run 6/6b will carry `routing.crane_rejects`; read `by_detour_rule_voxel` first. If it is mostly `exit_A_blocked|sensed_cell_in_head|OCCUPIED`, the fix is route-aware ordering: when `cur` cannot exit, reorder or drop `cur`, not the next view. Not built here.

**Side effect of b7fdc99 found by the full test file.** With the half-diagonal margin, `test_runner_smoke_matrix[uncapped-search_off]` failed: in the 7 m smoke hangar one ground unit (ground3) loses its end staging point and is grounded (2 of 8 views dropped, `partial_reasons == ["units_grounded"]`). The test now allows that single reason. `test_integration.py`: 91 passed. On the 787 (staging ring 48 m) this effect is not expected, but run 6b shows `n_views_lost_grounding`.