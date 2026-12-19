# Small round 1 plan review (A-E in parallel)

Review only. No code changed. Read: `prototype/README.md`, `coverage_planner.py`, `integration.py`, `paths.py`, `planner/__init__.py`, `run_small.py`, `config/small.json` (settle, speed), and `prototype/outputs/*`.

## Verdict

Do not fan out A-E as one round. A and B depend on C, D and a capture-loop fix. Run C, E and the fixes first, then A and B. Reasons below.

## Wrong or weak premises

1. **"Measured coverage" of 24.7% / 33.2% is not a measure of the plan.**
   - `integration.run` captures in time-sorted path order and breaks at `time_budget_s` (420 s).
   - The run stopped at the cap, so the late part of each unit's route was never captured. The score is a truncated-plan score.
   - `outputs/small_coverage_stop/` has only `cloud.ply` and `cloud_2mm.ply`. There is no `run_log.json` or `score.json`, so the captured count, the n_crane/n_ground split and the truncation point are not on disk.
   - A's goal "reduce views without losing measured coverage" has no valid baseline. First get one full, un-truncated run, or a recorded captured/planned ratio.
2. **The 3 mm number is capped by the pixel grid, not only by planning.**
   - `build_spec` shrinks the grid to `max_rays=20000`. It is 166x120 at 1 m, about 5 mm pitch over an 0.82 m footprint. The native grid is about 2 Mpx, under 1 mm.
   - 5 mm spacing cannot cover most samples within 3 mm. The 24.7% / 33.2% gap may be partly this artifact.
   - Pose noise adds more. The P1 error is about 1.5 mm mean and 2.9 mm max.
   - Isolate this with `P0_perfect` and a higher `--max-rays` on a small view set before judging the planner.
3. **100 mm coverage (33%) says most of the surface was never seen.** That is a search and candidate problem, not a view-count problem.
   - TLS stations are at z = 1 m, so tops and wings are unseen.
   - The planner only creates views from sensed cells, so unseen surface produces no candidate. The code comment says so.
   - Fewer views from the same sensed cells cannot raise coverage.
4. **"45% of sensed cells have no feasible view" is probably a rule artifact.**
   - The crane feasibility test rejects an eye if any sensed cell within 0.5 m xy sits above it. On a wing or fuselage this rejects most sensed cells.
   - The ground ring is capped at `ground_z` 2 m and the search is sparse.
   - The 0.3 m `tree.query(eyes)` clearance check uses sparse cells and cannot see unsensed geometry.
   - Likely causes are the rule and the data, not the hardware.
5. **The 80.6 min number is dominated by one settle value.**
   - `plan()` sets `p.dwell_s = crane rigid settle (5 s) + spec.settle_s`, and `plan_path` applies it to every unit. Ground bots use the crane's 5 s, but config has ground settle 0.3-1.0 s (base 0.6).
   - `_order` splits views into equal-count slabs per unit, not equal-time. The makespan is the slowest unit.
   - The crane likely carries most views, since anything above 2 m is crane and only 2 cranes serve a 17 m object. The log does not show the split.
   - Fixing per-unit settle and load balance may cut the time a lot, before any view reduction.
6. **B's "integrate continuous paths" is not a drop-in.**
   - `integration.py` does not import `paths.py`. It uses `SmallPlanner.plan_path`, which linearly interpolates at 2 Hz between views.
   - `paths.build_path` takes views and mode, has its own speed profile and `dwell`, and returns `PathSample`. `integration` expects `PathPoint` (`.t`, `.pose`, `.sensor_id`).
   - The coverage views are chosen for stationary 1 m stand-off. Continuous capture changes motion blur and sample spacing, which the stop-and-go greedy never modeled.
   - Zivid-like is not motion capable. Continuous is only valid for the motioncam mode.
   - Continuous over 2,449 nearest-neighbour waypoints is not a coverage-aware sweep. Redo the view choice as swaths first, or accept a weak result.
7. **C's premise needs one correction: the cloud is not duplicate-heavy.**
   - `cloud.ply` is 591 MB and `cloud_2mm.ply` is 566 MB. A 2 mm voxel removed only about 4%.
   - Voxel downsampling will not help much. The cost is the 42M-point tree plus the I/O.
   - A cheaper correct score: build the tree over the 200k surface samples, stream the cloud in chunks, and keep a running per-sample minimum distance. Memory stays bounded and no full-cloud tree is built.
   - Check parity against `test_scorer_parity.py` (official sample 0.136% / 10.88%).

## Overlapping ownership (file collisions)

| File | Touched by |
|---|---|
| `integration.py::plan()` | A (max_views, ordering), B (path builder, dwell), D (candidate/feasibility args) |
| `integration.py::run()` capture loop | B (continuous velocities), fix for the cap, C (evaluate) |
| `integration.py::evaluate()` | C only, but D and A read its output |
| `integration.py::SYNTHETIC`, `config/small.json` `objects` | E (new shapes), plus anyone adding settle keys |
| `coverage_planner.py` | A (greedy, `max_views`, `min_gain`), D (candidates, feasibility, cell size) |
| `planner/__init__.py::plan_path` / `dwell_s` | B (per-unit settle) and A (ordering) |
| `config/small.json` | B (settle), E (objects), D (thresholds) |

Assign one owner per file. Suggest this split:
- **C** owns scoring (`evaluate`, a new streaming scorer module).
- **B** owns the `plan()` and path side, plus `plan_path`.
- **A and D** share `coverage_planner.py`, so run them in sequence, not parallel.
- **E** owns `SYNTHETIC` and tests only.

## Handoffs that will not close in one round

- A needs C's fast score and a full-capture baseline before it can compare view sets.
- A needs D's findings, since a different feasibility rule changes the candidate set A reduces.
- B needs A's final view set for continuous sweeps. Per-unit settle and load balance do not need it and can go first.
- D needs E's oracle objects to separate "planner missed it" from "sensor/pose lost it".
- All need the cap fix. Without it every number is truncated.

## Missing tests and instrumentation

- **Truncation:** `run()` returns `capture_truncated`, but the score is not marked partial. Add a test that a truncated run cannot report as a full score. Log the captured/planned ratio.
- **Oracle objects (E):** flat plate and cube with a known achievable coverage, scored at P0 and a high `max_rays`. A planner that cannot reach about 99% at 100 mm on a cube is broken. Also add a check that tall pole and table-underside need a ground pose at 0.4 m. Boxes only have flat faces, so also add one curved case (cylinder or sphere) for incidence and normal estimation.
- **Planner vs measured gap:** log `covered_frac` (planner-predicted) next to the scored coverage per run. This separates a planning error from a sensing error.
- **Settle:** a test that ground views use ground settle and crane views use crane settle, and that makespan is the max over units.
- **Balance:** a test that unit time spread is under a stated limit.
- **Scorer parity at scale:** chunked scorer equals the direct scorer on a 1M-point cloud, same seed.
- **Boundary:** the existing `test_boundaries.py` should cover any new module (no STL read, no `actual_pose`). The chunked scorer is on the truth side, so mark it so.
- **Seeds:** coverage differences under about 1-2 points between view sets are noise. Run 2-3 seeds before calling a reduction "lossless".
- **Memory:** host has about 3.5 GB free. Cap parallel scoring to one process, and add a streaming guard. Per `project.hangar_scan.scoring_large_clouds`, leftover scoring processes must be killed.

## Recommended order

1. Round 1a, parallel and non-colliding:
   - **C** streaming scorer with a parity test. Owns scoring only.
   - **E** synthetic oracle cases and tests. Owns `SYNTHETIC` and tests.
   - **Cap fix and logging** (small): full-path capture, partial-score flag, captured/planned ratio, n_crane/n_ground in the log.
   - **B-part-1**: per-unit settle and time-balanced slabs. Quick, and likely the biggest time win.
2. Round 1b, sequential on `coverage_planner.py`:
   - **D** diagnosis, using P0, native resolution and a rerun that is not truncated. Split the 45% loss into rule loss (crane column rule, clearance) versus no-data loss.
   - Decide whether search needs a second stage, such as a crane pass over upper surfaces and replanning from captures. That is a design change. Flag it to the user.
3. Round 2: **A** reduce views on the corrected baseline. **B-part-2**: continuous sweeps on A's output (motioncam only).

## Decisions to flag to the user

- Is a second search stage (crane-mounted TLS or a coarse crane pass, then replan) in scope for Small? Without it, tops stay unseen and coverage will not reach the 80% stretch target.
- Is a `max_rays` cap acceptable for scoring? It lowers the 3 mm coverage. Use the native grid for the final numbers.
- Which seeds and how many define "no loss in coverage"?

Skipped or unchecked: I did not run any code, tests or the scorer, and I did not open the PLY files or `test_*.py` contents. The numbers on the capture rate and the unit split are not in the logs, so statements about the crane carrying most views are inference.
