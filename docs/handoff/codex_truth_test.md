# Truth independence handoff

Test file — `prototype/tests/test_truth_independence.py`

From the repository root, check that at least 2.5 GiB of physical memory is available and run this file alone.

```powershell
$env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = $env:OMP_NUM_THREADS = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q --durations=5 --tb=short prototype/tests/test_truth_independence.py
```

On 2026-12-19 the working tree at HEAD `92055fb` included the concurrent truth fix in `prototype/integration.py` (blob `287cec9e07`). **3 passed, 0 failed in 9.74 s.** No current failing line. The negative control loaded only the earlier `integration.py` from `16774b1` in memory.

| Check | Working tree | Negative control failure |
|---|---|---|
| TLS station selection | PASS | Test line 48, live clearance at `integration.py:340` |
| Same observations after moving the cube | PASS | Test line 150, changed views and schedule with truth filtering at `integration.py:1179,1053` |
| Planning with truth forbidden | PASS | Test line 89, object mesh read at `integration.py:1821` |

A repeat passed all three checks in 10.19 s while another worker continued editing integration. Only a synthetic cube and room were used. See [test design](../design/truth_independence_test.md) for guard scope and execution checks.

STATUS: DONE
