# Sweep pre-filter v2: flown voxels, staging clamp, ground route legs

Follow-up to docs/design/sweep_prefilter.md (83c2b96). Three separate commits, none pushed. No b787 run was made, so none of the
787 effects below are measured. All three use the hangar map or sensed data only; no margin was loosened.

## 1. Flown sweep voxels are FREE (b1a6e8b)

`grid_space_ok(..., flown_eyes)` and `mark_flown_free`: UNKNOWN voxels inside the crane head cylinder (radius/up/down, NO margin)
at points every voxel/2 along the straight moves between the KEPT sweep poses become FREE. OCCUPIED voxels and the
`hit_voxels_occupied` override stay as sensed. `_run` passes the kept sweep eyes in `frontier["flown_eyes"]`.
Switch: `coverage_planner.flown_voxels_free` (default on).
Limit: the space rule still inflates the head by clearance + sampling error, so a leg is freed only where the neighbouring voxels are
FREE from the rays (the step_m 0.1 sweep) or flown. It fills gaps along the sweep path; it does not widen the corridor. The effect on the 878 refused legs is unknown until a 787 run.

## 2. Staging clamp (359a096)

`unit_schedule.add_staging`: a bearing whose point falls outside the walls (inset by wall margin + r_ground + `wall_inset_m` 2.0 m) is
clamped to the wall along that bearing instead of skipped. Bearings that end in a hangar corner (both walls within `corner_m` 8 m)
are tried last, so wall-midpoint bearings come first. Small objects (radius about 4.5 m) are not clamped and behave as before.
On the 787 the radius is 48 m against a 40 m half-width: every bearing was skipped or landed in a corner.
Test: radius 48 m in a 40 m hangar gives staging points inside the inset walls, none None, and the first point on a wall midpoint.

## 3. Ground route legs vs the hangar map (c52aa5a)

`ground_map_mask` builds one 0.5 m cell mask over the hangar footprint from `Simulator.map_ground_clear` (body radius = the router's
`gR`, inflated by the cell half-diagonal). `Router.seg_clear` (ground legs) and `_astar` refuse blocked cells. Passed through
`plan -> route_and_gate`. Switch: `routing.ground_route_map_check` (default on; `routing.ground_map_check` still controls staging).
Test: a ground leg through a map-only block is straight without the term and detours around the block with it.
Cost: about 2.2 M map rays once per run (cube/table wall time 14-20 s before, 29-33 s after).
Risk: floor-level map features (footings, rails) now block ground legs. Views that were routable can become unroutable and lower
ground coverage. Cube and table lose none (rejected unroutable 0). If a 787 run shows a large unroutable count, set `routing.ground_route_map_check` false.

## Cube and table, medium_h, `--second-search --max-rays 3000`

| Step | cube exit / qualifying | table exit / qualifying | views (cube, table) | rejected unroutable |
|---|---|---|---|---|
| before (e71ae48) | 0 / yes | 0 / yes | 40, 34 | 0, 0 |
| 1 flown voxels | 0 / yes | 0 / yes | 40, 34 | 0, 0 |
| 2 staging clamp | 0 / yes | 0 / yes | not logged | not logged |
| 3 route legs | 0 / yes | 0 / yes | 40, 34 | 0, 0 |

Separation verdict ok in every run. On the table ground4's START staging is still None (unit tracked, verdict ok); the clamp does not touch it
because the staging radius is small there. The cause was not investigated.

## Tests (repo .venv, one process at a time)

test_integration.py 90 passed; test_unit_schedule.py + test_truth_independence.py 21 passed; test_boundaries.py 387 passed, 2 failed (the known
flat_plate_limits.py / flat_plate_search_check.py main-guard failures). New tests: flown voxels, staging clamp, ground route leg detour.

Commits: b1a6e8b, 359a096, c52aa5a.
