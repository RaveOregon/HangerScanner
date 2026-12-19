# Claude status (integration.py, coverage_planner.py and their tests)

## Earlier today (before the Codex NO-GO)

| Commit | What |
|---|---|
| 764467d | WIP: six-face frontier targets (undersides, unseen sides), per-ray TLS change detection (flat plate). Unit tests pass; small-shape checks not run yet (see below). |
| 16774b1 | Applied b787_crop_box_bbox_only.patch (57ff9e0) and b787_cloud_voxel_2mm.patch (491921a), with tests. This is step 5's first item, done before the reorder. |

Stashed, not committed: crane-head footprint credit (`git stash list`: "step5 crane head footprint (wip)"). Per-unit route stats were written into unit_schedule.py before the ownership change and reverted; they will move into integration.py in step 5.

## Codex blockers C1, C2, H2, H3, H4, H5, M2: coded, not committed

All in the working tree of prototype/integration.py, prototype/coverage_planner.py and prototype/tests/test_integration.py:

- C1: plan() / route_and_gate() / _routed_path() take no oracle; the plan is frozen from sensed data. truth_evaluate() checks the frozen plan (every driven leg incl. staging and parking, every capture eye) and only sets the stop time; execution stops at the first violation and the run records mission_failed. Simulator proximity stop: same, never a skip to another view. TLS stations use the hangar map (sim._empty.clearance). plan_digest in the plan event.
- C2: separation_verdict() (all-pairs report ok, no unresolved units or conflicts, every fleet unit tracked, worker A's untracked_units / unresolved_conflicts honoured). Not ok: the mission is rejected before execution, mission_failed, main() returns 3. The run-end report is enforced too. Grounding loop runs until it closes (one round per unit).
- H2: Router checks the swept cable column (sensed cells above the eye within the cable radius) on every crane leg; ground legs sweep a floor-to-head cylinder that covers the chassis/wheels circumradius + clearance and the mast. Second-search sweep moves are checked on sensed cells + hangar map (search_move_check); a failure is recorded, nothing re-planned.
- H3: stop_and_go keeps the arrival point (transit) and the departure point (capture) of each stop, so every motion model has the dwell at the view (worker A's dwell_s is not needed and not passed).
- H4: grounding makes the run partial ("units_grounded"), n_views_lost_grounding and grounded_units are reported, all_views_captured is judged against the planner's views, frontier-target coverage is recomputed after the gates (coverage_after_gate.n_targets_covered).
- M2: the 100 mm floor pre-filter in _bounded_score is removed (full sample population).
- H5: the second-search sweep gets the configured crane carrier count (1 on H).
- Worker A's API applied by hand: add_idle_units(polylines=), separation_report(expected_units=, parked=, schedule=).

Tests run (one file at a time, no simulation, while the audit process ran): test_coverage_planner 27 passed (stash state differs; re-run pending); test_boundaries 325 passed; test_integration new/changed unit tests 8 passed + 10 passed. test_truth_independence.py: 3 passed on this working tree (Codex, docs/handoff/codex_truth_test.md).

Known: test_ground_sensor_height_and_head_are_separate_config_values fails in the working tree because worker B's uncommitted safety_eval.py makes check_path default to 0.3 m clearance; the router margin is 0.25 m. Not changed by me.

Not run: full test_integration.py, the small-shape table (cube, table, L-shape, pole, cave), commits for steps 1-4.

STATUS: BLOCKED local b787 audit process (PID 10348, started 12:26, collision_log on a 26 h stop-and-go trajectory) still holds the one-Python-process slot; stopping it was refused by the permission classifier and needs the user's OK
