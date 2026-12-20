# Independent check: unit_schedule hardening vs Codex C2 (2026-12-19)

Checker, not the author. Commits checked: `ac5c8f2`, `92055fb` (master HEAD) plus `prototype/experiments/results/unit_schedule_integration.patch`.
Scratch worktree `../HangerScanner_sepcheck` (a sibling folder outside the repo) from HEAD, repo `.venv` Python, one process at a time, 3.1-5.1 GB free before each run, `--max-rays 3000`, seed 11, no b787. Worktree removed afterwards.

## Verdict

**C2 is fixed only once the integration patch is in. Today it is not in, and the patch does not apply.**

- With the patch's edits, every crowded or boxed-in case I built now fails the run (`RuntimeError: unit separation failed, mission rejected: ...`, exit 4, no traceback, `run_log.json` written). All four normal shapes still pass with 0 unplanned contacts.
- Without the patch (HEAD as committed), the new `unit_schedule` check does say `ok=False`, but the run still exits 0 and flies it: 7 unplanned ground3-ground4 contacts in the crowded case. That is the C2 bug, still live on master.

## 1. Patch and tests

| step | result |
|---|---|
| `git apply --check unit_schedule_integration.patch` on HEAD | **FAILS** (`patch failed: prototype/integration.py:755`) |
| same on the main working tree | **FAILS** (same hunk) |
| cause | patch was made against a dirty `integration.py`: its context has `max_rounds` and `rep["verdict"] = separation_verdict(...)`, which HEAD does not have |
| what I did | applied the same 5 edits by hand (signature `dwell_s`, `polylines=polys` to `add_idle_units`, `dwell_s` to `schedule_units`, full `separation_report(... expected_units, parked, schedule, dwell_s)`, `plan()` dwell + raise on `ok=False` unless `reject_unsafe` is false). The `separation_verdict` line was left out (function not on HEAD). |
| `test_unit_schedule.py` | 17 passed |
| `test_integration.py` | 70 passed, 1 failed: `test_perfect_pose_continuous_motioncam_smoke` (`2.5005 < 0.1`). Also fails on HEAD without the patch: pre-existing, not from this change. |
| note | `test_integration.py` needs untracked `data/official/Hangar_model.stl`; a fresh worktree gives 17 failed + 7 errors until it is copied in |

## 2. Four shapes, `medium_h.json` unchanged, stop_and_go

Command: `run_small.py --stl <shape> --output-dir <dir> --config prototype/config/medium_h.json --mode stop_and_go --max-rays 3000 --seed 11`.
Shapes: `prototype/outputs/h_smoke/cube.stl`, `prototype/outputs/three_stl/{table_yaw33,lshape_yaw-20,pole_yaw71}.stl`.
Gap rule: `gap_m` 0.2, `min_center_m` 1.0.

| shape | exit | ok | min gap g-g / c-g (m) | min centre g-g / c-g (m) | untracked | unresolved | grounded (views) | unplanned unit-unit | cov 3 mm | cov 100 mm |
|---|---|---|---|---|---|---|---|---|---|---|
| cube | 0 | True | 0.343 / 1.000 | 1.343 / 1.909 | none | none | none (0) | 0 | 0.133 | 1.000 |
| table_yaw33 | 0 | True | 0.373 / 0.386 | 1.373 / 1.691 | none | none | none (0) | 0 | 0.056 | 1.000 |
| lshape_yaw-20 | 0 | True | 0.343 / 1.000 | 1.343 / 1.903 | none | none | ground4 (7) | 0 | 0.091 | 0.967 |
| pole_yaw71 | 0 | True | 0.377 / 0.953 | 1.377 / 2.006 | none | none | ground4 (1) | 0 | 0.064 | 1.000 |
| lshape, continuous | 0 | True | 0.345 / 0.454 | 1.345 / 1.726 | none | none | none (0) | 0 | 0.189 | 0.948 |

Unplanned contacts are from `collision_log.json` (rule 17 audit). All runs had 0 unplanned events of any kind. For contrast, the 2026-12-18 `three_stl_proof.json` runs on older code had 4 unit-unit contacts on table and on L-shape.

## 3. Recreating the Codex failures (all on lshape_yaw-20)

Configs are `medium_h.json` with only `unit_separation` keys changed.

| case | change | with patch | `reject_unsafe: false` (what the check sees) | HEAD, no patch |
|---|---|---|---|---|
| crowded | `min_center_m` 3.0, `max_ground_rounds` 0 | **exit 4, rejected**: "pair violates the separation rule; scheduler left a unit unresolved", unresolved ground3, ground4, worst centre 0.366 m, gap -0.634 m | exit 0, ok=False, 7 unplanned ground3-ground4 contacts | **exit 0, flown**, ok=False, unresolved [] (not reported), 7 unplanned contacts |
| crowded, continuous | same, `--mode continuous` | **exit 4, rejected**, unresolved ground0-ground3 | not run | not run |
| parking boxed in | `min_center_m` 12.0 | **exit 4, rejected**: "unit has no valid track; parking impossible", untracked crane0, ground0, ground3, ground4 | exit 0, ok=False, parking_failed 4 units, 37 views grounded, cov 100 mm 0.471 | **exit 0, flown**, ok=False, untracked [] (the 4 units silently missing), cov 100 mm 0.471 |
| no staging | `staging` false, `max_ground_rounds` 0 | exit 0, ok=True, 0 contacts (scheduler resolved it with waits) | - | - |

Repro steps:

1. `git worktree add ..\HangerScanner_sepcheck HEAD`, copy `data/official/Hangar_model.stl` and the STL above into it, apply the 5 edits (or a regenerated patch).
2. Copy `prototype/config/medium_h.json`, set `unit_separation.min_center_m` to 3.0 and `max_ground_rounds` to 0 (crowded) or `min_center_m` to 12.0 (boxed in).
3. `.venv\Scripts\python.exe prototype\run_small.py --stl lshape_yaw-20.stl --output-dir out --config <that json> --mode stop_and_go --max-rays 3000 --seed 11`.
4. Expect exit 4 with "mission rejected". On HEAD without the edits you get exit 0.

I did not get the exact Codex numbers (0.0273 m, ground1); no review file with its config was in the repo. These cases hit the same two code paths: an unresolved pair, and parking impossible.

## 4. Still unsafe or open

1. **Master still flies unsafe missions.** The fix lives in the patch, which is not applied and no longer applies (`git apply --check` fails on HEAD and on the working tree). The integration owner must apply it by hand or regenerate it.
2. **Wrong exit code.** A rejected mission exits 4 ("other error"), not 10 ("unsafe route"). The web shell and docs cannot tell a safety reject from a crash. Fix: raise `UnsafeRouteError`, or map it in `run_small.py`.
3. **Grounding eats coverage before the reject.** Boxed-in case grounded 4 of 5 ground units (37 views) first. With `reject_unsafe: false` that mission flies at 47% coverage at 100 mm. Keep `reject_unsafe` true.
4. **Staging legs are straight chords.** Every normal run lists 8-12 chord-fallback legs (2 per unit, the staging legs) and `crane0` or `ground4` as unrouted. The separation check and the audit use the same straight-line model, so they agree, but those legs are not routed around the object.
5. **Audit model differs from scheduler.** As the author notes, `collision_log` still has no dwell model, and the score-side `separation_report` call (near `integration.py:1947` on HEAD) does not get `expected_units`/`parked`/`dwell_s`. The score can still show `ok=True` for a case the plan check would reject.
6. **Not checked:** b787, the full Medium fleet on large shapes, seeds other than 11, crane-crane pairs (H has one crane).
