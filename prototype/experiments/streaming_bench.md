# Streaming point-cloud utility benchmark

Code: `prototype/streaming.py`. Tests: `prototype/tests/test_streaming.py` (11 pass).
Reproduce: `cd prototype; ..\.venv\Scripts\python streaming.py --n 5000000`.

## What it does
- `PlyChunkWriter`: appends chunks to a binary little-endian PLY (float32 xyz + uint16 sensor_id, same layout as `estimation.write_ply`). The header vertex count is a zero-padded 12-digit field patched on close, so nothing is buffered.
- `StreamingVoxelDownsampler` / `downsample_to_ply`: keeps the first point seen per voxel, global across chunks and sensors (the first sensor's id wins), output in input order. State is a sorted int64 array of occupied voxel keys (21 bits per axis, +/-2^20 cells, so 2 mm voxels cover +/-2 km).
- `iter_ply_chunks`, `merge_chunks`, `merge_to_ply`: chunked reads and a merge iterator over several PLYs, sequential or round-robin by chunk, with optional voxel filter. Truncated files raise.

## Setup
Synthetic: points on a 0.5 m radius sphere shell plus 0.5 mm Gaussian noise, 4 sensor ids (round-robin per chunk), float32. Voxel 2 mm, chunk 262,144 points. Windows, Python 3.12, numpy 1.26.4, 16 logical CPUs, local disk (likely cached). Single run each, so timings are indicative only. Peak RAM is `tracemalloc` peak (Python + numpy allocations; excludes interpreter baseline and OS file cache).

Correctness: each run read the raw file back with `estimation.read_ply` and asserted count, exact point values, sensor ids and order equal to the generator. The downsampled and merged files were read back with the same function and the counts were checked (merged = raw + downsampled).

## Results
| points | write s | write peak MB | downsample s | downsample peak MB | voxels kept | raw file MB | ds file MB | merge s | merge peak MB |
|---|---|---|---|---|---|---|---|---|---|
| 1M | 0.14 | 19.5 | 0.32 | 29.8 | 662,558 | 14.0 | 9.3 | 0.07 | 14.0 |
| 3M | 0.48 | 19.5 | 0.92 | 34.1 | 1,118,717 | 42.0 | 15.7 | 0.16 | 14.0 |
| 5M | 0.78 | 19.5 | 1.76 | 36.1 | 1,280,314 | 70.0 | 17.9 | 0.33 | 14.0 |

Write and merge RAM are flat in point count. Downsample RAM grows only with occupied voxels (about 8 B each plus a transient copy in `np.insert`).

## Extrapolation (estimates, not measured)
Assumptions:
1. Disk is exactly 14 B/point + 152 B header (measured: 14,000,152 B per 1M).
2. Write and merge time scale linearly at the 5M rates (about 6.4M pts/s write, about 15M pts/s merge, warm cache). Real disks will be slower; 100M/500M on a spinning or network disk could be 5-20x slower.
3. Downsample RAM = ~20 MB chunk working set + 16 B per occupied voxel at peak (8 B set + 8 B `np.insert` copy). Occupied voxels depend on scene area / voxel^2, not on point count. The sphere's count saturates (about 0.8M surface cells; 1.28M with the noise thickness).
4. Downsample time grows faster than linear once V is large because each chunk copies the whole key array (O(V) per chunk). Treat the figures below as lower bounds in the unique-heavy case.

| points | raw PLY disk | write time (linear) | downsample RAM, saturated like this scene (V ~1.3-2M) | downsample RAM, worst case all points unique |
|---|---|---|---|---|
| 100M | 1.4 GB | ~16 s | ~50-60 MB | ~1.6 GB (V = 100M) |
| 500M | 7.0 GB | ~80 s | ~50-60 MB | ~8 GB (V = 500M) |

Downsampled output disk = 14 B x V (e.g. V = 1.3M gives 18 MB). Worst-case all-unique output equals the raw size.
Downsample time in the saturated case: ~0.35 us/point, so about 35 s for 100M and about 175 s for 500M. Worst case: 100M points is 381 chunks, each copying up to 800 MB, roughly 150 GB of memmove, which is minutes. 500M does not fit comfortably.

## Limits and recommendations
- Memory is bounded per chunk, except the voxel set. For scans where V could exceed about 1e7, replace the sorted array with a hash set or process in spatial tiles (comment in the code marks this as the upgrade point).
- Merge is chunk-ordered (sequential or round-robin), not a spatial or timestamp sort. A k-way sort by a key needs sorted inputs and was not built.
- Voxel filter keeps the first point per cell, not the centroid, so results depend on arrival order.
- `read_ply` itself reads the whole file; use `iter_ply_chunks` for large files. Verification at 5M used `read_ply` (70 MB).
