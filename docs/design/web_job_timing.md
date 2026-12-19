# Web job timing: why a 2x2x2 cube took 386 s (2026-12-19)

## Short answer
The "9-10 s" local figure is out of date. The same cube run on this PC with the committed `small.json` also takes about 224 s of mission time (440 s under cProfile). The server is not slow. Two stages grew:

1. Continuous capture (`sensors.Sensor.capture`, snapshot_motion): a Python loop over every point, each with a 4x4 `np.linalg.inv`. 1.79M iterations, **213 s**. Fixed (below).
2. Collision audit against the real hangar mesh (`run_small._write_collision_log` -> `collision_log.audit_trajectory`): 4,748 `trimesh closest_point` calls on the 34k-triangle hangar, **~200 s**. Not fixed.

## Stage table
The server log has no per-stage timestamps (run_log events carry none), so server rows are totals only. Local stage times come from cProfile of the web command: `run_small.py --stl cube.stl --output-dir out --seed 11 --config <HEAD small.json>`, repo `.venv`, one process.

| Stage | Server (e2-standard-2) | Local before | Local after fix |
|---|---|---|---|
| Whole job (upload to done) | 386 s (includes polling) | 440 s profiled (mission 224 s + audit 211 s) | 199 s unprofiled (222 s profiled) |
| Mission `integration.run` | not logged | 224 s (capture 213 s) | 17.6 s |
| Collision audit | not logged | 211 s | 199 s (profiled) |
| Search, planning, score, heatmap, regions | not logged | under 15 s together | under 15 s |

Output check: `collision_log.json`, `regions.json` are byte-identical before and after. `score.json` differs only in `score_seconds` and `peak_working_set_mb`. Local PC and server are in the same range (about 1.0-1.7x), so 2 vCPU is not the cause.

## Cause
- Capture: `Sensor.capture` in `snapshot_motion` mode called `trajectory.pose()` and `np.linalg.inv` once per point. The MotionCam default in `small.json` is continuous with `max_rays` 20000, so every view costs 20k loop iterations. The old 9-10 s runs predate continuous snapshot capture with the motion model.
- Audit: after commit 3c055b9 the audit also checks every sampled envelope point against the 34,156-triangle hangar mesh. `PC.MeshDistance.exact` goes through `trimesh.proximity.closest_point`, whose `nearby_faces` uses rtree (about 40 ms per call). Cost is per path sample, not per mesh size of the uploaded object, so it is nearly the same for a cube and a 787.

## Fix
- `prototype/sensors/__init__.py`: vectorised the per-point pose and inverse (rigid transform, `R^T (w - p)` via einsum). Capture 213 s -> about 17 s for the whole mission. New test `prototype/tests/test_capture_vectorised.py` checks it against the old loop (atol 1e-9). `test_collision_log.py` still passes (13) plus the new test (14 total). Commit sha: see "Commit" below.
- Tried and dropped: a tighter cap on the hangar mesh check, and pruning points before `exact`. No speed change (199 s, outputs identical), because ground wheels and the crane sit within centimetres of floor and roof faces on nearly every sample, so the prefilter cannot skip them.

## Remaining lever (not done)
The audit cost is rtree + `closest_point` per call. Options, all in `collision_log.py` / `physical_clearance.py` (untouched, uncommitted work elsewhere is in `integration.py`, `coverage_planner.py`, configs only):
- Skip the hangar mesh check for points whose distance to the bounding walls/floor is already known to be large and for wheels resting on the floor (they are exempted anyway).
- Check only every 2nd-4th sample along a leg (step_m 0.08 -> 0.25).
- Replace trimesh `closest_point` with a precomputed signed-distance grid for the 2 m prefilter region.
Expected: 4x or more on the audit. Not tested.

## 787 estimate on the server
Not run (no b787 allowed). Rough scaling only:
- Capture: before the fix about 1.8 M point-loops per 153 views, scaling with views. The 787 plan has 2,441 views, so about 16x the cube: 213 s x 16 = ~57 min before the fix, ~4.5 min after (cube mission 17.6 s x 16, ignoring raycast on a heavy mesh).
- Audit: the cube path is 4,748 samples. The 787 path is longer (makespan about 4,800 s vs the cube's short run), so roughly 15-30x: 200 s x 15-30 = **50-100 min** on this PC, maybe 1.5x on the server: 75-150 min. This is now the main cost and is under the 4 h timeout only with little margin once search, planning and scoring a 40M-point cloud are added.
- Memory and score time for a 42M-point cloud are separate risks (see earlier notes).
Conclusion: after the capture fix a 787 job is plausibly 1.5-3 h on 2 vCPU. Fix the audit before relying on the 4 h limit.

## Not checked
No b787 run, no server rerun after the fix (not redeployed), full test suite not run, scorer parity not rerun.

## Commit
See `git log -1 -- docs/design/web_job_timing.md`.
