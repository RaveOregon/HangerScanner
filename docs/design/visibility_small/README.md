# Visibility ceilings for the canonical Small layout

Status: **complete, 9 of 9 cases, 157 s** (cap was 15 min; not hit). Design analysis only. Ground-truth meshes are used offline to measure what each carrier could see. This is a visibility ceiling, not a timing, accuracy, density or full-scan claim.

Files (all under `C:\Users\steve\Documents\hangerscanner\docs\design\visibility_small\`):
- `C:\Users\steve\Documents\hangerscanner\docs\design\visibility_small\visibility_small.py`: script. It copies the synthetic shapes, pose generators, clearance rule and ray test from `C:\Users\steve\Documents\hangerscanner\docs\design\visibility\visibility_analysis.py` (that file runs `main()` and parses args at import, so it cannot be imported). It writes only in this folder.
- `C:\Users\steve\Documents\hangerscanner\docs\design\visibility_small\visibility_small.json`: all numbers (written after every stage of every case; `stage: done` on all 9).
- `C:\Users\steve\Documents\hangerscanner\docs\design\visibility_small\run.log`: console output.

Run: `.venv\Scripts\python.exe docs\design\visibility_small\visibility_small.py` (needs `data/official/b787_10.stl` and `Hangar_model.stl`).

## Layout modelled (canonical Small)
1 TLS/search, 2 crane fine sensors, 4 ground fine sensors on 4 low bots, 1 tracker candidate.

Cases: official `b787_10` (10,000 surface samples) and `tall_pole`, `hollow_side_cave`, `L_shape`, `table_overhang` at x2 and x4 (about 7.5k to 9.9k samples each after dropping floor-contact faces; 10,000 requested). Seed 7.

Visibility rule is the earlier one: in range, inside a conical FOV, incidence <= 60 deg, ray not blocked by object or hangar, pose >= 0.3 m from geometry, crane pose needs a clear column above.

| carrier | candidate poses | range / FOV |
|---|---|---|
| TLS/search | the earlier 20 fixed poses (8 ceiling, 8 mid-wall, 4 low-wall). Primary: 35 deg half-cone, 1-40 m (same as before). Sensitivity: `tls_360`, full sphere, same range | |
| crane fine | head grid over the footprint, 0.8/1.2/2.0 m over local top; nadir, four 50-deg-down obliques, inward oblique | 0.3-3 m, 30 deg half-cone |
| ground fine | ring around the footprint plus floor grid; heights 0.4, 1.0, 2.0 m; inward, up45, down45, up90 | 0.3-3 m, 30 deg half-cone |
| tracker | LOS only: same 20 fixed positions plus 8 floor tripods (1.5 m) on a ring | assumed 30 m, no sensor modelling |

Two views of the layout:
1. **Ceiling**: union over every candidate pose (unlimited moves). This is the visibility ceiling for a carrier class.
2. **One-shot greedy**: a single static configuration of the Small counts: 1 TLS pose, 1 crane head position with 2 sensors (best two directions at that position), 4 ground poses (one per bot), joint greedy by marginal gain. It is a lower bound on the best static set (greedy), and it shows what the counts see per station, not per mission.

## Results: ceilings, % of sampled surface (all faces)
`C+F` = crane + TLS (cone), `C+G` = crane + ground, `G0.4` = ground poses at 0.4 m only, `G all` = 0.4/1.0/2.0 m. Gain = pp over crane+fixed.

| case | C+F | C+G0.4 | C+G all | C+F+G0.4 | C+F+G all | gain G0.4 | gain G all | C+TLS360+G all |
|---|---|---|---|---|---|---|---|---|
| b787_10 | 59.0 | 53.2 | 67.6 | 73.2 | 81.3 | +14.3 | +22.3 | 87.9 |
| tall_pole x2 | 68.7 | 46.2 | 71.4 | 73.0 | 85.4 | +4.3 | +16.7 | 100 |
| tall_pole x4 | 59.6 | 24.8 | 38.0 | 62.0 | 68.3 | +2.4 | +8.7 | 100 |
| hollow_side_cave x2 | 66.7 | 100.0 | 100 | 100.0 | 100 | +33.3 | +33.3 | 100 |
| hollow_side_cave x4 | 53.5 | 44.3 | 100 | 54.6 | 100 | +1.2 | +46.5 | 100 |
| L_shape x2 | 89.3 | 93.3 | 93.3 | 93.3 | 93.3 | +4.0 | +4.0 | 93.4 |
| L_shape x4 | 86.9 | 81.4 | 97.0 | 90.3 | 99.4 | +3.4 | +12.5 | 99.4 |
| table_overhang x2 | 58.9 | 69.3 | 69.3 | 69.3 | 69.3 | +10.4 | +10.4 | 69.3 |
| table_overhang x4 | 58.6 | 98.8 | 98.8 | 98.8 | 98.8 | +40.3 | +40.3 | 98.9 |

Underside faces (normal z < -0.5), ceilings: crane+fixed sees 0% on every synthetic case and 14.4% on the 787. With ground: 787 43.1% (0.4 m) / 68.1% (all heights); hollow_side_cave x2 100%; L_shape 96.4% (x2), 100% (x4); table_overhang x2 24.0%, x4 98.5%; hollow_side_cave x4 0% at 0.4 m only, 100% with higher poses.

## Crane+fixed/search versus crane+ground
- **Crane+ground (no TLS) beats crane+fixed** on the 787 (67.6 vs 59.0), hollow_side_cave (x2 equal at 100 vs 66.7; x4 100 vs 53.5), L_shape (93.3 vs 89.3 and 97.0 vs 86.9), table_overhang (69.3 vs 58.9 and 98.8 vs 58.6) and tall_pole x2 (71.4 vs 68.7).
- **Crane+ground loses** on tall_pole x4 (38.0 vs 59.6): a 12 m pole is mostly out of reach of a 3 m sensor at 0.4-2 m, while a 40 m TLS cone sees it.
- **With 0.4 m ground poses only**, crane+ground is below crane+fixed on the 787 (53.2 vs 59.0), tall_pole x2/x4, hollow_side_cave x4 and L_shape x4. It wins where the target is an underside or low gap: hollow_side_cave x2, table_overhang x2/x4, L_shape x2.
- **Low poses matter only for gaps under objects.** table_overhang (0.3 m x scale gap): 0.4 m alone gives the full ground gain. Tall objects and cavities need 1-2 m ground poses: hollow_side_cave x4 gains 1.2 pp at 0.4 m and 46.5 pp with all heights; tall_pole x4 gains 2.4 versus 8.7 pp.
- The ground layer adds nothing to the top faces of the 787 (+0.7 pp) and little to the sides (+8.2 pp). Its gain on the 787 is 55.8 pp of underside (38.1 pp at 0.4 m).
- **Gate used earlier (>= 5 pp total over crane+fixed):** ground at all heights passes on 8 of 9 cases (L_shape x2 is +4.0). Ground at 0.4 m only passes on 4 of 9 (787, hollow_side_cave x2, table_overhang x2 and x4; L_shape x2/x4 at +4.0/+3.4 fail).
- **TLS field of view is a large sensitivity.** With a full-sphere TLS (360) the C+F+G ceilings rise by 1-32 pp on the pole and 787 cases (787 87.9; tall_pole 100). The earlier 35 deg cone understates a real RTC360-class scanner; a 360 model also ignores the nadir blind cone and 40 m accuracy. Read the TLS columns as bracketed between the cone and 360 numbers (TLS alone: 787 44.9 cone / 66.9 360).

## One-shot greedy (static Small set), % of all faces
| case | crane+TLS | crane+4 ground, all | crane+4 ground, 0.4 | Small full, all | Small full, ground 0.4 |
|---|---|---|---|---|---|
| b787_10 | 10.5 | 1.9 | 1.7 | 11.8 | 11.7 |
| tall_pole x2 | 35.2 | 46.7 | 35.2 | 66.9 | 53.7 |
| tall_pole x4 | 28.5 | 22.2 | 15.5 | 44.0 | 38.4 |
| hollow_side_cave x2 | 23.6 | 44.4 | 40.3 | 56.3 | 52.4 |
| hollow_side_cave x4 | 15.8 | 15.2 | 10.0 | 27.4 | 22.1 |
| L_shape x2 | 37.7 | 57.7 | 52.6 | 69.0 | 62.7 |
| L_shape x4 | 24.0 | 24.7 | 22.8 | 38.1 | 36.2 |
| table_overhang x2 | 43.5 | 52.4 | 51.4 | 55.7 | 55.1 |
| table_overhang x4 | 17.7 | 21.8 | 21.8 | 26.9 | 26.8 |

One shot of 7 sensors sees 12-69% (787 12%). The gap to the ceiling is the number of stations a mission needs; this analysis does not estimate that count or time. The greedy per-class quota picks the crane head position with the best two directions, so the crane's two sensors are assumed to share one rigid head. Ground bots in the 787 one-shot see about 2% because the aircraft is large and bots sit near one spot.

## Tracker candidate
Line-of-sight from 28 candidate stations to crane head positions and to 0.4 m ground-bot positions (assumed 30 m range, point target, no occlusion by the hook or bots):
- Union over all stations: 100% of crane head positions on every case. For 0.4 m ground positions: 100% on 5 of 9 cases (tall_pole x2, hollow_side_cave x2/x4, table_overhang x2/x4); 98.1% on the 787, 91.2% on tall_pole x4, 85.3% on L_shape x2 and 69.7% on L_shape x4.
- Best **single** station: 787 crane head 27.6%, ground 0.4 m 22.7%. Synthetic cases: crane head 69-100%, ground 0.4 m 47-93% (L_shape x4 ground 47.5%). A single tracker position does not cover the 787; it needs several stations or a re-position.
- The 5 poses chosen in the one-shot "Small full, ground 0.4" were in LOS of some station on every synthetic case; on the 787, 2 of the 5 chosen poses had LOS (the TLS pose is not a tracked target).
- A tracker supplies pose, not surface, so it adds 0 pp of visibility. This section only checks that its LOS is geometrically possible.

## Method differences from `visibility_analysis.py`
- Hits are stored per pose (the old script merged per group), enabling count-limited selection and the 0.4 m / higher height split. Ceiling numbers match the earlier run where cases overlap (for example table_overhang x2 crane+fixed 58.9 vs 58.6, +ground 69.3 vs 68.9; tall_pole x4 59.6 vs 60.6, 68.3 vs 68.9). Differences come from different random sample draws.
- Aircraft samples are 10,000 (earlier 50,000). The 787 ceiling is therefore sampled more coarsely.
- Ground "all heights" includes the earlier ring and grid poses; ground height groups 1.0 and 2.0 are merged as "1.0+2.0".

## Limitations
- Idealized sensors, perfect poses, no registration, no noise, no motion or timing. TLS at 40 m is detection-grade, not 3 mm.
- One static greedy set is not an optimal plan. The ceilings are unions over many poses and assume every pose is reachable and safe (the underside-entry protocol is unproven).
- Boxes are crude proxies (L_shape and table are not realistic). The 787 STL is approximate.
- The crane's 2 sensors are modelled as one head with two directions. Ground bots are modelled as one pose each, no mast beyond the stated heights, and the low-bot ground clearance rule is the 0.3 m 6-ray check.
- Tracker range (30 m) is an assumption. Moving obstacles (bots, cable) are not modelled for LOS.
- Ground truth was used offline to compute these numbers only; none of it is autonomy logic.
