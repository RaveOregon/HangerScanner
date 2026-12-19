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

## Steps 1-4 (Codex C1, C2, H2, H3, H4, H5, M2): committed 05c5264

The audit process ended on its own at 14:03:30 (no output; see docs/design/b787_medium_h_local_run_2026-12-19.md, committed with 05c5264). cloud.ply (3.2 GB, never committed) deleted.

What is in 05c5264 beyond the list above:
- unit_schedule_check.md points 1-3: dwell_s / parked / schedule / expected_units passed to schedule_units and to both separation_report calls (plan and run end); a failing verdict raises UnsafeRouteError before any capture (run_small exit 10, run_log keeps a mission_rejected event); reject_unsafe=false flies it as a failed mission. Point 4 (pose-error test): empty captures were counted; fixed.
- integration_acceptance_gate.patch applied (truth checks use the configured 0.3 m clearance).
- Sensed-side margins after worker B's 0.3 m default: router margin and planner heads keep clearance + half a cell + audit sampling error (0.475 m); no candidate eye whose head reaches unseen or occupied space of the search grid (fixed the cave: heads beside its unseen inner wall).
- Simulator proximity stop: the floor is not an obstacle for a ground unit's sensor (medium.json ground4.s1 sits 0.254 m above the floor).

Tests (one file at a time): test_integration 80 passed; test_coverage_planner 27; test_boundaries 327; test_truth_independence 3; test_unit_schedule 17; test_collision_log 14, test_floor_crop 6, test_playback_export 2, test_battery 10 (run on the tree before the last margin edits).

Repros from docs/design/unit_schedule_check.md on lshape_yaw-20.stl (scratch copies of medium_h.json): crowded (min_center_m 3.0, max_ground_rounds 0) exit 10 "mission rejected", unresolved ground2, ground4; boxed in (min_center_m 12.0) exit 10, untracked crane0, ground1, ground2, ground4.

Small shapes, small.json, stop_and_go, seed 11, --max-rays 3000, second search on:

| case | c3 | c100 | unplanned contacts object / hangar / unit | views planned / kept / dropped by routing / captured | grounded (views lost) | separation (plan, run end, worst pair centre) | truth evaluation |
|---|---|---|---|---|---|---|---|
| cube | 0.085 | 0.939 | 0 / 0 / 0 | 31 / 31 / 0 / 31 | none (0) | ok, ok, ground0-ground1 1.35 m | legs 0/68, eyes 0/31 |
| table | 0.064 | 0.886 | 0 / 0 / 0 | 44 / 44 / 0 / 44 | none (0) | ok, ok, ground2-ground3 1.34 m | legs 0/94, eyes 0/44 |
| L-shape | 0.090 | 0.858 | 0 / 0 / 0 | 44 / 44 / 1 / 43 | none (0) | ok, ok, ground2-ground3 1.47 m | legs 0/92, eyes 0/43 |
| pole | 0.091 | 0.789 | 0 / 0 / 0 | 50 / 50 / 0 / 50 | none (0) | ok, ok, ground2-ground3 1.33 m | legs 0/106, eyes 0/50 |
| cave | 0.053 | 0.645 | 0 / 0 / 0 | 47 / 47 / 0 / 47 | none (0) | ok, ok, crane0-crane1 1.45 m | legs 0/98, eyes 0/47 |

Against step 5 (e04f176, oracle in the loop): table c100 0.963 -> 0.886 and cave 0.755 -> 0.645. The old oracle dropped unsafe views silently; the sensed-only plan now keeps the larger margins and stays out of unseen space.

Open: staging legs are straight chords (checked on sensed cells and the envelope, not routed around the object); collision_log has no dwell model (arrival points make the timing explicit for every consumer). Step 5 not started: registration_cloudsink_report.patch, crane head footprint (stash), per-unit route stats, underside/flat-plate verification, worker B's scorer patch.

STATUS: DONE steps 1-4
