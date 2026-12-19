# Scorer parity check

Test: `prototype/tests/test_scorer_parity.py` (5 pass, 152 s). Inputs: `data/official/scan.ply` (297,459 pts), `data/official/b787_10.stl` (area 2128.5 m2, bounds x/y +-34.15/30.06, z 0..17.02). `prototype.estimation.score_cloud`, 500,000 area-weighted samples, `default_rng(0)`. Units metres.

## Official sample vs published

| Metric | Measured | Published |
|---|---|---|
| coverage_3mm | 0.136% | 0.13% |
| coverage_100mm | 10.88% | 10.9% |
| median NN spacing | 20.4 mm (mean 21.0) | 20 mm |
| point-to-mesh RMS (exact, 20k random points) | 3.45 mm (median 2.82, max 20 mm) | ~20 mm |
| sample-to-cloud RMS, matches <= 100 mm | 20.1 mm | ~20 mm |

Coverage and spacing reproduce. The scorer is consistent with the organizers' for these metrics.

## Why published RMS (~20 mm) differs from point-to-mesh RMS (3.45 mm)

- Point-to-mesh RMS measures each cloud point's distance to the true surface. Every sample point is within 20 mm of the surface and 54% are within 3 mm, so the figure is 3.45 mm. A rigid best-fit alignment barely changes it (3.18 mm), so a pose-alignment correction is not what moves it to 20 mm.
- The published ~20 mm is reproduced (20.1 mm) by the reverse direction: for each surface sample, the distance to the nearest cloud point, RMS over samples with a match within 100 mm. That value is set by point spacing (about 20 mm), not by surface accuracy. A sparse but exact cloud scores ~20 mm here.
- The same reverse direction without the 100 mm cutoff is 7.06 m, dominated by the surface far from the cloud (76.5% of mesh samples lie outside its bounding box).
- Inference: the 20.1 mm match to the published value is strong but the organizers' definition is unconfirmed. The scan covers only y +-2.4 m, z 4.4..17.0 m; 23.5% of mesh samples lie in its bounding box, and 46% of those are within 100 mm.
- Consequence for our prototype: `integration.py` reports RMS as point-to-surface over points within 10 mm (the first definition). It is not comparable to the published ~20 mm, and a dense cloud will score far better under the reverse-direction definition as well. Report both until the definition is confirmed.

## Small full-run cloud (`prototype/outputs/small_full_stop/cloud.ply`)

| Item | Value |
|---|---|
| points | 697,520 (sensor 1: 328,847; 2: 326,401; 3: 19,369; 4: 15,503; 5: 7,400) |
| bounds | x -34.15..0.73, y -30.06..30.06, z 5.47..7.55 |
| coverage_3mm / coverage_100mm (this scorer, 500k samples) | 0.29% / 0.52% (run's own score.json: 0.28% / 0.52%) |
| median NN spacing | 2.13 mm |
| point-to-mesh RMS (20k pts) | 1.16 mm (p95 2.3 mm, max 4.0 mm) |
| mesh samples inside cloud bbox (+100 mm) | 23.3%; coverage within that box 1.2% (3 mm), 2.2% (100 mm) |

Coverage is low because the cloud holds little surface, not because points are wrong:

1. Point count times spacing area: 697,520 x (2.13 mm)^2 = 3.2 m2, about 0.15% of 2128.5 m2. Even a perfect disjoint 3 mm disk per point gives at most 19.7 m2 (0.93%). Measured 0.29% fits.
2. Bounds: z spans only 2.1 m of a 17 m tall object, and x stops at 0.73, so the x>0 half is absent. Only about 23% of the surface is near the box, and coverage inside it is just 1-2%. The cloud is a thin horizontal band across the wing span (y +-30 m), not a full-surface pass.
3. Capture budget (run_log.json): 58 captures, 59 planned views, `max_rays` 20000 per view (166 x 120 sensor), 0.5-1.6 m range. Per-view footprint is about 1 m2, so 58 views reach a few percent of area at best, well under the 80% target.
4. Points that exist are accurate (1.16 mm RMS, all within 10 mm of surface), and spacing is 2 mm, so sensor noise and pose error are not the limiter. The pose error in the log (mean 1.5 mm, max 2.9 mm) is within the 3 mm tolerance.

Conclusion: the low Small-run coverage is a planning/coverage-extent limit (views cover one z band and one half), not a scorer fault. The same scorer gives 0.136% / 10.88% on the official sample, matching the published values.

## Not checked
- Official RMS definition (unconfirmed, inferred above).  Seed-to-seed variation of the 3 mm figure was not measured. Did not run Small with more views or edit the planner.

