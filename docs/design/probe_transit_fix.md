# Probe transit fix (review gaps M1 and M2 of e6fc7e6)

Code: bf90714 (`prototype/integration.py`, `prototype/run_small.py`, `prototype/search_stage.py`, `prototype/tests/test_integration.py`). No new flag: it is part of `routing.probe_unseen_lift` (default on).

## M1: the transit chord between probe walks
**Gap.** The move from the end of one walk to the start of the next (and from the end of the sweep to the first walk) was only given a time. No Router rule ran on it, and the truth check and collision audit saw walk eyes only.

**Fix.**
1. `probe_chord_ok` runs on every transit before it is flown: Router `seg_clear` (head with the 0.475 m margin, cable column, walls, sensed cells), crane reach on samples every 0.25 m, and map cable. This is the same set a sweep move and every walk step get. For each target the 8 nearest start positions above it are tried and the first whose transit passes is used. If none passes, that probe is dropped (counted as `n_dropped_transit`, never flown unchecked).
2. The probe is one timed trajectory: transit, descent along the walk, return along the same eyes (`frontier["probe_traj"]`, saved as `probe_trajectory` in the result). Transit time is at the crane speed, walks at the 0.5 m/s search speed.
3. Truth check (`_run`, evaluation only): the whole trajectory, with every segment sampled every 0.25 m, is checked for head clearance and swept collision against the object mesh. A violation adds the failure `probe_unsafe`.
4. Collision audit (`run_small._write_collision_log`): the trajectory is audited by `collision_log.audit_trajectory` as a pre-mission crane path, with every ground unit waiting at its first mission position, so object, hangar and crane-ground contacts are all checked. Events are tagged `phase: probe` and counted in the log summary (`probe_audit`), so the acceptance gate sees them.
5. Separation: the probes run before the mission path, with the ground units waiting, so the mission's separation schedule is unchanged. The crane-ground distance during the probes is covered by item 4.

## M2: a rejected re-route
**Decision: keep the probe's grid changes only when the probe is really flown (the re-route is accepted). Otherwise roll the grid back.** If the re-route is rejected, the probes are not flown, so their time and trajectory are not counted, and their sensing never happened. The grid is restored (`OccupancyGrid.snapshot` / `restore`), so nothing later reads space that was never sensed in flight. The same rollback applies when a walk would pass the time cap, and when no probe is produced.

## Results
`run_small.py`, `medium_h` copy, stop_and_go, seed 11, `--max-rays 3000`, one process, about 5 GB free.

| Shape | Exit | Crane planned / flown | Unroutable | Walks, dropped for transit | Probe time | Probe truth (eyes / segments below limit) | Probe audit (unplanned) | Mission contacts (unplanned) | Eyes low | Separation |
|---|---|---|---|---|---|---|---|---|---|---|
| wing_x3 | 0 | 427 / 345 | 49 | 91, 0 | 1,269 s (was 1,228) | 0 of 3,010 / 0 of 3,009 | 0 | 0 | 0 | ok |
| lshape_x3 | 0 | 20 / 20 | 0 | 6, 0 | 78 s (was 72) | 0 of 178 / 0 of 177 | 0 | 0 | 0 | ok |
| cube | 0 | 0 / 0 | 0 | no probe | 0 | n/a | n/a | 0 | 0 | ok |
| table | 3 / 3 | 3 / 3 | 0 | no probe | 0 | n/a | n/a | 0 | 0 | ok |

(table: exit 0.) No transit was dropped on these shapes, so the results equal e6fc7e6 plus the transit time (+41 s on wing_x3). The refusal path is covered by a test.

Tests: `test_integration.py` 95 passed. New: `test_probe_transit_through_sensed_occupied_space_is_refused_and_grid_rolls_back` (a transit through a sensed slab and a transit down into it are refused, one above it passes, and a restored grid has no sensed voxels). `test_truth_independence.py` 3 passed, `test_collision_log.py` 17 passed.

## Not done
- A transit that fails on the b787 drops its probe; there, the fraction dropped is unmeasured (no b787 run on this PC).
- Probe time is still outside `mission_time_cap_s` (review L2). The truth audit only runs when the truth gate is on (L1).
- Ground units are placed at their first mission position during the probes (a proxy: their real pre-mission positions are not modelled).