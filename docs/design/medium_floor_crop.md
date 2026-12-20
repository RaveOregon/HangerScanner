# Medium floor crop and known-floor fallback

Base: master `8bb88c1`. Scratch worktree: `../HangerScanner_patchcheck` (a sibling folder outside the repo) (branch `patch-stack-check`).

## What changed

1. **Configs (master).** `prototype/config/medium.json` and `prototype/config/medium_h.json` gain
   `"cloud_crop": {"floor": true, "floor_margin_m": 0.01}`, the same setting `small.json` already uses. Both still parse as JSON.
2. **Fallback (combined patch only, not on master).** It adds two things to `integration.py` in the worktree:
   - `floor_or_known(plane, hangar)` returns the sensed plane when `fit_floor_plane` found one. That keeps one plane and one cut, never two. When the fit returns None, it returns a flat plane at the known hangar floor height.
   - `_map_floor_z(hangar_mesh)` reads that height from the hangar map. It picks the z with the most up-facing face area and stores it as `known_hangar["floor_z"]`. Nothing is read from the object.
   - The `_CloudSink(...)` call now passes `floor_or_known(found.floor_plane, sim.known_hangar)`.
   - Why not `bounds_min` z: on the official hangar it is -0.5 m, the slab bottom, while the floor is at 0.0 m. A first try that used it removed 0 points. `bounds_min` is used only when the map has no up-facing faces.
3. **Test.** `prototype/experiments/test_floor_fallback.py` (5 tests, needs the combined patch). It covers the None case using the map floor, no `floor_z` falling back to `bounds_min`, the map floor being the floor and not the slab bottom, a fitted plane returned unchanged (no second cut), and the fallback cutting floor points once.
4. **Combined patch.** `prototype/experiments/results/integration_stack_combined.patch` is regenerated. It holds patches 3, 4 and 5, the patch 5 import fix, the patch 1 floor-contact scores and this fallback. One file, +60 / -17. `git apply --check` passes on master `8bb88c1`.

## Cube runs with medium_h.json

Settings: `small_cube_x1`, stop_and_go, seed 11, `--max-views 20 --max-rays 3000`. Runs went one at a time in the worktree with the combined patch applied. "Before" uses the `medium_h.json` from master `8bb88c1` (no `cloud_crop`). "Fallback" forces `fit_floor_plane` to return None.

| | before | after (sensed fit) | fallback (map floor) |
|---|---|---|---|
| floor crop | off | applied | applied |
| plane z at origin | none | 0.00043 m | 0.0 m (map) |
| stitched points | 6787 | 6787 | 6787 |
| removed as floor | 0 | 2953 | 2950 |
| points in cloud | 6787 | 3834 | 3837 |
| cloud points with z < 0.01 m | 2950 | 0 | 0 |
| cloud points with z < 0.02 m | 2954 | 1 | 4 |
| min z in cloud | -0.0027 m | 0.0105 m | 0.0101 m |
| RMS point-to-mesh | 134.44 mm | 0.82 mm | 0.82 mm |
| coverage 3 mm | 0.0666 | 0.0660 | 0.0660 |
| coverage 100 mm | 0.7603 | 0.6714 | 0.6714 |
| wall time | 15 s | 15 s | 14 s |

The floor points are gone: 2950 points below 1 cm before, 0 after. Coverage at 100 mm drops because floor returns within 100 mm of the cube's bottom faces no longer count as coverage. Those were never object points. Coverage at 3 mm barely moves. With the sensed fit working, the fallback is not used, so only one cut runs.

## Tests (worktree, repo .venv Python, one file at a time)

| File | Result |
|------|--------|
| prototype/experiments/test_floor_fallback.py | 5 passed |
| test_boundaries.py | 318 passed |
| test_floor_crop.py | 6 passed |
| test_continuous_adapter.py | 8 passed |
| test_continuous_accuracy.py | 1 passed |
| test_battery.py | 10 passed |
| test_registration.py | 4 passed |
| test_collision_log.py | 13 passed |

Nothing was written under `prototype/tests`. No b787 run. `integration.py` and `coverage_planner.py` on master are untouched.

## Notes

- `prototype/experiments/test_floor_fallback.py` fails on master until the combined patch is applied, because master has no `floor_or_known`.
- Running the fallback test with `test_boundaries.py` gives 323 passed.
- Apply the combined patch with:

```
git apply --check prototype/experiments/results/integration_stack_combined.patch
git apply prototype/experiments/results/integration_stack_combined.patch
```
