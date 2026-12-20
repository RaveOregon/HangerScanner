# Run 9 probe lever #2 (nearest neighbour, all rejects, skip blocked columns): NO CHANGE

Result: **no change for run 9.** Both parts made wing_x3 worse than the run 8 code (345 crane views), so the code is reverted to master before commit. Master code is still f1f7c14 (the run 8 code).

## What was tried (on top of master 12b4ad7)
Run 8's probe order is unchanged: nearest neighbour, one target per 1 m cell (its lowest eye), budget 1,800 s, max 150 walks.
1. `_crane_reject_summary` keeps every reject (cap 300 -> 5,000), so probe targets go beyond the first 300.
2. Once a walk stops "blocked", every other remaining target in the same 1 m cell or within 1 m in xy is skipped (config `routing.probe.skip_blocked_column`, default on).

## Checks (wing_x3, medium_h copy, stop_and_go, seed 11, `--max-rays 3000`, one process, about 3.9 GB free)

| Variant | Exit | Crane planned / flown | Unroutable | Probe walks (arrived / blocked), skipped | Probe time | Probe truth | Unplanned contacts | Low eyes | c3 |
|---|---|---|---|---|---|---|---|---|---|
| master (run 8 code, earlier run) | 0 | 427 / **345** | 49 | 91 (81 / 10), 0 | 1,269 s | clean | 0 | 0 | 18.1% |
| cap 5,000 + skip blocked column | 0 | 427 / **131** | 263 | 82 (69 / 13), 12 skipped | 1,109 s | clean (0 / 0) | 0 | 0 | 5.8% |
| cap 5,000 only (skip off) | 0 | 427 / **296** | 98 | 94 (84 / 10), 0 | 1,298 s | clean | 0 | 0 | 14.3% |

Both are below the 345 bar, so per the brief the change is reverted. The small-shape digests, `test_integration.py` and `test_truth_independence.py` were not run on the reverted code, because the code equals master, which passed them (run 8 checks, `probe_cost_cap.md`).

Why it is worse (from the probe stats, not proven view by view):
- Skipping: a column is blocked only for the start position and path that walk used. A neighbour target 0.5 to 1 m away often reaches the eye from another start, and its walk frees the shared column. Skipping 12 targets lost 214 crane views.
- Cap alone: four more target cells (94 vs 91) change the nearest-neighbour tour from the first step, so different walks run in the same budget. The result is not monotone in the target set: more targets gave fewer freed columns here.
- The probe result is very sensitive to which walks run and in what order. A small-shape gain does not predict a 787 gain (see `run9_coverage_fix.md`: ea9b04d gained on wing_x3 and lost on the 787).

## crane0 "untracked" in the ea9b04d 787 plan-only (10 min look)
Cause: `separate_units` (`integration.py`, `separate_units` loop). The scheduler (`unit_schedule.schedule_units`) left crane0 with an unresolved conflict, so crane0 was **grounded** (its 263 views, 1,146 path points dropped: `n_views_lost_grounding` 263). A grounded unit must be parked, and `add_idle_units` found no parking spot for the crane (`parked: {crane0: None}`, check reasons `unit has no valid track`, `parking impossible`). An unparked fleet unit makes `separation_verdict` fail with `units_without_valid_track`, and the mission is rejected. The extra grounding round also explains `separate_units` at 1,721 s (run 8: 735 s). Which conflict the scheduler could not resolve is not in the log. Not fixed.

## For run 9
No sha to run from this item. Run 8 stands unless another change lands.
