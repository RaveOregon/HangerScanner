# Crane route-aware ordering (wing_x3: 1 crane view flown -> 90)

Code: f662920 (`prototype/integration.py`, `prototype/tests/test_integration.py`). Flag: `routing.route_aware_ordering`, **default ON** (code default, `medium_h.json` not edited). Set it to `false` to get the old loop.

## Problem
Run 5 / wing_x3: the unit sits at a view `cur` whose lift column and every retreat direction hit sensed structure (`Router._exit` is None). Every later crane leg that needs a detour starts by leaving `cur`, so each later view was rejected as unroutable. `cur` never moved, so 394 of 476 views were lost to a few stuck positions (`docs/design/b787_run5_diagnosis.md` section 5).

## Change (`_routed_path`, `_cannot_exit`)
When a crane leg `cur -> v` fails and `cur` cannot exit under any router:
1. **Hop (a):** the unit retraces from `cur` to one of the last 6 flown views it can leave from, then routes on to `v`. Both parts are ordinary `Router.leg` calls, so head, 0.475 m margin, cable, reach, unseen-space and sensed-cell checks are unchanged. The two parts are joined into one polyline (`cur -> via -> v`), so time and the truth leg check see the retrace. `cur` keeps its capture.
2. **Drop (b), only if no hop works:** `cur` is un-flown. Its path points, polyline points, time and distance counters are rolled back to the state before it was added. It goes to `rejected` (reason `dropped_stuck`), and the unit continues from the view before it. If `cur` was the unit's first view, `v` becomes the first view. The drop is accepted only when the leg from the previous view to `v` routes. (a) keeps more views, so it is tried first. Every choice is logged in `plan.routing.final.route_ordering` (`n_hop`, `n_drop`, `n_stuck_checks`, `events`).
3. **Reorder by proximity (tried, removed):** also hopping through the 4 flown views nearest to `v` found 0 extra routes on wing_x3 and raised routing time from 444 s to 730 s. Not shipped (`shortcut` comment in the code).
Ground views are untouched (the check is for `v.unit == "crane"`). The existing retry-at-the-end stays.

## Results
`run_small.py`, `medium_h` copy (flag `legs_follow_sweep` off), stop_and_go, seed 11, `--max-rays 3000`, one process at a time, 5.4 GB free. "Before" = `7fc3093`.

| Shape | Exit | Crane planned / flown (before -> after) | Unroutable (before -> after) | Hop / drop | Unplanned contacts | Eyes below clearance | Unit separation |
|---|---|---|---|---|---|---|---|
| wing_x3 | 0 | 427 / 1 -> **90** | 394 -> 304 | 0 / 1 | 0 | 0 | ok |
| cube | 0 | 0 / 0 (same) | 0 | 0 / 0 | 0 | 0 | ok |
| table | 0 | 3 / 3 (same) | 0 | 0 / 0 | 0 | 0 | ok |
| wing_slab | 0 | 19 / 19 (same) | 0 | 0 / 0 | 0 | 0 | ok |
| lshape (yaw -20) | 0 | 0 / 0 | 0 | 0 / 0 | 0 | 0 | ok |
| lshape_x3 | 0 | 20 / 14 | 6 | 0 / 0 | 0 | 0 | ok |

wing_x3 coverage c3 0.5% -> 3.7%. Its truth check: 0 legs colliding, 0 eyes too close. The 6 lshape_x3 rejects were already there (not stuck views; first fail is the target's own lift in unseen space).

Tests: `test_integration.py` 93 passed (two new tests with a stub router: hop keeps the stuck view and retraces through the earlier one; drop leaves no capture, no time and no polyline point). `test_truth_independence.py` 3 passed.

## What is left (wing_x3, 304 rejects)
286 are `exit_B_blocked|unseen_space|UNKNOWN` and 12 are `transit_blocked|unseen_space|UNKNOWN`: the TARGET view's own lift (or the transit plane) crosses unseen voxels. Ordering cannot fix that, and `routing.legs_follow_sweep` did not either (same 90 with it on). The one drop here came from one stuck view at (-9.449, -3.531, 2.846).

## For run 7
Take it: default on, no loosened rule, no change on the small shapes. On the 787, read `route_ordering` and `crane_rejects` in the run log. If most rejects are then `exit_B_blocked|unseen_space|UNKNOWN`, the sweep has to see more of the space around the aircraft (more lines or a lower pass), not the router.

Not checked: any b787 run (not allowed on this PC), the hop path in a real run (0 hops happened; it is covered by the stub-router test only).