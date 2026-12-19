# Acceptance gate (Codex H1, H2, H5)

Round 3. Files owned: `prototype/run_small.py`, `prototype/web/app.py`, `prototype/safety_eval.py`,
`prototype/physical_clearance.py`, `prototype/score_run.py` and their tests. `integration.py`, `coverage_planner.py`,
`unit_schedule.py` and `config/medium_h.json` were not edited; the integration change is a patch (below).

## What changed

| Item | Change |
|---|---|
| 1. run_small.py (H1) | New acceptance gate. A run QUALIFIES only if the collision audit ran, has 0 unplanned contacts, and `ground_separation` and `unit_separation` are ok. An audit that raises, or has no trajectory, now fails the gate (before: it was swallowed). Not qualifying exits **11** (`EXIT_NOT_QUALIFYING`). `--allow-non-qualifying` keeps exit 0 for a diagnostic run. Either way `acceptance.json` and an `acceptance_gate` event in `run_log.json` carry `label: "NOT QUALIFYING"`, `reasons`, `diagnostic_run`. |
| 2. web/app.py | Exit 11 gives status `failed`, `error_code: not_qualifying`. A diagnostic exit-0 run is `done` with `qualifying: false`. `GET /jobs/{id}` adds `qualifying` and `not_qualifying_reasons` (from `acceptance.json`), and `acceptance` joins the download links. Downloads (ply, score, logs) stay available for failed jobs. |
| 3. safety_eval.py (H1) | `TruthSafety(min_clearance_m=0.3)` (`DEFAULT_MIN_CLEARANCE_M`). `check_path()` and `eye_report()` default to it, never 0. A segment fails if its clearance is below the requirement. Result adds `min_required_m`. Callers that need contact-only pass `0.0` explicitly. |
| 4. physical_clearance.py (H2) | `audit_plan` travel legs now sample the swept crane cable column (head to ceiling) and the ground mast (chassis top to sensor), reported as `segments.crane_cable_swept` and `segments.ground_mast_swept`. Same geometry as `collision_log.py`. |
| 5. score_run.py (H5) | `floor_contact_faces()` now means faces on the object's lowest elevation (not fixed z=0) AND a downward normal (nz < -0.5). Vertical and curved faces that reach the floor stay in both figures. New `score_population(mesh, fid, d)` returns full-population coverage and the floor-contact-excluded figure from the same samples. |

## Patch for integration.py

`prototype/experiments/results/integration_acceptance_gate.patch` (checked with `git apply --check` against the working tree
on 2026-12-19; not applied):

- `evaluate()`: drop the `samples[:, 2] > lowest + 0.1` pre-filter.
- `truth_evaluate()`, `_TruthOracle.leg_ok()`, `_TruthOracle.check()`: pass the configured clearance `mc` to `check_path`
  (without it these now use the 0.3 m default, which is the same value, but the explicit form follows the ground-specific config).
- `_bounded_score()` already has its pre-filter removed in the working tree (M2); nothing to patch there. It gets the new
  contact definition automatically through `score_run.floor_contact_faces`.
- integration.main() still returns 0 when the object is found. The gate lives in run_small.py, so use run_small.py as the entry point for qualifying runs.

Risk: with the 0.3 m default, leg checks that used contact-only now reject legs closer than 0.3 m. That is the intent of H1; expect
more rerouted or rejected legs on the next b787 run.

## Tests (one file at a time; no b787 run)

| File | Result |
|---|---|
| `prototype/tests/test_run_small_regions.py` | 4 passed (2 new: gate, exit code) |
| `prototype/tests/test_score_run.py` | 4 passed (1 new) |
| `prototype/tests/test_safety_eval.py` | 7 passed, b787 test deselected (1 new). The b787 test's `<= 0.0` assert became `< ts.min_clearance_m`; not re-run. |
| `prototype/tests/test_physical_clearance.py` | 9 passed, 1 skipped (1 new) |
| `prototype/web/tests/test_web_shell.py` | 11 passed (2 new) |
| `prototype/tests/test_boundaries.py` | 327 passed |

## Item 5, before and after (1 m cube on the floor, 30,000 samples, seed 3)

The cloud misses the bottom face and the lowest 8 cm of the walls.

| Figure | Coverage at 3 mm |
|---|---|
| Before: old pre-filter (drops samples within 0.1 m of the lowest point) | 100.0% (22,955 samples; the miss is hidden) |
| After: full population | 77.9% (30,000 samples) |
| After: floor-contact excluded (bottom face only, 5,042 samples) | 93.6% |

## Not checked

No real mission, no b787, no browser check of the web UI. The gate was tested with stubs, not an end-to-end `run_small.py` run.
