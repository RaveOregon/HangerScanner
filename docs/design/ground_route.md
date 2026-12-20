# Ground route: contiguous zones per bot, strip order, balanced on the slowest bot

Commit **ac6cba8** on master, not pushed. The flag is `ground.route_zones: {"enabled": true, "strip_m": 1.0}` in `medium_h.json`. It is off by default; the server chat owns that file.

## What changed (planner side only, `integration._balance`)

- **Before:** ground views were cut into slabs along x and balanced by moving boundary views between neighbouring slabs (`planner.balance_units`). Each slab was flown nearest-neighbour. A slab spans the full y width, so on a cross-shaped object (fuselage along x, wings along y) one bot gets a whole wing span.
- **After (`zone_balance`):** the views are cut recursively along their longer xy axis. Each cut sits where the two sides' estimated time per bot is closest, so the zones are balanced on the slowest bot, not on the sum. Each zone is flown in 1 m strips (boustrophedon along the zone's long axis), or nearest-neighbour when that is shorter.
- **Guard:** `_balance` computes both splits on the same straight-line time model and keeps the one with the smaller slowest bot.
- **Unchanged:** routing, gates, separation, the truth evaluation and every margin. The views themselves do not change; only which bot flies them, and in what order.
- **Shortcut:** the estimate uses straight-line travel, so the router's detours are not known when choosing. On cave x3 the zones won on the estimate but lost after routing (+3%).

## Results

Current `medium_h.json` (gain per second on, rate stop off, unseen_space_legs on), plus `route_zones` for "after". stop_and_go, seed 11, --max-rays 3000, one process at a time. Makespan is the mission path time; slowest ground is the slowest ground bot's modelled time.

| shape | makespan before s | makespan after s | slowest ground before s | slowest ground after s | change | c3 before / after | c100 before / after | qualifying after |
|---|---|---|---|---|---|---|---|---|
| cube | 64.1 | 45.6 | 64.1 | 45.6 | -29% | 0.102 / 0.111 | 0.938 / 0.938 | yes, 0 truth, 0 unplanned |
| table | 50.5 | 31.1 | 50.5 | 31.1 | -38% | 0.057 / 0.066 | 0.916 / 0.936 | yes |
| L-shape | 88.0 | 54.6 | 88.0 | 54.6 | -38% | 0.048 / 0.048 | 0.781 / 0.770 | yes |
| wing slab | 136.1 | 136.1 (crane sets it) | 95.6 | 64.0 | -33% | 0.130 / 0.129 | 0.742 / 0.739 | yes |
| L-shape x3 | 161.9 | 90.2 | 161.9 | 79.2 | -51% | 0.109 / 0.105 | 0.701 / 0.701 | yes |
| cave x3 | 181.5 | 187.8 | 181.5 | 187.8 | +3% | 0.085 / 0.079 | 0.528 / 0.531 | yes |

All after-runs exit 0 and qualify, with 0 truth eyes or legs too close and 0 unplanned contacts. The unit test `test_zone_balance_beats_x_slabs_on_a_cross_shaped_layout` builds a fuselage plus wings from 110 views: slowest bot 68.6 s with zones against 80.0 s with x slabs (-14%).

Tests, one file at a time: test_integration 86 passed, test_truth_independence 3, test_coverage_planner 30, test_flat_plate_detection 6, test_collision_log 17. test_boundaries: 377 passed and 3 failed, on other chats' untracked scripts (the same 3 as for d530ca3).

## 787 estimate (not a run)

The saved 787 run's slowest ground bot took 4,196 s (70 min), and the moving-mode forecast is 58-70 min. Small shapes cut the slowest ground bot by 29-51% on 5 of 6 shapes, with +3% on one. The cross-shaped test cut it by 14%. Applying -15% to -40% gives about **35-60 min** for the slowest ground bot. That range is a ratio estimate, not a run. The 787 has much more routing detour around gear and engines than the small shapes, so the low end is optimistic.

The total also depends on the crane. Since d530ca3 the crane works only at x > -9.5 m, and ground bots take more of the far end.

## Status for tonight

Committed and passing (ac6cba8). It goes into the second 787 run only if the first qualifies and there is time; turn on `ground.route_zones.enabled`. Not done: a route-aware cost (router detours) in the choice, which is the fix for the cave x3 case.
