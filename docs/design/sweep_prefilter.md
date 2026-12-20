# Sweep pre-filter and ground hangar-map check

Server run aefec470 (787, 49 min) ended MISSION FAILED, and its audit found 5 ground contacts. This note covers both fixes.
Neither adds truth: the pre-filter uses sensed TLS cells, the hangar map and crane reach; the ground check uses the hangar map only.

## 1. search_move_unsafe (commit 02219f1)

**Cause.** `search_move_check` ran after the second-search sweep had flown (integration.py, `_run`). 7 of 268 poses and 8 of 267
segments failed it, and the mission was marked `search_move_unsafe`. The check uses only sensed data, so it can run while planning.

**Fix.** `sweep_prefilter` (integration.py) runs the same checks on the planned sweep poses (`_sweep_router`: head cylinder + cable
column on TLS cells, map cable clearance, crane reach, same margins). It walks the poses in flight order and keeps a pose only if
the pose is safe and the straight move from the last KEPT pose is clear. `run_search_pipeline` takes a new `pose_filter` and drops
poses before any ray is cast. The count is in `stats.sweep.n_poses_dropped_prefilter`. `search_move_check` is unchanged in
behaviour, so after the fix it finds 0 bad poses and 0 bad segments by construction.

**Poses dropped.** On cube and table (medium_h, second search, `--max-rays 3000`): 0 dropped (4 and 8 poses, all safe).
The 787 count is unmeasured here (no b787 run). On the server run it is at most the 7 bad poses plus poses behind a blocked move.

**Limit (shortcut).** Greedy walk, no detour routing. A stretch behind a blocked move is dropped until a pose is reachable from the last kept one.

## 2. Ground contacts with the hangar mesh (commit e71ae48)

**Cause** (from docs/design/b787_low_coverage.md): the end staging legs of ground4 (35.9, 32.4) and ground2 (-39.7, -34.7) sit in
hangar corners. `staging_eye_ok` checked ground units against sensed cells only. The TLS never saw the block at x 35.6-37.2,
y 24.5-33.6, z 0-5.

**Fix.** `Simulator.map_ground_clear(eyes, radius)` casts horizontal rays (12 directions, 4 heights above the map floor) out from the
position and in from a ring of `radius`, on the empty-hangar world (hangar map only). `radius` = chassis/wheels/mast reach
+ the ground clearance and planner margin (`planner_ground_body`). `staging_eye_ok` ANDs it into the ground branch, so it applies to
staging legs (every `step_m`), idle-unit parking (`add_idle_units`) and continuous route padding. It is plumbed as
`map_ground_ok` through `plan` and `separate_units`. Config switch: `routing.ground_map_check` (default on).
`add_staging` already tries other bearings when a spot fails, so corners are skipped.

**Not done.**
- Fix (a), clamping the staging radius inside the walls. Without a 787 run I cannot show the staging point still clears the work zone, so the radius is unchanged.
- Ground ROUTE legs (Router.ground_leg) still use the bounds box and sensed cells. The audit contacts were staging only.
- Step 3 (free voxels on safe sweep poses) was skipped.

## Tests (repo .venv, one at a time)

- New: `test_sweep_prefilter_drops_sensed_unsafe_poses_so_the_post_flight_check_passes` and
  `test_ground_staging_leg_through_a_hangar_map_only_block_is_refused` (a ground leg through a block only in the hangar map; the sensed-only rule passes it, the map rule refuses it).
- test_integration.py: 88 passed. test_unit_schedule.py + test_truth_independence.py: 20 passed.
- test_boundaries.py: 387 passed, 2 failed (the pre-existing flat_plate_limits.py / flat_plate_search_check.py main-guard failures).
- Cube (small_cube_x1) and table (table_overhang_x2), medium_h, `--second-search --max-rays 3000`: exit 0, QUALIFYING, separation verdict ok,
  `search_move_check` ok. On the table, ground4's START staging is None (no valid spot) and the unit stays tracked. That start point was not checked before the map term.
- No b787 run. The map check adds rays per staging sample; its cost on the 787 is untested.

Commits: 02219f1 (pre-filter), e71ae48 (ground map check).
