# Visibility ceiling raycast (design research)

Status: **complete, 29 of 29 cases.** The first run stopped after 19 cases; the remaining 10 were run in a continuation (about 3.5 minutes). This is a visibility ceiling, not a full-scan claim.

Files (all under `C:\Users\steve\Documents\hangerscanner\docs\design\visibility\`):
- `C:\Users\steve\Documents\hangerscanner\docs\design\visibility\visibility_analysis.py`: the analysis script. Ground truth meshes are read only here, never in autonomy.
- `C:\Users\steve\Documents\hangerscanner\docs\design\visibility\visibility.json`: results parsed from the stopped run's stdout (totals only).

## Method
Samples on the surface of the official `b787_10.stl` (50k) and synthetic box-union objects (small cube, flat plate, tall pole, hollow open-top box, hollow cave open on one side, L shape, table with 0.3 m x scale gap) at scales x0.5, x1, x2, x4. Floor-contact faces are excluded. Occluders: the object plus `Hangar_model.stl` (Embree). A sample counts as seen if it is inside range, inside a conical FOV, has incidence <= 60 deg, and the ray is not blocked. Poses are rejected within 0.3 m of geometry; crane poses also need a clear column above them.

- Fixed: 20 sensors (8 ceiling at z=24 looking down, 8 mid-wall at z=10, 4 low wall at z=2), range 1-40 m, half-FOV 35 deg.
- Crane: grid over the object footprint, height = local top + 0.8/1.2/2.0 m; nadir, four 40-deg oblique views, and an inward oblique view outside the footprint. Range 0.3-3.0 m, half-FOV 30 deg.
- Ground: ring poses around the footprint plus a floor grid; heights 0.4/1.0/2.0 m; inward, up45, down45 (grid also up90). Same range and FOV as crane.
- Units: coverage is area-weighted percent of sampled surface; "pp" is percentage points. Gate: ground adds >= 5 pp over crane+fixed.

## Results: 29 of 29 cases complete (% of sampled surface, crane+fixed -> +ground)
The first 19 cases come from the first run's log (totals only). The last 10 (marked **new**) came from a continuation run with full breakdowns in `visibility.json` (`breakdown_available: true`). The first 19 were not rerun.

| case | crane+fixed | +ground | ground add (pp) | gate >=5 pp |
|---|---|---|---|---|
| b787_10 | 58.3 | 81.0 | 22.7 | pass |
| small_cube x0.5 / x1 / x2 | 100 | 100 | 0 | fail |
| flat_plate x0.5 / x1 / x2 | 100 | 100 | 0 | fail |
| tall_pole x0.5 | 100 | 100 | 0 | fail |
| tall_pole x1 / x2 | 85.6 / 68.9 | 100 / 85.8 | 14.4 / 16.9 | pass |
| hollow_open_top x0.5 / x1 / x2 | 100 | 100 | 0 | fail |
| hollow_side_cave x0.5 / x1 | 78.7 / 86.5 | 86.6 / 100 | 7.9 / 13.5 | pass |
| L_shape x0.5 / x1 | 90.2 / 89.7 | same | 0 | fail |
| table_overhang x0.5 / x1 | 59.4 / 59.2 | 59.7 / 59.4 | 0.3 / 0.2 | fail |
| **new** hollow_side_cave x2 | 66.2 | 100 | 33.8 | pass |
| **new** L_shape x2 | 89.4 | 93.3 | 3.9 | fail |
| **new** table_overhang x2 | 58.6 | 68.9 | 10.3 | pass |
| **new** small_cube x4 | 100 | 100 | 0 | fail |
| **new** flat_plate x4 | 100 | 100 | 0 | fail |
| **new** tall_pole x4 | 60.6 | 68.9 | 8.3 | pass |
| **new** hollow_open_top x4 | 85.6 | 100 | 14.4 | pass |
| **new** hollow_side_cave x4 | 53.8 | 100 | 46.2 | pass |
| **new** L_shape x4 | 87.5 | 99.5 | 12.0 | pass |
| **new** table_overhang x4 | 58.6 | 98.9 | 40.3 | pass |

## New breakdowns (new 10 cases only; not available for the first 19)
- Underside (faces with normal z < -0.5), crane+fixed -> +ground: hollow_side_cave x2 0 -> 100%, x4 0 -> 100%; L_shape x2 0 -> 96.4%, x4 0 -> 100%; table_overhang x2 0 -> 24.2%, x4 0 -> 98.7%. Crane+fixed saw no underside in any case. Other cases have no underside faces.
- Ground add by pose height, in pp over crane+fixed: table x4 is 40.3 at 0.4 m, 4.3 at 1.0 m, 0.1 at 2.0 m, and table x2 is 10.4 / 0.5 / 0. hollow_side_cave x4 is 1.0 / 42.8 / 46.2, and hollow_open_top x4 is 1.4 / 11.0 / 14.4. tall_pole x4 is 2.2 / 4.7 / 8.3. Low (0.4 m) poses matter for gaps under objects, and 1-2 m poses matter for tall and cavity objects.
- Ring poses alone add 0-8 pp (up to 7.5 for hollow_side_cave x2, 7.1 for table x4). The floor grid supplies most of the gain.
- Full per-carrier, per-direction and per-group tables are in `visibility.json` under each new case's `detail`.

## Kill / continue
- **Ground layer: continue.** It passes the >=5 pp gate on the 787 (+22.7) and on 11 of 28 synthetic cases. Passes cluster on large objects and on anything with an underside or cavity.
- **x2/x4 result:** ground passes in 8 of 14 cases. x2 passes: hollow_side_cave, table_overhang, tall_pole. x2 fails: small_cube, flat_plate, hollow_open_top, L_shape (+3.9 pp total, but +96.4 pp on its underside). x4 passes: tall_pole, hollow_open_top, hollow_side_cave, L_shape, table_overhang. x4 fails: small_cube, flat_plate.- **Underside is the ground layer's job.** Crane+fixed reaches 0% of underside everywhere; ground reaches 96-100% except the low table gap at x2 (24.2%), where the 0.3 m clearance rule limits entry.
- **Do not require ground for compact, flat or open-top objects below x4.** Crane+fixed already reaches 100%.
- Ground reaching undersides needs low poses (0.4 m) and floor-grid access into free space beneath the object. The underside-entry safety protocol is still unproven.
## Limitations
- Underside, per-carrier and height breakdowns exist only for the 10 new cases. The first 19 have totals only and were not rerun.
- Visibility only: no noise, no registration, no density, 3 mm accuracy or timing. Idealized sensors and perfect poses. Fixed sensors at 40 m cannot reach 3 mm, so fixed 'coverage' is detection-grade.
- Poses are a coarse hand-built set, not optimized, and clearance is a simple 6-ray check. Ground 'under the aircraft' assumes carriers can enter free space under the wings, which the safe-entry protocol has not validated.
- Synthetic shapes are boxes and the L-shape and table are not realistic. The 787 file is approximate geometry. Sample counts after contact removal are about 5-10k per synthetic object.
- The script now writes JSON after each case and has an --only option. All reported numbers used 10,000 requested synthetic samples. The continuation redrew samples with the same seed, so sample counts differ slightly from the first run's.
- The first run needed more than its 15-minute cap for all 29 cases at this pose density.


