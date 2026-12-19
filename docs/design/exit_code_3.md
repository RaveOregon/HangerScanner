# Runner exit code 3 (mission failed)

integration.main() returns 3 when a mission fails: truth violation, simulator collision stop, or an unsafe or unseparated mission. The mission is NOT QUALIFYING.

## Changes (commit 07f9194, code change)
- prototype/run_small.py: added EXIT_MISSION_FAILED = 3 and listed code 3 in the exit-code docstring. Behaviour is unchanged: run() returns 3 as is, and --allow-non-qualifying does not turn 3 into 0.
- prototype/web/app.py: EXIT_REASONS now has 3: "mission failed", so the web shows "runner exit 3 (mission failed)" and error_code mission_failed.

## Tests
- prototype/tests/test_run_small_regions.py: test_exit_3_mission_failed_passes_through (3 stays 3, with and without --allow-non-qualifying). File result: 5 passed.
- prototype/web/tests/test_web_hardening.py: test_exit_reasons_label_3. File result: 13 passed.
- Run one file at a time with the repo .venv Python. Free memory was about 3.9 GB. No simulations, no b787.

## Not touched
integration.py, coverage_planner.py, medium_h.json, deploy/.
