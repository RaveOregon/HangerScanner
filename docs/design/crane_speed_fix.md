# Step 5a: crane head footprint credit, per-unit route stats

Commit 75ed5ca (master). Safety is unchanged: frozen sensed-only plan, 0.475 m margins, no head in unseen space, unsafe missions rejected. No margin or flag was loosened.

## What changed

1. `coverage_planner.py`: `plan_coverage_views(crane_head=...)`. A crane candidate is a rigid head. Its credit is the union of the four sensor footprints (sensor pose = head pose @ T). `covered_frac_of` and `targets_covered_of` use the same rule. `integration.planner_crane_head(cfg)` reads the transforms the capture uses. Config switch `coverage_planner.credit_full_head` (default true; false = old one-footprint credit). The stash "step5 crane head footprint (wip)" applied with two conflicts, resolved by hand. It is still in the stash list.
2. `integration.unit_route_stats`: the `plan` event in `run_log.json` has `units`: per unit `n_views`, `routed_length_m`, `n_turns` (heading change over 20 deg), `time_s` (modelled busy time).
3. Step 3 (sweep lines) not done. See "Why not step 3".
4. `registration_cloudsink_report.patch` applied cleanly (`git apply --check` passed). `_CloudSink.report()` now has a `registration` block.

## Splay check (12 deg)

At 1.0 m, looking straight down, the four footprints overlap heavily. Union area is 1.43x one sensor (0.349 vs 0.244 m2), not 4x. There is no hole in the central +-0.2 x +-0.15 m. At 1.25 m the union is 1.75x with some holes (about 190 grid cells of 4 cm2 inside the bounding box). At 1.5 m the union is 0.94x one sensor, because the tilted sensors run past the 1.6 m range. So the splay leaves no gap near 1.0 m, but it also bounds the gain from full-head credit to about 1.4-1.7x of footprint area, never 2-3x. Test: `test_crane_head_splay_footprint_gain_and_central_gap`.

## Before / after (run_small.py, medium_h.json, stop_and_go, seed 11, --max-rays 3000)

old = `credit_full_head=false`, new = default. "Crane poses" = planned crane views (one stop each). Crane time is the modelled busy time of the slowest crane unit. Raw data: `prototype/outputs/crane_speed/table.json` (not committed). Script: `prototype/experiments/crane_speed_measure.py`. Shapes marked x3 are the STL scaled 3x so the crane has work.

| shape | poses old/new | routed m old/new | crane time s old/new | c3 old/new | c100 old/new | unplanned contacts old/new | exit old/new |
|---|---|---|---|---|---|---|---|
| cube | 0/0 | 0/0 | 0/0 | 0.102/0.102 | 0.938/0.938 | 0/0 | 0/0 |
| table | 1/2 | 0/0.92 | 20.0/25.9 | 0.032/0.057 | 0.804/0.972 | 0/0 | 3/3 |
| L-shape | 0/0 | 0/0 | 0/0 | 0.062/0.062 | 0.876/0.876 | 0/0 | 3/3 |
| pole | 0/2 | 0/6.72 | 0/40.2 | 0.059/0.092 | 1.000/1.000 | 0/0 | 0/0 |
| cave | 0/1 | 0/0 | 0/19.5 | 0.041/0.064 | 0.965/1.000 | 0/0 | 0/0 |
| table x3 | 15/17 | 22.8/18.3 | 120.5/121.6 | 0.137/0.140 | 0.813/0.815 | 2/1 | 3/3 |
| L-shape x3 | 27/24 | 39.5/24.8 | 213.9/169.5 | 0.152/0.139 | 0.740/0.739 | 1/1 | 3/3 |
| cave x3 | 46/50 | 69.0/86.7 | 385.1/432.6 | 0.137/0.141 | 0.605/0.609 | 2/1 | 11/11 |

Reading it:
- Small shapes need 0-2 crane poses, so they cannot show a pose reduction. Pole, cave and table now use the crane because the head credit lets the planner pick crane views for cells it would only cover from the ground.
- On the three x3 shapes the pose count is 88 old, 91 new (no reduction). Crane time is 719 s old, 724 s new. L-shape x3 is better (27 to 24 poses, 214 to 170 s). Cave x3 is worse (46 to 50 poses). The greedy picks differ; the route changes more than the pose count.
- Exit 3 (mission failed) and exit 11 are the same old and new. They come from the medium_h unit-separation and truth checks on these shapes, not from this change. Unplanned contacts do not rise (2/1/1 vs 1/1/2).
- Coverage c3/c100 does not drop on any shape.

## 787 projection (estimate, not a run)

No local b787 run was made. The pooled pose ratio on the x3 shapes is about 1.0x, the best single shape 1.13x (L-shape, poses) and 1.26x (L-shape, time). The splay overlap caps the footprint gain near 1.4-1.7x. Applying 1.0-1.4x to the P5 moving-mode crane estimate of 170 min gives about 120-170 min. The 48 min target is not reached by this change. The 4 captures per pose (13,379 over 3,374) are the four sensors of one head, so the planner was not simply crediting too little per pose: it was crediting one footprint, but the four footprints mostly overlap.

## Why not step 3

Sweep lines change how crane views are generated and routed, in the safety-gated planner. They need a real-scale scene to tune (swath width at 1.0-1.25 m is about 0.6-0.9 m, turn count, wing and tail clearance). Small shapes do not exercise that, and no b787 run is allowed now. Recommended next lever, in order: (a) sweep lines or boustrophedon ordering to cut the 2.21 detour factor, (b) crane stand-off near 1.25 m where the head union is largest, (c) lower crane settle in stop-and-go.

## Tests (one file at a time, repo .venv)

| file | result |
|---|---|
| test_coverage_planner.py | 29 passed |
| test_integration.py | 81 passed (new: `test_unit_route_stats_counts_views_length_turns_and_time`) |
| test_truth_independence.py | 3 passed |
| test_boundaries.py | 331 passed |

Not checked: a full b787 run, test files other than these four, and the viewer. Free memory was 2.4-5.5 GB at runs; one run at a time, but about 25 other Python processes of other chats were alive.
