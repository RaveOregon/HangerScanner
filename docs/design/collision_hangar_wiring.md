# Hangar mesh wired into the collision log

## Change
- `prototype/run_small.py`: `_write_collision_log` now passes `hangar_mesh=sim.hangar_mesh` to `collision_log.audit_trajectory`.
  `Simulator.hangar_mesh` is already public, so no `integration.py` patch was needed. integration.py, coverage_planner.py and planner/ are untouched.
- `prototype/collision_log.py` (two fixes found while wiring):
  1. The hangar mesh distance helper uses a 2 m coarse grid. At the default 0.25 m the real hangar (34,156 triangles, about 81 x 73 x 32 m)
     needs 46M triangles and failed with `MemoryError: 3.08 GiB`. The coarse grid is only a prefilter, so distances stay exact.
  2. New `cable_anchor_m` (default 1.0). The crane cable ends in the roof by design. Without this, every crane reported a false
     `hangar:mesh` contact for the cable top (contact z about 30.9 m, ceiling 31.5 m). Cable points within 1 m of the ceiling are not
     checked against the hangar mesh. The box check already skipped the ceiling for the cable.
- `prototype/tests/test_collision_log.py`: one new test, roof slab (cable anchor ignored) plus a girder across the cable (flagged).

## Run result (hangar_mesh in use, real Hangar_model.stl, 34,156 triangles, watertight)
Command: `run_small.py --stl <cube> --mode stop_and_go --seed 11 --max-rays 3000 --max-views 4 --score-samples 2000`
(driver `prototype/outputs/hangar_wiring/drv.py`, outputs in `prototype/outputs/hangar_wiring/`). About 85 s each.

| Object | Watertight | Events | Unplanned | object | hangar:mesh | hangar:floor (planned) | unit-unit |
|---|---|---|---|---|---|---|---|
| cube (closed) | yes | 13 | 9 | 0 | 0 | 4 | 9 |
| open-top cube | no | 30 | 26 | 0 | 0 | 4 | 26 |

- `collision_log.json` settings show `hangar_mesh: true`, `nonwatertight_clearance_m: 0.05`.
- The planned routes never touch the hangar structure, so no `hangar:mesh` event occurred in these runs. Before fix 2 the open-cube run showed 2 false cable events.
- Direct check on the real hangar STL (`real_hangar_check.py`): a crane eye 0.45 m from the x-min wall, with the bounding box moved away,
  logs `crane_head`, `crane_sensor_body` and `crane_cable` as `hangar:mesh`, detection `inside_test`, clearance -0.25, -0.20, -0.085 m.
  So the mesh path works on the real file.

## 5 cm non-watertight threshold effect
Same runs re-audited with `nonwatertight_clearance_m=0` (old 1 cm rule): identical counts (30 vs 30 events, 0 object contacts both).
The threshold adds 0 contacts on this cube run, because no unit comes within 5 cm of the cube. It would only matter on a 787 run.
The real hangar mesh is watertight, so the 5 cm rule does not apply to it.

## Tests
- `test_collision_log.py`: 13 passed.
- `test_boundaries.py`: 291 passed.

## Limits
- Hangar mesh check runs per sample for every part: audit time grew by a few seconds on these short runs. A full 787 run was not tried.
- The 1 m cable anchor zone is a fixed choice. A real obstruction within 1 m of the roof on the cable line is not flagged.
- No full 787 or multi-view run, to respect memory limits.
