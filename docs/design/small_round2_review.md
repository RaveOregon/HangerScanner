# Small round 2 plan review

Review only. No code, config or result files were changed. Nothing was run.

Read: `docs/design/small_round1_review.md`, `docs/design/search_stage_plan.md`, `prototype/experiments/results/{planner_rule_fix,search_pipeline_tests,scan_modes_tests,regression_final}.json`, `prototype/integration.py`, `prototype/run_small.py`. I also looked at `stitch_estimated` and `plan_path` in `planner/__init__.py`.

## Verdict

Do not run the plan as five steps in one round. Step 1 is already mostly done. Steps 2 and 3 cannot meet the time target. Step 4 rests on a misread number. Step 5 needs a time answer that steps 2-4 will not give. Fix four things first (section "Fix before any 787 run"), then run one baseline, then decide.

## Wrong or weak premises

1. **Step 1 is already in `integration.py`.** The runner already has `second_search_fn`, `--second-search`, `--search-ray-budget`, `--crane-rule`, head args, `frontier=` passed to `plan`, and `_bounded_score` (uses `chunk_score` and `score_run`). So step 1 is not "integrate". It is "verify and close gaps". The gaps are below. Do not hand this to a builder as new work.

2. **"Tune the roughly 5,000 view plan" cannot meet the time target.**
   - `planner_rule_fix.json`, `head_default`: 5,395 views, 4,624 crane, 771 ground.
   - Crane settle is 5 s per view. 4,624 x 5 s = 23,120 s. Over 2 crane units that is about 3.2 h of settling alone, before any travel. The target in project notes is 48 min.
   - Balancing cannot fix this. The load is almost all crane.
   - So "tune view count with three seeds" is the wrong lever. The real lever is crane time per view: continuous capture (no settle), fewer crane views, or a smaller settle. State this before spending runs.

3. **Planner coverage is far above real coverage.** `head_default` says 96.5% of cells coverable. The truth-side check in the same file says only 65.5% of truth samples fall in a coverable cell. Up-facing: 42.5%. Down: 71.8%. Side: 77.3%. Use the truth number as the planner ceiling. Any step that "compares coverage" against `covered_frac` is comparing to the wrong number.

4. **The "2.5-20% of end views" miss is a small-n artifact.** In `scan_modes_tests.json`, the miss is a fixed count of at most two views per unit (the test is named for that). 2/80 = 2.5% and 2/10 = 20%. At 5,000 views it is about 0.04%. It is probably an end-of-route off-by-one in the continuous adapter. Fix: pad the route by one capture at each end, then test for zero missed. Do not treat it as a reason to avoid continuous capture. The test passes with a loose bound ("at most two"), so it will not catch a regression.

5. **The continuous test is synthetic only.** It uses straight rows, two units, and `MOTIONCAM_LIKE`. The file says "not a hangar result". The real route is a nearest-neighbour order over about 5,000 greedy views, with turns and accel limits. Round 1 already warned that this is not a coverage-aware sweep.

6. **Continuous mode in `integration.run` may capture every interpolated path point, not every view.** `plan_path` samples at `capture_rate_hz` = 2 Hz along each segment, and `run` captures each path point. Only `stop_and_go` filters to the departure point. So continuous may produce many more captures than views (and more runtime, memory and points) than the view plan implies. Check the `n_planned_path_points` vs `views` counts on a small run before any full run. I did not run this, so it is a risk, not a finding.

7. **Motion-capable only.** Config has `motion_capable` per sensor mode. `run` only logs a warning for a non-capable sensor in continuous mode. It still runs. Make that an error or a flagged result, or a Zivid-class run could be quoted as continuous.

## Safety gaps

1. **Head clearance is checked only against sensed cells.** The check `planned_crane_eyes_with_sensed_cell_in_head_cylinder` = 0 uses the same sparse TLS/search cloud that missed the tops. A clean number there does not prove the head clears the aircraft. Add a truth-side check in evaluation only: for each planned crane eye, the distance from the head cylinder to the mesh. Report the minimum. Require at least `min_clearance_m` (0.3 m) on search off and search on. This is an oracle for the test, not planner input.

2. **Travel between views is not checked.** Eyes are checked. `plan_path` interpolates in straight lines between them. A line between two clear eyes can pass through a wing or the tail. The capture-time collision test (`n_skipped_collision`) only skips a capture. It does not stop the crane. Add a truth-side swept-volume check along the planned path, and report segments that intersect the mesh. If any exist, the plan is unsafe, whatever the coverage.

3. **Raised eyes change standoff.** 29 eyes are raised in `head_default` and 70 in `head_conservative`, by up to 0.6 m / 1.0 m. Raising moves the eye away from the surface. Range and incidence are probably rechecked, but I did not confirm it. Add a test that a raised eye still satisfies range, incidence and standoff.

4. **Head defaults are not validated against hardware.** Radius 0.5, up 0.6, down 0.3 are parameters. The head cylinder is vertical, but views are tilted. Say in the report that these are placeholders. Run `head_conservative` as a safety variant, not only the default. Note the cost: `head_conservative` drops coverable cells from 96.5% to 77.4%.

5. **Search sweep safety.** `search_stage_plan.md` K1-K6 are tested on a cube and a table in a 24 m box only. No 787 run exists. The sweep height comes from the TLS bbox, which underestimates the top. K3 (abort and raise) is the only guard. Test K3 on a case where the bbox top is wrong by more than 4 m. Ground bots stay parked in K5. The plan does not say whether the crane search overlaps ground motion in step 2, so state that it does not.

## Likely coverage bug to check first

`_run` crops the stitched cloud to `found.bbox_min - 0.5 .. found.bbox_max + 0.5`. The code comment says the crop stays at the TLS bbox on purpose when search is on, and `dataclasses.replace(found, points=...)` leaves the bbox unchanged. TLS stations are at 1.5 m, so `bbox_max.z` is the top as seen from the floor. Any top surface higher than that plus 0.5 m would be cropped out of the cloud, even if the sweep found it and the crane captured it. That would make search on look no better than search off. Check on one small run: the number of stitched points above `bbox_max.z + 0.5` before the crop. If it is large, the crop must use the merged search bbox (still estimated data), with a hangar-shell guard.

## Missing tests and instrumentation

- `regression_final.json` excluded `test_integration.py`, `test_coverage_planner.py` and `test_search_diagnosis.py`. These are the files that cover the code this round changes. The "19/19 pass" is not a gate for step 1. Run those three (one at a time, with a timeout) before and after.
- `search_pipeline_tests.json` states "Not done: integration.run wiring, the coverage_planner frontier hook, pose-error runs." The wiring now exists. Add an integration test: tiny object, `second_search=True`, no mesh or `actual_pose` in the planner inputs, and the log has the `second_search` event.
- Test that search on with the same seed and the same object gives the same stations and `frontier=None` equals the old behaviour when search is off.
- Test that a partial search (`search_budget`) makes the score `partial` (the code sets `second_search_partial`, but `result["partial"]` is only set from the capture reasons). A partial search should also mark the score partial, as `search_stage_plan.md` section 7 requires. This looks missing in `_run`.
- `total_time_s` adds `ss_time` (sweep time) but not the hoist or the occupancy replan wall time listed in `search_stage_plan.md` section 8. State this in the report or add the terms.
- Truth-side up-facing coverage (faces with normal.z > 0.5) is in the plan (section 13) but not in `_bounded_score`. Without it, you cannot show that search helps the tops, which is its only purpose.
- Add per-run: `covered_frac` next to scored coverage, reject counts per rule, planned vs captured by unit (already logged), and peak memory.

## Resource risks for full runs

- Free memory was about 6.2 GB at the time of this review. Memory notes said 3.5-3.7 GB earlier. It varies.
- `_run` keeps every `Capture` in a list, then stitches. At 5,000 views x 20,000 rays x 3 floats it is about 2.4 GB for points alone, before the stitch copy. Stitching is batched, but the list is not. Stitch per batch while capturing, or write captures to disk. Without this, one full 787 run may fail on memory.
- The truncated cloud was already 591 MB. A full cloud will be several times that. The bounded scorer handles the score, but the PLY write still holds the whole cloud in memory.
- Run times are unknown. Round 1 and `search_stage_plan.md` both lack a measured full-run wall time. Measure a 100-view run and extrapolate before launching six full runs.
- Run one 787 process at a time. Leftover scoring processes must be killed.

## File ownership

| File | Step that writes it | Note |
|---|---|---|
| `prototype/integration.py` | 1 (gaps), 4 (continuous), memory fix, crop fix | One owner. Steps 1 and 4 collide here (`plan`, `_run` capture loop, `velocities`). |
| `prototype/coverage_planner.py` | 3 (tuning) | Do not edit while step 1 runs. |
| `prototype/planner/__init__.py` | 4 (`plan_path`, `capture_rate_hz`) | Shared with step 3 ordering. |
| `prototype/config/small.json` | 1 (second_search), 3 (head), 4 (rates) | One owner for config. |
| `prototype/experiments/results/*` | 2, 3, 5 | Fresh filenames per run, no overwrites. |
| `prototype/tests/*` | all | New files per step. |

Assign one builder to `integration.py` and `config/small.json` for the whole round. Run steps that only read (runs, reviews) in parallel only if they use separate output dirs.

## Steps that will hand work to each other

- 2 needs the crop check, the memory fix and the safety checks from step 1. Otherwise the baseline is truncated or fails.
- 3 needs step 2's baseline. Tuning on a different baseline wastes runs.
- 4 changes the time model, so 3's tuned view count may be wrong afterwards. Decide the settle and continuous question before tuning view count.
- 5 needs 2, 3 and 4. Medium has no runs at all in this plan. Small vs Medium cannot be decided from Small data only. It needs a Medium run, or an explicit rule such as "Small passes if X". Write the rule first.

## Recommended order

1. **Gate (small, one builder, `integration.py`):**
   - run the three excluded test files;
   - check the crop issue and fix it if confirmed;
   - add the partial-search flag and truth-side up-facing coverage;
   - add the truth-side head clearance and path-sweep checks;
   - bound memory (stitch per batch);
   - confirm continuous capture count vs view count on a 50-view run.
2. **Timing smoke:** 100-view run, search off and on. Record wall time, memory, planned vs captured. Extrapolate. Stop if one full run is over a few hours.
3. **Baseline:** one full 787 run, seed 11, search off, native or stated `max_rays`, stop-and-go. Then the same seed with search on. Use `head_default`. Compare coverage 3 mm and 100 mm, up-facing coverage, RMS, mission time.
4. **Time lever:** continuous capture for motion-capable sensors on the same plan. Fix the end-view off-by-one first. Compare against step 3 on the same seed.
5. **Seeds:** only if steps 3-4 show a difference larger than 1-2 points (round 1's noise bound). Then run seeds 23 and 37 for the best two configs, not all.
6. **Small vs Medium:** write the pass rule first (coverage, time, safety, hardware count). Then decide.

## Acceptance evidence

| Step | Evidence |
|---|---|
| Gate | Test output for the three excluded files plus the new tests. Truth-side min head clearance >= 0.3 m. Zero path segments through the mesh. Crop result with counts. |
| Timing smoke | `run_log.json` with wall time, peak working set, counts. |
| Baseline | `score.json` and `run_log.json` for both runs. `partial` false for both. Same seed. Planned vs captured counts equal. |
| Search on vs off | Table: coverage 3 mm, 100 mm, up-facing, RMS, total time, `t_search` share (flag if over 10%). |
| Continuous | Zero missed end views. Capture count vs view count. Coverage and time vs stop-and-go on the same seed. Motion-capable sensor only. |
| Seeds | Three seeds, mean and spread, difference vs the 1-2 point noise bound. |
| Decision | The written pass rule and the filled table. |

## Decisions for the user

- Is the 48 min target still the bar? At 5 s settle the current plan is about 3.2 h on the crane.
- Are the head cylinder numbers placeholders or real? They set both safety and coverage (96.5% vs 77.4% coverable).
- Is the long-range crane search sensor (assumed 30 m, 25 mm sigma) in Small? The whole search-on branch assumes it.
- What is the pass rule for Small vs Medium?

Not checked: I ran no code or tests. The crop issue, the continuous capture count and the missing partial flag come from reading code, not from a run.
