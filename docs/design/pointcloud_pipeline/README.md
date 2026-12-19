# Memory-bounded point-cloud pipeline

Date: 2026-12-18. Status: architecture and estimates only. Nothing here is
implemented. No hardware is selected. Labels follow `docs/homework/registration.md`:
**[Measured]** = observed in this repo, **[Estimate]** = arithmetic from stated
assumptions, **[Rec]** = design decision, not yet validated.

Files:

- `README.md`: this design.
- `thinning_sim.py`, `thinning_sim.log`: synthetic check of how export thinning
  affects 3 mm coverage (section 9). Analysis only, not pipeline code.

## Summary

- **Peak RAM stays flat at about 3.8-4.4 GB for the pipeline at 100-900 M raw
  points**, or 5.7-6.9 GB with the simulator in the same hosted container
  [Estimate]. The 8 GB target holds because no data structure grows with the
  total point count. Only per-keyframe items grow, at about 100 KB per keyframe.
- **Disk is the resource that scales**: about 28-33 B per raw point at peak,
  or 3.3 / 8.7 / 25 GB for 100 / 300 / 900 M. The output PLY is about 15 B per
  raw point (1.5 / 4.4 / 13 GB) at 21 B per output point [Estimate].
- **Post-scan wall time is about 1.6 / 5 / 16 min** when pairwise
  registration runs online during the scan. If all of it runs after the scan,
  the figures are 4 / 12 / 35 min. Pairwise ICP cost is the largest unknown,
  at plus or minus 3x [Estimate].
- How it works: per-sensor append-only capture chunks in the sensor frame.
  Registration uses small per-keyframe proxies, never the export points. Fusion
  happens only after the pose graph is frozen, as an out-of-core pass over 1 m
  world tiles. Measured points are kept, never centroids. A layer-aware covering
  filter keeps redundant views wherever the views disagree.
- The main coverage risk is not the voxel size. It is **removing redundancy
  where poses are worst**: undersides, thin sheets and single-view regions.
  In the synthetic check, a 5 mm registration-grade voxel export lost 1.9-23
  percentage points (pp) of 3 mm coverage. Plain thinning lost 10 pp once
  per-capture pose error reached 2.5 mm sigma [Measured, synthetic].

## 0. Inputs and constraints

| Item | Value | Source |
|---|---|---|
| Raw points, 787-class object, 3 mm capture spacing | 330 M (30% overlap) to 385 M (40%) | `time_model/README.md` |
| Unique surface points at 3 mm | about 200 M (2,128 m2 x 0.85 coverable) | same |
| Bytes per point, sizing | 21 B = xyz float32 + sensor uint8 + timestamp float64 | same; R7 wants a per-point timestamp |
| Organizer sample | 13 B (xyz float32 + `sensor` uchar), 297,459 points | `registration.md` section 1 |
| Fleet | 1 crane head and 5 ground bots, about 10-12 fine-sensor streams, 1 TLS | Medium layout, `sensor_config_draft.json` |
| Fine sensor frame | 1680 x 1200 static, 1120 x 800 dynamic, up to 20 Hz | same |
| Error budget | p95 of 2 mm, about 1.0 mm normal sigma, RSS | `pose_budget/README.md` |
| RAM target | 8 GB or less at peak | task |
| Forbidden | object mesh in the pipeline; simulator ground-truth poses | R7; `registration.md` |

Holding the cloud whole costs 21 B x 330-390 M = 6.9-8.2 GB, before any
copies. With the time model's 2.5x working-set factor that becomes 17-20 GB.
Even the time model's "streamed" figure of 10.6 GB, a global set of unique
points, is over budget. The existing `StreamingVoxelDownsampler` copies its
whole sorted key array on every chunk. Its benchmark notes that 500 M points
"does not fit comfortably" (`prototype/experiments/streaming_bench.md`). The
design below therefore keeps no global per-point or per-voxel structure.

## 1. Data flow

```
 capture hosts (one per carrier)          fusion host (8 GB)
 ------------------------------          -----------------------------------------------
 sensor frame (full res)                  A  INGEST (online)
   |- normals from organized grid  ---->     append-only capture store, per sensor
   |- incidence-aware decimation             keyframe selection, proxy pyramid (disk)
   |- confidence, edge masks                 coarse proxies in RAM, frame table
   '- HSC frame record (sec. 2)           B  REGISTRATION (online + post-scan)
 telemetry: encoders, IMU, odometry ----->   pairwise ICP on proxies, LRU-cached
 tag detections, TLS scans                   incremental graph (iSAM2) during scan
                                             post-scan: loop closures, PCM, batch LM
                                             freeze -> poses.bin + pose_set_id
                                          C  EXPORT PASS 1 (streaming)
                                             capture store -> world transform with frozen
                                             poses -> soft filters -> 1 m tile spill
                                          D  EXPORT PASS 2 (per tile, parallel)
                                             layer-aware covering thinning -> single
                                             PLY writer + journal -> finalize
                                          E  JOB WRAPPER: timeouts, partial PLY, cleanup
```

Rule: **nothing is fused across captures before the poses are frozen.**
Online work is per-capture and append-only. Any cross-capture dedupe done on
prior poses would discard points against poses that later move by several mm.
The discarded copy could be the correct one (section 9, risk R1).

## 2. Capture format and per-sensor chunking

### 2.1 Where decimation happens

A full-resolution fine-sensor frame is about 2 M points. The 330-390 M figure
already assumes a capture spacing of about 3 mm, which is 30-40x fewer points
than native. **[Rec]** Decimate on the capture host, per frame, before
anything crosses the network or reaches disk. In simulation, raycast only the
rays that would be kept. Native data never reaches the fusion host.

Decimation is **incidence-aware**, not a fixed image stride. For each 16 x 16
pixel block, the host computes the local surface spacing,
`pixel_pitch x range / cos(incidence)`, from the full-resolution normals. It
then picks the largest stride that keeps that spacing at or below `s_cap`
(default 3.0 mm). A fixed stride tuned at normal incidence would leave
grazing undersides at 3.9x the intended spacing at 75 degrees (section 9, R6).

### 2.2 Record layout (`.hsc`, "HangerScanner capture")

One directory per sensor: `captures/<carrier>/<sensor>/seg_<n>.hsc`. A
segment closes at 256 MB or 60 s, whichever comes first. One writer thread
serves each sensor.

Frame record:

| Field | Type | Notes |
|---|---|---|
| magic, version | 4 B + u16 | `HSC1` |
| sensor_id, carrier_id | u8, u8 | sensor ids also go to the PLY |
| frame_seq | u32 | monotonic per sensor |
| t_exposure_start | f64 | mission clock in s (PTP on hardware, simulation clock in the sim) |
| exposure_s, row_time_s | f32, f32 | row_time 0 for snapshot structured light |
| prior pose T_W_S | 7 x f64 | from telemetry and extrinsics; replaced later by graph poses |
| prior covariance | 21 x f32 | upper triangle of 6x6 |
| keyframe flag, quality stats | u8 + 16 B | new-area fraction, valid count, range histogram |
| scale | f32 | 0.1 mm per LSB |
| n_points, codec, payload bytes | u32, u8, u32 | codec `raw` or `zstd` |
| payload | n x 9 B | below |
| crc32c | u32 | covers header and payload |

Point payload, 9 B per point: x, y, z in the **sensor frame** as int16 at
0.1 mm (range plus or minus 3.27 m, enough for the 1.57 m maximum of the S+
class). Quantization sigma is 0.03 mm, small next to 0.1-0.15 mm sensor noise.
Then a 2 B octahedral normal from the full-resolution grid and a 1 B confidence.
The per-point time is `t_exposure_start + row x row_time`. It is derived, not
stored. With framing and invalid points, a planning figure is **9.5 B per raw
point** on disk, against 21 B.

Each frame also appends `(segment, offset, length, crc)` to a sidecar `.idx`
after the frame bytes are written. The segment footer repeats the index on
close. On a crash, resume truncates each segment after its last
CRC-valid frame.

Other streams use the same segment rules but have their own fixed-size
records: telemetry (encoders, IMU, wheel odometry, crane axes; 64 B),
tag detections and TLS scans. TLS scans are kept as float32 in the world
frame. They are a registration anchor and never part of the final cloud
unless the organizers allow it (section 4).

### 2.3 Back-pressure

Each sensor has a queue of 2 frames in flight. **[Rec]** Never drop a
frame silently. A full queue raises a signal to the planner: in stop-and-go
mode it holds the next trigger, and in continuous mode it slows the carrier.
Every stall is logged. In continuous mode, frames are not graph nodes.
Keyframes are chosen when at least 30% of the frame is new surface relative
to the last keyframe, using the coarse proxy against the 5 cm surfel map.
Other frames get poses by interpolating the optimized keyframe chain with
odometry.

## 3. Bounded fusion: tiled out-of-core thinning

### 3.1 Why not a global voxel hash or TSDF

| Option | Memory at 787 scale | Problem |
|---|---|---|
| Whole cloud in RAM | 17-20 GB working | over budget |
| Global voxel hash, 3 mm, open addressing | about 200-350 M occupied voxels x 16 B / 0.5 load = 6.4-11 GB | over budget; first point or centroid per voxel |
| Existing sorted-key downsampler | 8 B per voxel plus a full copy per chunk; O(V) memmove per chunk | quadratic time past about 1e7 voxels (`streaming.py` docstring) |
| TSDF / occupancy grid | volumetric; truncation of 3x voxel or more | carves sheets thinner than the truncation band; produces surface estimates, not measured points (R7) |
| **Tiled spill plus per-tile thinning** | bounded by tile cap x workers | needs a second disk pass (cheap; section 8) |

A plane cuts on average `1.5 / c^2` cubic voxels per unit area. A 3 mm voxel
filter therefore keeps about 167 k points per m2. Its worst-case gap is the
voxel diagonal, 5.2 mm. A covering filter with radius `r` keeps about
`0.70 / r^2` (random sequential packing): 111 k per m2 at r = 2.5 mm, with a
guaranteed covering radius of r. It keeps fewer points and bounds the gap
[Estimate; `thinning_sim.log` gives 114-135 k per m2 at r = 2.5 for the
two-view cases].

### 3.2 Pass 1: transform and spill

This pass starts only after `poses.bin` is frozen. It streams the capture
store in segment order with 4 worker processes:

1. Decode int16 to float64 and apply the frozen pose. Keyframes use their node
   pose. Other frames use the interpolated pose. Math runs in float64 around a
   local origin. Output is float32 in world coordinates; at 40 m from the
   origin the float32 step is under 4 micrometres.
2. Apply soft filters only (section 4). Nothing is dropped on multi-view
   rules.
3. Assign each point to a 1 m world tile, Morton-coded, and quantize to
   tile-local uint16 at 0.05 mm.
4. Append to the tile's buffer. Buffers share a 512 MB budget. When the budget
   is reached, the largest buffer is flushed as a block `(tile_id, n, crc,
   payload)` to the spill file of its 8 m super-bucket, and the block is
   recorded in the tile index.

Spill record, 14 B: tile-local xyz 3 x u16, octahedral normal 2 B, frame id
u32 (so sensor id and time come from the frame table), quality u8 (range,
incidence, confidence and posterior pose sigma, bucketed), row bucket u8.

### 3.3 Pass 2: per-tile thinning

Six workers process tiles in super-bucket order. Each worker:

1. Reads the tile's blocks. If a tile holds more than 4 M points, the worker
   streams it into 8 child tiles (a second-level spill) and recurses. Memory
   per worker is therefore capped at about 4 M x 90 B = 360 MB.
2. Builds a 5 cm surfel grid. For every pair of frames with at least 30
   points in the same cell, it computes their **layer offset**: the median
   signed distance of frame B's points from frame A's local plane.
3. Thins with a greedy covering filter of radius r = 2.5 mm, in descending
   quality order (low pose sigma, low incidence, mid range, high confidence).
   A point is suppressed only if a kept point lies within r **and** all of
   these hold:
   - normals agree (dot product above 0.5), so the two faces of a thin
     sheet never suppress each other;
   - the two frames' layer offset in that cell is under 1.0 mm;
   - the cell's posterior normal pose sigma is 1.0 mm or less.

   Otherwise both layers survive. Single-view cells are never thinned across
   frames. Within one frame, points are thinned only down
   to the `s_cap` spacing, never below it.
4. Sends kept points (21 B records) to the writer queue, which is capped at
   256 MB. Each worker also keeps a per-tile reservoir sample for the preview.

Tiles need no halo. A point is removed only when a kept point in the same
tile covers it, so tile borders can add points but never leave gaps.

The layer offsets double as a QA output: surface thickness and disagreement
area per carrier pair (`registration.md` section 6). They also feed the
rescan list during online runs, where the same computation runs on proxies.

## 4. Points used for registration and for export

| Use | Points | Density | Filters | Where they live |
|---|---|---|---|---|
| Pairwise ICP | Per-keyframe proxy pyramid: voxel centroids at 20 / 10 / 5 mm, capped at 2 k / 6 k / 16 k points, normal-space sampled so weak directions keep constraints | about 24 k points per keyframe | hard: floor removed, robot masks, incidence over 75 deg dropped, depth-edge band dropped, low confidence dropped | 20 mm level in RAM (24 B per point); others on disk (8 B per point) behind a 1 GB LRU |
| Floor-plane factor | floor inliers per ground keyframe (RANSAC, normal within 5 deg of gravity) | 10 mm | plane fit only | in RAM as (n, d, covariance) |
| World anchor | TLS scans plus passive targets | TLS at 10 mm | range-gated | disk; 10 mm proxy in RAM |
| Coverage map and rescans (online) | 20 mm proxies on current poses into a 5 cm surfel map | about 14 MB for 2,128 m2 | none | RAM |
| **Export** | every decimated fine-sensor point from the capture store | `s_cap` = 3 mm per capture | **soft only** (below) | capture store, then spill, then PLY |

Export soft filters:

- Drop: sensor-invalid pixels, the far side of a depth discontinuity
  (one-sided mixed-pixel removal), points inside a robot hull plus pose sigma
  (at most 15 mm), and hangar-structure points within 10 mm of the hangar STL
  whose normal agrees with it. The hangar STL is environment, not object, so
  it is allowed.
- Floor: drop only points less than 4 mm above the TLS floor plane whose
  normal is within 10 deg of vertical.
- Keep: grazing points up to 80 deg. Quality ordering in pass 2 removes them
  only where a better point covers the same spot.
- Never: statistical or radius outlier removal, "seen by 2 or more views"
  rules, centroids, or any proxy point.

Sensors:

- Fine sensors only. Search lidars and the safety lidar stay out
  (`design_decision.md`).
- TLS points in the final cloud are an open organizer question. If they are
  allowed, add TLS as the lowest-quality layer, used only where no fine point
  lies within 10 mm. That helps 100 mm coverage, not 3 mm.

## 5. Pose graph

The full method rationale is in `registration.md`. This section fixes the
inputs and the scale.

**Nodes:**

- `T_W_Hk`: one per carrier keyframe, about N / 75 k keyframes, so 1.3 k /
  4 k / 12 k at 100 / 300 / 900 M.
- One extrinsic node `T_H_S` per sensor, with a tight calibration prior.
- Optional per-carrier bias nodes, enabled only when cross-carrier residuals
  show a consistent offset.
- Optional per-sensor time offset.

**Factors (all from measurements, none from simulator truth):**

| Factor | Source | Covariance |
|---|---|---|
| Crane kinematic prior | bridge, trolley and hoist axis encoders plus head rotation | grows with hoist length and acceleration (sway) |
| Crane tracker (if fitted) | 6DoF tracker on the head | metrology class, per datasheet |
| AMR odometry | wheel plus IMU between consecutive keyframes | grows with distance; about 60-85 mm and 4 deg class (`sensor_config_draft.json`) |
| Gravity | IMU roll and pitch | per IMU |
| TLS anchor | fine proxy registered to the TLS cloud; TLS sighting of carrier targets | TLS 1.9-2.9 mm at 10-20 m, inflated |
| Fiducial tags | fine-sensor detections of floor and wall tags | grows with range and obliquity (`pose_budget` section 4) |
| Floor plane | per ground keyframe, (n, d) against the TLS floor | from the plane fit |
| ICP edge | proxy pairs: same-carrier sequential and spatial neighbours (degree about 6) and cross-carrier overlaps | Hessian, inflated; Huber kernel; larger kernel scale across carriers |
| Loop closure | verified non-sequential pairs | switchable constraint |

In the simulator, sensors and carriers emit only noisy measurements with
configured noise models. `actual_pose` is written to an evaluation log in a
directory the pipeline process cannot read (section 7). Interfaces reject
any `ground_truth_*` field, which the existing R7 lint test enforces.

**Loop closure.** Candidates come from three sources:

- pose proximity: predicted proxy overlap of at least 0.25 m2 within the 3
  sigma prior;
- shared 5 cm surfel cells seen in different passes or by different
  carriers;
- planned revisits: each carrier revisits a tag or an earlier patch on a
  schedule.

Verification is two-stage: 20 mm ICP, then the gates in `registration.md`
section 6 (fitness at least 0.15, RMSE, prior Mahalanobis at most 16.8,
bidirectional agreement, multi-start agreement). Accepted loops pass PCM
consistency and enter as switchable constraints. Global FPFH plus TEASER-type
registration is a fallback only, for subgraphs with no usable prior.

**Schedule.**

- During the scan: incremental iSAM2 runs as keyframes arrive and feeds the
  coverage map and rescan requests.
- After the scan: loop-closure sweep, then batch Levenberg-Marquardt with
  robust kernels and three graduated-non-convexity or PCM rounds, then
  marginals.
- Then freeze: `poses.bin` holds per-keyframe SE(3) and a 6x6 marginal, and
  `pose_set_id` is its SHA-256. Export reads only this file.

**Failure handling** (records `(ids, metric, value, threshold, action)`, as
in `registration.md` section 7):

| Failure | Detection | Action |
|---|---|---|
| Edge fails gates | section 6 gates | not added; online: rescan request with a viewpoint region |
| Degenerate geometry (flat skins slide) | Hessian conditioning under 1e-3; normal diversity | constrain the weak DoF from priors; online: request a view with a tag or features along the weak axis |
| Orphan keyframe (no accepted ICP edge, no absolute factor) | graph connectivity | export on prior pose if p95 under 20 mm (helps 100 mm coverage), flagged in the report; otherwise exclude |
| Disconnected carrier subgraph | connectivity per carrier | TLS-to-proxy registration, then the global fallback, then priors only, flagged |
| False loop | switch weight near 0; PCM | loop off, logged, odometry kept |
| Divergence | chi-square far above expected, or exploding marginals | robust re-solve; then freeze that subgraph to priors |
| Time-sync error | residual correlated with carrier speed | estimate time offset; online: slow the carrier |
| Timeout during optimization | wall clock | use the last converged iSAM2 estimate; export continues (section 7) |

## 6. Incremental PLY and crash recovery

### 6.1 Output schema

```
ply
format binary_little_endian 1.0
comment hangerscanner pose_set=<sha256> partial=<0|1>
element vertex 000000000000        <- fixed 12-digit field, patched at finalize
property float x
property float y
property float z
property uchar sensor
property double timestamp
end_header
```

That is 21 B per point, in the world frame, in metres. The `sensor` name and
uchar type match the organizer sample. The existing `streaming.py` writes
`ushort sensor_id` (14 B); this design changes it to match the sample.
Dropping the timestamp would give 13 B and scale the PLY by 0.62. That depends
on the open question about the timestamp field (section 11).

### 6.2 Writer and journal

- One writer thread owns `cloud.ply.partial`. Tiles arrive in completion
  order, and order does not matter in a PLY.
- After each tile, or every 64 MB: write, `fdatasync`, then append a journal
  record `{tile_id, start, end, count, crc32c, pose_set_id}` to
  `cloud.journal` and fsync it.
- Resume reads the journal up to the last CRC-valid record. It checks that
  `pose_set_id` matches, truncates the PLY to the recorded end, rebuilds the
  done-tile set and continues. If `pose_set_id` changed, export restarts from
  pass 1.
- Finalize:
  1. Check that the journal count equals (size - header) / 21.
  2. Patch the header count and fsync.
  3. Atomic rename to `cloud.ply` (`os.replace`, then a directory fsync on
     POSIX).
  4. Stream a SHA-256.
  5. Write `manifest.json` with counts, hash, `pose_set_id`, timings, peak
     RSS and QA.
- Partial finalize runs the same steps with `partial=1`, from whatever the
  journal holds. Pass 2 processes tiles in descending order of expected value
  (surfel area x mean confidence), so a partial cloud holds the
  best-supported surface first.
- In containers, page cache counts toward the memory cgroup. After each
  journaled chunk the writer calls `posix_fadvise(DONTNEED)` on the written
  range, so dirty pages do not push the job toward its limit.

### 6.3 Stage checkpoints

| Stage | Durable state | On restart |
|---|---|---|
| Ingest | `.hsc` segments plus `.idx` | truncate after last valid frame; resume appending |
| Proxies | per-keyframe files (derived) | regenerate missing ones from the capture store |
| ICP edges | append-only edge log with CRC | recompute pairs not in the log |
| Graph | `poses.bin` via temp file, fsync and rename; iSAM2 snapshots every 60 s | load the latest snapshot; redo the post-scan sweep |
| Pass 1 | spill blocks with CRC; per-segment done markers in `spill.journal` | truncate the spill to the last journaled block; skip done segments |
| Pass 2 and PLY | `cloud.journal` (above) | truncate and skip done tiles |
| Finalize | `cloud.ply` plus `manifest.json` | idempotent: rerun if the manifest is missing |

Every stage writes `stage.json` (inputs hash, outputs, status) last, through
an atomic rename. A stage is done only if its `stage.json` exists and its
inputs hash matches.

## 7. Hosted job lifecycle

This extends the existing `prototype/web/app.py`: FastAPI, `Popen` with
process-tree kill, a token check, and a sweeper. Its defaults are 50 MB
uploads, 2 M faces, a 3600 s timeout and a 24 h TTL. A judge uploads an STL
and downloads a PLY (D5, X1, X4, X5).

```
UPLOADED -> VALIDATING -> QUEUED -> SIMULATING+INGEST -> REGISTERING -> EXPORTING -> FINALIZING -> READY
                |                         \______________ soft deadline ______________/       |
             REJECTED                         -> DRAINING -> PARTIAL_READY                    -> EXPIRED (deleted)
                                  any stage: error -> FAILED (partial PLY kept if journal valid); hard deadline -> KILLED -> partial finalize
```

- **Isolation.**
  - The simulator process alone receives the STL path. It writes `.hsc`
    segments to `spool/` and `actual_pose` to `eval/`.
  - The pipeline process gets `spool/` and `work/` only. In hosted mode it
    runs as a different OS user or container mount, without `upload/` or
    `eval/`.
  - The same code reads hardware captures, so hosted and local runs share one
    path (R6).
  - The offline scorer (`prototype/chunk_score.py`, bounded at O(samples +
    chunk)) runs after export for the heatmap. Then the STL is deleted.
- **Admission.**
  - One active job per 8 GB host; the queue holds at most 5 jobs (HTTP 429
    beyond that).
  - A job is admitted only if free disk is at least `N_max x 29 B + 2 GB`,
    plus the retained outputs of earlier jobs. N_max comes from the config
    (default 900 M points).
  - Projected N above N_max ends scanning early with a flagged partial
    result. Coarsening `s_cap` silently would cost coverage.
- **Timeouts.**
  - Soft deadline: hard minus 12 min (48 min by default with the existing
    3600 s hard limit). At the soft deadline the planner stops, registration
    uses the current estimate, and export runs with those poses. The 12 min
    reserve covers passes 1-2 and finalize at 900 M on a 125 MB/s disk
    (about 9.1 min, section 8).
  - Hard deadline: kill the tree, then run the short partial finalize from
    the journal (seconds) in a fresh process.
  - Watchdog: the pipeline writes `heartbeat.json` (stage, progress, RSS)
    every 10 s. With no heartbeat for 120 s the job is treated as hung and
    handled like the hard deadline.
  - Memory governor: above 6.5 GB RSS, no new tiles or ICP jobs are
    dispatched; above 7.5 GB, drain and partial-finalize. The cgroup limit is
    8 GB with `memory.high` at 7 GB.
- **Restart.** On service start, jobs in running states are resumed from
  their checkpoints if the deadline allows. Otherwise they are
  partial-finalized. The job table is one `job.json` per job, written by
  atomic rename.
- **Cleanup.**
  - The STL is deleted when simulation and scoring finish.
  - `spool/`, `work/` and the spill are deleted at READY, FAILED or
    PARTIAL_READY, after the PLY is finalized.
  - The PLY is kept until 24 h after the first complete download, capped at 7
    days (X1), and never past the 120 h service window plus teardown.
  - The sweeper runs every 60 s. Under disk pressure, new jobs are refused
    rather than deleting outputs that have not been downloaded.
- **Download.**
  - `GET /jobs/{id}/files/cloud.ply` uses a 128-bit unguessable token that
    expires with the TTL. The file is streamed from disk with
    `Content-Length`, HTTP Range support for resumable downloads of 4-13 GB
    files, `ETag` = SHA-256, and `Content-Disposition`.
  - The job also serves `preview.ply` (2-5 M points, for the web viewer) and
    `report.json` (QA without ground truth, timings, peak RSS, partial flag).
- **Capacity.** Five consecutive judge jobs at 300 M retain about 5 x 4.4 GB
  of PLYs, plus 8.7 GB for the active job: provision at least 40 GB. At 900
  M: 5 x 13.2 + 25, so provision at least 100 GB.

## 8. Estimates for 100, 300 and 900 M raw points

Assumptions:

- N = raw points after capture-host decimation (`s_cap` = 3 mm).
- Keyframes = N / 75 k (a 0.7 m2 usable view at 3 mm, from `time_model`).
- Output K = 0.7 N. The synthetic check kept 0.52-0.70 of raw for
  overlapping views at 3 mm capture spacing and 1.0 for single views.
  Undersides push the ratio up, so 0.7 is the conservative end.
- Hardware: 8 cores, disk at 250 MB/s sustained (cloud gp3-class volumes can
  be 125 MB/s; noted where it matters).
- Required compiled code: ICP (Open3D or small_gicp), a factor graph (GTSAM)
  and a thinning kernel (numba or a C extension). **None is installed in
  `.venv` today** [Measured]; licences go through `license_audit.md`.

The 900 M case assumes the object grows: 12 k keyframes. If 900 M instead
comes from denser capture on the same object (2 mm `s_cap`, or continuous-mode
redundancy), keyframes stay at about 4 k. Registration and graph cost then
stay at the 300 M figures, and K is capped by area at about 200-300 M.

### 8.1 Peak RAM (GB)

| Component | Scales with | 100 M | 300 M | 900 M |
|---|---|---|---|---|
| Runtime (Python, numpy, scipy, ICP and graph libraries) | fixed | 0.5 | 0.5 | 0.5 |
| Ingest queues: 12 streams x 2 frames x 24 MB (scan only) | fixed | 0.6 | 0.6 | 0.6 |
| Coarse proxies in RAM, 48 KB per keyframe | keyframes | 0.06 | 0.19 | 0.58 |
| Keyframe table, 4 KB per keyframe | keyframes | 0.01 | 0.02 | 0.05 |
| Proxy LRU (10 and 5 mm levels) | fixed | 1.0 | 1.0 | 1.0 |
| ICP workers, 6 x 50 MB | fixed | 0.3 | 0.3 | 0.3 |
| Pose graph and solver, about 40 KB per keyframe with fill-in | keyframes | 0.05 | 0.16 | 0.48 |
| **Phase: scan and online registration** | | **2.5** | **2.8** | **3.5** |
| Pass 1: spill buffers 0.5 + 4 workers x 60 MB + base | fixed | 1.3 | 1.3 | 1.3 |
| Pass 2: 6 workers x 360 MB (tile cap) + 0.25 writer queue + base | fixed | 3.0 | 3.0 | 3.0 |
| **Pipeline peak (max phase) x 1.25 allocator margin** | | **3.8** | **3.8** | **4.4** |
| Simulator during scan (hangar + 2 M-face object BVH + ray buffers; assumed 2.0, measure it) | object | +2.0 | +2.0 | +2.0 |
| **Hosted peak (scan phase + simulator) x 1.25** | | **5.7** | **6.0** | **6.9** |

Knobs, if a host has less RAM:

- Pass 2 workers: each worker is 0.36 GB.
- LRU size: 1.0 GB, can drop to 0.5.
- Tile cap: 4 M points.
- Simulator ray batch size.

None of them changes the output.

### 8.2 Disk (GB)

| Item | Per raw point | 100 M | 300 M | 900 M |
|---|---|---|---|---|
| Capture store (`.hsc`) | 9.5 B | 0.95 | 2.85 | 8.55 |
| Proxies, 192 KB per keyframe | about 2.6 B | 0.26 | 0.77 | 2.30 |
| Tile spill (95% survive soft filters) | 13.3 B | 1.33 | 3.99 | 11.97 |
| Output PLY (K = 0.7 N at 21 B) | 14.7 B | 1.47 | 4.41 | 13.23 |
| Telemetry, logs, journals, preview | fixed | 0.5 | 0.5 | 0.5 |
| **Peak, everything retained** | | **4.5** | **12.5** | **36.6** |
| **Peak, spill super-buckets deleted as their tiles finish** | about 28-33 B | **3.3** | **8.7** | **25.2** |
| Retained after cleanup (PLY + preview + report) | about 15 B | 1.6 | 4.5 | 13.3 |
| For reference: raw at 21 B, no copies | 21 B | 2.1 | 6.3 | 18.9 |

### 8.3 Post-scan wall time (minutes)

| Stage | Basis | 100 M | 300 M | 900 M |
|---|---|---|---|---|
| Ingest (decimate, normals, proxies, write) | about 0.2 us per point per core, during the scan | 0 | 0 | 0 |
| Pairwise ICP, all after the scan | 3 edges per keyframe x 0.17 s (bidirectional, 3 levels, multi-start on 10%) + 0.5 loop candidates per keyframe x 0.1 s; 6 workers at 70% | 3.0 | 8.9 | 26.7 |
| Pairwise ICP, online (residual: loops + 20% re-check) | same rates | 0.8 | 2.4 | 7.2 |
| Global graph, PCM and marginals | sparse LM, 3 robust rounds | 0.25 | 1.0 | 4.0 |
| Pass 1 | 22.8 B per point of I/O at 250 MB/s; CPU at 16 M points/s | 0.2 | 0.55 | 1.65 |
| Pass 2 | 28 B per point of I/O; CPU at 18 M points/s | 0.25 | 0.7 | 2.0 |
| Finalize (SHA-256 read, header, rename) | I/O bound | 0.1 | 0.3 | 0.9 |
| **Total, online registration** | | **1.6** | **5.0** | **16** |
| **Total, batch registration** | | **3.8** | **11.5** | **35** |
| Extra on a 125 MB/s disk | passes 1-2 and finalize I/O doubles | +0.5 | +1.5 | +4.5 |

Measured anchors: the numpy-only streaming benchmark wrote PLY at about 6.4 M
points/s and merged at about 15 M points/s per thread, with a warm cache
(`streaming_bench.md`). Pass 1 and 2 CPU rates assume 4-6 workers at a
similar per-thread rate plus a compiled thinning kernel. The ICP time per
edge (about 60 ms for one direction on 16 k points) is a library-class guess.
**Measure it first: it sets most of the runtime.**

The 30 min local budget (X4) includes the simulated scan. At 300 M the
pipeline needs about 5 min after the scan with online registration. That
leaves the simulator about 25 min, which `time_model` does not cover.

## 9. Where downsampling can erase thin surfaces or underside coverage

### 9.1 Synthetic evidence (`thinning_sim.log`)

The setup: 200 mm plane patches at random orientations, 6 trials per case,
and 40 k samples per trial. Each capture is a square grid with one rigid
normal offset (pose error) plus 0.5 mm per-point noise. Compare rows within a
case only. Differences between cases are dominated by the few random offset
draws.

| Case | Raw | Covering r = 2.5 | Layer-gated r = 2.5 | Voxel 3 mm, any point | Voxel 3 mm, centroid | Voxel 5 mm, centroid |
|---|---|---|---|---|---|---|
| A: 2 views, 1.5 mm spacing, pose sigma 1.0 | 100.0 | 99.9 | 100.0 | 99.9 | 100.0 | 98.1 |
| B: 2 views, 3 mm, pose 1.0 | 100.0 | 100.0 | 100.0 | 99.9 | 100.0 | 96.7 |
| C: 2 views, 1.5 mm, pose 2.0 | 100.0 | 99.8 | 99.9 | 99.9 | 100.0 | 94.6 |
| D: 2 views, 1.5 mm, pose 2.5 | 99.9 | **89.8** | 94.2 | 95.5 | 98.2 | **76.5** |
| E: 1 view, 2 mm, pose 1.0 | 100.0 | **96.2** | 97.0 | 97.9 | 99.6 | **85.7** |
| F: 1 view, 3 mm, pose 1.0 | 99.7 | 99.7 | 99.7 | 98.6 | 99.4 | 88.3 |

Values are 3 mm coverage in %. Kept density at r = 2.5 is 91-135 k per m2,
against 108-111 k per m2 for a single 3 mm capture.

What the table shows:

- **While pose error is in budget, thinning is almost free**: 0.2 pp or
  less in cases A-C, with 6.5x fewer points than 1.5 mm raw.
- **Registration-grade voxels must never be exported**: the 5 mm voxel lost
  1.9-23 pp in every case.
- **Thinning costs coverage where views disagree** (D: 10 pp) or where it
  thins a single view below a 3 mm grid (E: 3.8 pp). In D, redundancy between
  views rescued coverage: each sample needs only one well-placed view. The
  layer gate gets back about 4 pp of D. The design adds the posterior-sigma
  and single-view rules (section 3.3) so that these cells are not thinned
  across frames at all.
- 3 mm centroids scored well on flat patches because averaging cancels noise
  and splits the difference between layers. They are still rejected:
  - they are synthesized points with no single sensor id or timestamp (R7);
  - they shrink convex edges and pull thin trailing edges inward, which flat
    patches cannot show.
- Not modelled: curvature, edges, thin sheets, grazing incidence, or
  correlated pose error across neighbouring captures. These are covered by
  the experiments in section 10.

### 9.2 Risk register

| # | Where | Mechanism | Effect | Design rule |
|---|---|---|---|---|
| R1 | Any overlap, worst under the object | Cross-capture dedupe on prior poses, before the graph | keeps the copy that later moves away; holes | no cross-capture fusion before `poses.bin` is frozen (section 1) |
| R2 | Undersides, belly, wheel wells | Weakest anchoring: the TLS cannot see under the fuselage, and floor tags are rarely in an upward view, so pose sigma is highest exactly where views are fewest | plain thinning loses about 10 pp (case D) | no cross-frame thinning where posterior sigma exceeds 1.0 mm or layers disagree (section 3.3); planner schedules overlap between underside and side views |
| R3 | Single-view regions (most underside patches; low 0.4 m poses per `design_decision.md`) | Any thinning below the capture grid; "seen by 2 or more views" confirmation | 3.8 pp (case E); confirmation deletes the whole region | single-view cells are never thinned across frames; multi-view status only labels confidence |
| R4 | Flaps, slats, trailing edges, winglets, fairings (sheets 1.5-3 mm) | Covering radius r = 2.5 mm without normal gating: a back-face point within r of a kept front point is dropped, so back samples sit about sqrt(t^2 + gap^2), more than 3 mm, from the nearest point | back face loses coverage | normal gate (dot product above 0.5): opposite faces never suppress each other |
| R5 | Thin sheets in volumetric fusion | TSDF truncation band (3x voxel or more) is wider than the sheet; the SDFs of the two sides cancel | sheet vanishes | no TSDF or occupancy fusion for export (section 3.1) |
| R6 | Undersides seen from 0.4 m poses at grazing angles | Fixed-stride decimation: spacing grows as 1/cos(incidence). At 1120 px over 49.3 deg (0.77 mrad per px) and 0.5-0.94 m, native spacing is 0.38-0.72 mm, becoming 1.5-2.8 mm at 75 deg and 2.2-4.2 mm at 80 deg | stride k makes it k times worse; beyond about 80 deg even native data misses 3 mm | incidence-aware stride (section 2.1); the planner adds a less oblique view where native spacing exceeds `s_cap` |
| R7 | Same, at export | A hard grazing-angle filter (registration uses 75 deg) applied to export | deletes the only view of an underside strip | export keeps up to 80 deg; quality ordering removes oblique points only where a better point covers them |
| R8 | Antennas, pitot tubes, probes, edges seen edge-on | Statistical or radius outlier removal (few neighbours); two-sided depth-edge filters (a thin feature is all edge pixels) | feature deleted | no SOR or ROR in export; one-sided mixed-pixel removal only |
| R9 | Gear, tyres, low fairings near the floor | Floor removal with a RANSAC band of 2-5 cm | deletes scored surface just above the floor contact | export removes floor only below 4 mm with a vertical normal; the wider band applies to registration proxies only |
| R10 | Underside near bots working beneath it | Peer-robot masks inflated by odometry sigma (60-85 mm) | deletes object points near the bot | mask with graph-optimized peer pose, margin at most 15 mm; if peer sigma exceeds 10 mm, mask only inside the hull and flag |
| R11 | Object parts near hangar structure | Hangar-STL removal with a wide margin | deletes object points | margin at most 10 mm plus normal agreement |
| R12 | Everywhere | Exporting registration proxies (5-20 mm centroids) | 1.9-23 pp (cases A-F) | proxies are never written to the PLY |
| R13 | Convex edges, trailing edges | Centroids | edges shrink inward by up to about half a voxel | keep measured points only |
| R14 | Coverage map that drives rescans | 20 mm proxies on prior poses call a patch "covered" when it is not | hole found only after export; nobody rescans | rescan decisions use proxy coverage on current graph poses plus layer-disagreement cells; underside cells need 2 views where reachable |

## 10. Experiments before implementation

1. **ICP cost per edge** with the chosen library on real-size proxies
   (16 / 6 / 2 k points). Runtime depends on it most.
2. **Covering radius sweep** r = 1.5 / 2.0 / 2.5 / 3.0 mm on simulated 787
   captures, scored offline with `chunk_score.py`. Pick the largest r that
   loses under 0.5 pp against no thinning. Report size and coverage
   separately for underside cells.
3. **Thin-sheet and edge cases**: synthetic flap (1.5 / 3 / 5 mm thick),
   trailing edge, 6 mm rod, and a tyre 2 cm above the floor, through the full
   filter chain. This tests R4, R8 and R9.
4. **Layer-gate thresholds**: `tau_layer` and the posterior-sigma cut, against
   pose sigma 0.5-3 mm with correlated errors between neighbouring captures.
5. **Simulator RAM and raycast rate** at 2 M faces, which feeds the hosted
   peak (assumed 2.0 GB).
6. **Disk throughput on the chosen host** (passes 1 and 2 are I/O bound) and
   page-cache behaviour under the 8 GB cgroup.
7. **Crash injection**: kill at random points in each stage; resume must give
   a byte-identical PLY or the same point set (thinning is seeded and ordered).

## 11. Open questions

- PLY schema: is a per-point `timestamp` required, and with which name and
  type? This decides 21 B versus 13 B per point, which is 38% of output disk.
  Field name `sensor` (sample) or `sensor_id` (current `streaming.py`)?
- May TLS points appear in the final cloud (section 4)?
- Hosted host size: 8 GB RAM and at least 40 GB disk for 300 M; at least 100
  GB for 900 M with 5 retained jobs.
- Is the PLY download size acceptable to judges (4-13 GB)? If not, the
  covering radius is the lever, at a coverage cost to be measured in
  experiment 2.
