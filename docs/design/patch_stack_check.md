# Patch stack check (integration.py)

Base: master `b10060e`. Scratch worktree: `../HangerScanner_patchcheck` (a sibling folder outside the repo), branch `patch-stack-check` (left in place). In it, `data/` is a junction to the main repo's `data/`, and `_cube_run/` holds the cube output. Owned files on master are untouched.

## Apply results (in order, against HEAD / stacked)

| # | Patch | Result | Note |
|---|-------|--------|------|
| 1 | floor_crop_integration.patch | CONFLICT, skipped | 3 of 9 hunks reject (`_CloudSink.__init__`, the `report()` dict, the `_CloudSink(...)` call). HEAD `integration.py` already has its own floor crop (`fit_floor_plane`, `floor=`, `floor_margin_m`, `floor_crop` in the report), so this patch is superseded. Not a simple conflict, so not forced. |
| 2 | continuous_fix_integration.patch | CONFLICT, skipped | All 3 hunks reject, same area. It adds `floor_cut_z`, a second floor cut on top of HEAD's floor crop. Superseded. |
| 3 | p3_tracker_continuous.patch | clean | |
| 4 | battery_integration.patch | clean | |
| 5 | registration_integration.patch | 4 of 5 hunks clean, 1 conflict | Hunk 1 (import line) rejects because patch 4 changed the `from prototype import ...` line. Fixed by hand: added `from prototype.estimation import registration` on its own line after it. This is the only hand edit. |
| 6 | playback_hook.patch (run_small.py) | not needed | HEAD `run_small.py` already imports `playback_export` and calls `write_playback`. The patch is already applied. |

No `playback_poses` patch exists in `prototype/experiments/results/`. Only `playback_hook.patch` does.

Patches 3, 4 and 5 each pass `git apply --check` alone on HEAD. Patches 1, 2 and 6 fail alone, for the reasons above.

## Tests (worktree, repo .venv Python, one file at a time)

| File | Result |
|------|--------|
| test_boundaries.py | 314 passed |
| test_floor_crop.py | 6 passed |
| test_continuous_adapter.py | 8 passed |
| test_continuous_accuracy.py | 1 passed |
| test_battery.py | 10 passed |
| test_registration.py | 4 passed |
| test_collision_log.py | 13 passed |

Nothing was written under `prototype/tests`. No b787 run.

## Cube run

Command: `run_small.py --object small_cube_x1 --mode stop_and_go --seed 11 --max-views 20 --max-rays 3000`. The id `cube` does not exist. The config id is `small_cube_x1`. Wall time 19 s.

- Wrote battery_report.json, cloud.ply, collision_log.json, playback.json, run_log.json, score.json.
- Scorer: bounded. Points: 5539 (7651 stitched, 2112 floor points removed).
- Coverage at 3 mm: 9.72 %. Coverage at 100 mm: 93.96 %.
- RMS sample-to-cloud: 20.47 mm. RMS point-to-mesh: 0.60 mm.
- Collision log: 4 events, all planned. 0 unplanned, 0 object, 0 hangar, 0 unit-unit.
- Battery: ground0 final SoC 0.9998, no service needed.
- Only 20 views at 3000 rays, so the 3 mm coverage is a smoke number, not a score.

## Combined patch

`prototype/experiments/results/integration_stack_combined.patch` is `git diff HEAD` of `prototype/integration.py` in the worktree. It holds patches 3, 4 and 5 plus the one import line. One file, +28 / -11 lines. `git apply --check` passes on master `b10060e`.

Apply it instead of patches 3, 4 and 5:

```
git apply --check prototype/experiments/results/integration_stack_combined.patch
git apply prototype/experiments/results/integration_stack_combined.patch
```

Patches 1 and 2 are not in it. The integration.py owner decides: drop them, or port anything HEAD's floor crop lacks. Hunks 1-4, 6 and 7 of patch 1 applied cleanly on HEAD (scoring fields such as `n_floor_contact_samples`). Check what they change before dropping.
