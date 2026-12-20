# Crane lifts through unseen space: sense-before-move probing

Code: e6fc7e6 (`prototype/integration.py` `probe_unseen_lift` and the hook in `plan`, `prototype/search_pipeline.py` `probe_walks`, tests in `prototype/tests/test_integration.py`). Flag: `routing.probe_unseen_lift`, **default ON** (code default; `medium_h.json` not edited). Knobs under `routing.probe`: `max_walks` 150, `max_time_s` 1800, `step_m` 0.5.

## Problem
After the route-aware ordering fix (f662920), wing_x3 still lost 304 of 427 crane views: 286 `exit_B_blocked|unseen_space|UNKNOWN` plus 12 transit. The target view's own lift column crosses UNKNOWN voxels, because the sweep looks down from above and never sees the space beside and below the structure.

## Choice (from the reject log)
The reject log says the blocked voxels are UNKNOWN, not occupied, and sit in a vertical column above each eye. That is option 1/2 of the brief in one form: a targeted walk that senses before it moves. Nothing is assumed free: a voxel turns FREE only when a simulated ray from the head passes through it.

## How it works (`probe_unseen_lift`, `probe_walks`)
1. Targets: rejected crane views whose own lift failed on the unseen-space rule (`routing.crane_rejects`). One walk per 1 m xy cell, to its lowest eye.
2. Each walk starts at a position the head already flew (a kept sweep pose, or an earlier walk) at least 1 m above the target. Path: a steep diagonal (drop of at least 1.5 x the horizontal offset, at least 2 m), then a vertical drop to the eye.
3. Steps of 0.5 m. Before each step the head casts the search sensor's ray fan (same assumed sensor as the sweep: 60 x 60 deg, 30 m, 400 rays) along its heading and the occupancy grid is updated. The step is taken only if the NEW position (a) passes the sweep's own sensed checks (Router head with the 0.475 m margin and cable column on the sensed cells, crane reach, map cable) and (b) has no UNKNOWN or OCCUPIED voxel in the LEADING half of its head cylinder, inflated by the 0.3 m clearance plus the 0.05 m audit error exactly like `grid_space_ok`, on the UPDATED grid. Otherwise the walk stops ("blocked"). The half behind the motion is where the head just was; on a descent those voxels were seen from above on the way down.
4. One re-route of all views with the new grid (`grid_space_ok` rebuilt with the probe positions as flown). The new plan is used when it keeps at least as many views.
5. The truth boundary holds: `plan` gets only a `probe_sense` callable that returns ray origins, ends and hit flags; the world stays in `_run`. After the plan, `_run` checks every probe position against the object mesh (evaluation only). A violation adds the failure `probe_unsafe`.
6. Time: each walk costs descent plus return at the search speed (0.5 m/s), and the transit between walk starts at the crane speed. It is added to `second_search_time_s` and so to `total_time_s`.

No margin was lowered. Shortcut: the leading-half rule is the one judgment call (the trailing half of the inflated cylinder is not required to be free during the walk). The final legs are still judged with the full `space_ok` rule.

## Results
`run_small.py`, `medium_h` copy, stop_and_go, seed 11, `--max-rays 3000`, one process, about 5 GB free. Before = f662920.

| Shape | Exit | Crane planned / flown (before -> after) | Unroutable | Probe walks (arrived / blocked), added time | Unplanned contacts | Eyes below clearance | Probe eyes below clearance (truth) | Separation |
|---|---|---|---|---|---|---|---|---|
| wing_x3 | 0 | 427 / 90 -> **345** | 304 -> 49 | 91 (81 / 10), **1,228 s** | 0 | 0 | 0 of 652 (min 0.599 m) | ok |
| cube | 0 | 0 / 0 | 0 | none | 0 | 0 | n/a | ok |
| table | 0 | 3 / 3 | 0 | none | 0 | 0 | n/a | ok |
| wing_slab | 0 | 19 / 19 | 0 | none | 0 | 0 | n/a | ok |
| lshape (yaw -20) | 0 | 0 / 0 | 0 | none | 0 | 0 | n/a | ok |
| lshape_x3 | 0 | 20 / 14 -> **20** | 6 -> 0 | 6 (4 / 2), 72 s | 0 | 0 | 0 of 37 (min 0.570 m) | ok |

wing_x3: c3 3.7% -> 18.1% (0.5% in run 5), total modelled time 4,171 s, of which 1,228 s is probing. A first run with `max_walks` 80 flew 341 views (probe 1,069 s). Raising the cap to 150 added 4 views for 159 s.

Tests: `test_integration.py` 94 passed (new: `test_probe_walks_move_only_into_space_the_sensor_just_freed`), `test_truth_independence.py` 3 passed.

## Left over (wing_x3, 49 rejects)
35 `exit_B_blocked|unseen_space|UNKNOWN` and 12 `exit_A_blocked` (a stuck previous view whose column was not probed, because the log does not carry the previous eye), 10 walks stopped "blocked". Next step if wanted: probe the `exit_A` eyes too, and let walks start from the lowest probed position.

## Cost and run 7
The probing time is real mission time: 1,228 s on wing_x3 against 90 -> 345 crane views. On the 787 the number of rejected columns (920 unroutable in run 5) and the 0.5 m/s sensing speed decide the cost; `routing.probe.max_time_s` (1,800 s) caps it, and `routing.probe_unseen_lift: false` turns it off. Not run on the b787 (not allowed on this PC). The re-route runs routing twice, so planning wall time grows (wing_x3 about 14 min against 8 min).