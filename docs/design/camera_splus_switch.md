# Camera switch for layout H: Photoneo MotionCam-3D Color M+ for all 10 fine sensors

Status: provisional, pending spec check. Owner decision, 2026-12-19. The file name keeps "splus" from the first request (S+ for all). A later owner instruction replaced S+ with the Color M+, so the file describes the M+ switch. Values: `docs/design/external_reports/photoneo_motioncam_comparison.md` (datasheets and Graftek prices checked Dec 19, 2026).

## What changed

| Place | Before | After |
|---|---|---|
| BOM `docs/submission/bom_h_draft.md` | crane 4 x S+, ground 6 x M | 4 + 6 x Color M+, marked provisional, pending spec check; notes list the cross-talk limit |
| Write-up `docs/submission/writeup_draft.md` | S+ and M paragraphs | one M+ paragraph |
| PDF `docs/submission/bom_h_draft.pdf` | old BOM | rebuilt with `build_bom_pdf.py` |
| Sensor file `docs/submission/sensor_config_draft.json` | S+ crane, M ground | M+ for both, datasheet values; candidate totals updated |
| Sim config `prototype/config/{small,medium,medium_h}.json`, `motioncam_like` | "M+ class", assumed values | M+ with datasheet values |
| Python fallback `prototype/sensors/__init__.py` `MOTIONCAM_LIKE` | FOV 60 x 40, range 0.5-3.5 m, sigma 2 mm | FOV 49.8 x 37.2, range 0.63-1.574 m, sigma 0.1 mm |
| `prototype/experiments/config_report.py` | note said sim and BOM differ | note says both name M+ |

Not touched: `prototype/integration.py`, `prototype/coverage_planner.py` (outside agent), `prototype/viewer/*`, `prototype/tests/*`, `sensor_models.json` (its test lists the exact set of ids, so an M+ entry is not added; the values are in the comparison file).

## Sim model, old vs new

| Field | Old (assumed) | New (M+ datasheet) |
|---|---|---|
| Range | 0.5 - 1.6 m | 0.63 - 1.574 m |
| Stand-off sweep | 0.5, 0.8, 1.0, 1.3, 1.6 | 0.7, 0.907, 1.0, 1.3, 1.5 |
| FOV (h x v) | about 44.7 x 33.1 deg from a 1.317 x 0.951 m footprint at 1.6 m | 49.8 x 37.2 deg from 841 x 610 mm at 907 mm |
| Point spacing | 0.40 mm per m | 0.573 mm per m (0.52 mm at 907 mm, 2 MP) |
| Base sigma at 1.0 m | 0.45 mm | 0.10 mm (dynamic 0.09 mm at 907 mm) |
| Sigma low / high | 0.3 / 0.6 mm | 0.08 (static) / 0.6 (dynamic calibration) mm |

The planner and the run read these from the config, so the 1.0 m stand-off sits inside the new range. Min range rises from 0.5 to 0.63 m. The FOV is about 5 degrees wider than before. The scan areas given are not a single pinhole cone, so the optimal-distance values are used. The sim uses the 2 MP spacing. Dynamic mode (0.9 MP, 0.78 mm at 907 mm) is coarser and is not modelled.

## Cost

| | Low | High |
|---|---|---|
| Crane 4 x M+ | 70,266 | 77,700 |
| Ground 6 x M+ | 105,399 | 116,550 |
| 10 fine sensors | 175,665 | 194,250 |
| Sensor subtotal (was 238,453 - 376,774) | 254,338 | 390,400 |
| Layout H total, compute outside (was 350,353 - 582,674) | 366,238 | 596,300 |
| With compute (was 360,353 - 608,674) | 376,238 | 622,300 |
| Small candidate (2 + 4 M+; was 215,633 - 292,716) | 224,872 | 299,550 |
| Medium draft, structures at $0 (was 330,453 - 502,274) | 346,338 | 515,900 |

The first request (S+ for all 10) would have given 345,973 - 562,550. The M+ costs about 20,000 - 33,700 more for the same count.

## Camera comparison

| | S+ | M | M+ (chosen) |
|---|---|---|---|
| Range | 0.63 - 1.574 m | 0.497 - 0.939 m | 0.63 - 1.574 m |
| Dynamic Z-noise near / opt / far | 0.06 / 0.12 / 0.27 mm | not given | 0.04 / 0.09 / 0.21 mm |
| Dynamic calibration | 1.0 mm | not given | 0.6 mm |
| Price each | $16,317.00 - $16,852.50 | $17,083.50 - $19,404 | $17,566.50 - $19,425 |

## Run check (one small cube run)

Run: `prototype/run_small.py --stl prototype/outputs/h_smoke/cube.stl --mode stop_and_go --seed 11 --max-views 4 --max-rays 3000 --config prototype/config/small.json`. Output `prototype/outputs/camera_mplus/cube` (git-ignored). One run only, because host memory was tight. The brief named `medium_h.json`. `small.json` was used because the earlier saved cube run (`prototype/outputs/hangar_wiring/cube`) used the Small fleet (2 crane, 4 ground), and the model block is the same in both files.

| | Before (saved run) | After (M+) |
|---|---|---|
| Planned views | 13 (13 ground) | 4 (4 ground) |
| Captures | 4 (capped) | 4 (capped) |
| Planner cell coverage | 109 / 109 | 23 / 26 |
| Cloud points | 8,726 | 3,927 |
| coverage_3mm | 4.8% | 8.5% |
| coverage_100mm | 67.0% | 100% |
| Point-to-mesh RMS | 0.58 mm | 0.65 mm |

This is not a like-for-like change. The two runs search different clouds (9,472 vs 2,251 points, 109 vs 26 cells), so the cube STLs differ, and `coverage_planner.py` has uncommitted edits by the outside agent. Do not read the drop from 13 to 4 planned views as an M+ effect. The saved run's STL was not found, and no second run was done. What the run does show: the M+ spec loads, the planner uses FOV 49.8 x 37.2 and range 0.63 - 1.574, the sensor event shows sigma 0.1 mm, and the run finishes with exit 0.

## Checks

- `prototype/experiments/config_report.py`: no flags; camera note reads M+ for both.
- `prototype/tests/test_sensors.py`: 7 passed. `test_sensor_models.py` and `prototype/experiments/test_config_report.py`: 13 passed.
- Not run: b787, the full suite, other planner tests.

## Open items

- Cross-talk: Photoneo shows 2 overlapping projectors. Four on one crane head is unverified. Plan: Red/Blue mix or sequential hardware triggers.
- M+ power draw is not published [E]. The AMR power note keeps its estimate.
- Ground reach: the min range is now 0.63 m and the max 1.574 m. Low and underside views were not re-tested on the 787.
- `range_m.assumed` is still true in the sim config because the field gates other code. The values are datasheet values.
- `medium_layout_options.json` still prices H with the old cameras.
- Another agent's uncommitted block in the configs (`coverage_planner` envelope settings) was left out of this commit.
