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
