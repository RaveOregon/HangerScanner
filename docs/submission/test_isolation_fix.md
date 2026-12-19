# Test isolation fix

## Problem
Running `prototype/web/tests` rewrote saved evidence files in `prototype/experiments/results/`. Tests must not change saved results.

## Files that were written by tests
| Test file | Result file it overwrote |
|---|---|
| prototype/web/tests/test_web_hardening.py | web_hardening_tests.json |
| prototype/web/tests/test_web_shell.py | web_shell_tests.json |
| prototype/web/tests/test_web_stl.py | web_stl_tests.json |
| prototype/web/tests/test_web_ui.py | web_ui_tests.json |
| prototype/tests/test_safety_eval.py | safety_eval_tests.json |

The five JSON files were restored with `git checkout -- <file>`. The writers were all in test files. No planner or integration code was touched.

## Fix
Each test now calls a small helper, `_evidence_path(name)`. It writes to the folder in env var `SMALL_TEST_EVIDENCE_DIR`. If that is unset, it uses `<system temp>/small_test_evidence`. Nothing goes to `experiments/results/` any more.

Also committed: `requirements.txt` gains `websockets`, and a `.gitignore` line.

## Test counts (after fix)
- prototype/web/tests: 37 passed
- prototype/tests/test_boundaries.py: 270 passed
- prototype/tests/test_safety_eval.py: 6 passed, 1 deselected (the b787 test, skipped on purpose: no 787 runs)
- `git status` after the runs: no files under `prototype/experiments/results/` changed.

## Commit
Local only, branch master, not pushed. SHA: 1aa760b (this doc was committed in it; sha recorded after)

Not checked: the b787 test in test_safety_eval.py was not run, so its new output path is untested.

