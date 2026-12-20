# Patches 1 and 2: does HEAD already cover them?

Base: master `b10060e`. Scratch worktree: `../HangerScanner_patchcheck` (a sibling folder outside the repo) (branch `patch-stack-check`). Compared by behavior, function by function.

## Verdict

| Part | Patch | Verdict |
|------|-------|---------|
| Floor crop of the exported cloud | 1 (`floor_crop.FloorCrop`, two-pass at `finish`) | Covered by HEAD. Superseded. |
| Floor-contact scores (`coverage_*_excl_floor_contact`, `n_floor_contact_samples`) | 1 (hunks 2-4, `_bounded_score`) | MISSING at HEAD. Ported. |
| Continuous-scan fix (floor cut at floor + 0.02 m) | 2 | Covered by HEAD. Superseded. |

## Floor crop (patch 1, `FloorCrop` part): covered

HEAD does the same job a different way:

- `fit_floor_plane` (integration.py:224) fits a plane z = ax + by + c to live TLS returns that match the empty-hangar survey. Sensed data only.
- `_CloudSink.flush` drops points at or below plane + `floor_margin_m` in each batch, and the report carries `floor_crop`, `floor_plane`, `n_removed_floor`.
- It is on in `prototype/config/small.json` (`cloud_crop.floor: true`, margin 0.01 m). Patch 1 used RANSAC on the cloud and a second pass over all parts; HEAD's one pass is cheaper on b787-size clouds.
- Applying patch 1's `_CloudSink` hunks on top would break HEAD: `self.floor` is a dict there, not a `FloorCrop`. They were not ported. `prototype/floor_crop.py` and its test stay as unused library code.

## Floor-contact scores (patch 1, scoring part): missing, ported

HEAD only has the old switch `exclude_floor_contact` (drops samples within 0.1 m of the object's lowest z; set for b787 and the medium configs). It has no separate numbers for faces lying on the floor. Ported patch 1 hunks 2, 3 and 4 only:

- `_bounded_score` now samples with `score_run.sample_surface_faces` and marks `score_run.floor_contact_faces` (both already exist in HEAD).
- New score fields: `coverage_3mm_excl_floor_contact`, `coverage_100mm_excl_floor_contact`, `n_floor_contact_samples` (also in the empty-cloud branch).
- Check that the swap keeps the sample stream: for the same seed `_sample_with_normals` and `sample_surface_faces` return the same samples and normals. A cube stop_and_go run gives the same coverage and RMS as before the port (below).

## Continuous-scan fix (patch 2): covered

Patch 2 is one idea: drop cloud points below floor + 0.02 m so floor returns do not inflate point-to-mesh RMS in continuous mode (`continuous_accuracy_fix.json` calls it an optional suggestion). HEAD's floor crop sits in the same sink and runs for every mode.

Behavior check, cube, continuous, seed 11, 20 views, 3000 rays, stacked tree: floor crop "applied", 4709 of 16818 stitched points removed, point-to-mesh RMS 1.24 mm (patch 2 claims about 1 mm). Marked superseded.

Two limits, not ported (both are configuration, not missing code):

- `cloud_crop.floor` defaults to false. Only `small.json` turns it on. `medium.json` and `medium_h.json` have no `cloud_crop` block, so Medium runs get no floor crop at HEAD. Fix by adding `"cloud_crop": {"floor": true, "floor_margin_m": 0.01}` to those configs.
- If `fit_floor_plane` returns None (fewer than 50 floor returns), HEAD crops nothing. Patch 2's cut used the known hangar floor and had no such gap. Left out because patch 2 stacked on HEAD's crop would cut twice.

## Tests (stacked worktree, repo .venv Python, one file at a time)

| File | Result |
|------|--------|
| test_boundaries.py | 314 passed |
| test_floor_crop.py | 6 passed |
| test_continuous_adapter.py | 8 passed |
| test_continuous_accuracy.py | 1 passed |
| test_battery.py | 10 passed |
| test_registration.py | 4 passed |
| test_collision_log.py | 13 passed |
| test_integration.py (uses `_bounded_score`) | 63 passed, 189 s |

## Cube runs (`small_cube_x1`, seed 11, `--max-views 20 --max-rays 3000`)

| | stop_and_go | continuous |
|---|---|---|
| points | 5539 | 10841 |
| coverage 3 mm | 0.0972 | 0.1575 |
| coverage 100 mm | 0.9396 | 0.9387 |
| coverage 3 mm, floor contact excluded | 0.1166 | 0.1891 |
| coverage 100 mm, floor contact excluded | 1.0 | 1.0 |
| floor-contact samples of 200000 | 33298 | 33400 |
| RMS sample-to-cloud | 20.47 mm | 19.62 mm |
| RMS point-to-mesh | 0.60 mm | 1.24 mm |
| wall time | 19 s | 28 s |

The stop_and_go numbers match the first stack run exactly, so the port did not change the old metrics. 20 views is a smoke test, not a score. No b787 run.

## Combined patch

`prototype/experiments/results/integration_stack_combined.patch` is regenerated: patches 3, 4 and 5, the import-line fix for patch 5, and the three scoring hunks from patch 1. One file, +36 / -15 lines. `git apply --check` passes on master `b10060e`.

```
git apply --check prototype/experiments/results/integration_stack_combined.patch
git apply prototype/experiments/results/integration_stack_combined.patch
```
