# Layout review: sensor-count and carrier-mix options

Status: design research only. No submission code, no simulator runs, nothing here is a reproduced result.
Date: 2026-12-18. Scope: only files under `docs/design/layout_review/`.

## Evidence rules

- Everything rated below is a hypothesis from geometry reasoning and weak evidence. Weak evidence means `docs/design_decision.md`, `docs/homework/sample_teardown.md`, `docs/homework/public_submissions.md` (self-reported README numbers, simulated, on the public 787-10 sample) and the sample BOM write-up.
- Ratings are 1 (worst) to 5 (best) in `layout_scorecard.csv`. "Cost class" is a band, not a quote: $ under 150k, $$ 150-300k, $$$ 300-450k, $$$$ above 450k (design target is under 450k).
- Targets: 80% within 3 mm, zero unplanned collisions. Time: **30 min is a stretch target; 48 min is the first peer benchmark** (peer mean quoted in `design_decision.md`). A layout that clearly beats 48 min and is still safe is a pass for the first gate. Reaching 30 min is upside, not a requirement for selection.
- Do not select on public numbers. Examples of why: S12 reports 94.8% within 3 mm but 122 min sim and 369 min wall clock. S4 reports 78.1% in 30.4 min but the design notes mark its headline metrics as self-reported. S10's 3 mm coverage was not reproduced. The GMR sample itself reports 0.13% within 3 mm with 20 mm RMS alignment, so pose error (5-15 mm per block, 1 deg crane heading) dominates and extra reach does not fix it.

## Option definitions (assumed compositions)

Counts follow the task: Small 7, Medium 13, Large 18-20. The mix inside each is my assumption, to be tested.

| Option | Assumed mix | Notes |
|---|---|---|
| Small (7) | 1 crane head with 2 fine sensors, 2 ground carriers with 1 fine sensor each, 2 fixed wide search sensors | Fine sensors 4; search 2; 1 spare/tracker |
| Medium (13) | 3 fine on crane head, 4 ground carriers with 1-2 fine each (about 6), 3 fixed search, 1 tracker or tag camera | Close to the 13-17 case in `design_decision.md` |
| Large (18-20) | 5-7 fine on crane head, 6 ground carriers with 2 fine each, 3-4 fixed search, optional tracker | At the 20-sensor budget limit |
| Crane-only | Overhead head carrying fine sensors, plus minimal fixed search | No ground layer |
| Fixed-only | Wall/catwalk/ceiling mounted units | No moving carrier; no near-range fine sensing |
| Ground-only | Ground AMRs with masts or arms, plus minimal fixed search | No overhead |
| Crane + ground (+ optional residual drone) | Crane for tops, ground for sides and undersides, fixed search for finding the object; drone only for gaps left by the shared coverage map | Drone is a residual fix, not a baseline |

Small, Medium and Large are sizes of the crane + ground hybrid. The other four rows are alternative architectures, compared at similar scale. Scores for the hybrid rows assume the shared coverage map exists.

## Criteria, and how each option reads

**3 mm coverage potential.** Needs fine sensors within working range of every surface (sensor spec is not chosen) and pose error under about 1-2 mm after registration. Crane head is limited to upward-facing surfaces and by heading error. Ground carriers reach sides and undersides but carry 15 mm xy stop noise in the sample noise model. Fixed-only and search units cannot reach 3 mm at hangar range, so they do not count toward final-cloud coverage (`design_decision.md`). Expected order, lowest to highest: fixed-only, crane-only or ground-only (each misses a whole surface class), Small, Medium, Large. The step from Medium to Large is probably smaller than from Small to Medium if Medium already covers every surface class, but this is the main thing to test.

**Time.** Fine capture is the long pole. Crane sensors share one carrier, so adding crane sensors shortens lanes but not travel. Ground carriers move in parallel. Small is likely slower than 48 min on large objects because few fine sensors cover the area. Medium is the first size with a plausible route to 30 min. Large mainly buys parallelism and may be limited by collision-avoidance waiting. The sample ran 5.2 h with 1 ground arm and 1 crane head, so the lower bound is large and parallelism is clearly needed. S9 and S11 claim 10 and 3-4 min but with 3 mm results either weak or not claimed.

**Cost class.** Sensors are not the main cost driver. In the sample BOM, the single ground platform was about 45% of the total, and the Zivid arm contributed 0.0% coverage. Ground carriers (AMR, mast or arm, power) cost more than sensors, so Medium vs Small is mostly a ground-carrier-count question. Crane head is cheap by comparison (about $38k in the sample). Excluded from every figure: crane, facility power, integration labour ($60-150k in the sample).

**Pose burden.** Every added moving carrier adds a pose chain to register at 3 mm. More sensors on the same rigid head share one pose, so they add little burden. More ground carriers add the most. Fixed-only has the lowest burden (calibrate once). Drone has the highest (no stable reference, vibration).

**Collision and integration risk.** Rises with carriers and with sensors per carrier. Underside entry into unknown space is the main collision risk and is a ground-layer issue. Crane head over unknown tall objects is the second. Drone adds propwash and tether or battery risk near the object and is a poor fit for zero collisions.

**Unknown-object robustness.** Judged by failure modes below. Hybrid with a coverage map and a second pass is more robust than single-carrier options because gaps are visible and re-assigned. Fixed-only cannot adapt.

**Interview and demo value.** Medium is easiest to explain: each sensor has a stated job, a sensor ablation can show it, and failures are traceable. Large risks looking like "buy more sensors." Small is attractive if it works, since it shows restraint. Fixed-only is dull and hard to defend. Drone adds spectacle but weak safety story.

## Object failure modes

| Object | Crane-only | Ground-only | Fixed-only | Hybrid (S/M/L) |
|---|---|---|---|---|
| Small (under about 1 m, low) | Head may be too coarse or too high to reach range; fine at 0.35-1.9 m working range (Gocator class) but search units may miss it entirely | Good if search finds it; risk of mis-localising it so no station is aimed at it | Search misses it; point spacing too coarse | Finding is the risk, not scanning. Fixed search density matters more than fine sensors. Small layout may fail here if it has only 2 search units |
| Flat (low, wide, e.g. wing panel or sheet) | Tops easy; undersides absent | Sides thin and grazing, undersides blocked at low clearance | Grazing angles, large range error | Tops from crane. Underside needs ground entry under low clearance, which may not be allowed. Coverage ceiling may be capped for every layout, so score "of observable surface" separately |
| Tall (fuselage, tail, above crane-safe head height) | Head must stay above 6 m in the sample, tail top may be unreachable or clash; sway | Mast reach limited; upper sides lost | Wall units see only far faces | Upper and mid band falls in a gap between ground mast reach and crane stand-off. Tests the ceiling of each layout. Large adds more crane lanes but not new reach. Drone is only residual option here |
| Hollow (open shell, intake, cockpit, cargo bay) | Sees through the top only if open; interior shadowed | Entry needed; unknown interior is a collision hazard | Cannot see inside | Interior surfaces are probably out of reach for all layouts; the sample also excludes wheel wells and nacelle interiors. Define "observable surface" up front and do not enter unknown cavities. Drone could enter but is unsafe |
| Large (nearly hangar size, near walls, under crane) | Lane planning conflicts with walls and hook limits; travel time dominates | Ground paths blocked by object footprint; carriers cannot pass each other | Fixed units occluded by object itself | Time is the failure: scan area scales with object size, so Small likely exceeds 48 min and Medium may. Wall clearance can block both sides of the object. Large layout helps here more than on any other object |

## Select / kill criteria

Evidence is measured with the experiments in the last section. Thresholds are proposals to be fixed before running them.

### Small (7)
- **Select if** a raycast with fixed poses reaches within 5 points of Medium on the 3 mm observable-surface ceiling across the test objects, **and** the time model puts it under 48 min on the sample 787-10 and on the Large test object, **and** it keeps at least 3 search units' worth of detection on the small object (or 2 units suffice in the visibility test).
- **Kill if** observable-surface ceiling is more than 5 points below Medium on any of flat or tall objects, or the time model exceeds 48 min on the sample aircraft, or the search layer cannot localise the small object.

### Medium (13)
- **Select if** it clears the ceiling that Small fails, models under 48 min, and its extra carriers' pose error can be kept within the 3 mm budget (error-budget experiment below passes with realistic stop/pass noise plus tags or tracking).
- **Kill if** it gains less than 5 points over Small on the ceiling, or its time gain over Small is under 10% (then Small wins on cost and risk), or the pose budget cannot close at 3 mm even with tags and ICP, since then extra carriers add noise rather than coverage.

### Large (18-20)
- **Select if** Medium models above 48 min on the large-object case or misses ceiling by more than 5 points, and Large recovers both, with no collision-planning deadlock in the envelope check.
- **Kill if** it gains less than 5 points on the ceiling or less than 15% time over Medium, or the total modelled cost passes $450k, or the envelope check shows carriers cannot be separated safely. Large is the first thing to drop under any cost, integration, or interview-simplicity pressure.

### Ground layer
- **Select if** it adds at least 5 points of 3 mm observable-surface coverage over crane plus fixed sensing on the test set (rule already in `design_decision.md`), and the underside-entry protocol can keep unknown space safe with zero modelled collisions.
- **Kill if** it adds under 5 points, or its pose error cannot be brought under the 3 mm budget (sample ground arm contributed 0.0% coverage at 15 mm stop noise), or the staged entry protocol cannot be defined without entering unknown space. Fallback is crane-plus-fixed, with an optional residual drone only if it passes a separate safety review.

### Drone (residual only)
- Select only if the shared coverage map leaves a gap that neither crane nor ground reaches and the gap is above 5 points. Kill by default on any collision or pose-reference risk.

## Smallest experiment set to choose Small vs Medium (no full simulator)

Four experiments, in dependency order. None needs a physics or sensor simulator.

1. **Score check.** Write an independent scorer (3 mm and 100 mm coverage) and reproduce the official sample score on `data/official/scan.ply` and the sample STL. Without this, no other number counts. This is already a gate in `design_decision.md`.
2. **Visibility ceiling by raycast.** Load `data/official/Hangar_model.stl` plus a few primitive objects (small box, flat slab, tall column, hollow shell, large hull-like body, and the 787-10 STL used only as a development object). Place Small and Medium sensor sets at fixed candidate poses with a stated working range and incidence angle limit. Count the fraction of object surface samples hit by at least one fine sensor, per option and per object. This gives the coverage ceiling and the ground-layer gain (rule: under 5 points then drop it). Output is a table, one row per option and object.
3. **Pose error injection.** Take the raycast hits from step 2, apply the published noise model (platform 15 mm xy per stop, crane 5 mm xy and 1 deg heading per pass), then apply optional correction scenarios (tags, ICP residual of 1, 2 and 5 mm). Re-score with the scorer from step 1. This shows whether extra ground carriers help at 3 mm or only add noise, which is what separates Medium from Small.
4. **Spreadsheet time and envelope model.** From sensor field of view and range, capture and settle time, carrier speeds and lane counts, compute fine-scan time per option on the sample aircraft and the large object. Add a geometric check that carrier footprints and mast reach can be separated around each object (no deadlock). Compare to 48 min and 30 min.

**Decision rule.** Choose Small if experiments 2 and 3 are within 5 points of Medium and experiment 4 is under 48 min. Choose Medium if Small fails 2 or 4 and Medium passes 3. If Medium fails 3, do not add sensors; resolve pose first (tags or tracking) and rerun step 3. If both fail 4, test Large on step 4 only before spending more.

## Open items

- Sensor models are not chosen. Replace working range and incidence limits with datasheet values before step 2 is trusted.
- No object test set exists yet. The 787-10 is development geometry only and autonomy code must not read it at test time.
- Cost class is relative. Quotes are missing for 77% of sample BOM value.
