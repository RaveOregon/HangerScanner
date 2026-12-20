# Run 7 planning: where the time goes (2026-12-20 ~01:50 EST)

Job fba907a1db9843a6b0774d506f18bdcd, image a8e80e5 (e6fc7e6 probe_unseen_lift, f662920 route_aware_ordering), medium_h same config as 6b. Started 00:00:07 EST. At 01:50 it is still in planning: `out/` holds only `config_used.json`, no `_parts`, the web log is empty (run_small prints nothing until the run ends). One core at ~100 %, RSS 1.10 GB, 4 threads. Run 6b (b3907df, no route-aware ordering, no probe) was capturing after ~30 min.

## How it was sampled
py-spy 0.4 in a sidecar container sharing the job's PID namespace (`docker run --pid=container:hangar --cap-add SYS_PTRACE --user root <image>`; ptrace from inside `hangar` is denied). `--nonblocking`, so the job was not paused. One `dump` plus one 40 s `record` at 25 Hz (936 samples). Nothing restarted.

## Result
The probe (e6fc7e6) is NOT on the stack: 0 of 936 samples contain a probe frame. All time is crane routing inside `route_and_gate -> _routed_path`, mostly in the route-aware ordering fallback (f662920).

Stack (dump):
`plan -> route_and_gate (2092) -> _routed_path (1758) -> Router.leg (1694) -> Router.crane_leg (1598) -> Router._exit (1588) -> Router.seg_clear (1490) -> Router.blocked (1468)`

Inclusive share of 936 samples:

| Frame | % |
|---|---|
| `_routed_path` | 98.8 |
| `Router._exit` | 98.3 |
| `Router.seg_clear` | 98.2 |
| `Router.crane_leg` | 92.8 |
| `Router._space_bad` -> `grid_space_ok.space_ok` | 72.1 |
| `OccupancyGrid.index` (search_stage.py:56-57) | 34.1 |
| `Router.blocked` (KD-tree ball queries) | 15.7 |
| `_cannot_exit` (1751) | 5.9 |

Which `_routed_path` line the samples sit under:

| Line (a8e80e5) | What | % |
|---|---|---|
| 1758-1759 | (a) HOP: `router.leg(cur, rec)` and `router.leg(rec, v)` over the last 6 flown views x every router | 69.1 |
| 1744 | normal leg attempts (escalated unknown-top margins) | 12.5 |
| 1772 | (b) DROP: `router.leg(prev, v)` | 11.4 |
| 1751 | `_cannot_exit(routers, cur)` | 5.9 |

Leaf lines: `space_ok` 744/748 (head-offset broadcast and `np.isin` on the voxel states) 28.7 %, `OccupancyGrid.index` 21.5 %, `np.all` 12.3 %, `Router.blocked` 12.6 %.

## Why it is slow
Each failed crane leg costs one `_exit` per end. `_exit` tries straight up, then `retreat_m` (5 distances) x up to 9 directions, two `seg_clear` each: up to ~90 `seg_clear` calls. Every crane `seg_clear` runs `_space_bad`, which tests every 0.25 m sample's whole head-offset cloud against the occupancy grid (`space_ok`, up to 400k points per chunk). On the 787 most crane views fail (6b: 824 unroutable, only 100 crane views flown), so the stuck branch fires for most crane candidates. Each stuck view then pays `_cannot_exit` (one more `_exit` per router), up to 6 hops x 2 legs x routers, then a drop leg. That is about 15-20x the per-view routing cost of 6b, once per failing crane view.

## Pointers for the planner chat (not done here)
- Cap the hop loop (1756-1767) by a time or leg-count budget per unit, or skip it once a unit has N consecutive stuck views.
- Cache `_exit(P, z, hs)` per view position and router: the same `cur` and `rec` exits are recomputed in `_cannot_exit`, every hop and the drop.
- `space_ok`: test each leg's sample centres first and only expand head offsets where the centre voxel is FREE next to non-FREE voxels; or precompute a dilated "unsafe" voxel mask once per grid so a leg check is one index lookup per sample.

The probe cost cap now being added will not help this run's hot path, since the probe never showed up in the samples.
