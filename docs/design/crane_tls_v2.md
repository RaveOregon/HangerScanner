# Crane TLS v2: levers, honest credit, plan-only aircraft runs, GO/NO-GO

Status: **NO-GO for tonight's 787 run.** Crane TLS stays off (`crane_tls.enabled=false` is the default). The patch is not applied to
`integration.py`; the planner chat owns that file. This line is parked, with a clear way to resume (section 8).

Files (all mine, committed with explicit paths): `prototype/crane_tls.py` (v2), `prototype/tests/test_crane_tls.py` (11 tests),
`prototype/experiments/results/crane_tls_v2_integration.patch` (the whole crane TLS patch, v1 + v2, 3-way applied on master a6a4599, adds
`prototype/tests/test_crane_tls_integration.py`), `prototype/experiments/crane_tls_v2_plan.py` (plan-only driver), `crane_tls_v2_plan_table.py`,
results `crane_tls_v2_plan_*.json`. The older v1 patch `crane_tls_integration.patch` is unchanged.

## 1. What changed from v1 (the reviews' fixes, steering items 1-6)

| # | Fix | Where | Check |
|---|---|---|---|
| 1 | TWO only. The ground search unit stays; the crane RTC360 only does the fine scan. The ONE code (`search_time_s`, search from the crane) is still there and not measured or used. | config `dedicated_unit=true` in every variant | variants never call the crane search |
| 2 | Dome time per setting from the RTC360 manual p.46, scan only: 12 mm 25 s, 6 mm 50 s, 3 mm 100 s (`MANUAL_DOME_S`; I took the values from `docs/handoff/codex_crane_tls_review.md`, I did not open the PDF). Settle (10 s, hung) and overhead (8 s) are separate fields. Stop = 68 s at 6 mm, 118 s at 3 mm. Hoist charged at 0.15 m/s in the TLS greedy (`leg_s`) and reported for every crane unit (`hoist_extra_s`, `time_hoist_s` in the plan event). The 150 s figure from `public_solutions_lessons.md` was **not run**. | `crane_tls.params_from_config`, `unit_route_stats` | `test_params_dome_times...`, `test_greedy_filters...` |
| 3 | Honest credit: `sqrt((p^2 + q^2)/4 + sigma_range^2 + sigma_pose^2 + (R sigma_rot)^2) <= 3 mm`, p = pitch x R, q = p / cos(incidence). Pose sigma = target resection at 20 m anchor distance: 1.54 mm per axis, 0.005 deg. RANK credit orders stops; only SKIP credit (pitch x 1.5) takes a cell away from the camera planner. Reach at normal incidence, no incidence limit applied: 6 mm 5.9 m, 3 mm 11.1 m (v1 claimed 8.67 and 17.3). | `credit_sets(with_skip=True)`, `range_max_m` | `test_credit_rule_is_2d_spacing...` |
| 4 | Fallback: a TLS stop that routing drops gives its cells back to the camera planner before the plan freezes (the plan is re-run without the stop, `crane_tls_stops_dropped` event). | `integration.plan`, `crane_tls.restrict` | `test_a_dropped_tls_stop_gives_its_cells_back...` (the review's zero-views repro) |
| 5 | The a-priori map cable check runs every 1 m along a routed leg to or from a TLS stop, not only at the eyes. | `_cable_ok_along` in `_routed_path` | `test_the_map_cable_check_runs_on_intermediate_samples...` |
| 6 | Filter by gain before ranking (the early-stop bug): a 7-cell near set no longer ends the search while an 8-cell set 10 m away qualifies. | `greedy_stops` | `test_greedy_filters_small_gains_before_ranking...` |

Also added: `--plan-only` in `integration.py` (stops after the plan event: no capture, no stitching, no score), `crane_tls.tls_first` (TLS first,
then rebuild cells and occupancy from search + TLS clouds, 1-2 rounds), `restrict`, `covered_by`, `max_stops` 120 (v1's 40 cap was below the 787 demand).

## 2. The 1 m2 patch check (review request): 8 m, 45 deg, 6 mm and 3 mm

`test_patch_8m_45deg_sampling_matches_the_credit`. No ray cap (full 0.6 / 0.3 mrad pitch), 0.4 mm range noise, 20,000 uniform surface samples,
sampled 3 mm coverage = share with a return within 3 mm, against the planner's credit for the same patch (no pose term in this check unless stated).

| setting | range, incidence | pitch p x q | sampled 3 mm | rank credit | skip credit |
|---|---|---|---|---|---|
| 6 mm | 8 m, 45 deg | 4.8 x 6.8 mm | **43%** | no | no |
| 3 mm | 8 m, 45 deg | 2.4 x 3.4 mm | **100%** | yes | no (skip reach 7.6 m) |
| 3 mm | 6 m, 45 deg | 1.8 x 2.5 mm | 100% | yes | yes |
| 3 mm | 6 m, 45 deg, 1.54 mm rigid pose error | | 100% (> 97%) | yes | yes |
| 3 mm | 8 m, 45 deg, 1.54 mm rigid pose error | | 99.9% | yes | no |

3 mm does not fail on this patch, so I did not stop. The 6 mm setting is correctly not credited, and the sampling agrees with it (v1 would have
credited it at 8.67 m). One catch found on the way: a capture cone built from a credited cell cuts the corners of a larger patch (95% instead of 100%);
the test passes the patch size as the cell size.

## 3. Aircraft plan-only runs (`aircraft_scene.stl`, medium_h, stop_and_go, seed 11, --max-rays 3000, TWO)

Driver `crane_tls_v2_plan.py`: starts only with 3 GB free and no other prototype Python job above 300 MB, one variant at a time, cap 2.5 GB working
set per variant, stops at the plan event. `crane s` = modelled crane busy time (stop-and-go, 5 s camera dwell, 0.5 m/s in 3-D, TLS stops at
their dome dwell). `moving` removes the 5 s camera dwell; `+ hoist` adds the extra seconds of charging vertical legs at 0.15 m/s.
`787` = the 787 baseline (160 min moving crane, b787_time_breakdown) times this row's ratio to the base row on the aircraft.

| variant | TLS stops | crane M+ views | cells | cells TLS supports | planner coverage | crane s stop-and-go | moving | moving + hoist | P2 stop-and-go (25 s) + hoist | 787 stops | 787 moving, model | 787 moving, hoist charged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base (no crane TLS) | 0 | 1,925 | 12,019 | 0 | 0.621 | 24,907 | 15,282 | 45,958 | 94,083 | 0 | 159 min | 159 min |
| **3 mm** (tls3, scan 100 s) | 22 | 1,414 | 12,019 | 4,395 (36.6%) | **0.753** | 21,949 | 14,879 | 37,425 | 72,775 | 39 | 155 min | 130 min |
| 6 mm (tls6, scan 50 s) | 43 | 1,528 | 12,019 | 2,732 (22.7%) | 0.641 | 25,465 | 17,825 | 45,693 | 83,893 | 75 | 186 min | 158 min |
| 3 mm + replan (re3) | not available | | | | | | | | | | | |
| 3 mm + replan + TLS-only crane (only3) | not available | | | | | | | | | | | |
| 6 mm + replan, + TLS-only (re6, only6) | not run | | | | | | | | | | | |

Wall time 334 s (base), 842 s (tls3), 698 s (tls6). Peak working set of tls6 2.27 GB, tls3 1.1 GB. One stop in each TLS run was dropped by routing
and re-planned without it (`n_dropped_events` 1); the plan then froze with 22 and 43 flown stops. All three rows come from `crane_tls_v2_plan_a.json`,
`_b.json` and `_f.json` (base, tls3, tls6). Scale factor 787 / aircraft crane views: 3,374 / 1,925 = 1.75.

Reading:
* **3 mm at the manual's 100 s scan is the only setting that helps.** It halves the number of stops against 6 mm (22 against 43), supports 37% of
  the sensed cells instead of 23%, and lifts planner coverage from 0.621 to 0.753. At 6 mm the crane TLS costs more than it saves (crane time up 2%
  at the model speed, 75 stops on the 787).
* **The crane time barely moves at the model's speed**: 3 mm is -2.6% moving and -12% stop-and-go on the aircraft. That is the same break-even as
  v1. A TLS stop at 3 mm costs 118 s plus travel and removes 1925 - 1414 = 511 camera views, 23 per stop.
* **Hoist at 0.15 m/s changes the picture for every row, including the base.** The path model moves the crane at one speed in 3-D. Charged at the
  hoist speed, the base aircraft crane takes 45,958 s moving instead of 15,282 s: the 7.6 km camera route carries a large vertical component. The 787 baseline
  of 160 min in the earlier documents has the same understatement, so no 787 crane number in this repo is hoist-honest yet. With the hoist charged, 3 mm
  is 19% better than base (37,425 against 45,958 s), but the absolute 787 figure (130 min if the ratio holds, more if the base is itself 3x longer) is
  nowhere near 48 min.
* **48 min is not reached** by any measured variant. The best is about 130 min of crane time for the 787, plus 14 min serial. The crane would need
  about 34 min to fit.

## 4. Replan and TLS-only: not measured (memory), and why

Every attempt, with what happened. Rule from the owner: skip a variant that needs more than 2.5 GB.

| run | when | result |
|---|---|---|
| re3 (first) | batch b | killed by my watchdog at 516 s when SYSTEM free memory fell to 1.97 GB, during the PC's 0 GB dip. Not a result. |
| re3 | batch c | stopped at 441 s: working set 2.82 GB (> 2.5 GB cap). Skipped. |
| only3, tls6, re6, only6 | batch c | invalid: the driver took the dying previous run's leftover processes for its own memory. Readings of 2.9-3.1 GB discarded, bug fixed (the driver waits for the old run to be gone). |
| re3 | batch d | killed at 883 s by the system-free rule with my own peak at 0.78 GB (other jobs had eaten memory). The rule was changed to 1 GB system free, the 2.5 GB cap on my own working set stays. |
| re3 | batch e | stopped at 922 s: 2.75 GB working set (cap). Skipped. |
| re3l, only3l (lighter TLS-first: 1 round, 0.02 rad dome, 0.3 m thinning) | batch f | stopped at about 520 s with 4.6 and 4.4 GB. Skipped. |
| re6, only6 | | never run (time). |

The memory goes after the TLS clouds are added: with the cloud in, the cell set and the credit sets grow, and the 3-mm reach (11 m ball over a
bigger cell set, line of sight per candidate) is what spikes. I did not profile it. **So the two levers the owner asked about (replan from TLS clouds, TLS-only
crane via the cbc4081 rate stop) have no aircraft result.** The code and the unit tests exist (`tls_first`, `crane_tls.replan`, `coverage_planner.gain_per_second`);
what is missing is a memory-lean implementation of the replanned credit.

## 5. Tests

Patched master a6a4599 (worktree `HangerScanner_tlsv2chk`, later removed) and the earlier worktree on 19f7711:

- 	est_crane_tls.py 11 passed; 	est_crane_tls_integration.py 3 passed (new, shipped in the patch); 	est_truth_independence.py 3 passed; 	est_coverage_planner.py 30 passed (both worktrees).
- Patched master a6a4599: 	est_integration.py + 	est_boundaries.py together **469 passed, 1 failed, 1 skipped**. The one failure is 	est_experiment_scripts_have_main_guard for prototype/experiments/corner_search_laser_reach.py, another chat's script that is already in master (it has no main guard); it is not in the patch.
- Earlier worktree on 19f7711: 	est_integration.py 83 passed after the hoist-key fix, 	est_boundaries.py 361 passed after the main-guard fix.

`test_integration.py::test_unit_route_stats_counts_views_length_turns_and_time` failed once in the earlier worktree (my hoist keys read `cfg["crane"]`
from an empty cfg); fixed, and `test_boundaries` failed once on a script without a main guard; fixed.

## 6. Decision: NO-GO for crane TLS in tonight's 787 run

A GO needed a 787 plan-only time clearly better than today's and the patch passing its tests. Neither holds:

1. Best measured config (3 mm, no replan): crane time -2.6% at the model speed on the aircraft proxy, -19% with the hoist charged. Neither is "clearly
   better" for a 787 run, and the 787 itself was not planned (no b787 run was allowed; the figure is the aircraft ratio applied to the earlier 787 baseline).
2. The levers meant to get toward 48 min (replan from TLS clouds, TLS-only crane) did not fit the 2.5 GB cap, so there is no evidence for them.
3. Open review items (FIX FIRST) are not closed: the crane's cable-vs-truss contacts, pose resection is a model (no target solve, no sway), the TLS
   head envelope is the camera head's cylinder, and the crane time model itself ignores the hoist speed. The unit-separation and routing code for the
   TLS legs was exercised only by synthetic plans and the aircraft plan-only runs, not by a full mission.
4. The mission would also have to be re-qualified with the planner's own crane-safety fix, which is landing first.

If the owner overrides: set `crane_tls.enabled=true`, `dedicated_unit=true`, `setting_mm_at_10m=3`, keep `scan_s=null` (100 s from the manual),
`replan=false`, `conservative=1.5`, `pose_in_credit=true`, `max_stops=120`; needs a hardware owner decision on a second RTC360 ($38k-$87k) and the hook mount
($3k-$8k, see crane_tls.md section 8). Expect about 39 stops and about 130 min of crane time, not 48.

## 7. What I did not check

No b787 plan; no capture, c3 or contact numbers for any aircraft variant (plan-only by design); the 3 mm manual figure is quoted, not read from the PDF;
150 s not run; the 12 mm setting not run; replan and TLS-only variants have no result; the TLS dome is thinned for planning (0.012 rad) and not scored.

## 8. How to resume

```
git worktree add ..\HangerScanner_tlsv2 -b crane-tls-v2 master
cd ..\HangerScanner_tlsv2
git apply --3way prototype\experiments\results\crane_tls_v2_integration.patch      # integration.py, coverage_planner.py, medium_h.json, 1 test file
mklink /J data ..\HangerScanner\data
python prototype/experiments/crane_tls_v2_plan.py --out prototype/experiments/results/crane_tls_v2_plan_x.json --variants base tls3
```
Wait for a free slot (the driver does: 3 GB free, no other prototype Python above 300 MB). Next steps, in order: (1) profile the memory of
`tls_first` + `credit_sets` after the clouds are added (suspect: the ball query and per-eye line of sight over 100k+ cells; thin the TLS cloud at the
source to the 0.25 m cell, voxel-average, and cap the candidate eyes by a coarser grid); (2) rerun `re3`, `only3`; (3) charge the hoist in `plan_path`
for every crane leg so base and variants are comparable; (4) only then a 787 plan-only with the best variant.
