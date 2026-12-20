# Run 9 coverage: where run 8 loses surface, and the fix that did not hold

Result first: **no code change for run 9.** The lever I built (ea9b04d) passed the small shapes and wing_x3 but failed the 787 plan-only check, and it is reverted (edc5eb8, 5566393). Master code is again the run 8 code (f1f7c14).

## 1. Where run 8 loses coverage (heatmap.json, 200,000 area samples, 2,128 m2)

Uncovered at 100 mm, by cause. The cause is set by position: the crane reach box is x -9.5 to 37.5 (hangar map rule, `crane_reach.box_xy`), and the ground sensor reaches up to about 3 m.

| Cause | Uncovered m2 | Covered |
|---|---|---|
| Crane cannot go there: x < -9.5 (aft fuselage, tail) | **548** | 0.4% |
| Crane can go there, z > 3 m (fuselage, wings, nacelles) | **789** | 33.5% |
| Low, z <= 3 m (ground units' band: belly, gear, low nacelles) | **354** | 9.7% |

| Region | Out of reach | In reach, high | Low |
|---|---|---|---|
| fuselage_upper | 200 | 210 | 0 |
| fuselage_lower | 140 | 73 | 198 |
| wing_lower | 9 | 222 | 15 |
| wing_upper | 10 | 144 | 3 |
| nacelle | 0 | 94 | 88 |
| fin | 82 | 0 | 0 |
| htail upper + lower | 107 | 0 | 0 |
| pylon | 0 | 47 | 0 |
| main + nose gear | 0 | 0 | 50 |

Plan side (run_log): 3,636 views planned (1,455 crane). 531 crane views are outside the reach box, 250 are unroutable (249 `exit_B_blocked|unseen_space|UNKNOWN`), 672 flown. Down-facing coverage is 5.9% (c100) against 28.3% up-facing. The planner covered only 12 of its 528 "under" targets.

Ranked by area:
1. **Crane reach box (548 m2, about 26% of the aircraft).** The map rule keeps the cable off the beams at 21.5 m near x = -12. Nothing aft of x -9.5 can be reached. Fixing it needs a hangar-map change (a lower crane path under the beams, or a second reach region). That is a rule change, not a margin, and was not attempted.
2. **In reach but missed (789 m2).** Wing undersides (222 m2) and wing tops (144 m2) dominate. This splits into (a) crane views still unroutable (250, unseen space), and (b) surfaces flown past but missed (wing_lower is a crane view problem: the ground sensor sees only below 3 m).
3. **Low band (354 m2).** Belly, gear and low nacelles: ground views exist (2,181) but cover 9.7% of this band.

## 2. The lever tried: probe every rejected view (ea9b04d, reverted)

Finding: run 8's probe saw only the first 300 crane rejects, because `_crane_reject_summary` keeps 300 views. ea9b04d raised the log cap to 5,000, picked probe targets greedily by rejected views served per second of flight, and raised the probe budget to 3,600 s.

| Check | f1f7c14 (run 8 code) | ea9b04d |
|---|---|---|
| wing_x3 crane flown / unroutable | 345 / 49 | **369 / 25** |
| wing_x3 unplanned contacts, low eyes, probe truth | 0, 0, 0 | 0, 0, 0 |
| small shapes (cube, table, wing_slab, lshape) | plan digest | identical |
| lshape_x3 | 20 / 20 | 20 / 20 |
| test_integration.py / test_truth_independence.py | | 96 + 1 passed / 3 passed |
| **787 plan-only (hangar-plan VM)** | 672 crane flown, 2,258 s mission, 47 min planning | **263 crane flown, mission REJECTED** |

787 plan-only for ea9b04d (`prototype/outputs/plan_only/summary_ea9b04d.json`): planning wall 3,556 s, probe 57 walks (41 blocked, 16 arrived), probe flight 1,479 s, 661 unroutable, and `unsafe_mission_rejected`: `units_without_valid_track (untracked=['crane0'])`. Ground views 2,181, modelled mission 1,769 s (ground only).

Why it failed:
- The greedy pick prefers deep columns that serve many rejected eyes. On the 787 those walks are long, and 41 of 57 were blocked partway. The run 8 order (nearest neighbour, 1 m cells, first 300 rejects) did 91 walks for 1,782 s and freed more.
- With fewer crane views, the separation stage left `crane0` without a valid track, so the mission was rejected. The cause of that was not found in the time left; it did not happen on any small shape.
- wing_x3 is not a good proxy for this: its columns are short and few walks block.

## 3. For run 9

Run master (f1f7c14 code). The conductor said run 9 will not repeat master as is, so this report has no qualifying change for it.

Next levers, in order of area, none built:
1. Crane reach aft of x -9.5 (548 m2): needs a hangar-map decision (cable path under the 21.5 m beams).
2. Probe targets beyond the first 300 rejects, but keeping run 8's nearest-neighbour order and skipping a column once a walk there is blocked. Test it on the 787 plan-only before a run.
3. Wing undersides from the crane (222 m2): views below the wing need lifts that cross unseen space; same root cause as item 2.

Not checked: the `crane0` untracked rejection in ea9b04d (no time); no full 787 here.
