# Crane reach test: lower runway, second crane, crane TLS

Status at 10:00 EST: plan-only numbers for the base and the second crane are in. Runway runs and the full 787 run 9c are still running on VM `hangar-reach`. GO/NO-GO is at the end and is updated when run 9c ends.

## 1. Cause (measured from the code and the hangar STL)

- The crane cable is modelled as a vertical column from the eye up to the roof: `Simulator.map_cable_clear` (`prototype/integration.py` about line 190; the cable reaches `bounds_max z` 31.51 m minus 1 m anchor, lowered by the local arched roof). The truth audit uses the same rule: `collision_log.unit_parts` draws the cable to `ceiling_z` (`prototype/collision_log.py` line 122-132, anchor skip line 380).
- There is no runway or trolley height in the model. The config only says `crane.head = "rigid_trolley_mount"` (`prototype/config/medium_h.json` line 334).
- `CraneReach` (`prototype/integration.py` line 1235) samples `map_cable_clear` on a 0.5 m grid at z = 2 m, dilates the blocked cells by one cell, and keeps the 4-connected region holding the object centre.
- `Hangar_model.stl` has two roof beams across the hangar: bottom z = 21.49 m, top 22.69 m, at x = -13.4 to -12.6 and -11.4 to -10.6 (ray casts up from z = 2 m; full width y -30..30). Above them the roof is at 27-31 m.
- So every cable column at x -13.4..-10.6 hits a beam. With the one-cell dilation the blocked band cuts the hangar in two. The seed is in the forward part, so the reach box ends at x = -9.5 (`box_xy` [-9.5, 37.5] in run 8).
- Answer: the cause is the cable going through the beams to the roof. It is not a rail position or the seed. Aft of the beams (x < -13.4) the roof is clear, but that region is a second component the crane cannot get to.

## 2. Fixes modelled (config only, default-off flag)

Flag `crane.runway_z_m` (default absent = old behaviour). Commits 499db79 and f2f1d04.

- `map_cable_clear`: with the flag set, the cable ends at `runway_z_m` (the hoist hook under the trolley). Only hangar-map structure below it blocks a cable, and an eye must be below it. Map data only.
- `collision_log.audit_trajectory` / `run_small.py`: the truth audit draws the cable to `runway_z_m` and checks ALL of it against the hangar mesh (no anchor skip), so the audit is stricter, not looser.
- `_reach_sweep_poses`: the search sweep flies under `runway_z_m - head up_m` (first try without this dropped all 3,705 sweep poses, see section 4).

Configs (new files, `medium_h.json` and `medium_h_eased.json` not touched):

| File | Change |
|---|---|
| `prototype/config/medium_h_reach.json` | `crane.runway_z_m` = 20.8 (lower runway only) |
| `prototype/config/medium_h_crane2.json` | `crane.heads` = 2, `layout.crane_fine` = 8 (second crane + head only) |
| `prototype/config/medium_h_reach2.json` | both |
| `prototype/config/medium_h_reach2_eased.json` | both, on top of `medium_h_eased.json` (898d8cb: margins 0.05 m, crane may cross unseen space). This is run 9c. |

Runway height: rail bottom flange about 21.4 m, hung just under the 21.49 m beams; a low-headroom hoist puts the hook about 0.6 m under the rail, so the hook limit is 20.8 m [E]. The sweep then flies at most 19.7 m; the 787 top is 17.02 m, so a sweep leg over the fin needs 19.02 m and fits.

Limit: the second crane is modelled with the code's existing `crane.heads = 2` (two crane carriers sharing one reach region and one pose scenario). Both cranes can go anywhere in the region; there is no bridge-vs-bridge rule (two bridges on one runway cannot pass each other). shortcut: no bridge ordering constraint, upgrade by splitting the reach region per crane at an x line.

## 3. BOM lines (all [E] unless a source is given; not added to `bom_h_draft.md` totals)

| Line | Qty | Product class | Low USD | High USD | Source |
|---|---|---|---|---|---|
| Underhung runway + bridge, light duty (head < 150 kg) | 1 | Underhung (under-running) bridge crane, 1-3 t class, hung from roof trusses below the 21.49 m beams; long hangar span needs an enclosed-track multi-runway system (Demag KBK / Gorbel class) | 120,000 | 350,000 | [E]. Catalogue range for short-span 1-3 t underhung cranes is $2,000-10,000 per crane, before span, runway length and install ([eotcranekit underhung price guide](https://www.eotcranekit.com/underhung-bridge-crane/1-10-ton-underhung-crane-price.html)); the 70+ m span and 80 m runway are the cost, not the hoist |
| Second bridge on the same runway, with low-headroom hoist and festoon | 1 | Underhung bridge + electric hoist | 15,000 | 60,000 | [E], same source for the 1-3 t class |
| Second crane head frame + hoist interface | 1 | as the existing head lines (frame 3,000-9,000; rigging 1,500-5,000) | 4,500 | 14,000 | copy of `bom_h_draft.md` lines 57-58 |
| Second crane head safety lidar | 1 | Hesai XT32 | 3,500 | 6,250 | `bom_h_draft.md` line 21 |
| Second crane fine sensors | 4 | Photoneo MotionCam-3D Color M+ | 70,266 | 77,700 | `bom_h_draft.md` line 24 ([graftek](https://graftek.com/product/motioncam-3d-color-m-plus/)) |
| Second head pose: Leica AT960 + T-Mac | 1 + 1 | laser tracker + 6DoF target | 36,900 | 114,900 | `bom_h_draft.md` lines 22-23 |
| **Second crane system total** | | | **130,666** | **272,850** | |
| **Lower runway (if the existing crane is moved onto it)** | | | **120,000** | **350,000** | |

Pose source for the second head: a second AT960 + T-Mac. One tracker cannot follow two heads, and the model gives both heads the same pose scenario as crane0. TLS-target resection would cost less but is a different pose model and was not simulated for crane1.

Sensor count: today 13 (TLS, safety lidar, tracker, 10 fine), or 14 if the T-Mac counts. The second crane adds 4 M+, 1 safety lidar and 1 tracker: 19, or **21 if both T-Macs count (over the limit of 20)**. Dropping the second safety lidar gives 18 / 20. The config `layout.total_sensors` is set to 17 (13 + 4 M+ only); it is a label, no code reads it for the limit.

## 4. Plan-only 787 results (VM hangar-reach, seed 11, continuous, measured)

| Config | Commit | Crane views flown | Unroutable | Crane busy s | Longest unit s | Sweep s | Truth check | Note |
|---|---|---|---|---|---|---|---|---|
| medium_h (base) | 499db79 | 672 | 250 | 2,258 | 2,258 (crane0) | 620 | clean | matches run 8 plan |
| medium_h_crane2 | 499db79 | 381 (crane0 + crane1) | 543 | 286 + 571 | 1,768 (ground3) | 295 | clean | probe 1,781 s |
| medium_h_reach (v1) | 499db79 | 203 | 714 | 516 | 516 | 0 | 2 legs, 3 eyes FAIL | INVALID: sweep at 21.0 m above hook limit 20.8, all 3,705 sweep poses dropped, so no map of the object |
| medium_h_reach2 (v1) | 499db79 | 199 | 718 | 423 + 106 | 423 | 0 | clean | INVALID, same cause |
| medium_h_reach (v2, lower runway only) | d3d1966 | 408 | 1,353 (1,325 unseen-space UNKNOWN) | 1,153 | 2,533 (ground0) | 1,020 (sweep at 19.7 m, 6 lines, 3,810 poses cast) | clean | reach box now the whole hangar [-37.5, 37.5]; ground views 3,835 (base 2,181); probe 307 s; planning wall 2,477 s |

Reading (measured, plan only, no coverage numbers): the lower runway opens the aft bay (reach box x -37.5..37.5, 3 views outside), but the crane flies FEWER views (408 vs 672) because 1,325 views stay unroutable through unseen space, and the lower sweep costs 400 s more. The plan gets longer (2,533 s vs 2,258 s), with the ground units now the longest. The second crane alone cuts the longest unit from 2,258 s to 1,768 s (-22%, not -50%): ground3 becomes the limit, and the crane flies 381 views. Coverage needs the full run.

"Longest unit s" is the modelled path time only; the mission adds serial search time and the sweep.

## 5. Full 787 runs (started 14:13 UTC on hangar-reach, image hangar-plan:d3d1966, run_small.py web-job args: --stl b787_10.stl --seed 11 --mode continuous)

### 9c-strict: medium_h_reach2.json (lower runway + second crane, normal margins). Measured.

Outputs except cloud.ply: `prototype/outputs/server_b787_run9c_strict/` (local; outputs/ is git-ignored). cloud.ply on the VM: 458,654,442 bytes, 32,761,021 points. Wall time 6,363 s.

| | Run 8 (submit) | 9c-strict |
|---|---|---|
| Qualify | QUALIFYING | QUALIFYING (exit 0) |
| Contacts | 0 unplanned | 0 unplanned: 0 object, 0 hangar, 0 unit-unit (10 planned: wheels on floor) |
| Truth check | clean | safe, 0 eyes under 0.3 m, min head clearance 0.446 m |
| c3 / c100 overall | 16.55 / 20.56 | **7.46 / 9.46** |
| c3 / c100 up-facing | | 10.36 / 12.24 |
| c3 / c100 down-facing | | 1.21 / 2.64 |
| c3 / c100 aft (x < -9.5, 51,688 of 200,000 samples) | 0.23 / 0.39 | **21.55 / 25.81** |
| c3 / c100 forward (x >= -9.5) | 22.36 / 27.55 | **2.32 / 3.56** |
| Crane views flown | 672 | 274 (probe: 76 walks, all blocked) |
| Unit busy s | crane0 2,258 | crane0 596, crane1 43, ground0-4 2,199-2,533 |
| Mission time | 83.1 min | **59.5 min** (path 2,533 + serial 300 + sweep 696 + replan 42 = 3,571 s) |

Run 8 aft/forward split is from its own heatmap.json (same 200,000 samples).

Reading: the runway opens the aft bay (aft c100 0.4% -> 25.8%). The forward part collapses (27.6% -> 3.6%), and the cranes fly only 274 views. Ground units become the long pole. Cause not found inside the budget. Leads: the lower sweep (19.7 m, 6 lines, 636 poses dropped by the pre-filter), the larger plan (3,835 ground views; 1,353 crane views unroutable through unseen space), and crane1 busy only 43 s, so the second crane sits idle.

### 9c: medium_h_reach2_eased.json (same + medium_h_eased.json). Running.

Still in planning at 3 h 15 min (16:28 UTC). Container `f-medium_h_reach2_eased` on hangar-reach, output `/home/steve/full/medium_h_reach2_eased/`.

**Cancelled at 16:27 UTC (11:27 AM EST), still in planning, by conductor ruling.** The submit run is now 9b (ground TLS points in the cloud, c3 43.45% / c100 81.51%). 9c eased has no TLS points in the cloud, and 9c-strict scored c3 7.46%, so 9c cannot beat 9b. VM hangar-reach is stopped, not deleted; its disk is kept.

## 6. Crane TLS

Not tested. `prototype/crane_tls.py` exists, but its integration is only a patch file (`prototype/experiments/results/crane_tls_v2_integration.patch`, against a6a4599); `integration.py` has no `crane_tls` code today. Applying it on top of master and the other workers' open hunks was not possible inside this budget.

## 7. GO / NO-GO

**NO-GO for run 9 as configured (9c-strict, measured).** c3 7.46% and c100 9.46% are less than half of run 8 (16.55 / 20.56). It qualifies, with 0 contacts and a 59.5 min mission. The aft gain is real (+25 points c100 in the aft section), so the runway is worth more work once the forward loss is found. If the forward part kept run 8's coverage, the aft gain alone would add about 0.26 x 25 = +6.5 points c100 overall (estimate, not run).

The second crane alone (plan-only, no runway) cuts the longest unit by 22%, not 50%, because the ground units become the limit.

Small shapes (table_overhang_x2, --max-rays 3000) exit 0, QUALIFYING, 0 unplanned contacts for all four configs; `test_truth_independence.py` 3 passed.

Not checked: other small shapes (cube, wing_slab, lshape); bridge-vs-bridge ordering; a real hoist headroom figure; the cause of the forward loss; crane TLS.
