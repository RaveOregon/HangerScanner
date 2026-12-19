# Step 5b: exit-3 failures, cable anchor, unseen-space legs, and crane rate stop and gain per second

The file name is kept from the first plan. Sweep lines were dropped on the conductor's order. Part 2 is now the planner's gain-per-second pick and the per-unit rate stop (ideas 2 and 3 of `public_solutions_lessons.md`, ideas only, no code taken).

Commits on master (not pushed):

| sha | what |
|---|---|
| 4ae4c76 | Part 1: `Simulator.map_cable_clear` anchors the cable to the local arched roof |
| cbc4081 | Part 2: gain-per-second pick, per-unit rate stop, gain curve and dropped tail in run_log (default off); aircraft scene builder |
| 2d55340 | Addition 1: `collision_log.RoofHeight`: the audit's cable anchor follows the arched roof; a real truss is still a contact |
| 8899eba | Addition 2: optional unseen-space rule on crane legs (`routing.unseen_space_legs`, default off); vectorised `grid_space_ok` |

Safety from steps 1-4 is unchanged. The plan is still frozen from sensed data, the margins are still 0.475 m, no head goes into unseen space, and unsafe missions are still rejected. No margin or flag was loosened. Every new drop happens on the sensed side before the plan freezes.

## Part 1: why medium_h small shapes exited 3 and 11

Read from `run_log.json`, `score.json` and `acceptance.json` of the step 5a runs.

| shape | exit | reason | real safety problem? |
|---|---|---|---|
| table, L-shape, table x3, L-shape x3 | 3 | `failure_reasons: [search_move_unsafe]`. `search_move_check` had 2/4, 4/6, 18/18 and 21/21 bad sweep poses and 0 bad segments. Every bad pose failed only `map_cable_clear`: head and cable on sensed cells were clear. | No. It was a false positive. |
| cave x3 (and table x3 / L-shape x3 once exit 3 was gone) | 11 | `acceptance.json`: "collision audit: N unplanned contact(s)". Each one was `crane0 / crane_cable / hangar:mesh`, with the contact point at z of about 30.4 m. | No. It was a false positive, from the same cause. |

The cause is that the hangar roof is arched. Rays up from 4.65 m hit the roof at 31.0 m on the apex line (y = 0) and at 25.2 m at y = +-30 (`Hangar_model.stl`). Both checks treated "anything hit below ceiling minus 1 m" (30.5 m) as an obstruction. So any cable more than about 2 m off the apex line "hit" the roof it is anchored in. The separation report, the truth evaluation and the unit tracking were all ok on these runs: 0 colliding legs and 0 eyes too close.

The fix keeps the same rule, but measures the 1 m anchor zone under the local roof. The zone is ceiling minus 1 m, lowered by how far the roof at that x, y lies below the apex. A flat roof gives the old rule exactly.

- `integration.Simulator.map_cable_clear` (4ae4c76, refined in 2d55340). New test `test_map_cable_clear_follows_the_arched_roof_not_the_apex`: clear at y = 0 and y = +-10, still blocked beside a wall.
- `collision_log.RoofHeight` (2d55340): a 1 m grid of rays down onto the hangar mesh. The lowest of the 4 nearest nodes is used, which is conservative. New test `test_cable_anchor_follows_the_arched_roof_and_a_truss_is_still_a_contact`: a sloped roof gives no event, and a truss 2.5 m under the local roof is still flagged, with the contact at z 4-5 m. The old flat-roof anchor test and the beam test still pass.

Result after both fixes (medium_h.json, stop_and_go, seed 11, --max-rays 3000):

| shape | exit before | exit after | unplanned contacts | c3 | c100 |
|---|---|---|---|---|---|
| table | 3 | 0 | 0 | 0.057 | 0.972 |
| L-shape | 3 | 0 | 0 | 0.062 | 0.876 |
| table x3 | 3 | 0 | 0 | 0.140 | 0.816 |
| L-shape x3 | 3 | 0 | 0 | 0.139 | 0.739 |
| cave x3 | 11 | 0 | 0 | 0.141 | 0.609 |

I did not add views reassignment for grounded units. None of these failures came from grounding.

## Addition 2: how a sensed-only crane plan can come within 0.3 m of the true 787

This is from reading the code. No aircraft run was made.

1. Crane eyes pass three sensed-side rules: head cylinder on sensed cells plus 0.475 m, the cable column, and `grid_space_ok` (no unseen or occupied voxel in the inflated head).
2. Crane legs (the `Router`) check only sensed cells (`blocked`: cells inside the head cylinder plus margin) and the cable. They do not apply the unseen-space rule. A leg between two good eyes can pass through unseen voxels. On a large object those are the fuselage crown, the wing tops and the fin, where ground TLS returns are sparse. The `unknown_top_m` lift (1 to 4 m above the highest sensed cell) helps only when a leg needs a lift. A direct leg at eye height never lifts.
3. The 787 failure (44 legs and 61 eyes too close, crane0 first at 809 s) fits this. Eyes too close also fit: the head rule looks at 0.25 m cells within the head radius, so a surface the TLS saw only as a few points per m2 can sit under an eye with no cell inside the cylinder. `grid_space_ok` should catch that on 0.5 m voxels, unless the voxel was ray-marked FREE by a grazing ray that passed just over the real surface.

I measured how much of each planned crane polyline has its inflated head in unseen or occupied voxels of the sensed grid (`leg_space_probe.py`, medium_h.json):

| object | crane leg samples (0.25 m) with head in unseen space, before | after `unseen_space_legs` |
|---|---|---|
| tall_pole_x2 | 24 of 118 (6 m of travel) | 0 of 27 |
| hollow_side_cave_x2 | 46 of 96 (11.5 m) | 0 of 6 |
| L_shape_x2 | 25 of 82 (6.25 m) | 0 of 70 |
| table_overhang_x2 | 0 of 10 | 0 of 10 |

None of these small shapes collided in truth: 0 legs hit and 0 eyes below 0.3 m, before and after. Even with the second-search lidar thinned to 40 or 10 rays per frame, the small shapes stayed clean. So the small shapes show the gap exists, but they cannot reproduce the 787 contacts.

The fix is coded in 8899eba: `Router.seg_clear` on crane legs also requires `grid_space_ok` every 0.25 m. It is off by default (`routing.unseen_space_legs`), because it costs coverage on small shapes. A leg it refuses drops its view, and the higher unknown-top margins do not win it back:

| object | crane views off / on | c3 off / on | c100 off / on |
|---|---|---|---|
| tall_pole_x2 | 12 / 6 | 0.145 / 0.078 | 0.767 / 0.515 |
| hollow_side_cave_x2 | 11 / 2 | 0.077 / 0.036 | 0.599 / 0.463 |
| L_shape_x2 | 7 / 6 | 0.120 / 0.109 | 0.850 / 0.850 |
| table_overhang_x2 | 4 / 4 | 0.093 / 0.093 | 0.896 / 0.896 |

Recommendation: turn `routing.unseen_space_legs` on for the next server 787 run, then read where the remaining violations are. It is the sensed-side rule eyes already follow, so it widens no margin. If the coverage loss on the 787 is too high, the better next step is to route crane transits over unseen space at the Router's lift height (`hs`) instead of dropping the view. The rule as written only drops views; that is the shortcut. If violations remain with the rule on, the cause is FREE-marked grazing voxels. The fix then is to count a voxel as FREE only after 2 or more pass-through rays.

## Part 2: rate stop and gain per second

Code (cbc4081, `coverage_planner._lazy_greedy`, `integration.planner_gain_time`):

- **Gain per second.** Each candidate's key is new cells / (dwell + assumed travel) of its unit. On medium_h stop_and_go the crane costs 9.4 s and the ground costs 5.0 s. Gains only fall as cells get covered, so the lazy re-check stays exact. Travel is a per-view constant (1 m times a detour factor of 2.2, over the unit speed); that is a marked shortcut.
- **Rate stop.** Per unit kind, a candidate whose rate is under its unit's stop rate is dropped and covers nothing. `rate_stop_cells_per_s` is absolute. `rate_stop_frac` is a fraction of that unit's best first-pick rate, so it does not depend on object size.
- **Log.** The plan's `coverage.gain_time` holds, per unit kind, the views, cells gained, unit time, last rate, a sampled curve `[view, gain, rate, cumulative]`, and the `dropped_tail` (views, cells, unit time the stop cut).
- **Default off.** `coverage_planner.gain_per_second.enabled` is false, because turning it on changes the plan.

Measurements (medium_h.json plus only the gain_per_second block, stop_and_go, seed 11, --max-rays 3000). These runs were made before 2d55340, so their exit codes still carry the cable false positive. Planning is not affected by that. Crane time is the slowest crane unit's modelled busy time, and ground time is the slowest ground unit's.

| shape | variant | crane views | crane time s | ground time s | c3 | c100 |
|---|---|---|---|---|---|---|
| table | off / gain/s / frac 0.1 | 2 / 2 / 2 | 25.9 / 25.7 / 25.7 | 49.4 / 50.5 / 50.5 | 0.057 / 0.057 / 0.057 | 0.972 / 0.916 / 0.916 |
| pole | off / gain/s | 2 / 0 | 31.6 / 0 | 34.8 / 34.8 | 0.092 / 0.059 | 1.000 / 1.000 |
| cave | off / gain/s / frac 0.1 | 1 / 0 / 0 | 17.4 / 0 / 0 | 56.0 / 31.1 / 50.9 | 0.065 / 0.041 / 0.043 | 1.000 / 0.965 / 0.970 |
| table x3 | off / gain/s / frac 0.1 / frac 0.2 | 17 / 16 / 16 / 9 | 133.6 / 128.6 / 128.6 / 80.8 | 71.0 / 62.0 / 73.3 / 49.3 | 0.140 / 0.142 / 0.133 / 0.080 | 0.816 / 0.814 / 0.798 / 0.714 |
| L-shape x3 | off / gain/s / frac 0.1 / frac 0.2 | 24 / 18 / 14 / 9 | 184.0 / 151.9 / 117.9 / 88.0 | 95.1 / 141.8 / 148.2 / 116.4 | 0.139 / 0.129 / 0.105 / 0.081 | 0.739 / 0.739 / 0.711 / 0.697 |
| cave x3 | off / gain/s / frac 0.1 / frac 0.2 | 50 / 30 / 23 / 14 | 432.6 / 254.7 / 224.0 / 151.0 | 121.5 / 202.3 / 182.5 / 163.5 | 0.141 / 0.119 / 0.105 / 0.070 | 0.609 / 0.610 / 0.608 / 0.574 |

Summed over the three x3 shapes, crane time is 750 s with it off, 535 s with gain per second (0.71x), 470 s with frac 0.1 (0.63x) and 320 s with frac 0.2 (0.43x). Ground time rises, because the ground bots take the cells a ground view can reach. That is the intent: they were idle before. c100 holds with gain per second alone (0.739 to 0.739, 0.609 to 0.610). c3 drops by 1 to 2 points on L-shape x3 and cave x3, because ground views see those cells at a worse angle. With frac 0.2 the drop is large, 5 to 7 points of c3.

The gain curves are in the logs. The crane's first pick on cave x3 is 1.38 cells/s and the last is 0.11 cells/s. The last third of the crane views adds about 7% of the crane's cells.

On the small shapes the planner moves the 0 to 2 crane views to the ground when it can. Table c100 drops from 0.972 to 0.916 because the ground has to cover the top, and pole c3 drops because the crane top view is gone.

### Aircraft scene

`prototype/experiments/make_aircraft_scene.py` writes `prototype/experiments/aircraft_scene.stl`: a 55 m by 5.5 m cylinder fuselage with domed ends, a 58.5 m wing span, engines, a fin and a tail plane, 2,275 m2. A local run reached 5.3 GB and was stopped by the conductor. My own retry hit `MemoryError` in a 2.25 GiB allocation. No numbers came from it. For the server:

`python prototype/run_small.py --stl prototype/experiments/aircraft_scene.stl --output-dir <dir> --config <medium_h.json with coverage_planner.gain_per_second {"enabled": true} and optionally "rate_stop_frac": {"crane": 0.1, "ground": 0.1}> --mode stop_and_go --max-rays 3000 --seed 11`

### Projected 787 crane time (estimate, not a run)

The base is 170 min P5 moving-mode crane time (`b787_time_breakdown.md`), and the ratios come from the x3 shapes above. Gain per second alone gives about 0.71x, or about 120 min. Frac 0.1 gives about 0.63x, or about 107 min, with about 2 to 3 points less c3. Frac 0.2 gives about 0.43x, or about 73 min, with about 6 points less c3. None reaches 48 min. On the 787 the crane carries about 3,400 views at 25 s of stop each, and the ground bots already finish in about 70 min. Moving crane work to the ground will push the ground time up. The crane TLS (idea 1, another worker's `crane_tls.py`) is still the only lever that reaches the 48 min order of size.

## Tests (one file at a time, repo .venv)

| file | result |
|---|---|
| test_integration.py | 84 passed |
| test_coverage_planner.py | 30 passed |
| test_truth_independence.py | 3 passed |
| test_boundaries.py | 352 passed |
| test_collision_log.py | 17 passed |

Not done: idea 4 (spacing-gated credit) and any aircraft-scale run. The 787 figures above are ratios from small shapes, not runs. The unseen-space leg rule could not be shown to remove a real truth contact, because no small shape produced one.
