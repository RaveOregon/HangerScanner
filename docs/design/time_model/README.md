# Time and data-volume model: Small / Medium / Large

Status: design research, 2026-12-18. No submission code. Everything here is an analytic estimate built on labelled assumptions. Treat results as ±30% at best; the direction and ordering matter more than any single number.

Files (all in this directory):

- `README.md`: this summary.
- `time_model.csv`: full grid, 5,184 rows (4 layouts x 4 view areas x 3 capture x 3 settle x 3 ground speeds x 4 overlaps x 3 crane speeds).
- `model.py`: stdlib-only generator and the only place constants live. `python model.py` regenerates all CSVs.
- `sensitivity.csv`: one-at-a-time changes around the baseline. `thresholds.csv`: kill thresholds (bisected).

## Layouts

| Layout | Search (fixed) | Crane fine | Ground bots | Ground fine | Total sensors |
|---|---|---|---|---|---|
| S | 2 | 3 | 2 | 2 | 7 |
| M | 2 | 5 | 6 | 6 | 13 |
| L8 | 3 | 7 | 6 | 8 | 18 |
| L10 | 3 | 7 | 6 | 10 | 20 |

## Model

1. Surface = 2,128 m2 (measured: summed triangle area of `data/official/b787_10.stl`). The test object is unknown; the sensitivity table scales area 0.5x to 1.5x.
2. Coverable fraction 0.85 (ASSUMED: wheel wells, gear bays, gaps no sensor sees). Coverable area 1,809 m2.
3. Fine views = coverable area / (view area x (1 - overlap)) x 1.15 gap-fill rescan factor (ASSUMED). The `(1 - overlap)` rule treats overlap as one-dimensional; a 2-D grid would need fewer views, so this is on the conservative side.
4. Each stop costs: move (trapezoid profile, accel 0.5 m/s2 ASSUMED, +10% for turnarounds) + settle + capture. Step length = sqrt(view area) x (1 - overlap), 0.2-1.2 m.
5. Crane: one head, all crane fine sensors fire at each stop; each extra sensor adds 0.8 of a view (ASSUMED redundancy). Crane efficiency 0.85 (ASSUMED).
6. Ground: bots run independently and in parallel. Efficiency = 1 - 0.04 x (bots - 1) (ASSUMED deconfliction loss): 0.96 for 2 bots, 0.80 for 6. Bots with more than one sensor get the same 0.8 factor.
7. Crane and ground work in parallel: scan time = max(crane, ground), never the sum. Two splits are reported:
   - fixed split (primary): crane gets 50% of surface area (ASSUMED, roughly the top-facing half). This is the realistic number, because the crane cannot reach undersides and bots cannot reach upper surfaces.
   - balanced: the best case if work could be shifted freely until both finish together. A lower bound, not a plan.
8. Total = search 120 s + plan 60 s + scan + serial registration/merge (120 s + 10 s per 100 M raw points). All ASSUMED. Stop-and-go is assumed; continuous scanning is a mitigation, not the baseline.
9. Battery and charging are not modelled. Add them before relying on any figure under 48 min.

Data volume: points = views x view area / spacing2 (raw, including overlap); unique surface points = coverable area / spacing2. Bytes per point: 13 B is measured from the organizers' `scan.ply` (3,867,171 B / 297,459 pts: xyz float32 + uchar sensor). The rules also want a timestamp, so 21 B (adds float64) is used for sizing. Working RAM = 2.5 x raw (ASSUMED: float copies, voxel hash or KD-tree, normals). Disk = 2 x raw + merged output.

## Baseline

View 0.5 m2, capture 1 s, settle 1.5 s, ground 0.8 m/s, overlap 40%, crane 0.5 m/s.

| Layout | Fine views | Crane scan | Ground scan | Bottleneck | Total, fixed split | Total, balanced |
|---|---|---|---|---|---|---|
| S | ~6,900 | 118 min | 136 min | ground | ~142 min | ~132 min |
| M | ~6,900 | 73 min | 55 min | crane | ~79 min | ~68 min |
| L8 | ~6,900 | 53 min | 43 min | crane | ~59 min | ~53 min |
| L10 | ~6,900 | 53 min | 36 min | crane | ~59 min | ~48 min |

No layout meets 30 or 48 min at baseline. The cause is the per-view stop cost, not hardware reach.

## Feasibility across the grid

Total minutes (fixed split) by view area, capture 1 s / settle 1.5 s / 40% overlap, plus the optimistic corner (capture 0.5 s, settle 0.5 s, overlap 30%):

| Layout | 0.5 m2 base / opt | 1.0 m2 base / opt | 2.0 m2 base / opt |
|---|---|---|---|
| S | 142 / 88 | 80 / 52 | 46 / 32 |
| M | 79 / 50 | 46 / 31 | 28 / 20 |
| L8, L10 | 59 / 38 | 35 / 24 | 22 / 16 |

Of the 1,296 grid points per layout (fixed split), counting those within 48 min: S 111 (0 within 30), M 429 (120 within 30), L8 and L10 612 (297 within 30). Smallest total in the grid: S 32, M 20, L 16 min.
At 0.2 m2 views no grid point reaches 48 min in any layout (best totals: S 182, M 101, L 74 min).

Reading: view area per sensor dominates. 30 min needs roughly L-size with 1.0 m2 views, or M with 2.0 m2 views. S needs 2.0 m2 views and fast settling to reach even 48 min. A 2.0 m2 view means about 1.4 m footprint; whether a sensor can hold 3 mm accuracy at that standoff is an open sensor question this model does not answer.

## Sensitivity (M layout, baseline total 79 min)

| Change | Total (min) |
|---|---|
| View 0.2 / 1.0 / 2.0 m2 | 172 / 46 / 28 |
| Settle 0.5 / 3 s | 63 / 103 |
| Capture 0.5 / 2 s | 71 / 95 |
| Overlap 30% / 50% / 60% | 71 / 90 / 107 |
| Ground speed 0.4 / 1.0 m/s | 79 / 79 |
| Crane speed 0.25 / 1.0 m/s | 85 / 79 |
| Object area x0.5 / x1.5 | 42 / 116 |
| Crane share 30% / 70% | 82 / 108 |
| Rescan 1.0 / 1.4 | 69 / 95 |

Findings:

- Ground speed and crane speed barely matter. Steps are 0.2-1.2 m and accel-limited, so cycle time is mostly settle + capture. Buying faster carriers does not help; cutting stop time does.
- Doubling the view area roughly halves the time. Overlap from 40% to 60% adds about 35%.
- Object size is linear: a 1.5x larger object costs about 1.5x time.
- Crane share matters. If most surface is crane-only (70%), the crane is the single point of failure, and extra bots do not help. L10's balanced time (48 min) is 10 min lower than its fixed-split time (59 min) for this reason.
- S is ground-limited (2 bots); M and L are crane-limited. Past M, extra ground bots add little unless crane share falls.

## Data volume (M layout, 0.5 m2 views, 3 mm unless noted)

Raw volume depends on overlap and rescan, not on layout or view area (every layout covers the same surface).

| Case | Raw points | Raw size at 21 B | RAM (2.5x) | Disk |
|---|---|---|---|---|
| 2 mm, 40% overlap | ~870 M | 18 GB | ~46 GB | ~46 GB |
| 3 mm, 30% overlap | ~330 M | 6.9 GB | ~17 GB | ~18 GB |
| 3 mm, 40% overlap | ~385 M | 8.1 GB | ~20 GB | ~20 GB |
| 3 mm, 60% overlap | ~580 M | 12 GB | ~30 GB | ~29 GB |
| 5 mm, 40% overlap | ~140 M | 2.9 GB | ~7 GB | ~7 GB |

Unique surface points at 3 mm: ~200 M (4.2 GB at 21 B, 2.6 GB at 13 B). At 13 B the 3 mm baseline raw cloud is 5.0 GB. For scale, the official sample has 0.3 M points.

Memory and disk pressure: a 3 mm full cloud is more than 20 GB in RAM if held whole. A 16 GB laptop fails; 2 mm does not fit in 32 GB. The cloud must be streamed per sensor, voxel-downsampled to the target spacing as it arrives, and written in chunks. Hosted mode needs the same. The 30 min local limit (X4) is also a wall-clock compute limit; serial registration of hundreds of millions of points is a separate risk this model only prices crudely.

## Kill thresholds

Hard limits at baseline, fixed split, bisected in `thresholds.csv` (one parameter varied, others at baseline):

| Layout | Limit | Min view area (others baseline) | Max settle (others baseline) |
|---|---|---|---|
| S | 30 / 48 min | 3.6 / 1.9 m2 | none / none (even 0 s fails) |
| M | 30 / 48 | 1.8 / 0.9 m2 | none / none |
| L8, L10 | 30 / 48 | 1.2 / 0.64 m2 | none / 0.6 s |

Decision rules (derived from the above, apply to the sensor study):

- Kill S for the 30/48 min goal unless a sensor delivers at least ~2 m2 usable views at 3 mm, with settle under 0.5 s.
- Kill any layout whose measured usable 3 mm view is under ~0.9 m2 for M or ~0.65 m2 for L; those layouts cannot hit 48 min at baseline stop costs.
- Kill stop-and-go scanning when settle + capture per stop exceeds the following (40% overlap, 0.8 m/s, fixed split, capture and settle split evenly): L10 at 1.0 m2, 1.8 s for 30 min and 4.8 s for 48 min; L10 at 0.5 m2, 0.1 s and 1.6 s; M at 1.0 m2, 0.6 s and 2.8 s; M at 2.0 m2, 3.1 s and 7.5 s. Past those, move to continuous capture (settle ~0), which the model approximates with settle = 0.
- Kill 2 mm spacing as a design target: ~870 M raw points and ~46 GB working RAM, with no score benefit stated for the 3 mm metric. Use 3 mm, and downsample to 3-4 mm spacing before registration.
- Kill relying on crane share above ~60%: L's time grows with crane share while the bots idle. Plan surfaces so ground bots take at least 40-50% of the area.
- Kill any plan whose raw cloud, at 21 B per point, exceeds available RAM / 2.5 without streaming.

## Caveats

- Constants marked ASSUMED are untested. The model has no occlusion, collision, reachability, battery, localization-error or planning-latency terms. Every one of them adds time.
- Crane and ground work overlap in time, but both depend on the same shared coverage map; real gaps surface late and add rescans (covered only by the 1.15 factor).
- "Total sensors" counts all sensors including search; the 20-sensor budget is met only by L10 and only at the limit.
- The 30 and 48 minute limits are applied to simulated scan time plus the serial processing estimate. If the 48 min limit refers to simulated time alone, subtract the ~3-5 min processing term.


