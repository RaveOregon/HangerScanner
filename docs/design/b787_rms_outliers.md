# 787 point-to-mesh RMS outliers (step5_b787_medium_h)

Method: seeded (11) random sample of 200,000 of 231,172,802 points, read with `np.memmap` (14-byte records, header 149 bytes, one process, no full load). Exact nearest-surface distance to `data/official/b787_10.stl` (trimesh). Raw numbers: `prototype/experiments/results/b787_rms_outliers.json`.

## Distances

| Band | Share of points |
|---|---|
| within 3 mm | 99.09% |
| within 100 mm | 99.11% |
| within 1 m | 99.11% |
| beyond 1 m | 0.89% (about 2.06M points; nearest 24 m, median 27 m, max 31.5 m) |

Nothing lies between 100 mm and 1 m. The cloud is split cleanly in two.

| RMS | Value |
|---|---|
| all points (reproduces score.json 2,659 mm) | 2,601 mm |
| points within 100 mm (judge style) | **0.588 mm** |

The far 0.89% makes 99.99999% of the squared error. Without it the cloud is as good as the earlier small runs (0.6 mm vs 0.8-1 mm).

## Where the far points come from

- They are real hangar structure, not mis-posed captures. All 1,778 far samples sit within 2.4 mm of `data/official/Hangar_model.stl`. They fill one compact block: x 35.6 to 37.2, y 24.5 to 33.6, z 0.07 to 5.0 (the +x/+y corner, behind the tail end of the aircraft; the aircraft ends at x 34.15, y 30.06).
- Sensors (ids from run_log `sensor_ids`): ground4.s0/s1 (ids 3, 4) have 31-34% of their points far. Crane0.s0-s3 (ids 5-8) have 0.6-0.7% each, ground0/1/2/3 have none. So ground4 and the crane see that block. Per-sensor RMS of the rest is about 1 mm, so poses and registration are fine.
- Height: far points are 0.07-5 m up (97% above 0.3 m), so not floor. The floor crop worked (87.3M floor points removed, 0 floor-contact samples).

## Cause (code path)

1. The TLS stations are `(-38,-34)`, `(38,-34)`, `(-38,34)` (run_log `search_coarse`). No station covers the +x/+y corner, so the empty-hangar survey has no points there.
2. The second-search sweep does see that block. Its background subtraction (`prototype/integration.py:1695-1713`, tolerance 0.25 m against the empty-hangar survey) cannot remove what the survey missed. The code already notes this: `integration.py:1697` "interior hangar structure the survey misses would stay".
3. The kept points are added to `found.points` (`integration.py:1719-1722`).
4. `crop_box` (`integration.py:1593-1594`) grows the crop box to `found.points.min/max`. The box hi becomes x 37.65, y 33.68 (run_log `crop.box_hi`), instead of the search bbox x 34.6, y 30.5. The cloud sink (`integration.py:1847`, `_CloudSink.flush` line 1544-1545) keeps everything in that box, so the block is written to the PLY.

The floor crop (`_CloudSink.flush`, lines 1546-1550) and the hangar-shell inset are not the problem. Registration is not the problem.

## Effect on the judged score

- Judge drops points over 100 mm: RMS is 0.588 mm and coverage is unchanged (far points cover no aircraft surface). No harm except about 2M wasted points (0.9% of the file).
- A scorer that does not drop them sees 2.6 m RMS. Any accuracy or coverage-to-accuracy ratio built on a raw RMS is ruined. Also `score.json` `rms_point_to_mesh_mm` is unusable as written. Fix the cloud, and also report an RMS over points within 100 mm.
- Dry run on the sample: cropping to the TLS search bbox +/- 0.5 m (x 34.6, y 30.5) removes all 1,778 far points and 0 near points. RMS then equals 0.588 mm on 198,222 points.

## Smallest fix

Patch (not applied; `integration.py` is owned by another agent): `prototype/experiments/results/b787_crop_box_bbox_only.patch`. It makes `crop_box` use `found.bbox_min/max` (TLS search bbox) instead of `found.points` min/max. `git apply --check` passes on the current working copy.

Alternatives: add a 4th TLS station at (+38,+34) so the survey sees the corner. Or drop sweep points beyond the search bbox in step 3 above.

Risk: a real object part found only by the second search outside the TLS bbox would be cropped. Here the TLS bbox (x -33.97..34.11, y -29.82..29.97) matches the mesh (x +-34.15, y +-30.06), so nothing was lost. Not rerun: needs a full 787 run, which memory does not allow now.
