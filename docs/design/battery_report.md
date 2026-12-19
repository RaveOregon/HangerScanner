# Battery report (Rule 3, task C1)

## What it does
After each `run_small.py` run, `prototype/battery_report.py` reads the planned path. It takes each unit's busy time (last pose time per sensor id). It runs `prototype/battery.py` with the `battery` block of the config. It writes `battery_report.json` next to `cloud.ply`.

Per unit it gives: energy used (Wh), state of charge at the end, lowest state of charge, `over_budget` (the unit passed its 20% reserve, so it needs a swap or recharge), the service events, and the time that adds. The file also has the makespan before and after, and the count of units over budget.

The hook sits in `_write_collision_log` in `prototype/run_small.py`, next to the `playback_export` hook. It is wrapped in try/except, so a failure prints to stderr and never fails the run. `integration.py` is not touched. The mission clock in `total_time_s` is not changed either; the in-loop wiring is still the patch `prototype/experiments/results/battery_integration.patch`.

Limits: all power numbers are [E] estimates. Busy time is split drive/capture by `capture_fraction` (0.4), not by real dwell. Crane head is mains, so it never depletes.

BOM: `docs/submission/bom_h_draft.md` has three unpriced `[E]` battery rows (AMR pack, spare pack, crane mains). `bom_h_draft.pdf` was rebuilt with `build_bom_pdf.py`.

## One small cube result
`python -m prototype.run_small --object small_cube_x1 --mode stop_and_go --seed 11 --max-views 20 --output-dir prototype\outputs\c1_battery` (config small.json, 7.7 s run).

| Unit | Busy s | Energy Wh | End SoC | Over budget |
|---|---|---|---|---|
| ground0 | 4.45 | 0.24 | 0.9998 | no |
| ground1 | 0.60 | 0.03 | 1.0 | no |
| ground2 | 0.60 | 0.03 | 1.0 | no |
| ground3 | 0.60 | 0.03 | 1.0 | no |

0 units over budget, 0 s added. A cube run is seconds long, so no unit gets near its reserve.

## Tests
- `prototype/experiments/test_battery_report.py`: 2 passed. One synthetic track with 2 ground units plus a crane. The 6 h unit is flagged and adds time. The 10 min unit is not. The mains crane is not.
- `test_boundaries.py` with the new test: 310 passed, 1 failed, 1 skipped. The failure is `test_experiment_scripts_have_main_guard[prototype/experiments/edge_proxies.py]`, a file this task did not touch.