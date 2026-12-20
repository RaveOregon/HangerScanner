# 787 qualifying run aefec470: contacts, low coverage, crane loss

Read-only diagnosis. Sources: `prototype/outputs/server_b787_qual/{run_log,score,collision_log,acceptance}.json` and code at commit a9875b2. All `file:line` below are in a9875b2 (`git show a9875b2:<file>`). The working copy of `integration.py` is being edited by another chat, so its line numbers differ. Nothing was run. Claims marked HYPOTHESIS were not proven from the logs.

## 4. The 5 unplanned contacts (answer first, for the sweep-fix chat)

**Which move: the END STAGING leg of each unit. Not a route leg, not parking.**

| Evidence | Value |
|---|---|
| ground4 contact interval | t 934.2 to 944.2 s. 944.216 s is exactly `units.ground4.time_s` (the unit's last path time). |
| ground4 end staging (`unit_separation.staging.ground4.end`) | (35.920, 32.443, 0.78), leg 42.6 m. Contact positions are (35.89, 32.20) to (35.92, 32.44): the final approach and the staging point itself. |
| ground2 contact | t 1175.703 s = `units.ground2.time_s`. Position (-39.686, -34.669, 1.5) = `staging.ground2.end` exactly (leg 58.7 m). Penetration 0.09 m, chassis corner at (-40.09, -34.96). |
| Parking | `separation.parked` is `{}`: no idle unit was parked. Not parking. |
| Route legs | `truth_evaluation`: 0 of 10,807 legs and 0 eyes colliding. The routed legs are fine. |
| What it hit | ground4: the real hangar structure block at x 35.6 to 37.2, y 24.5 to 33.6, z 0.07 to 5.0 (contact point (36.2, 32.55, 0.10)). Found earlier in `docs/design/b787_rms_outliers.md`. Wheels, chassis, sensor body and mast all go in (0.27 to 0.58 m). ground2: HYPOTHESIS, a wall or footing at the -x/-y corner (not identified). |

**Why the planner checks missed it** (one cause plus three gaps):

1. **Root cause: the staging ring sits on the hangar corners.** `separate_units` (`integration.py:1031`) sets `radius = half-diagonal of the object bbox + staging_extra_m (3.0)` = 48.3 m (`unit_separation.staging_radius_m`). The hangar is about 80 x 72 m, so half-width is 40 m. Only bearings near the four corners fit inside the wall test, so every ground staging point lands in a corner, where the structure is.
2. **No hangar-map check for ground staging.** `add_staging` (`unit_schedule.py:249`) tests only the hangar **bounds box** (`lo + 0.15 + r_ground`). The box is the OUTER extent of the mesh (the floor slab bottom is z -0.5, see `medium_floor_crop.md:13`), so interior blocks and wall thickness are not seen. The straight leg `e -> s` is then tested only by `eye_ok` (`unit_schedule.py:256-259`).
3. **`staging_eye_ok` has no map term for ground** (`integration.py:994-1000`). The ground branch checks `ground_head_check` and `ground_body_check` against SENSED cells only. The map term `map_cable_ok` is applied only on the crane branch (`integration.py:1002-1003`). Same for parking (`unit_schedule.py:338`).
4. **The sensed cells do not hold the corner block** (HYPOTHESIS, strongly suggested). The TLS stations are (-38,-34), (38,-34), (-38,34): none covers +x/+y (`b787_rms_outliers.md`). The sweep is clipped to the crane reach box x <= 37.5, y <= 33.5 and cast at 1 pose per metre (see section 2). So the cells near (36, 32) are thin or absent and the body check passes.
5. **No later stage checks the hangar.** The ground Router uses sensed cells plus the bounds box only: its own docstring says "The hangar is its bounds box only" (`integration.py:1235`), `ground_leg` uses `self.lo/self.hi` and the sensed-cell tree (`integration.py:1339-1345`). `truth_evaluate` checks the OBJECT mesh only (`score.json safety_truth.note`: "object mesh only"). Staging legs are added after routing (`integration.py:1033`) so `route_and_gate` never sees them. Only the post-run audit (`collision_log.py:388`, `hangar:mesh`) sees the hangar.

Does the ground router check the known hangar map? **No, only the bounds box.**

**Cheapest safe fix (Q4):**
- (a) Clamp the staging radius to the inside of the walls, and prefer wall-midpoint bearings over corners.
- (b) Give the ground branch of `staging_eye_ok` and `add_idle_units` a map term, like `Simulator.map_cable_clear` (`integration.py:186`): chassis box and sensor-head cylinder, swept every `step_m` along the leg, must hold no hangar-map surface. The hangar map is a-priori data, so this uses no truth about the object.
- (c) Add the same map term to `Router.ground_leg`/`seg_clear` so route legs also see interior structure.

(a)+(b) is about 30 lines. Risk: a corner may then have no valid staging point; `add_staging` already returns `None` and the unit is `untracked`. The `separation_verdict` then fails the mission, so check that path.

## 1. Why c3 is only 1.10% with 1,758 views

**The cloud is not blanked or cut. The views simply are not on the aircraft's upper surface.**

| Item | Value |
|---|---|
| `execution_stopped_at_s` | `null`. `t_stop` stays `inf` (`integration.py:2379`), so no capture was dropped. |
| `search_move_unsafe` | Appended to `failures` only (`integration.py:2380-2381`). It sets `mission_failed` and exit 3 (`:2476`, `:2641`). It does not touch capture or the cloud. |
| Captures | 8,213 = 132 crane + 8,081 ground. `n_views_captured` 1,758 of 1,758 planned, `n_views_skipped_collision` 0. |
| Cloud | 90.65 M stitched, 81.45 M floor points removed, 7.08 M outside the crop box, 2.12 M kept. Floor crop is working. |
| Planner's own estimate | `covered_frac_planner` (after gates) is 1.79%, before gates 49.75%. Score c3 is 1.10%. They agree. |

So **if the sweep failure were gone, these captures would give the same c3 of about 1.1%** (c100 2.15%). Only the exit code and the "NOT QUALIFYING" label would change. (acceptance.json says NOT QUALIFYING for the 5 contacts in section 4, not for the sweep.)

The coverage is low because of WHICH views survive: 1,740 ground views and 18 crane views.

- Ground sensor: z 0.36 to 2.25 m, range 0.63 to 1.574 m. It reaches only the lowest few metres of a 17 m tall aircraft. Planner view of that: the 1,740 ground views cover 223 of 12,448 sensed cells.
- Crane: it carries the tops and sides. Only 18 of its 1,429 planned views are flown (section 2).
- Reference: run 1 (stop-and-go, before the reach and unseen-space rules) kept 2,910 views and scored c3 41.8%.

## 2. Why 879 of 2,637 views are unroutable and the crane flies 33 points

The 879 are almost all CRANE views. Arithmetic from `run_log.json` (plan event):

| Step | Crane | Ground | Total |
|---|---|---|---|
| Planned (`coverage.n_crane`, `n_ground`) | 1,429 | 1,741 | 3,170 |
| Dropped by crane reach (`crane_reach.n_crane_views_outside`, `integration.py:1139-1143`) | -533 | 0 | -533 |
| Into routing (`routing.views_in`) | 896 | 1,741 | 2,637 |
| Unroutable (`routing.rejected_reasons`) | **-878** | -1 | -879 |
| Flown | **18** | 1,740 | 1,758 |

(Crane = 2,637 - 1,741 = 896 follows from `n_ground_views` 1,740 + 1 ground rejected. The split of the 879 is derived, not logged per view: `views_raw`/`views` are counts only in this log.)

The 18 crane views are all close together: `units.crane0` has routed length 9.8 m, 15 turns, 20 s. The 33 path points are those 18 views plus pads and staging.

**Two separate losses:**

1. **Crane reach limit: 533 views (37% of crane views).** `CraneReach` box x -9.5 to 37.5, y -33.5 to 33.5, 4,990 blocked 0.5 m cells (roof beams near z 21.5 m, from d530ca3). The aircraft spans x -34 to 34, so the whole nose side beyond x -9.5 is out. This is a map rule, not a margin. Not cheap to change.
2. **Unseen-space leg rule: 878 of the remaining 896.** Likely cause (HYPOTHESIS, matches every number, not proven view by view):
   - `Router.seg_clear` rejects a crane leg when any 0.25 m sample has an UNKNOWN voxel inside the inflated head cylinder (`integration.py:1294-1297`, `grid_space_ok` `:683-718`, with `routing.unseen_space_legs: true`).
   - A detour needs a lift column and a transit plane at `hs = zmax + up + margin + unknown_top` (`:1262`, `crane_leg` `:1319-1332`), with unknown_top 1, 2 and 4 m.
   - After the sweep, 883,422 of 1,278,420 voxels (69%) are still UNKNOWN (`occupancy_after`). The sweep cast **107,200 rays = 5% of the 2,112,000 planned** (`rays_planned` vs `rays_cast`) because it casts one pose per metre (`second_search.step_m: 1.0`, `integration.py:2217`) while the sensor really makes a frame every 0.05 m (10 Hz at 0.5 m/s). The 2 M ray budget is 95% unused.
   - `n_legs_escalated_margin` is 0: the 2 m and 4 m margins never rescued a leg. `n_retried_later` is 880, so nearly every lost view was retried and failed again.
   - Not the cable check: `n_crane_rejected_cable` (9,675) is applied to candidates in the planner before the 1,429 are chosen. Not the 0.475 m margin: that is `ground_body.clearance_m` and is a ground rule (`n_ground_rejected_chassis` 715). The router margin is 0.3 m. The ground units lose 1 view of 1,741.
   - Supporting history: run 1, before `unseen_space_legs` and the reach box, had 249 unroutable of 3,474.

**Which units lose most:** crane0 loses 1,411 of 1,429 views (533 reach + 878 routing). Ground loses 1 of 1,741 in routing. Timing is also lopsided: crane0 is done in 20 s, ground1 takes 1,663 s.

## 3. Cheapest safe changes, ranked (no margin loosened, no truth use)

| # | Change | Expected effect | Risk |
|---|---|---|---|
| 1 | Cast the sweep at its real frame rate: `second_search.step_m` 1.0 to 0.1 in `medium_h.json` (read at `integration.py:2217` and `search_pipeline`). 0.1 m gives about 3,100 poses and 1.24 M rays, inside the 2 M budget. Path time (620 s) does not change, since it is length / speed. | Most voxels along the transit plane and lift columns become FREE. Targets the 878 crane losses. Best guess: most of the 878 come back. | Config only. More ray-cast CPU and memory on the 7.8 GB VM (est. a few minutes; peak was 2.1 GB). More hits also change cells and frontier counts. Hypothesis 2 is unproven: if routing still fails, nothing is lost but time. 0.05 m would pass the 2 M budget, so use 0.1. |
| 2 | Mark the voxels the crane head physically flew through during the sweep (head cylinder on each sweep pose) as FREE in the occupancy grid used by `grid_space_ok`. | The sweep path itself is a known-safe highway. Legs along it pass. | Needs the sweep to be safe first: 7 of 268 sweep poses and 8 of 267 segments failed `search_move_check`. HYPOTHESIS: sweep z 21.016 m plus head up 0.6 m is above the 21.49 m beams. The sweep-fix chat owns this. Small code change in `search_pipeline`/`grid_space_ok`. |
| 3 | Fix the staging ring (section 4 a to c) so a re-run is clean and can qualify. | Removes the 5 contacts. No coverage change by itself. | Corner staging may find no spot (unit untracked, verdict fails). |
| 4 | Plan with the ground units' share in mind: nothing cheap. Ground-only gives about 1% by geometry (range 1.57 m, height under 2.3 m). | Not a fix. | Do not tune ground views to chase c3. |
| 5 | Crane reach box (533 views). | Would recover the nose side. | Not cheap: it is the roof-beam map rule from d530ca3. Loosening it re-opens the cable-through-beams collision of run 3. Leave it. |

Order: 3 and 1 first (small, independent), then 2 when the sweep is safe. After 1, check the next run's `routing.views_rejected_unroutable` and `units.crane0.routed_length_m` (9.8 m now) before trusting c3.

## Not checked

- Per-view reasons for the 878 crane losses (not in `run_log.json`). A one-off `route_and_gate` re-run with per-view reasons would settle it, but it needs a 787 plan, which was not allowed.
- The kind of structure at ground2's contact point (-40.09, -34.96), and whether the corner block was in `found.points`.
- Hangar bounds numbers (taken from docs as about 80 x 72 m).
