# Round-2 plan review (review only, no code or plan changed)

Plan reviewed: restore safe b787 coverage (sensed occupancy, measured-surface clearance, route-aware view order); target >=20% accepted-view footprint and >14 low-ground views with 0 colliding segments and 0 eyes <0.3 m; verify the model viewer in a real browser; wire the planner into the web runner; run the full gated b787 mission (PLY, log, 3 mm / 100 mm scores).
Read: `safe_paths.json`, `model_viewer_tests.json`, `runner_integration.json`, `integration.py` (`_TruthOracle`, `route_and_gate`, `run_small` flags), `web/app.py`, `web/tests/fake_runner.py`. I ran nothing heavy. The repo has no commits (`git log` fails), so "State: what main has" is unavailable and nothing is pinned.

## 1. Wrong or weak premises

1. **"More than 14 low-ground views" is already met or nearly met and means almost nothing.** `safe_paths.json` b787 seed 11: ground_0p40 accepted 14 (so ">14" is +1), ground_0p36 accepted 12. Low-ground views cover 0.2% of truth samples (planned 0.92%). The count is not a coverage goal. Even all 83 planned low-ground views give <1% footprint. Underside coverage is the stated main risk, and this target does not measure it. Suggest a low-ground footprint or underside-cell target, or drop the count.
2. **The 20% target is a footprint bound, not coverage.** The `coverage_footprint_upper_bound` note says: share of 50k truth samples inside a view's range/fov/incidence cone, no occlusion, "an upper bound, not a score". It is also a ceiling-limited number: planned views reach only 32.2%. So 20% needs about 62% of the planned footprint to survive. Today 6.65% survives (about 21%). The 3 mm / 100 mm scores need occlusion, noise and registration, so they will sit below it. 20% footprint can pass while the 100 mm score is far under any submission bar. Earlier audit notes already say the 80% coverage target is unproven. Suggest: keep footprint as a gate for the planner, but also require a scored coverage number (100 mm) from an actual run, and say what the pass number is before the run.
3. **"Safe" is partly circular.** `_TruthOracle.keep_views` drops views with the same `TruthSafety` object (same head, same 0.3 m, same 0.1 m sampling) that is then used to verify. Reported min crane eye clearance is 0.30002 m and ground 0.30342 m, i.e. exactly on the filter edge. Distance comes from surface points 0.1 m apart and can read about 0.05 m high (`err_m` is subtracted, good, but only the same sampler checks it). Min segment clearance is 0.090 m at ground 0.40. Suggest an independent check: exact point-to-triangle distance on the STL (not sampled points), a different sample seed, and a larger margin or 0.3 m + `err_m` in the filter.
4. **The oracle uses truth in the loop.** The planner never imports the mesh, but accept/reject uses it. The result "0 collisions" is then an oracle-filtered plan. Measured-surface clearance and occupancy only matter if the plan passes WITHOUT the oracle (oracle off = a real check, oracle on = the gate). The plan never says which. Without that, "sensed occupancy" cannot be shown to work: 1943 of 3600 eyes are within 0.3 m of the true surface because the surface was not sensed. Suggest reporting, for the new planner, how many views the oracle still rejects (target near 0). If the oracle still removes many, the sensed model is not the fix.
5. **Only seed 11, one 787 mesh, placeholder heads.** Head sizes are placeholders (`runner_integration.json`). Two ground heights (0.40, 0.36) differ in segment clearance (0.09 vs 0.195), so the result moves with a placeholder. Not a reason to stop, but "safe" should say "safe for these head numbers, seed 11".
6. **30-minute target is not addressed.** `mission_path_time_s` is 3655 s, all on crane0 (the other units are 64 to 171 s). The 20% target will add views to the same unit. Route-aware ordering should also balance units, or time will worsen. The default web timeout is 3600 s wall.

## 2. Safety gaps

- `0.3 m` only covers the eye (head) point and the swept head cylinder. Not checked: the arm, cable, sensor body in tilted views, or the tracker/search unit. `planner_rule_fix.json` and the earlier b787 run found "tilted views" as an unchecked cause of 0 m clearance.
- The mesh is not watertight, so `check_inside` is off. The gate cannot tell "inside the solid" from "near the surface". 1,765 eyes were flagged inside by parity in the earlier run (diagnostic only). New eyes near thin or open parts could pass.
- Final gate raises `UnsafeRouteError` on any colliding segment. In a web job that is a failed job with no PLY. The plan should say whether the mission falls back to fewer views or fails. A silent fallback to `--no-truth-gate` or `--no-routing` (both flags exist) must stay impossible from the web path.
- Truth gate also depends on `n_mesh` sampling (300k, seed 0) in `_safety_truth`. A different seed was not tried.

## 3. Missing hand-offs (the likely bounce)

1. **Web runner cannot run the b787 STL.** `DEFAULT_CMD` is `run_small.py --output-dir {out} --max-views 40`. The app's own docstring says the runner "has no STL input flag". `integration.py` has `--object b787_10` only (looks up `data/official/b787_10.stl`), no `--stl`. The uploaded file is never read. `{stl}` is stored but unused. So "wire the accepted planner into the web runner" is not just a command change: it needs an `--stl` (or object path) flag, plus a decision on the hangar model and on the config `object_id`. Also `--max-views 40` would make the default job a smoke capture, not a full mission.
2. **Web job cannot pass flags or a seed.** Wiring needs `--seed 11`, `--mode`, `--second-search` (if accepted), planner settings and ground height in the runner command. Today none of these are set by the app.
3. **Output names.** The app marks done only if `cloud.ply` exists, returncode 0. `score.json` and `run_log.json` are expected names (fake runner, viewer link). Check that the real runner writes `score.json` with both 3 mm and 100 mm values under those names. `web_*_tests.json` use only the fake runner ("no b787 mission launched"), so the real subprocess path is untested.
4. **Timeout.** Default 3600 s. The earlier b787 safety test alone took about 285 s; a full gated mission with routing plus scoring on 200k samples is not timed. If it passes 3600 s, the job fails with "timeout" and no PLY. Set `SMALL_WEB_TIMEOUT_S` for the full run and record wall time.
5. **Upload limits.** `b787_10.stl` is 5.35 MB (under the 50 MB cap). Face count is not checked here; `max_faces` is 2M. Probably fine, but confirm.
6. **Viewer "real browser" check.** `model_viewer_tests.json` is node-only: 49 checks of math, manifest and string presence (`index.html has #mVis`). Nothing rendered. This machine shows no Playwright in `.venv` and no `chrome`/`msedge` on PATH from my check (`import playwright` failed). Plan: pick a browser, serve from the repo root (`python -m http.server 8765`, models need `../../assets/models`), and ALSO test through the web app (`/viewer/index.html?run=...`) because that is a different server root and uses token cookie. Check the console for 404s on `three` and `three/addons` (the import map may load from a CDN, which fails offline). The test artifact should be screenshots plus console log.
7. **Order of work.** The plan says "after those land". The web/mission step depends on the planner AND the viewer. The viewer check does not depend on the planner. Run it in parallel to avoid a serial bounce.

## 4. Likely one-round bounces

- Planner hits 20% footprint with the oracle doing much of the work, then fails when the oracle is off or when seed or head size changes.
- Full mission runs, safety passes, but the 100 mm score is low and the "20%" bar was met. Reviewer asks what the score should be. Fix: set the score expectation first.
- Web job fails at the first real run (no `--stl`, timeout, `UnsafeRouteError`) because only the fake runner was tested.
- Viewer "verified" with node only again.
- 0.3 m gate reported as pass at 0.30002 m, then questioned.

## 5. Recommended corrections (for the decider)

1. Replace ">14 low-ground views" with an underside or low-ground footprint goal, or state that it is a sanity check only.
2. Keep 20% footprint as a planner gate, add a scored 100 mm number and a stated pass bar; report occlusion-aware coverage.
3. Report oracle rejections after the change (oracle on and off) and run seeds besides 11 and both ground heights.
4. Verify clearance independently (exact triangle distance, other sample seed), and add margin over the 0.3 m edge.
5. Add `--stl` (or equivalent) to the runner and set seed/mode/flags in the web command before the full mission; run one real small mission through the web path first (cube, a few minutes) before b787.
6. Set the web timeout for the full run and log wall time. Forbid `--no-truth-gate` and `--no-routing` on the web path.
7. Browser check: name the browser, save screenshots and console log, test both servers.
8. Make the planner balance units (crane0 is 3655 s vs 64 to 171 s elsewhere) or state the time target is out of scope.

Not checked: planner source for route ordering, actual browser availability beyond PATH, whether `score.json` has both scores, true wall time of a full mission. Risk: none of the numbers above were re-run; they come from the saved JSON files.
