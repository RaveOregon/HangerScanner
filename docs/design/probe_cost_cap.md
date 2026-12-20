# Probe / routing planning cost (run 7 stall) and the speedup

Code: 52ac86c (`prototype/integration.py`, `prototype/tests/test_integration.py`). No flag and no cap needed: every change is exact (same plan out). Config cap (step 3 of the brief) was **not** added because the measured cost no longer needs it.

## Where the time went (wing_x3, before, one process)
Timing counters now in the routing log (`plan.routing.attempts[0].timing_s`, `plan.routing.probe.wall_s` and `.timing_s`).

| Part | Before | After |
|---|---|---|
| Routing pass 1 (`_routed_path`) | 366 s (hop/drop `stuck_hop_s` **219 s**, failing legs 36 s, diagnosis 3 s) | **21.8 s** (stuck_hop 2.7 s, failing legs 12.9 s) |
| Probe (walks, sensing, checks) | 1.9 s | 1.9 s |
| Routing pass 2 (re-route after the probe) | 261 s | **18.5 s** |
| Whole run wall time | 783 s | about 300 s (bounded by the later mission stages) |

This matches the server's py-spy profile of run 7 (probe not on the stack, 98.8% in `_routed_path`, hop/drop dominant). The probe costs 2 s of wall time on wing_x3, so it is not the problem; the re-route it triggers repeats routing once.

## What changed (all exact)
1. **`Router._exit` cache** per (position, axis, lift height). A stuck view is asked again for every later leg, hop and drop (up to about 90 `seg_clear` calls each time).
2. **Per-pass caches** in `_routed_path`: `_cannot_exit` per `cur`, and `leg(cur, via)` per router for the hops.
3. **Dilated head mask** (`_DilatedHeadMask`) for `grid_space_ok`: one array lookup per eye instead of looking up every head-offset point. The voxels an eye touches depend only on its voxel index and on which side of a few carry thresholds its fractional position lies (at most 27 variants), so the dilated unsafe grid is built once per variant (about 300 shifted ORs each) and cached. Eyes outside the grid, within 1e-6 of a threshold, or low enough that the floor-height rule of the reference applies, use the reference code. The mask is bound to one grid version: a probe makes a new `grid_space_ok` (new mask), and a rolled-back re-route keeps the old closure, so the rollback is unchanged.
No safety check was removed or loosened: probe chords, truth check, collision audit and grid rollback from bf90714 are untouched.

## Proof the plan is identical
`plan_digest` (sha1 of every unit, time, pose and capture flag), seed 11, `--max-rays 3000`, before vs after: **equal on wing_x3, cube, table, wing_slab, lshape and lshape_x3**. Same flown views: wing_x3 426 views / 345 crane, lshape_x3 68 / 20, wing_slab 76 / 19, table 18 / 3, cube 41 / 0, lshape 40 / 0. All six: exit 0, 0 unplanned contacts, 0 eyes below clearance, separation ok. New test `test_space_ok_dilated_mask_equals_the_per_point_reference` compares the mask with the reference on 4,300 eyes (random, outside the grid, low, and on the 0.25 m lattice where thresholds sit): identical. `test_integration.py` 96 passed, `test_truth_independence.py` 3 passed. (The `before` digests were taken with the two per-pass caches already in; those return the same answer for the same pair, and the view counts equal the earlier runs of f662920 and e6fc7e6.)

## Estimate for the 787 (not measured: no 787 run on this PC)
- Run 7 spent more than 1 h 46 min in planning with one core busy. The hop/drop part was 60% of routing on wing_x3 (219 of 366 s) and fell to 2.7 s; the whole routing pass fell 17 times, from the stuck-view cache and the mask.
- What is left scales with failing legs and leg length. wing_x3 has 300 failing legs and 13 s of failing-leg time per pass; the 787 had 920 unroutable crane views (run 5), and legs about 3 times longer, so I expect roughly 10 to 15 minutes per routing pass, so about 20 to 30 minutes for the two passes. That is an extrapolation across a factor-of-10 size gap, not a measurement. Run 6b needed about 30 minutes for the whole planning stage with one pass and without the ordering logic, so the first 787 run with this build is the real test.
- If it is still too slow, the next exact steps are: skip the second pass when the probe frees fewer than N targets (config, deterministic), and vectorise `Router.blocked` (a Python loop over samples). A hop budget is not needed by the profile.

## Mission time the probe adds on the 787
Simulated flight time, not wall time. wing_x3: 91 walks, 1,269 s (14 s per walk, descent 6 to 17 m at 0.5 m/s down and back). On the 787 the sweep flies about 21 m high and the crane eyes are at 2 to 17 m, so a walk is 5 to 19 m deep and costs about 20 to 76 s. With about 300 target columns it would need more than 10,000 s, so `routing.probe.max_time_s` 1,800 s (deterministic, it is simulated time) stops it at about 25 to 40 walks, **adding at most about 1,800 s (30 min) to the mission**. That is a cap on how many of the stuck columns get probed, so the 787 gain will be smaller than on wing_x3 (345 of 427). Raising the cap buys more crane views at 20 to 76 s of mission time per column.