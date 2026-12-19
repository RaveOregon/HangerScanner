# Collision audit speed-up (hangar mesh check)

## Result
Same inputs (planned path of a real `run_small.py` run, seed 11, current `small.json`), audit stage only, one process, repo `.venv`.

| Shape | Before | After | Speed-up | `collision_log` events identical |
|---|---|---|---|---|
| 2x2x2 cube (`outputs/oracles/cube.stl`) | 104.0 s | 16.4 s | 6.3x | yes, byte-identical JSON (4 events) |
| table (`outputs/run_outputs_check/table.stl`) | 78.9 s | 11.1 s | 7.1x | yes, byte-identical JSON (4 events) |

(The 200 s in `web_job_timing.md` was under cProfile; unprofiled it is 79-104 s here.)

## Method (`prototype/collision_log.py`, class `HangarNear`)
Before: every envelope point within 4 m of the hangar went to `trimesh closest_point` on all 34,156 triangles (rtree query, ~40 ms per call).
After:
1. A 0.25 m voxel grid marks every voxel touched by any triangle's bounding box grown by `margin` (contact threshold + largest part radius + 0.05 m = 0.16 m). A point in an unflagged voxel is farther than `margin` from every triangle, so it cannot be a contact. This is exact, not sampled: no leg or sample is skipped.
2. Flagged points go to `closest_point` against only the triangles whose grown box touches the points' box. For any point nearer than `margin` the nearest triangle is in that set, so the distance is the same float.
3. The watertight inside test: an unflagged voxel has no surface in it, so it is entirely inside or outside. It is decided once per voxel by one batched `contains` call (cached). Flagged points use `contains` as before.
4. If any point is inside the solid (a penetration), the code falls back to the old full path for that call, so penetration depths are unchanged.
5. The 2 m `MeshDistance` of the hangar is now built only if the fallback is hit.
`physical_clearance.py`, `run_small.py`, `integration.py`, `coverage_planner.py` and configs are unchanged.

## Proof the outputs match
- `outputs/audit_speed/{cube,table}_before.json` (old code) vs `_after.json` (new code), same pickled inputs: string-equal for both shapes.
- New test `test_hangar_near_prefilter_matches_full_mesh_check` compares old and new checks on a slab hangar (near, far, inside, deep inside): equal clearance and contact point whenever clearance < margin.
- `test_collision_log.py`: 14 passed (includes the hangar-mesh beam test, which exercises the fallback).
- Harness: `outputs/audit_speed/dump.py` (saves inputs and runs old code), `cmp.py` (runs new code and compares).

## 787 estimate
The remaining cost per sample is the object check plus `contains`. The 787 audit was estimated at 50-150 min; with 6-7x it is about 8-25 min. Not run (no b787 allowed). A 787 path may hit the fallback more often near the aircraft, which would cost more.

## Not checked
No b787 run, no L-shape (table used as the second shape), full suite not run, server not redeployed.

## Commit
See `git log -1 -- docs/design/collision_audit_speed.md`.
