# Reconciled Small / Medium / Large time model

Status: design analysis, 2026-12-18. Candidate layouts, nothing simulated, no hardware chosen. Every number is a planning estimate from labelled assumptions. Treat results as a range, not a prediction.

Files in this directory:

- `README.md`: this file.
- `reconciled.csv`: 36 rows (6 fleet/workload cases x stop-and-go and continuous x best/base/worst), with Monte Carlo P10/P50/P90, drivers, first-break strings, point counts and RAM.
- `reconcile.py`: stdlib-only model. `py reconcile.py` regenerates the CSV. Flags: `--legacy` replays `time_model/model.py` (reproduces its 142 / 79 / 59 min exactly), `--walk` prints the reconciliation walks below, `--thresholds` prints single-parameter limit crossings.

## Answer

- **Main driver: crane throughput.** The crane head is the bottleneck in all 12 cases at base. The ground fleet finishes in 1/2 to 1/36 of the crane's time (2x faster on the 787 with Large, 36x on the class-L box) and then idles. Crane throughput is (crane sensors) x (usable 3 mm view area) x (effective crane speed, or 1/(settle + move) per stop). In continuous mode the most sensitive single parameter is crane speed with row-turn cost folded in (`crane_v`, 0.2 to 0.67 m/s). In stop-and-go it is crane settle time per stop (`crane_settle_s`, 2 to 15 s). Usable view area is second in both.
- **Can Small meet 48 min? Only conditionally.** Small (1 TLS, 2 crane sensors, 4 bots) meets 48 min plausibly only in continuous mode and only if the object is about the 20 x 15 x 6 m class (720 m2 surface). Base 37 min, P10 to P90 34 to 55 min, 74% of Monte Carlo draws at or under 48. On the 787-10 surface (2,128 m2) base is 63 min, P10 to P90 53 to 97, 4% at or under 48. Stop-and-go does not reach 48 min in any base case; its best corner is 35 min (small object) and 55 min (787), and no Monte Carlo draw passes. Small does not plausibly meet 30 min (2% of draws on the small object).
- **First parameter to break 48 min** (Small, small object, continuous, others at base): crane speed falling below 0.32 m/s. The next ones are view area and turn time. **First to break 30 min**: no single parameter is enough; view area must reach about 1.24 m2 (the best-case value) or crane turn cost must drop to about 9 s.
- Medium: 37 min base on the 787 in continuous mode (P10 to P90 33 to 57, 73% at or under 48), but 63 min on its own 40 x 30 x 10 m class object. Large: 26 min on the 787 continuous (98% at or under 48, 50% at or under 30); 116 min on its own 60 x 50 x 20 m class.

## Why earlier estimates differed

| Source | Small | Medium | Large | What it assumed |
|---|---|---|---|---|
| `sensor_error` | 58 to 328 min | 26 to 146 min | n/a | 787 surface, 4 s per view flat, perfect parallelism of all fine sensors, 4 fine (Small) and 9 (Medium), view 0.78 m2 at LR110 1.0 m. No motion, settle, crane/ground split or overhead |
| `time_model` | ~142 min | ~79 min | ~59 min (L8) | 787, stop-and-go, settle 1.5 s, capture 1 s, accel 0.5, 40% overlap counted 1-D, Small = 3 crane + 2 bots, 20-sensor-class fleets |
| `continuous_scanning` | ~11 min continuous, ~44 stop | ~43 / ~190 | ~110 min / ~10 h | Class boxes 20x15x6, 40x30x10, 60x50x20, crane workload = top + sides above 3 m, 5 crane sensors with 4 m swath, full-FOV view, crane settle 5 s, x1.3 complexity |
| `canonical_layouts` | not timed; says S ~142, M ~79, L ~59 are invalid for 7/13/19 | | | 2/4/6 crane sensors, 4/5/6 bots; new fleets |
| `prototype/config/small.json` | gate: 48 min needs usable view >= 1.9 m2 stop-and-go (>= 1.0 to continue) | | | 2 crane + 4 ground sensors, 4 bots, 30% overlap, crane settle 5 s, ground 0.6 s |

Five things differ at once, so the numbers cannot be compared directly:

1. **"Small" means three things.** In `sensor_error` and `time_model` it is a sensor fleet scanning the 787. In the continuous report it is a 20 x 15 x 6 m object. In `pose_budget` it is an object up to about 3 m. The canonical layouts fix the fleet and say nothing about the object. This file models fleet x workload explicitly: each fleet on its own class object (S/M/L) and each fleet on the 787.
2. **Workload size.** The 787 is 2,128 m2. The class boxes are 720 / 2,600 / 7,400 m2 (top + sides), so Small on the small box has 3x less surface than on the 787.
3. **Sensor count and credit.** The continuous report gives the crane 5 sensors with full credit (4 m swath). Canonical Small has 2, with 0.8 value per extra sensor on a carrier.
4. **Stop cost.** `time_model` used settle 1.5 s for crane and ground. The continuous report and `small.json` use 5 s for a rigid crane head (2 to 15 s range) and about 0.6 s for bots. Accel was 0.5 versus 0.2 m/s2 for the crane.
5. **Overlap rule.** `time_model` computed the step length as `side x (1 - overlap)` but counted views with `1 - overlap`, an inconsistent 1-D rule; its README says a 2-D grid would need fewer views, which is backwards. A grid with linear overlap `ov` on both axes adds only `(1 - ov)^2` of new area per stop. This file uses `(1 - ov)^2` for stop-and-go (consistent with `small.json`'s pitch rules) and `(1 - ov)` for continuous (along-track overlap costs only frame rate). Switching Small on the 787 back to the 1-D rule gives 222 instead of 314 min base.

### Reconciliation walks (`py reconcile.py --walk`)

Continuous report, Small crane scan, to canonical Small at base parameters (crane scan minutes). The replica starts at 9.0 (continuous) and 34 (stop-and-go) versus the report's published ~11 and ~44 (which include x1.3); it is within 20 to 25%.

| Step | Continuous | Stop-and-go |
|---|---|---|
| Report parameters (5 crane sensors, full-FOV 1.31 m2 view, x1.3, coverable 1.0) | 9.0 | 34.2 |
| coverable 0.85 and rework 1.15 (time_model pair) | 6.8 | 25.7 |
| 5 crane sensors to 2 (canonical Small) | 16.9 | 64.3 |
| array efficiency 1.0 to 0.8 | 18.8 | 71.4 |
| crane efficiency 1.0 to 0.85 | 22.1 | 84.0 |
| usable view 1.31 to 0.70 m2 | **30.1** | **146.7** |

`time_model` baseline Small to canonical Small on the 787, stop-and-go (scan minutes, then total 314 with 8 min serial):

| Step | Scan min |
|---|---|
| time_model baseline (ground-limited, 2 bots) | 136 |
| fleet to 2 crane / 4 bots / 4 ground (crane now limits) | 171 |
| overlap rule 1-D to 2-D at 0.40 | 285 |
| overlap 0.40 to 0.30 | 217 |
| view 0.5 to 0.7 m2 | 162 |
| capture 1.0 to 0.5 s | 145 |
| crane settle 1.5 to 5 s | 261 |
| crane accel 0.5 to 0.2 m/s2 | 306 |

`sensor_error` formula, N = 2128 x 1.5 / (A x 0.75 x 0.7), 4 s per view: 4 fine sensors 131 min (LR110 at 1.0 m); canonical Small's 6 fine sensors 87 min; Medium's 10 fine 52 min. It is the optimistic end because every sensor is assumed to work at 4 s per view with no travel, no crane/ground split and no efficiency loss.

## Parameter table

One table drives everything (`PARAMS` in `reconcile.py`). Best = fastest or smallest, worst = slowest or largest. Best/worst corners stack every parameter and are bounds, not forecasts. Use the Monte Carlo P10/P50/P90 (triangular draws, 3,000 samples, seed 20261218) for the likely range.

| Parameter | Best | Base | Worst | Source / status |
|---|---|---|---|---|
| Usable 3 mm view area (m2) | 1.25 | 0.70 | 0.40 | MotionCam M+ 1.317 x 0.951 m at 1.6 m, x0.75 edge loss gives ~0.94; Zivid LR110 ~0.69. small.json gate: >= 1.0. ASSUMED |
| Point spacing (mm) | 4 | 3 | 2 | 3 mm target; T1 wants p95 <= 2 mm, so 2 mm is the RAM worst case. Not a time driver |
| Capture, stop-and-go (s) | 0.05 | 0.5 | 1.0 | MotionCam frame 50 ms; small.json base 0.5; Zivid up to 1.0 |
| Crane settle (s) | 2 | 5 | 15 | small.json rigid 2/5/8, hung 5/10/15 |
| Ground settle (s) | 0.3 | 0.6 | 1.0 | small.json; no vendor source |
| Crane speed (m/s) | 0.67 | 0.5 | 0.2 | Demag bridge 0.67; continuous report suggests 0.2 to 0.3 until frame skew is resolved |
| Ground speed (m/s) | 0.8 | 0.5 | 0.3 | small.json |
| Crane / ground accel (m/s2) | 0.35 / 0.3 | 0.2 / 0.3 | 0.15 / 0.3 | small.json; MiR250 0.3 |
| Crane row-turn (s) | 15 | 25 | 40 | small.json; includes shaped decel/accel |
| Ground reversal / lap change (s) | 5 | 10 | 20 | ASSUMED; not in earlier docs |
| Overlap (linear) | 0.25 | 0.30 | 0.40 | small.json |
| Array efficiency per extra sensor on a carrier | 0.9 | 0.8 | 0.6 | time_model 0.8 ASSUMED |
| Crane efficiency | 0.95 | 0.85 | 0.70 | time_model 0.85 ASSUMED |
| Parallel carriers: loss per extra bot | 0.02 | 0.04 | 0.08 | time_model 0.04 ASSUMED; efficiency = max(0.5, 1 - loss x (bots - 1)) |
| Rework / gap-fill multiplier | 1.0 | 1.15 | 1.3 | time_model 1.15; continuous report 1.3 |
| Coverable fraction | 0.85 | 0.85 | 0.85 | time_model; fixed |
| Crane share of surface (787 only) | 0.4 | 0.5 | 0.6 | time_model 0.5; small.json T3 0.5 to 0.6. Class boxes use top + sides above 3 m (crane) and 0 to 3 m band (ground): 71% / 84% / 91% crane |
| Mean crane row length (787 only, m) | 60 | 30 | 15 | ASSUMED; class boxes use the long edge |
| Frame redundancy (continuous raw points) | 1.0 | 1.5 | 3.0 | ASSUMED; extra frames for pose refinement |
| TLS setups | 1 | 2 | 3 | small.json 2 to 3; 120 s each, divided by TLS units (S 1, M 1, L 2) |
| Plan (s) | 30 | 60 | 120 | time_model |
| Registration base (s) / per 100 M raw points | 60 / 5 | 120 / 10 | 300 / 20 | time_model, ASSUMED |

Fleets (from `canonical_layouts.csv`): Small = 1 TLS, 2 crane sensors, 4 bots with 1 sensor each. Medium = 1 TLS, 4 crane, 5 bots carrying 6 sensors. Large = 2 TLS, 6 crane, 6 bots carrying 9 sensors. The crane and ground carriers run in parallel; scan time is the larger of the two. Total = TLS search + plan + scan + serial registration. If the 48 and 30 min limits apply to scan time alone, subtract 6 to 9 min.

Model forms:

- Stop-and-go: per carrier, stops = area x coverable x rework / (view x (1 - ov)^2); cycle = trapezoid move over step `sqrt(view) x (1 - ov)` x 1.1 + settle + capture; carrier rate = sensors-credit x efficiency / cycle.
- Continuous: area / (swath x effective speed); swath = sensors-credit x `sqrt(view)` x (1 - ov); effective speed = run / (run / v + turn). Acceleration ramps are discarded, which the turn cost covers. Valid only with a snapshot-class sensor (MotionCam class, not Zivid) and hardware sync.
- Not modelled: occlusion, reachability, collision, battery, localization error, planning latency, ground-crane interference. Each adds time.

## Results (total minutes, best / base / worst corners, and Monte Carlo P10 to P90)

Corners above ~300 min are not forecasts; they show how steeply stop-and-go degrades. "Class" means the fleet scans its own class box.

| Fleet | Workload | Mode | Best | Base | Worst | MC P10 / P50 / P90 | P(<=48) | P(<=30) | Bottleneck |
|---|---|---|---|---|---|---|---|---|---|
| Small | class S (720 m2) | continuous | 14 | 38 | 173 | 34 / 42 / 55 | 0.74 | 0.02 | crane |
| Small | class S | stop-and-go | 35 | 154 | >1000 | 122 / 184 / 286 | 0 | 0 | crane |
| Medium | class M (2,600 m2) | continuous | 23 | 64 | 357 | 57 / 72 / 99 | 0.01 | 0 | crane |
| Medium | class M | stop-and-go | 72 | 340 | >2000 | 268 / 412 / 648 | 0 | 0 | crane |
| Large | class L (7,400 m2) | continuous | 42 | 116 | 730 | 103 / 134 / 188 | 0 | 0 | crane |
| Large | class L | stop-and-go | 146 | 706 | >5000 | 555 / 862 / 1357 | 0 | 0 | crane |
| Small | 787 (2,128 m2) | continuous | 18 | 63 | 454 | 53 / 70 / 97 | 0.04 | 0 | crane |
| Small | 787 | stop-and-go | 56 | 314 | >2000 | 240 / 379 / 588 | 0 | 0 | crane |
| Medium | 787 | continuous | 11 | 37 | 272 | 33 / 42 / 57 | 0.73 | 0.04 | crane |
| Medium | 787 | stop-and-go | 30 | 170 | >1000 | 132 / 206 / 322 | 0 | 0 | crane |
| Large | 787 | continuous | 9 | 26 | 197 | 24 / 30 / 40 | 0.98 | 0.50 | crane |
| Large | 787 | stop-and-go | 22 | 116 | >1000 | 91 / 142 / 222 | 0 | 0 | crane |

Reading:

- Continuous is 4 to 6x faster than stop-and-go at base because the 5 s crane settle per stop is removed and only the row turn remains. The continuous report found about 4x for Small; the extra comes from the 2-D overlap rule, which raises the stop count but not the continuous pass count.
- Every row is crane-limited. Adding bots does not help; sensors on the crane head, view area and crane speed do. A fleet's time grows roughly with surface area per crane sensor.
- At base and in the Monte Carlo draws only continuous mode passes 48 min. The stop-and-go best corners require simultaneous best view (1.25 m2), 0.05 s capture, 2 s settle, 0.67 m/s and 25% overlap, and still reach 30 min only for Large (22 min) and, marginally, Medium (30.3 min) on the 787.
- Class workloads do not scale with fleet size: Medium and Large fleets are slower on their own class than Small is on its own, because surface grows faster (3.6x, 10x) than crane sensors (2x, 3x).

## First parameter that breaks 48 and 30 min

Method (`first_break_48` and `first_break_30` in the CSV): with all other parameters at base, move one parameter from base toward its worst value (if the base passes) or toward its best (if the base fails) and take the smallest fraction of that move that crosses the limit.

| Case | 48 min | 30 min |
|---|---|---|
| Small, class S, continuous (base 38) | breaks if crane speed < 0.32 m/s (t = 0.60 toward worst) | not met at base; needs view ~1.24 m2 (best case) or crane turn ~9 s |
| Small, 787, continuous (base 63) | not met; no single parameter rescues it. View 1.25 alone gives 49; view 1.25 + crane 0.67 m/s gives 42; add 60 m rows gives 36; add rework 1.0 and crane eff 0.95 gives 30 | not reachable by single changes |
| Small, any, stop-and-go | no single parameter rescues it (best corner 35 / 56 min) | no |
| Medium, 787, continuous (base 37) | breaks if crane speed < 0.33 m/s | needs view ~1.24 m2, or crane speed ~0.77 m/s (above the 0.67 best) |
| Medium, class M, continuous (base 64) | needs view ~1.36 m2 or crane speed ~0.79 m/s; both outside the plausible range | no |
| Large, 787, continuous (base 26) | holds in base; none alone | breaks at crane speed ~0.39 m/s |

Decision rules (derived from this table, to be re-checked once T1 and T3 in `small.json` are measured):

- Kill stop-and-go for the 48 min goal for every canonical fleet. No stop-and-go case passes at base or in any Monte Carlo draw, and even the all-best corner passes 48 min only for Small (class S, 35 min), Medium (787, 30 min) and Large (787, 22 min). `small.json` also requires a usable view of at least 1.9 m2 for stop-and-go to reach 48 min.
- Small continuous: needs a motion-capable sensor with corrected frame skew, crane speed of at least about 0.35 m/s sustained, and an object of at most about 700 to 800 m2 surface. On a 787-size object it needs usable views of at least about 1.3 m2 and a crane speed of at least about 0.8 m/s, or two or more further levers; treat it as not plausible.
- Keep the crane sensor count a first-class design variable. Doubling it (Small 2 to 4) roughly halves Small's crane time.

## Point count and RAM

Per case (base, 21 B per point including timestamp, working set 2.5x; `raw` = all frames including overlap and rework, `unique` = coverable surface at spacing). `RAM whole` = raw cloud held in memory; `RAM streamed` = unique points only, with voxel downsampling as data arrives. From `reconciled.csv`.

| Surface | Mode | Raw points | Unique points | Raw size | RAM whole | RAM streamed |
|---|---|---|---|---|---|---|
| Class S 720 m2 | stop / continuous | 160 M / 239 M | 68 M | 3.4 / 5.0 GB | 8 / 13 GB | 3.6 GB |
| 787 2,128 m2 | stop / continuous | 472 M / 708 M | 201 M | 9.9 / 14.9 GB | 25 / 37 GB | 10.6 GB |
| Class M 2,600 m2 | stop / continuous | 576 M / 864 M | 246 M | 12 / 18 GB | 30 / 45 GB | 12.9 GB |
| Class L 7,400 m2 | stop / continuous | 1.64 B / 2.46 B | 699 M | 34 / 52 GB | 86 / 129 GB | 36.7 GB |

Range across best / worst (spacing 4 / 2 mm, overlap 0.25 / 0.40, rework 1.0 / 1.3, continuous redundancy 1 / 3), for Small on the 787: raw 0.20 to 4.9 B points (4 to 103 GB), streamed RAM 5.9 to 24 GB. At 13 B per point (sample `scan.ply`), scale all sizes by 0.62.

- Point counts depend on surface area, spacing, overlap and rework, not on the fleet. Fleet size changes only the time.
- The `small.json` Small runtime guard `peak_ram_gb <= 4` holds only for streamed class-S data at 3 mm and 4 mm spacing (3.6 and 2.0 GB). It fails for the 787 at 3 mm (10.6 GB streamed) and for any whole-cloud approach. Streaming and voxel downsampling are required, not optional, from the 787 up.
- 2 mm spacing on a class-L surface is about 82 GB streamed. Treat 2 mm as a kill for Medium and Large.
- Continuous mode produces 1.5x the raw points of stop-and-go at base because of redundant frames; decimate at ingest.

## Open items and risk

- Which object each canonical fleet must scan is undecided. This is worth more than any sensor choice: the 787 versus the class box changes Small's base from 63 to 38 min. Ask the organizers or fix one workload.
- Continuous mode depends on unverified claims: MotionCam intra-frame skew correction at 0.5 m/s, hardware sync, crane sway after ramps, and AMR behaviour at constant speed near obstacles. If skew is uncorrected, speed is capped near 0.2 m/s, which is the worst-case end of the crane speed range and breaks 48 min for Small.
- Usable view area (0.4 to 1.25 m2) is a derived guess; the 3 mm accuracy test (T1) decides it.
- The replica of the continuous report is 20 to 25% below its published numbers (different step and turn accounting); differences smaller than that are inside model error.
- Not checked: battery, charging, collision and occlusion effects, whether 80% coverage (rather than full coverage) is enough to stop early, and the fixed 15% uncoverable fraction.


