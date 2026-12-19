# unit_schedule hardening (Codex review C2, H3)

Files: `prototype/unit_schedule.py`, `prototype/tests/test_unit_schedule.py`.
Patch for the other owner: `prototype/experiments/results/unit_schedule_integration.patch` (`git apply --check` passes on the working tree of 2026-12-19; not applied, not run).

## What changed

1. **Parking checks whole legs.** `add_idle_units(..., polylines=None, route_step_m=0.1)`. Every leg of every other unit (routed polyline when `polylines` holds it, else the chord, staging legs included) is sampled every 0.1 m. The spot must keep the gap and centre distance to every sample (margin 0.3 m + half a step). Before, only path points were tested, so a spot could sit on a leg between two points. A unit with no spot still returns `None` in the report.
2. **Exact closest approach.** `pair_stats()` replaces sampling. Each unit is a piecewise-linear trajectory (`UnitTrack.knots()`). On each time window where both units are linear, the signed gap (crane-ground 3D with the vertical-overlap rule, kept as is) and the centre distance are convex in time, so each window is minimised exactly (ternary search, 48 steps). Windows that cannot hold the minimum or a violation are skipped using a 1-Lipschitz bound. Test: exact result matches 2 ms dense sampling within 5 mm (never above it).
3. **Scheduler is judged by the exact check.** The dt grid (slack = speed*dt) stays as the search, it is conservative for constant speed (each unit is at most speed*dt/2 from a grid sample). After scheduling, `pair_stats` runs; a unit that still violates is added to `unresolved` (later unit in the placement order) with `why`, and `exact_violations` is listed. Integration then grounds it.
4. **Chord fallback is reported.** `UnitTrack.chord_legs` (a polyline was given but does not contain the leg) and `UnitTrack.unrouted` (others have polylines, this unit has none). Same flight model as `collision_log`, but listed, in both `schedule_units` (`chord_fallbacks`) and `separation_report`.
5. **Dwell ordering (H3).** New optional `dwell_s` (float or `{"crane": s, "ground": s}`) on `UnitTrack`, `schedule_units`, `separation_report`. Stop_and_go points are stamped at departure; with `dwell_s` the move ends `dwell_s` before the stamp and the dwell is spent at the stop. `None` keeps the old model (identical to `collision_log`).

## API (all old fields and signatures kept; new arguments are optional)

`separation_report(path, polylines, speed, env, dt=0.25, expected_units=None, parked=None, schedule=None, dwell_s=None)`

| field | meaning |
|---|---|
| `ok` | False if any reason below |
| `reasons` | list of strings |
| `untracked_units` | expected units not in the path, non-finite, or with no parking spot |
| `parking_failed` | units whose `parked[uid]` is None |
| `unresolved_conflicts` | exact violations: `{units, t, gap_m, center_m, n_intervals}` |
| `unresolved_units` | `schedule["unresolved"]` |
| `chord_fallbacks`, `n_chord_fallback_legs`, `unrouted_units` | item 4 |
| `n_violation_intervals` | exact violating windows. `n_violation_samples` is kept and holds the same number |
| `pairs[..].min_gap_m / min_center_m` | now exact minima |
| `method` | `exact closest approach per linear time window` |

Without `expected_units`, `parked`, `schedule` the check covers only the path it is given (old behaviour plus exactness). That is why integration must pass them.

## Tests

`.venv\Scripts\python.exe -m pytest prototype\tests\test_unit_schedule.py -q`: 17 passed (9 old, 8 new). `prototype\tests\test_boundaries.py`: 327 passed.
New tests: parking on a long leg and on a routed detour; parking impossible gives ok=False with all 5 untracked units (old: ok=True, 1 unit); missing expected unit; unresolved schedule gives ok=False; the 0.25 s blind-spot pair (grid sees 0 violations, exact sees the 0.195 m gap, a 1 ms grid agrees); exact vs dense sampling on random pairs (ground-ground, crane-ground); chord fallback report; dwell at the stop.
Not run: the full H-config synthetic geometry from the review (needs integration), any b787 run, `test_integration.py`.

## What integration.py must do (the patch does this)

- `separate_units(..., dwell_s=None)`: pass `polylines=polys` to `add_idle_units`; `dwell_s` to `schedule_units`; build the final check with `expected_units=ids, parked=rep["parked"], schedule=rep["schedule"], dwell_s=dwell_s`.
- `plan()`: for stop_and_go pass `dwell_s={"crane": p.dwell_s, "ground": p.ground_dwell_s}`; after `separate_units`, raise when `sep_rep["check"]["ok"]` is False (config `unit_separation.reject_unsafe`, default true). Returning an unsafe mission is the C2 bug.
- Open points, not in the patch: `collision_log.build_trajectories` still uses the old (no dwell) model, so the audit and the scheduler disagree about where a unit sits during a dwell; the second `separation_report` call near `integration.py:1960` (score) should get the same `dwell_s` and `expected_units`; the grounding loop still stops after `max_ground_rounds` (the check now fails instead of passing).
- Risk: with the dwell model on, existing stop_and_go plans get more or longer waits, and `plan()` can now raise where it used to return.
