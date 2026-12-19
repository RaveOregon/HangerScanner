# Sample score check (GMR official sample)

Inputs: `data/official/scan.ply`, `data/official/b787_10.stl` (unmodified). Units are metres (inferred from bounds). Runtime 128 s. Full numbers in `sample_score_check.json`.

| Metric | Measured | Published |
|---|---|---|
| Points | 297,459 (header and data agree) | 297,459 |
| Sensor split | sensor 0: 1,113; sensor 1: 296,346 | n/a |
| Coverage at 3 mm | 0.137% (500k area-weighted samples); 0.134% (2M samples) | 0.13% |
| Coverage at 100 mm | 10.86% (500k); 10.84% (2M) | 10.9% |
| Median nearest-neighbour spacing | 20.4 mm (mean 21.0 mm) | 20 mm |
| Cloud bounds (m) | x -33.01..29.20, y -2.16..2.44, z 4.44..17.02 | n/a |
| Mesh bounds (m) | x ±34.15, y ±30.06, z -0.01..17.02; area 2128.5 m², watertight, 107,074 faces | n/a |
| RMS, exact point-to-triangle, random 20,000 points | 3.45 mm (median 2.82 mm); 100% of points within 100 mm; 53.8% within 3 mm | about 20 mm |
| RMS, KD-tree to 2M surface samples, all points (approximation) | 18.76 mm | about 20 mm |

Method: area-weighted `trimesh.sample.sample_surface` (seeded), then `scipy.spatial.cKDTree` nearest-neighbour queries from surface samples to cloud points. Coverage is the fraction of surface samples with a cloud point within the threshold.

## Caveats
- The coverage values and the 297,459 / 20 mm figures reproduce the published numbers. Coverage is a Monte Carlo estimate, so the 3 mm value moves by about ±0.003 points between sample sizes.
- The published about-20 mm RMS is not reproduced by exact point-to-surface distance (3.45 mm). The 18.76 mm KD-tree value is inflated by the roughly 33 mm spacing of the 2M surface samples, so do not use it as an RMS. It resembles the published figure only because both reflect sample spacing. The judge may define RMS differently, for example against surface samples or including pose error. The official definition is not confirmed.
- Every cloud point is within 100 mm of the surface, so the discard rule removes nothing and all points enter RMS.
- The cloud covers only a y band of about ±2.4 m and z 4.4–17.0 m, so it covers the upper fuselage strip only. The mesh extends to y ±30 m, which includes the wings, and to z ≈ 0.
- Mesh area is 2128.5 m² (units assumed metres). Coverage depends on surface-sample density (area-weighted), not on mesh vertices.
- Sensor tag 0 and 1 meanings are not defined in the PLY header.
