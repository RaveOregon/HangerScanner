# Crane-mounted RTC360 (layout H): design, ONE vs TWO units, numbers

Code commit: `205ab66` (local, not pushed). Module `prototype/crane_tls.py`, test `prototype/tests/test_crane_tls.py` (7 tests),
patch `prototype/experiments/results/crane_tls_integration.patch` (integration.py, coverage_planner.py, medium_h.json; `git apply --check`
passes on master 2d55340; it does not apply to the main working tree while the other worker's uncommitted integration.py edits are there).
Measurements were taken on 4ae4c76 with the patch applied in a scratch worktree (removed). After master moved to 2d55340 the patch was
rebased, the small-shape table run reproduced (c3 0.2532 / c100 0.757), and test_coverage_planner 30, test_crane_tls 7, test_truth_independence 3,
test_boundaries 344, test_integration 83 passed there. Ideas only from public entries (Rule 12): no code or constants copied.

## 1. Answer

* **Choose TWO RTC360s** (ground unit for search as today, second unit on the crane hook), by the owner's rule: ONE adds **+560 s (9.3 min)**
  on every shape (search 680 s from the crane against the 120 s the repo charges the ground search, limit 5 min). ONE at 4 m search height also
  loses 4.1 points of 3 mm coverage on the pole. ONE found every object the ground search found. TWO is behind `crane_tls.dedicated_unit`.
* **Crane TLS does not reach 48 min.** Projection for the 787 (no b787 run): about 58 stops, crane about 162 min moving (base 156-160) and about
  9.6 h stop-and-go (base 26.1 h). In moving mode it is break-even, see section 6.
* Recommended config to run it: `crane_tls.enabled=true, dedicated_unit=true`. The shipped default is `enabled=false`, so nothing changes until set.

## 2. Design

`crane_tls.plan_stops` (sensed data only) then `capture_stop` (simulator side).

1. **Sensor numbers** (`params_from_config`, from `prototype/config/sensor_models.json`, id `leica_rtc360`): setting 6 mm @ 10 m, so pitch
   0.6 mrad (`spacing_mm["10.0"]` = 6.0); noise 0.4 mm (`datasheet_point_precision`); range min 0.5 m; FOV 360 x 300 deg, so a 30 deg half-angle
   blind cone, pointing up when inverted; 2 M pts/s. **Dome time is a judgement, not a datasheet value:** 60 s inside the sheet's estimated
   `capture_time_s` 30-120 s, plus 8 s overhead, plus the crane `hung` settle 10 s = **78 s per stop**. The point rate alone gives only 16 s
   for the 33 M points of the dome (stored in `source.dome_s_from_point_rate`). With 16 s a stop would cost 34 s and the result would be better.
2. **Candidates:** a 3 m xy grid over the sensed cells plus the 8.67 m reach. Per xy the eye hangs 1.5, 3 or 5 m above the highest **sensed**
   cell within the head radius (so above the local sensed top, which lets a stop sit beside the fuselage). Then the M+ head rules unchanged:
   inflated head cylinder (`head_violations`), cable column free of sensed cells, point clearance, hangar bounds, `map_cable_clear` for the roof,
   and the second-search grid rule (`grid_space_ok`).
3. **Credit** (a sensed 0.25 m cell is covered at 3 mm): range <= **8.67 m**, incidence <= 70 deg with a known normal, outside the blind cone,
   line of sight through sensed-free space (voxel march, unknown does not block). The gate is computed, not typed: half the pitch plus one sigma
   must fit the tolerance, `0.5 * 0.6 mrad * R + 0.4 mm <= 3 mm`, so `R = 2.6 mm / 0.3 mrad = 8.67 m`. The 3 mm @ 10 m setting gives 17.3 m
   (tested). `strict_slant` also divides by cos(incidence); off by default.
4. **Greedy:** newly covered cells per second of (78 s + travel at 0.5 m/s, 3-D). Stops under 0.5 cells/s or under 8 cells. 0.5 cells/s is about
   2.5x the M+ rate in stop-and-go (5.6 cells per 28 s = 0.2 cells/s). It returns the cells left for the M+ head and the ground views.
5. **Capture:** `sim.tls_scan` (integration.py, called, not edited) with sigma 0.4 mm, rays at the full 0.6 mrad pitch inside the cone that holds
   the cells credited to the stop, capped at `max_rays_per_stop` (400k). `density_scale` in `run_log.json` says how far the cap thinned it
   (0.07 to 1.0 in the runs), so **c3 from capped stops is understated**. A real dome also scans the rest; that is not simulated.
6. **Pose of a stop:** resection on the TLS-surveyed targets, scenario `P1_tls_targets` at an anchor distance of 20 m (crane stops are farther
   from the wall targets than ground stops): 1.54 mm per axis, 0.005 deg. No 20 s tracker stop. The AT960 / T-Mac cross-check is not simulated.

## 3. Truth boundary

* The planner half reads only sensed points (cells and normals built by the same code as the M+ planner), the known hangar bounds, sensor
  numbers, config, and two predicates passed in (second-search grid, a-priori hangar map). `test_module_has_no_truth_access` bans `simcore`,
  `actual_pose`, `trimesh`, `object_mesh`, `raycast` and `integration` in the module code; test_boundaries (344) and test_truth_independence pass.
* The capture half takes the simulator as an argument and calls only `sim.tls_scan`. The pose error is injected the same way as for M+ (one
  `inject_pose_noise` draw per stop), and stitching uses the estimated pose.
* Safety stays sensed-only, truth only stops execution: the stops are ordinary crane views (kind `tls`), so routing, the unit-separation
  scheduler, `truth_evaluate`, `_safety_truth` and the collision audit cover them with the M+ head cylinder. The TLS head is **assumed** to have the
  M+ head's keep-clear cylinder; the real RTC360 envelope is not modelled.
* The search from the crane uses the same `search()` with the station height and the blind cone changed. It never sees the object.

## 4. Search from the crane (one unit for the whole mission)

`experiments/crane_tls_search_check.py`, `results/crane_tls_search.json`. Same 3 corner stations (count_max 3), rays
150k, inverted blind cone applied.

| shape | ground 1.5 m | crane 1.5 m | crane 4 m | crane 8 m, 12 m |
|---|---|---|---|---|
| cube, table, L, pole, cave | found | found | found | no station with 1 m clearance |
| **flat plate** | **not found** | not found | not found | no station |

* The flat plate is missed by today's ground search too, so it is not a crane loss. It needs a separate search fix.
* At 4 m the table loses its underside: c100 0.757 against 0.963 for the 1.5 m or ground search. **Search from the crane at 1.5 m** (`one_low`).
* From 8 m up no hangar-corner station keeps 1 m clearance (hangar map). Search height is capped near 4-6 m with those stations.
* Search time from the crane is modelled honestly: 3 x (10 s settle + 30 s coarse + 60 s ROI + 8 s) + 178 m of travel at 0.5 m/s = **680 s**.

## 5. ONE vs TWO on small shapes (medium_h, stop_and_go, seed 11, --max-rays 3000, one process, 4.2-7 GB free)

Raw: `results/crane_tls_measure_base_one_two.json`, `crane_tls_measure_onelow.json`. base = crane_tls off. TLS = crane TLS stops, M+ =
crane M+ views, crane s = modelled crane busy time, total s = `total_time_s` including search. c3 / c100 = coverage at 3 / 100 mm.

| shape | variant | found | TLS | M+ | crane s | search s | total s | c3 | c100 | unplanned | exit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cube | base | yes | 0 | 0 | 0 | 120 | 361 | 0.082 | 0.939 | 1 | 11 |
| cube | ONE 4 m / ONE 1.5 m / TWO | yes | 0 | 0 | 0 | 680/680/120 | 933/929/361 | 0.062/0.084/0.082 | 0.940/0.939/0.939 | 0/1/1 | 0/11/11 |
| table | base | yes | 0 | 4 | 38 | 120 | 396 | 0.093 | 0.896 | 0 | 0 |
| table | ONE 4 m | yes | 1 | 7 | 167 | 680 | 1043 | 0.253 | 0.757 | 2 | 11 |
| table | ONE 1.5 m | yes | 1 | 4 | 139 | 680 | 1015 | 0.111 | 0.963 | 1 | 11 |
| table | TWO | yes | 1 | 4 | 139 | 120 | 455 | 0.123 | 0.963 | 1 | 11 |
| L-shape | base | yes | 0 | 7 | 82 | 120 | 397 | 0.120 | 0.850 | 1 | 11 |
| L-shape | ONE 4 m / ONE 1.5 m / TWO | yes | 2 | 4/3/4 | 241/255/267 | 680/680/120 | 1117/1130/582 | 0.467/0.426/0.426 | 0.899/0.895/0.900 | 3/3/2 | 11 |
| pole | base | yes | 0 | 12 | 127 | 120 | 430 | 0.145 | 0.767 | 1 | 11 |
| pole | ONE 4 m / ONE 1.5 m / TWO | yes | 2 | 0/0/0 | 183/201/183 | 680/680/120 | 1046/1064/486 | 0.083/0.187/0.125 | 0.871/0.742/0.869 | 2 | 11 |
| flat plate | all | **no** | | | | | | | | | 2 |

Rule check:

| criterion | result |
|---|---|
| ONE misses an object the ground search finds | no (the plate is missed by both) |
| ONE loses more than 2 points of 3 mm coverage | ONE 4 m: pole -4.1, cube -2.0, table +13.0, L +4.0. ONE 1.5 m: table -1.3, others +0.2 to +6.2. Mixed, noisy |
| ONE adds more than 5 min | **yes, +560 s = 9.3 min, every shape** |

TWO wins on the time criterion alone. Small shapes need 0-2 stops and the capped dome thins the cloud, so the c3 numbers carry noise of several
points (the same shape differs by 1-6 points between variants whose crane work is identical). Exit 11 is the baseline's own
not-qualifying gate: base also exits 11 on 3 of the 4 shapes it finds, from `crane_cable` vs `hangar:mesh` contacts (penetration 2-6 cm, the audit's "real
truss still a contact"). Two of the extra contacts under ONE/TWO sit exactly at TLS eyes, because the stop dwells 78 s under the same truss.
Fixing the cable-truss check is outside this item.

## 6. Real-scale scene and the 787 projection (no b787 run)

`prototype/experiments/aircraft_scene.stl` (cylinder 5.5 m x 55 m, thin wings, made by make_aircraft_scene.py, already in master). Plan numbers
from `run_log.json` (`results/crane_tls_measure_aircraft.json`); both runs then died with `MemoryError((25165824, 12), int64)` after the plan
event, so there is **no c3, no contact count and no exit code for this scene**.

| | base | TWO (crane TLS) |
|---|---|---|
| crane TLS stops | 0 | 33 (z 2.5-10.2 m, median 216 cells = 13.5 m2) |
| crane M+ views | 1,925 | 566 |
| crane routed length | 7,617 m | 3,068 m (incl. 1,230 s of TLS travel) |
| crane time stop-and-go (5 s dwell) | 24,907 s | 11,594 s |
| crane time moving (length / 0.5 + stops) | 15,234 s | 6,137 + 33 x 78 = 8,711 s |
| planner cells covered | 62.1% | 88.4% (TLS alone 85.1% of 12,019 sensed cells) |

787 estimate. Inputs: 3,374 crane views and 4,700-4,811 m path (b787_time_breakdown), scaled by the view ratio 3,374 / 1,925 = 1.75.

| | base | with crane TLS |
|---|---|---|
| crane TLS stops | 0 | **about 58** (about 93 if scaled by sensed area, 2,128 / 751 m2) |
| crane M+ views | 3,374 | about 992 |
| crane time moving | 9,500-9,620 s (160 min) | 3,056 (M+) + 58 x 78 + 2,157 (TLS travel) = **9,737 s (162 min)** |
| crane time stop-and-go (25 s dwell) | 94,000 s (26.1 h) | 992 x 25 + 3,056 + 6,681 = **34,500 s (9.6 h)** |
| mission moving = crane + 843 s serial | 170-174 min | about 176 min (ONE: +9.3 min more) |

Why moving mode is break-even: a stop costs 78 s plus about 37 s travel and removes about 41 M+ views on the aircraft scene. At the 787's view
density (1.41 m of path per view, 2.8 s moving) a stop must remove about 40 views to pay. The scene gives 41. The 48 min target is not reached, and
nothing here moves it far. Levers, untested: a 12 mm @ 10 m dome (26 s, but then no 3 mm credit at 8.7 m), higher gain per stop by sensing more
of the aircraft first (the sensed area is 40% of the surface), and the 16 s dome time if the vendor confirms it.

## 7. Patch and config

Patch (`git apply --check` passes on 2d55340; apply with `git apply prototype/experiments/results/crane_tls_integration.patch`; add
`--ignore-whitespace` if line endings differ):
* `integration.py`: `crane_search(cfg)`, `_search_dirs` (blind cone), search station height; `_TlsPlanner` (per-view TLS dwell, kind `tls`, in
  stop-and-go and continuous); `plan_crane_tls`, `tls_pose_sigmas`; TLS views are put first in crane0's route and the covered cells go to the M+ planner as
  `skip_cells`; the run loop captures them with `crane_tls.capture_stop`, stitches them in their own batch (pose error from resection, no M+
  registration); `result["crane_tls"]` and `crane_tls_capture` / plan `crane_tls` entries in `run_log.json`; search time charged to the crane when ONE.
  Continuous mode needs routing (a TLS stop dwells only in the routed path).
* `coverage_planner.py`: `plan_coverage_views(skip_cells=...)` and `covered_frac_of(..., extra=)`. A stop dropped by routing gives its cells back
  (`n_tls_stops_dropped` in the plan event).
* `medium_h.json`: block `crane_tls` (separate file patch), `enabled=false`, `dedicated_unit=false`. Nothing changes until `enabled=true`.

## 8. BOM changes (BOM files not edited)

* **Both options:** a crane hook mount / adapter for the RTC360 (inverted, damped, with power and data to the head or a battery-swap plan and a
  wireless link): rough **$3k-$8k**, my estimate, no quote. The RTC360 battery runtime on the hook is not checked.
* **TWO only:** +1 Leica RTC360, **$38k-$87k** (sensor_models.json lists $38k-$42k used; the owner's range is $38k-$87k). Sensor count 13 -> 14 of 20.
* The AT960 / T-Mac is not needed for crane TLS stops (target resection). No new sensor in ONE.

## 9. Not checked

No b787 run; the aircraft scene died after planning (memory); small shapes need 0-2 stops so they test the plumbing, not the savings; c3 is
understated where `density_scale` < 1; the TLS head envelope is the M+ cylinder; AT960 cross-check and crane hoist speed (0.15 m/s) are not
modelled (travel is 3-D distance at 0.5 m/s); the search time of the ground unit is the repo constant 120 s with no travel; the contact audit
failure on the cable is inherited, not fixed.
