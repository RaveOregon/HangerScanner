# Rule 17 collision coverage (prototype/collision_log.py)

Rule 17: detect, show and log every collision between the system and the object, the hangar, or another robot.
The audit is simulator side (truth geometry). The planner must never import it.
Each event carries sim time (`t_start`, `t_end`, `t`), `unit`, `part`, `other`, `other_part`, `min_clearance_m`,
`position_xyz`, `contact_point_xyz`, `planned`. All tests below assert `planned == false` and a time window.

| Contact type | `other` value | How it is detected | Test (prototype/tests/test_collision_log.py) |
|---|---|---|---|
| Unit part vs object | `object` | Envelope surface points vs object mesh. Exact point-to-triangle distance; watertight mesh also gets `mesh.contains()` (negative clearance = penetration). | `test_box_hits_box_event_with_time_and_penetration` (crane), `test_deliberate_unit_part_vs_object` (ground bot) |
| Unit vs hangar box | `hangar:wall_x_min/max`, `wall_y_*`, `ceiling`, `floor` | Signed distance of envelope points to the hangar bounding box. Wheels on the floor are `planned`. | `test_hangar_wall_contact_is_unplanned`, `test_deliberate_unit_vs_hangar_wall_box_still_works`, `test_wheels_on_floor_are_planned` |
| Unit vs hangar structure | `hangar:mesh` | New: `hangar_mesh=` argument. Same mesh check as the object, on the real hangar STL. Wheels touching the floor are skipped (planned). | `test_deliberate_unit_vs_hangar_mesh_structure` (pillar plus open panel that exist only in the mesh, box sees nothing) |
| Unit vs unit | other unit id | Both units sampled on a `dt_pair_s` time grid, KD-tree surface distance per part pair. | `test_two_units_too_close`, `test_deliberate_unit_vs_unit_ground_ground` |
| Crane head vs ground unit | ground unit id (`part=crane_head`) | Same unit-unit check: `crane_head`, `crane_sensor_body`, `crane_cable` vs ground parts. | `test_deliberate_crane_head_vs_ground_unit` (and a far-bot control) |

## Non-watertight meshes (the 787)

A non-watertight mesh has no inside test. New argument `nonwatertight_clearance_m` (default 0.05 m).
For a non-watertight object (or hangar mesh) a contact is the nearest-surface distance below
`max(contact_tol_m, nonwatertight_clearance_m)`. Events carry `detection: "nearest_surface"`
(`"inside_test"` for watertight meshes). Clearance is never negative on this path.
Test: `test_nonwatertight_object_uses_nearest_surface_threshold` (2 cm gap flagged, 20 cm gap not,
threshold 0 turns it off).
Effect on 787 runs: gaps under 5 cm now count as collisions. Set 0 to get the old 1 cm rule.

## Limits

- Envelopes are boxes and cylinders sampled every `step_m`. A clearance can read up to `step_m/2` high.
- Unmodeled, so not checked: crane arm, tracker, ground arm, cable sway, MotionCam CAD, ground sensor offset and heading.
- Non-watertight: a part buried deeper than `cap_m` from any surface is missed.
- Unit-unit: crossing surfaces can slip between samples (clearance up to about 2 cm high). A contact shorter than `dt_pair_s` between grid steps can be missed. Only unit pairs within `pair_range_m` in xy are tested.
- Between stops the sensor orientation is held at the leg start pose.
- Hangar: only what is in the STL counts. The box is always checked too. Mesh checks add cost with hangar triangle count.
- Tests use small synthetic meshes only. No 787 or real hangar run was made for this change.
- The real hangar file (34,156 triangles) is not wired into `run_small.py` yet. `audit_trajectory(hangar_mesh=...)` is the hook.
