# Server b787 run 9 (2026-12-20)

**Not run: no qualifying change** (see `docs/design/run9_coverage_fix.md` and `docs/design/run9_probe_nn.md`; the ea9b04d probe change failed the 787 plan-only check and was reverted in 5566393, and the nearest-neighbour probe lever made wing_x3 worse, 21a840f). Master code is still run 8's code. **Run 8 (job 1a8493a12d304b4f98e5906ed45f7649) is final.** No 787 job was started. The server (the live demo link in the README) and the run 8 job are left up; at 06:59 EST `/jobs/1a8493a1...` still returned status `done`.

## Run 8 (final), from `prototype/outputs/server_b787_run8/`

Image e9595ee (61d3b93 + docs). Config medium_h: P5 continuous, register on, unseen_space_legs on, gain/s on, rate stop off, second_search.step_m 0.1, crane_tls off, route_zones off, legs_follow_sweep off.

| Item | Run 8 |
|---|---|
| Exit / acceptance | 0 / QUALIFYING, no reasons |
| Contacts | 10 planned (ground wheels on floor); 0 unplanned, 0 object, 0 hangar, 0 unit-unit |
| Truth check | 0 of 17,562 legs, 0 of 17,558 eyes |
| Separation | ok |
| Views | in 3,105; unroutable 250; routed and captured 2,853 (crane 672, ground 2,181) |
| crane_rejects.by_detour_rule_voxel | exit_B_blocked / unseen_space / UNKNOWN 249; OCCUPIED 1 |
| Probe time | 1,781.8 s (mission) |
| Planning wall | route1 115.6 s + probe 8.8 s + route2 96.7 s |
| c3 / c100 | 16.55 % / 20.56 % |
| RMS | sample-to-cloud 19.1 mm, point-to-mesh 0.68 mm |
| Mission time | 4,960 s (82.7 min) |
| Wall time | 7,785 s |
| Peak RAM | 5,722 MB (score peak_working_set_mb) |
| cloud.ply | 949,010,000 B, 67,786,418 points |

## Overlap error (crane vs ground), run 8

Computed from run 8's `cloud.ply` on the VM, using the per-point `sensor_id` (run_log `sensor_ids`: 1-4 = crane0.s0-s3, 5-10 = ground units). Points per id: crane 66,917,426; ground 868,992 (the 1 mm stitcher keeps one point per voxel, so ground points on surfaces the crane also saw are mostly gone; 0 points carry id 5).

Method: for every ground point, take the crane points within 10 mm (k = 12, at least 6), fit a local plane (SVD), and take the point-to-plane distance. Crane points are pre-selected to the 2 cm voxels around ground points, so the tree stays small.

| Statistic | Value |
|---|---|
| Overlap points (ground points with a crane plane) | 58,825 (6.8 % of ground points) |
| Mean | 1.62 mm |
| **Median** | **1.52 mm** |
| RMS | 1.84 mm |
| p95 | 3.00 mm |
| Max | 6.03 mm |

Cross-check in the other direction (200,000 random crane points to ground planes, same radius and k): only 711 overlap points, median 2.39 mm, RMS 2.17 mm, p95 3.05 mm. That sample is small because the ground cloud is sparse.

Command (on the VM, read-only mount, memory capped, 64 s, well under the 8 GB box):

```
docker run --rm -v /tmp/overlap2.py:/tmp/overlap2.py:ro -v /mnt/stateful_partition/jobs:/jobs:ro --memory=5g --entrypoint python3 <hangar image> /tmp/overlap2.py
```

Script: `prototype/experiments/overlap_error_run8.py` (the same file as `/tmp/overlap2.py`). It is not the repo scorer (`score_run.py` has no overlap metric), so treat the number as this method's, not a GMR-defined value.

## Side-by-side

Run 9 did not run, so there is nothing to compare. Run 8 stands.
