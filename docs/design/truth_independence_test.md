# Truth independence regression

`prototype/tests/test_truth_independence.py` exercises the default coverage runner on a 0.5 m cube in a synthetic room. The test uses 3,000 TLS rays per scan and `max_rays=3000` for fine captures.

## What the checks establish

- **TLS stations** — Place the cube at the first empty-room station. Confirm that live clearance falls below 1 m while map clearance stays at least 1 m. The ordered stations must stay identical.
- **Plan replay** — Run TLS and the second search once. Replay copies of both outputs, including occupancy, through the runner before and after moving the cube to the first selected eye. Compare view indices, routed waypoints, full poses, unit IDs, capture flags, standoffs, timestamps and duration exactly. Reject replanning, in-place edits and any capture sequence other than a prefix of the frozen schedule. A shortened run must report failure.
- **Truth access** — During replay, fail on access to the live world (including clearance), object mesh or loader, `_TruthOracle`, `TruthSafety` construction or `actual_pose` on the simulator, search result or capture. The empty map remains available. Restore truth access when `plan()` returns so the simulator may stop execution and score the run.

## Run from the repository root

Check for at least 2.5 GiB of available physical memory first. Run this file alone.

```powershell
$env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = $env:OMP_NUM_THREADS = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q --durations=5 --tb=short prototype/tests/test_truth_independence.py
```

## Results on 2026-12-19

The working tree at HEAD `92055fb` included concurrent edits to `prototype/integration.py` (Git blob `287cec9e07`). All three checks passed in 9.74 s with 3.401 GiB available at launch. No failing line on that tree. Station selection used the empty map at line 345. Planning returned at line 1903 before the oracle was built at line 1917.

A repeat with 3.168 GiB available also passed all three checks in 10.19 s. The integration file changed during that repeat, so the line numbers above refer to the earlier stable run.

As a negative control, loading only `prototype/integration.py` from `16774b1` in memory with the other dependencies left in place produced three failures in 7.97 s.

| Check | Failing test line | Earlier integration.py behavior |
|---|---:|---|
| TLS stations | 48 | Line 340 used live clearance. The first station's x coordinate changed from −3.5 to +3.5 m. |
| Plan replay | 150 | Views and schedule changed. Lines 1179 and 1053 applied truth to view and leg selection. |
| Truth access | 89 | Line 1821 read `sim.object_mesh` to construct the oracle before planning. |

This regression covers the synthetic scene and the exercised interfaces. It does not establish aircraft coverage or collision safety.
