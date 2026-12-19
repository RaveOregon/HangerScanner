# Step 5c: 787 crane safety fix, underside protection, ground route (status 19 Dec, 18:55 EST)

Commits on master, not pushed:

| sha | what |
|---|---|
| 743f433 | Underside protection for the gain-per-second pick: `down_weight`, `protect_down`; wing-slab test shape; `underside_measure.py` |
| 941b813 | Claude's `flat_plate_detection.patch` applied as its own commit (test_flat_plate_detection 6 passed, test_truth_independence 3 passed) |
| d530ca3 | **787 crane safety fix** (sensed and map side only) |

## 1. Why the server 787 crane failed (job 4ad69f24, code 4ae4c76)

Read from `prototype/outputs/server_b787_diag/run_log.json` and `score.json`. No local aircraft run was made.

1. **`search_move_unsafe`, 16 of 480 sweep poses.** `Hangar_model.stl` has two beams at z = 21.49 m that run across the whole hangar width, at x of about -13 m and -11 m. The upward rays from z = 17-21 m hit them at every y; the roof is at 26-31 m. The sweep flies at 21.0 m in 6 lines along x, so every line crosses x = -12 and hangs its cable through the beams. This is a real contact on the hangar map, not a false positive.
2. **Crane legs and cable.** Crane eyes and legs were never checked against the hangar map (`map_cable_ok` was used only for staging and the sweep check). So crane0 could cross the beams on any leg. The collision audit (with the hangar mesh) would flag those legs as cable-vs-hangar contacts.
3. **`truth_violation`: crane0 from t = 2,691.8 s, 55 legs and 66 eyes under 0.3 m, min 0.052 m.** The run was in continuous mode, so the violating "eyes" are capture points along the legs. Three planned view eyes were also too close (min 0.015 m) although they passed the head rule and the unseen-space rule. The reason in the code is the occupancy log-odds: a hit adds 0.85 and a miss -0.4. On grazing surfaces (fuselage flanks, crown) rays pass through a surface voxel's empty part more often than they hit, so a voxel that holds sensed surface ends up FREE. The unseen-space rule then lets an eye or leg sit inside it.
4. **Continuous pad points.** `_pad_routes` adds a capture point 0.25 m past each unit's first and last view along the last leg. That point was never checked, and it moves toward the surface when the leg descends onto the view. It caused a truth violation on L_shape_x2 in continuous mode (crane1, eye 0.345 m) once the plan changed.

## 2. Fix (d530ca3)

All of it uses only sensed data and the a-priori hangar map, never truth. No clearance or margin was loosened.

| change | what it does | flag (default) |
|---|---|---|
| `CraneReach` | A 0.5 m xy grid of `map_cable_clear` at a 2 m eye height, blocked cells dilated by one cell, and the connected free region holding the sensed object centre. On the real hangar it is x from -9.5 to 37.5 m and y from -33.5 to 33.5 m (2 regions). Crane views outside it are dropped before routing. `Router` crane legs (every 0.15 m), `search_move_check` poses and segments, and staging eyes must stay inside it. | `routing.crane_map_reach` (on) |
| `_reach_sweep_poses` | The second-search sweep is planned inside the reach box (same `plan_sweep` arguments); the occupancy grid keeps the full hangar | follows `crane_map_reach` |
| `grid_space_ok(hit_pts=found.points)` | Every voxel holding a sensed object point counts as OCCUPIED for the unseen-space rule (planner eyes, frontier targets, and crane legs when `unseen_space_legs` is on) | `coverage_planner.hit_voxels_occupied` (on) |
| `_pad_routes(eye_ok)` | A continuous pad point is added only if it passes the planner's sensed eye rules, the unseen-space rule and the reach | always |
| fallback | `coverage_planner.crane_fine_views: false` drops every crane fine view (ground-only fine scan) | off; not chosen |

Flags for the server (`medium_h.json`, owned by the server chat): keep `routing.unseen_space_legs: true` and gain per second as they are now. Nothing new needs turning on: `crane_map_reach` and `hit_voxels_occupied` default on. The fallback flag `crane_fine_views: false` is there if the qualifying run still fails.

Effect on the 787 (an estimate): the crane can no longer work at x < -9.5 m, about 36% of the aircraft's x span (tail or nose, depending on orientation; the aircraft spans x from -34 to 34). Ground bots still plan views there. Crane coverage on that part drops, but the mission no longer hangs the cable through the beams.

### Small-shape check (current `medium_h.json`: gain per second on, rate stop off, unseen_space_legs on; seed 11, --max-rays 3000; one process at a time)

| shape | mode | exit | qualifying | crane / ground views | c3 | c100 | c3 down | truth eyes / legs | unplanned contacts |
|---|---|---|---|---|---|---|---|---|---|
| cube | continuous | 0 | yes | 0 / 33 | 0.205 | 0.940 | 0.000 | 0 / 0 | 0 |
| table | continuous | 0 | yes | 3 / 31 | 0.132 | 0.957 | 0.001 | 0 / 0 | 0 |
| wing slab | continuous | 0 | yes | 19 / 73 | 0.223 | 0.792 | 0.067 | 0 / 0 | 0 |
| L-shape | continuous | 0 | yes | 1 / 46 | 0.183 | 0.866 | 0.000 | 0 / 0 | 0 |
| cube | stop_and_go | 0 | yes | 0 / 34 | 0.102 | 0.938 | 0.000 | 0 / 0 | 0 |
| table | stop_and_go | 0 | yes | 2 / 26 | 0.057 | 0.916 | 0.000 | 0 / 0 | 0 |
| wing slab | stop_and_go | 0 | yes | 18 / 71 | 0.130 | 0.742 | 0.032 | 0 / 0 | 0 |
| L-shape | stop_and_go | 0 | yes | 0 / 46 | 0.048 | 0.781 | 0.000 | 0 / 0 | 0 |

The fix costs little on small shapes. Wing slab stop_and_go with `crane_map_reach` and `hit_voxels_occupied` off gave c100 0.756 and c3 0.133, against 0.742 and 0.130 with them on. Cube and table are identical. No small shape sits near the beams, so the reach rule changes nothing there. Its own test is `test_crane_reach_keeps_the_crane_on_the_object_side_of_a_hangar_beam`.

Tests, one file at a time: test_integration 85 passed, test_truth_independence 3, test_coverage_planner 30, test_flat_plate_detection 6, test_collision_log 17. test_boundaries: 377 passed and 3 failed, on other chats' untracked scripts (`corner_search_laser_reach.py`, `flat_plate_limits.py`, `flat_plate_search_check.py` have no main guard); none of my files.

What is not proven: no small shape reproduces a truth contact from the FREE-voxel cause. The 787 itself must show 0 violations on the server.

## 3. Underside protection (743f433)

The gain-per-second pick gains `coverage_planner.gain_per_second.down_weight` (a down-facing cell, normal z < -0.5, counts this much in gain and rate) and `protect_down` (the rate stop never cuts a view that still adds a down-facing cell). `unseen_space_legs` applies to crane legs only, so ground underside views are not touched by it. Both are off by default. Recommended for the server: `down_weight: 2.0, protect_down: true`, together with any rate stop.

Measured (medium_h.json of 17:40, stop_and_go, seed 11; c3 down from `score.json` `coverage_3mm_down`):

| shape | variant | crane / ground views | c3 | c3 down | c100 down | slowest ground s |
|---|---|---|---|---|---|---|
| table | off | 2 / 32 | 0.057 | 0.000 | 0.972 | 49.4 |
| table | gain/s + rate stop 0.1 | 2 / 26 | 0.057 | 0.000 | 0.962 | 50.5 |
| table | + protect_down, down_weight 2 | 2 / 26 | 0.057 | 0.000 | 0.962 | 50.5 |
| cave | off | 1 / 19 | 0.065 | 0.001 | 1.000 | 56.0 |
| cave | gain/s + rate stop 0.1 | 0 / 13 | 0.043 | 0.000 | 0.884 | 50.9 |
| cave | + protect | 0 / 13 | 0.043 | 0.000 | 0.884 | 50.9 |
| wing slab | off | 18 / 70 | 0.133 | 0.036 | 0.596 | 77.7 |
| wing slab | gain/s + rate stop 0.1 | 13 / 63 | 0.109 | 0.034 | 0.595 | 77.8 |
| wing slab | + protect | 13 / 65 | 0.110 | 0.034 | 0.596 | 71.5 |
| table x3 | off | 16 / 59 | 0.142 | 0.046 | 0.603 | 62.0 |
| table x3 | gain/s + rate stop 0.1 | 16 / 47 | 0.133 | 0.031 | 0.585 | 73.3 |
| table x3 | + protect | 16 / 53 | 0.141 | 0.046 | 0.602 | 60.8 |

On table x3 the rate stop cost 1.5 points of down c3, and protect_down brought it all back (0.046) with 6 more ground views. Down-facing 3 mm coverage on the small shapes is near zero in every variant: at --max-rays 3000 the point pitch is about 5 mm at 1 m, and the ground views see undersides at a steep angle. So these runs show the rate stop is not cutting underside views. They cannot show the 787's 31.7% rising. The 787's down-facing c3 needs the full ray count on the server.

Open: wing slab x3 (an 18 x 6 m slab at 4.8 m) under gain per second lost 296 of 328 crane views as unroutable from the first crane view. All exits from that view are clear, so the failing part is a later step of the crane leg (cross or descend). It was not diagnosed. The server's medium_h has gain per second on, so crane views may be dropped this way on the 787 too. That is safe, because dropped views are not flown, but it costs coverage.

## 4. Ground route (not started)

Parked on the conductor's order. The slowest ground route has not been changed, and no 787 estimate was made for it.
