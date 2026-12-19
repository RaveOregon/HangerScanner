# b787 cloud size vs voxel size

Input: `prototype/outputs/step5_b787_medium_h/cloud.ply` (231,172,802 points, 3.24 GB, seed 11, medium_h).
Scored against `data/official/b787_10.stl`.

## Result

| Voxel | Points | File | vs full | c3 (3 mm) | c100 (100 mm) | RMS (<=100 mm) | Downsample peak RAM |
|---|---|---|---|---|---|---|---|
| full (1 mm per batch) | 231.17 M | 3.24 GB | 100% | 60.83% | 75.19% | 15.73 mm | - |
| 0.5 mm | 228.64 M | 3.20 GB | 98.9% | 60.83% (0.00) | 75.19% | 15.73 mm | 1.18 GB |
| 1.0 mm | 225.80 M | 3.16 GB | 97.7% | 60.82% (-0.00) | 75.19% | 15.73 mm | 1.17 GB |
| 1.5 mm | 199.50 M | 2.79 GB | 86.3% | 60.76% (-0.06) | 75.19% | 15.73 mm | 1.13 GB |
| **2.0 mm** | 174.91 M | 2.45 GB | 75.7% | 60.67% (-0.16) | 75.19% | 15.74 mm | 1.08 GB |
| 3.0 mm (extra) | 122.24 M | 1.71 GB | 52.9% | 60.21% (-0.61) | 75.19% | 15.75 mm | 0.98 GB |
| 5.0 mm (extra) | 60.82 M | 0.85 GB | 26.3% | 56.24% (-4.59) | 75.19% | 15.79 mm | 0.85 GB |

Scoring peak RAM was 198 MB for every file. All rows use the same 199,668 samples (seed 0, floor-contact band removed), so
the deltas compare like with like. The full row reads 60.83%, the run's own `score.json` says 60.62% (different sample draw).
Voxel rows keep the centroid of each voxel. Every row is also cropped to the object bbox + 0.2 m (229.1 M points, 0.9% removed).

## Recommendation

Largest voxel within 0.5 points of the full cloud: **2.0 mm** (c3 -0.16). 3.0 mm costs 0.61, so it fails the bar.
2.5 mm was not measured. c100 and RMS do not move.

2.0 mm is a weak shrink: 24% fewer points, 3.24 GB to 2.45 GB. The cloud is a thick noisy shell (about 15 mm RMS), so few
points share a voxel until the voxel is large. Getting to 1.7 GB needs 3 mm and costs 0.6 c3. Under 1 GB needs 5 mm and loses 4.6 points.
For a real size cut, thin at capture time (fewer rays or views), not at export.

## Does the pipeline already voxel-downsample?

Yes, at 1 mm, but only per batch. `prototype/integration.py:1742` sets `voxel=0.001` in `run()`. `_CloudSink` gets it
(`integration.py:1847`) and each batch is cut to one point per voxel in `Stitcher.cloud()` (`prototype/estimation`, `np.unique(floor(pts/voxel))`,
first point wins, not the centroid). `_CloudSink` does not de-duplicate across batches (`integration.py:1497-1501`),
so overlapping batches keep duplicates. The table shows an extra global 1 mm pass removes only 2.3%.
The export step `_CloudSink.finish` (`integration.py:1566`) only concatenates parts.

## Patch

`prototype/experiments/results/b787_cloud_voxel_2mm.patch` changes the default to `voxel=0.002` at `integration.py:1742`
(one line; `git apply --check` passes on the current working tree). It applies 2 mm per batch, not globally, so expect
less than the 24% in the table. `integration.py` is owned by another agent, so the patch is not applied.
Not done: cross-batch dedupe or centroid. A global pass with `prototype/streaming.py` keeps the first point and holds the
occupied-voxel set in RAM (about 8 B per voxel; 175 M voxels = 1.4 GB, too much). The study used x-slab tiling instead.

## Method

1. One pass: bbox crop, 6 mm x-bin histogram, 29 slabs of <= 8 M points written to `%TEMP%`.
2. Per voxel size, one slab at a time: voxel key, `np.unique`, centroid by `bincount`, written with `PlyChunkWriter`.
   A voxel can split at a slab edge only by float rounding (negligible).
3. Score: `np.fromfile` chunks of 1 M points, one `cKDTree` per chunk, running per-sample minimum (the `chunk_score` method).
4. Temp clouds and slabs were deleted. The study script lived in `%TEMP%` and is not in the repo.

Not checked: 2.5 mm; point-to-mesh RMS (hangar corner block outliers, see the earlier doc); a real run with the patch applied.
