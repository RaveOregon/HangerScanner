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


---

# Round 2: object check and hangar check for the 787 (commit after f3f272e)

## Why the 787 took > 2 h 42 min
Profile (cProfile, one process, 3 stops of a synthetic path hugging the real b787 placed in the hangar, 480 samples, old code, 59 s):

| Where | Time | Share |
|---|---|---|
| `_mesh_check` on the object (107,074 triangles): KD-tree query of every envelope point against a 0.25 m surface sample, then `closest_point` over the full mesh for every point within 2.25 m, then `contains` | 45 s | 76% |
| hangar mesh check (b956b4a prefilter, `exact` builds an rtree per call, `contains`) | 14 s | 23% |
| pair checks, `unit_parts`, trajectory build | < 1 s | 1% |

The old code spent about 0.1 s per sample, almost all in the object check: `cap_m` is 2 m, so every point within 2 m of the aircraft paid for an exact distance against all 107k triangles, although a contact needs only about 0.2 m.

## What changed (`prototype/collision_log.py` only)
1. The object now uses the same exact prefilter as the hangar (`HangarNear`, margin = contact threshold + largest part radius + 0.05 m = 0.16 m watertight, 0.20 m open-mesh). A point in an unflagged voxel is farther than the margin from every triangle, so it cannot be a contact. Nothing is skipped by sampling.
2. `HangarNear.exact` no longer builds a trimesh/rtree per call. It keeps, per 0.25 m voxel (two levels, 8-voxel block first), the list of triangles whose grown box touches the voxel, and does one batched point-to-triangle pass. Same nearest triangle for every point nearer than the margin.
3. The inside test of unflagged points uses face-connected blocks of unflagged voxels (`scipy.ndimage.label`): a block has no surface in it, so it is all inside or all outside, and one `contains` call decides the whole block (before: one per voxel).
4. Penetrations and deep-inside points still fall back to the old full path (`MeshDistance`, now built lazily, also for the object), so penetration depths are unchanged.
`integration.py`, `coverage_planner.py`, configs, `run_small.py`, `web/app.py` untouched.

## Before / after (one process, repo `.venv`, this PC, other jobs running so times are noisy)
787 segment: `prototype/outputs/audit_speed/b787_seg.py` (crane over the fuselage plus a ground unit under it; this path is contact-heavy, which is the slow case).

| Input | Samples | Old | New | Events |
|---|---|---|---|---|
| 787, 3 stops | 480 | 49.9 s | 8.6-9.3 s | 6 = 6, JSON byte-identical |
| 787, 12 stops | 586 | 59.9 s | 10.1-11.5 s | 10 = 10, JSON byte-identical |

About 6 s of the new time is the one-off `MeshDistance` builds that the penetration fallback triggers, so the per-sample cost is about 8-10 ms against about 100 ms before.

Small shapes (pickled planned paths of `run_small.py --max-rays 3000 --seed 11`, audit stage only):

| Shape | Old | New | Events (old / new) | collision_log JSON |
|---|---|---|---|---|
| cube | 14.1 s | 6.5 s | 4 / 4 | byte-identical |
| table | 11.8 s | 3.7 s | 4 / 4 | byte-identical |
| L-shape (`lshape_yaw-20`) | 58.0 s | 17.0 s | 4 / 4 | byte-identical |
| pole (`pole_yaw71`) | 8.9 s | 4.0 s | 4 / 4 | byte-identical |
| cave | 33.5 s | 10.5 s | 4 / 4 | byte-identical |

Small shapes gain less because their cost is mostly fixed (hangar grid build, `MeshDistance`).

## Projection for the full 787 on 2 vCPUs (not measured, no full 787 run was allowed)
The old audit ran 10,775 s without finishing; at about 0.1 s per sample here and an assumed server CPU 1.5-2x slower than this PC, that is at least 55,000 samples. The new code costs about 8-10 ms per sample (about 20 ms on the server), so 55k-100k samples take roughly 18-35 min plus the 1-2 min of setup. Caveat: every penetration sample still takes the old full path (about 70 ms here, 140 ms on the server). An unsafe plan with thousands of penetrating samples adds about 2 min per 1,000. The audit is single-threaded.

## Tests (`prototype/tests/test_collision_log.py`, 16 passed)
- `test_near_prefilter_nonwatertight_matches_full_mesh_check`: open box, 120 random point sets, same clearance and contact point as the old check wherever a contact exists.
- `test_audit_object_events_equal_full_mesh_reference`: whole audit on a watertight and an open box with the old check swapped back in via monkeypatch: identical events JSON, object events present.
- Existing `test_hangar_near_prefilter_matches_full_mesh_check` still passes with the new `exact` and block labelling.

## Not checked
No full 787 run, no real 787 trajectory (the segment is synthetic), no run on the server, `test_scorer_parity` and the full suite not rerun.

Commit: 35d40c3 (prototype/collision_log.py, test, this doc).
