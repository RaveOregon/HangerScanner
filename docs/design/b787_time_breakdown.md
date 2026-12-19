# 787 layout H: where the time goes, and a moving-mode forecast

Source run: `prototype/outputs/step5_b787_medium_h/` (`run_log.json`, `score.json`; `cloud.ply` was not opened). Repo commit of the run per the requester: e04f176. Mode `stop_and_go`, seed 11, poses `P1_tls_targets` (ground) + `P2_tracker_stop_and_go` (crane).

Labels: **[M]** measured (read from the run files), **[C]** computed here from run numbers, **[E]** estimated (assumption or judgement, not simulated).

## 1. Where the ~26 h goes

Run totals [M]: `path_time_s` 93,972; `serial_overhead_s` 300; second-search sweep 535.56 s; replan wall 7.52 s; `total_time_s` 94,815 (= 26.3 h). Coverage 3 mm 60.6%, 100 mm 75.2%. 8,721 views planned, 8,235 kept (480 dropped by head clearance, 5 unroutable, 1 truth collision).

There is one crane (`crane0`, 4 sensors on one head) and five ground bots. The crane sets the makespan.

| Unit | Views [M/C] | Unit time, s [M] | Hours |
|---|---|---|---|
| crane0 | 3,374 [M] | 93,972 | 26.1 |
| ground3 | (4,861 ground views over 5 bots; per-bot split not logged) | 4,196 | 1.17 |
| ground0 | | 4,177 | 1.16 |
| ground1 | | 4,008 | 1.11 |
| ground2 | | 3,983 | 1.11 |
| ground4 | (2 sensors) | 3,977 | 1.10 |

The ground fleet finishes in about 4.5% of the crane's time and then idles. Balancing moved views to the ground bots (crane 101,303 s before, 93,972 s after, [M]); the ground bots went from about 2,000 s to about 4,000 s.

Crane time split [C]:

| Part | Formula | Seconds | Share |
|---|---|---|---|
| Tracker stop (P2) | 3,374 x 20 s | 67,480 | 71.8% |
| Settle | 3,374 x 5 s | 16,870 | 18.0% |
| Travel | 93,972 - 84,350 | 9,622 | 10.2% |
| Capture (exposure 10 ms) | not charged | ~0 | 0% |
| Scheduler waits | all `delay_s` = 0, 0 backtracks [M] | 0 | 0% |

`dwell_s` = 25 [M] = 5 settle + 20 tracker stop. The separation scheduler added nothing: `makespan_before_s` = `makespan_after_s` [M]; the closest crane-ground gap was 0.9986 m, no violations.

Ground bots [C]: 4,861 views x 0.6 s settle = 2,917 s dwell in total. Their total time is 20,342 s (sum of the five), so travel is about 17,425 s, about 3,485 s per bot. Ground time is mostly travel, not dwell.

Travel length [C]: routed length for all units is 13,388 m (straight 6,055 m, so routing detours multiply the length by 2.21) [M]. Speed is 0.5 m/s for both crane and ground [M, config]. Ground travel is about 17,425 s x 0.5 = 8,712 m, so the crane's share is about 13,388 - 8,712 = 4,676 m. Directly from time: 9,622 s x 0.5 = 4,811 m. The two agree within 3%, so travel time is about length / speed and accel ramps add little [C]. Crane path length is therefore about 4,700-4,800 m [C].

## 2. Forecast in moving mode (P5, continuous capture, crane 0.5 m/s)

Inputs: the actual 3,374 crane views and the crane path length above. Method: keep the same view list and the same routed path, remove every stop.

```
T_crane_moving = L_crane / v            (no 25 s dwell, no tracker stop)
               = 4,676..4,811 m / 0.5 m/s = 9,352..9,622 s
T_total        = T_crane_moving + serial 300 s + second search 543 s
               = 10,195..10,465 s  = 170..174 min  (2.8..2.9 h)
```

| Case | Time | Label |
|---|---|---|
| Crane, moving, same view list | 9,352-9,622 s (156-160 min) | C |
| Ground bots (still limited by travel) | about 3,500-4,200 s (58-70 min) | C |
| Serial overhead (search plan 300 s + second search 543 s) | 843 s | M |
| **Mission, moving** | **about 170-174 min** | C |
| Stop-and-go as run | 94,815 s (1,580 min) | M |

So P5 + continuous saves about 91% of the time (84,350 s of dwell) but still lands at **3.6x the 48 min target**. The old estimate for H was 37-47 min, which is about 4x too optimistic for this view list.

What is not in this forecast [E]: continuous keep-rule (accel <= 0.02 m/s2, sway <= 0.5 mm) may drop frames at turns, so extra passes could be needed; turns cost 25 s each in the old model and the actual number of direction changes in the view-to-view path was not logged; ground bots in continuous mode were not recomputed. Coverage of a continuous run was not simulated and was not assumed equal to 60.6%.

## 3. Why 8,235 views is so many, and the levers

Footprint [C]: sensor FOV 49.8 x 37.2 deg. At 1.0 m stand-off (7,565 of 8,721 views [M]) the footprint is 2 x 1.0 x tan(24.9) = 0.93 m by 2 x 1.0 x tan(18.6) = 0.67 m = 0.63 m2. Range 0.63-1.574 m [M]. With 30% overlap a step is about 0.55 m.

Area the planner wants [C]: 13,076 cells x 0.25 m x 0.25 m = 817 m2 (a cell-count proxy; the reconciled time model uses 2,128 m2 of true 787 surface, so the planner's target area is smaller and the gap is not explained here). Area per planned view = 817 / 8,721 = 0.094 m2. The time model assumed a usable view of 0.40-1.25 m2 (base 0.70) with `(1 - ov)^2` new area, about 0.34 m2 per stop at base [from `time_model/reconciled/README.md`]. The run gets about 3.6x less new area per view than the model's base.

Why [E, partly checked in the log]:
1. The planner places views at the closest stand-off, 1.0 m (87% of views), so each footprint is small. Range allows 1.574 m, which is 2.5x the footprint area.
2. Head, cable and chassis rules reject many candidates (crane cable rejected 21,043 candidates; ground cylinder 74,271; [M]) and 1,156 views were pushed to a farther stand-off [M]. Incidence limit 60 deg and occlusion-aware normals shrink usable area.
3. One crane pose carries 4 sensors (13,379 crane captures / 3,374 poses = 3.97 [C]), but the planner appears to credit one footprint per pose. This is inferred from the counts; the planner code was not read. If true, 3 of 4 sensors mostly re-image the same cells.
4. Views are visited one by one with routing (detour factor 2.21 [M]), not as sweep lines. The time model's moving case assumed sweeps (`area / (swath x speed)`).
5. Even with this many views, coverage is only 60.6% at 3 mm (down-facing 31.7%, up-facing 80.2% [M]). The planner's own estimate was 83.9% after gates [M]. More views did not buy coverage.

Target for <= 48 min [C]: 2,880 s total. Minus 843 s serial = 2,037 s for the crane. At 0.5 m/s the crane path must be <= about 1,020 m, a 4.6x cut from 4,676-4,811 m. The ground bots also need to fall from about 3,500-4,200 s to under 2,037 s, an about 2x cut.

Three biggest levers (all [E]; none was simulated):

| # | Lever | Time saved (moving mode) | Likely coverage cost |
|---|---|---|---|
| 1 | Replace view-to-view routing with sweep lines along the fuselage, using the whole 4-sensor swath (swath about 2 m with 0.8 credit per extra sensor, about 335 m2 of crane area from the crane's 41% share of views). Crane path goes to about 600-1,000 m. | 7,400-8,000 s of 9,400 s; this alone reaches the crane target | Medium risk. Sweeps struggle with curved, overhung or cabled areas (down-facing is already 31.7%). Needs a re-plan, so expect a different coverage, not the same 60.6%. |
| 2 | Plan with the full 4-sensor head footprint (credit all sensors per pose, not one). Cuts crane poses by about 2-3x. | About 5,500-6,500 s of crane travel | Low if the 12-degree splay has no gaps. Overlap between sensors must be checked. |
| 3 | Fewer, larger views: stand-off 1.25-1.5 m instead of 1.0 m (area x1.6-2.3) and overlap 0.3 to 0.2. Applies to ground bots too. | About 40-50% of both crane and ground travel, about 4,000 s crane and about 1,700 s per bot | Highest risk. Pixel size grows (166 x 120 px over 1.4 m is about 8 mm at 1.5 m), so 3 mm coverage will fall. Not recoverable by placement. |

Levers 1 and 2 stack with each other only partly (both cut the same crane poses). Lever 3 is the one that costs coverage. A second crane would halve crane time but is a layout change, not a planner change, and is not priced here.

## Open items
- Per-unit ground view counts and per-unit routed lengths are not in `run_log.json`; the ground split above is derived from totals. Log them before the next run.
- Number of crane turns is not logged.
- `rms_point_to_mesh_mm` in this run is 2,659 mm (vs sample-to-cloud 15.7 mm). It was not investigated here.
