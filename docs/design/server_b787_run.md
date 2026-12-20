# Server b787 runs (2026-12-19)

Server: GCP project <your-gcp-project>, VM hangar-small (e2-standard-2, 7.76 GiB visible to the container), the live demo link in the README. Every image was built by `deploy/gcp/02-build.ps1` from a clean `git worktree` of HEAD with `data/official/Hangar_model.stl` copied in, then `gcloud compute instances reset`. Nothing was deleted. Peak RAM is `docker stats` sampled every ~3 min (raw samples in `docs/design/server_b787_*mem_samples.txt`) plus `score.json peak_working_set_mb`.

## Config and web-path changes (mine)

| Commit | Change |
|---|---|
| e3f9941 | `prototype/web/app.py` default config `small.json` -> `medium_h.json` (+ test_web_stl.py). 5 web test files pass one at a time. |
| d58bf54 | web command adds `--mode stop_and_go` (medium_h P2 tracker rejects continuous). Superseded. |
| 3061430 | patch `prototype/experiments/results/h_p5_continuous_config.patch` (P5 scenario + crane_head P5). |
| 58e6c7e | patch applied to medium_h.json; web command `--mode continuous`. |
| 719028e | `cloud_crop.register: true` (medium_h_register_on.patch). |
| f2671bf | `routing.unseen_space_legs: true`, `coverage_planner.gain_per_second` on with `rate_stop_frac` 0.1. |
| 1b97515 | rate stop off again: with frac 0.1 the 2 m cube gave exit 3 (truth_violation, ground3 eye 0.321 m at 3.9 s). Gain-only and gain-off both exit 0 with identical c3/c100 on the cube. |

Continuous-mode error before the fix: `ValueError: P2 tracker pose needs a stop per capture: continuous mode is rejected for a P2 carrier`, raised in `integration.py` `_run` when `mode == "continuous"` and a carrier's pose scenario is `P2_tracker_stop_and_go` (medium_h `pose_assignment.crane_head`). medium_h had no `P5_tracker_continuous` block, so a CLI flag alone could not fix it; the config needed the new scenario.

Cube smoke on the live link: 386 s before the speed fixes; 51 s at d58bf54; 140 s at f3f272e (continuous, register on, rc 0); 96 s at 2d90657 (rc 11, 2 unplanned crane_cable vs hangar:mesh at roof z 30.47 m, the known cable-roof false positive, fixed later in 2d55340).

## Run 1: job d4396479 (image d58bf54). PRE-REVIEW, TRUTH ORACLE ON, NOT QUALIFYING, STOP-AND-GO

Stop-and-go with the P2 tracker is not H's design. Its mission time is not H's time.

| Item | Value |
|---|---|
| Wall | 10,775 s, cancelled by hand in the collision audit (not the 4 h limit, but on track to hit it) |
| Mission + score | done after ~18 min |
| Peak RAM | 3.13 GiB container; score peak_working_set_mb 2941.7 |
| c3 / c100 | 41.8 % / 54.5 % (floor-excluded same) |
| RMS | sample-to-cloud 17.96 mm, point-to-mesh 0.58 mm |
| Simulated path time | 64,862 s (18.0 h) + 300 s serial |
| Views | in 3474; rejected head clearance 271, unroutable 249, truth collision 44 (truth oracle); routed and captured 2910 |
| Points / captures | 162.8 M / 10,003 |
| Collision log | not produced (audit cancelled) |

## Run 2: job 72303288 (image f3f272e = 847cd1d code, P5 continuous, register on). NOT QUALIFYING

| Item | Value |
|---|---|
| Wall | 4,640 s, cancelled in the collision audit after ~31 min (pre-cb85da7 audit code) |
| Mission + score | done after 46 min |
| Exit path | mission failed (would exit 3), stopped at t = 98.7 s |
| failure_reasons | search_move_unsafe (480/480 second-search sweep poses bad), truth_violation, simulator_collision_stop |
| truth_violation | crane0 first at 809 s; 44 legs colliding, 61 eyes too close |
| Views | planned 3864, captured 195, not attempted 3669 |
| c3 / c100 | 0.86 % / 1.18 % |
| Planned path time | 11,052 s + second-search sweep 1,100 s + 300 s serial |
| Peak RAM | 1.12 GiB container; peak_working_set_mb 2166.9 |
| Separation | ok (min crane-ground gap 1.92 m, ground-ground 0.33 m) |

## Run 3: job 4ad69f24 (image 2d90657 = 4ae4c76 + docs). DIAGNOSTIC, NOT QUALIFYING

Config at that image: P5 continuous, register on. unseen_space_legs and gain/s were NOT in this image (committed after).

| Item | Value |
|---|---|
| Wall | 7,998 s, cancelled 18:56 EST in the collision audit (audit ran ~90 min with cb85da7 code, did not finish) |
| Mission + score | done after ~45 min |
| failure_reasons | search_move_unsafe (16/480 sweep poses bad, down from 480), truth_violation, simulator_collision_stop at t = 98.7 s |
| truth_violation | crane0 only. First at 2,691.8 s (leg 5221). 55 legs below min clearance, 66 eyes too close. Closest true clearance 0.052 m (leg 5221 / eye at 2,692.6 s). First 20 logged events: 11 leg, 9 eye, all crane0, 2,691.8 s onward. |
| Position | not in run_log (events carry no xyz; playback/collision_log are written after the audit, which was cancelled). The planner chat located the cause from the map: hangar roof beams at z 21.49 m near x -13 and -11; the sweep lines and crane cable crossed them. |
| Views | planned 3483, captured 122 |
| c3 / c100 | 0.10 % / 0.19 % |
| Planned path time | 11,675 s + sweep 1,100 s + 300 s serial |
| Peak RAM | 1.10 GiB container; peak_working_set_mb 2167.4 |

Fix: d530ca3 (crane reach region from the hangar map: cable never through the 21.5 m beams; eyes, legs, sweep, staging).

## Finding: the collision audit is the long pole

In all three 787 jobs mission + scoring took 18-46 min, then the truth-side collision audit ran 31-160 min without finishing. A 787 judge upload risks the 4 h web limit (SMALL_WEB_TIMEOUT_S 14400) on the audit alone.

## Run 4: job aefec470 (image a9875b2 = d530ca3 + docs). QUALIFYING CANDIDATE: MISSION FAILED, exit 3

Config: medium_h P5 continuous, register on, routing.unseen_space_legs on, gain_per_second on, rate stop off, crane_tls off, crane_fine_views default, ground.route_zones off. Cube smoke on this image: rc 0, 89 s, c3 45.3 %.

| Item | Value |
|---|---|
| Uploaded / finished | 19:02:46 EST / 20:04 EST, wall 3,697 s (runner 2,925 s) |
| Exit | 3, `runner exit 3 (mission failed)`; log ends `MISSION FAILED: search_move_unsafe` |
| failure_reasons | search_move_unsafe only: second-search sweep 7/268 poses and 8/267 segments bad |
| truth_violation | none (0 of 10,807 legs, 0 of 10,807 eyes) |
| acceptance.json | NOT QUALIFYING: "collision audit: 5 unplanned contact(s)" |
| Unplanned contacts (all ground vs hangar:mesh, inside_test) | ground4 chassis, wheels, sensor body, mast at t 943.7-944.2 s, (35.9, 32.2-32.4, 0.78), penetration up to 0.58 m; ground2 chassis at t 1,175.7 s, (-39.7, -34.7, 1.5), 0.09 m. Both near hangar corners. |
| Planned contacts | 5 (ground wheels on floor) |
| Unit-unit | 0; separation ok (min crane-ground gap 1.57 m, ground-ground 0.32 m, ground3/ground4 at 817.6 s) |
| Views | in 2,637; unroutable 879; routed and captured 1,758 (crane path points 33, ground 10,774) |
| Captures / points | 8,213 / 2.12 M |
| c3 / c100 | 1.10 % / 2.15 % (floor-excluded same) |
| RMS | sample-to-cloud 27.2 mm, point-to-mesh 1.01 mm |
| Planned time | path 1,663 s + sweep 620 s + 300 s serial = 2,583 s (43 min) |
| Peak RAM | 1.02 GiB container sampled; score peak_working_set_mb 2,091 |
| Audit | about 12 min (00:51-01:03 UTC); cb85da7 speedup confirmed on the server |

Files: `prototype/outputs/server_b787_qual/` (score, run_log, collision_log, acceptance, regions, battery_report, log.txt).

## Run 5: job b288e5e5 (image 83c2b96: 02219f1 sweep pre-filter, e71ae48 ground hangar-map check, 086c72f step_m 0.1). MISSION FAILED

Config: run 4 config + `second_search.step_m` 0.1; route_zones off, crane_tls off. Cube on this image: rc 0, 94 s, c3 43.6 %.

| Item | Value |
|---|---|
| Uploaded | 20:39:03 EST; score written ~21:40 (about 61 min) |
| Exit | mission failed (exit 3 expected); job was still in the collision audit when the VM was reset for run 6, so no exit code, collision_log or acceptance.json |
| failure_reasons | truth_violation only: ground1 eye 0.335 m (below min clearance) at t 796.9 s; 0 colliding legs of 13,467. Mission stopped at 796.9 s. |
| search_move_check | ok: 2,571 poses, 0 bad (73 dropped by the pre-filter) |
| Sweep | 4 lines (1 cast), 2,571 poses, rays cast 1,028,400 of 2,112,000 planned (budget 2 M), path 310 m, sweep time 620 s, clipped to crane reach; occupancy replan wall 27.2 s |
| Routing | views in 3,186; unroutable 920; routed 2,266 |
| crane0 | 57 crane views (564 outside crane reach), 116 path points, routed length 31.1 m, 62 s |
| Ground | 2,209 views; ground0-4 routed 660-830 m each, slowest ground3 1,792 s |
| Captured | 1,153 of 2,266 views (1,113 not attempted after the stop); 6,082 captures, 4.95 M points |
| c3 / c100 | 1.83 % / 2.92 % (floor-excluded same) |
| Planned time | path 1,792 s + sweep 620 s + 300 s serial = 2,712 s (45 min) |
| Separation | ok (crane-ground 1.92 m, ground-ground 0.34 m) |
| Peak RAM | score peak_working_set_mb 5,787 (new high; step_m 0.1 sweep); container sampled max 1.63 GiB (3 min sampling missed the peak) |

Decision: run 5 does not qualify and crane0 flew under 300 views, so run 6 started at once on master 551122d (b1a6e8b, 359a096, c52aa5a), same config. Files: `prototype/outputs/server_b787_run5/`.

## Run 6: job dc4cd001 (image 551122d). CANCELLED
Started 21:47:39 EST; cancelled by the VM reset at 22:08 EST (about 21 min, still in mission, no score). It lacked fix b7fdc99 (skin margin half cell diagonal).

## Run 6b: job faee6f0e4a524ee487822f9782fdfc60 (image b3907df = b7fdc99 + docs, same config). Started 22:11:40 EST. Cube on this image: rc 0, 99 s.

### Run 6b result: QUALIFYING (exit 0)

| Item | Value |
|---|---|
| Wall | 5,770 s (22:11:40 to ~23:48 EST); score at ~80 min, audit ~16 min |
| Exit / acceptance | 0 / QUALIFYING, no reasons |
| failure_reasons | none; truth check 0 of 13,392 legs, 0 of 13,388 eyes |
| Contacts | 5, all planned (ground wheels on floor); 0 unplanned, 0 object, 0 hangar, 0 unit-unit |
| Separation | ok |
| search_move_check | ok, 2,571 poses, 0 bad |
| Sweep | rays 1,028,400 of 2,112,000, 2,571 poses, 620 s |
| Routing | views in 3,105; unroutable 824; routed 2,281 |
| Crane | 100 crane views; crane0 181 path points, 48.1 m routed, 96 s |
| Ground | 2,181 views |
| Captured | 2,281 of 2,281 views, 11,843 captures, 7.80 M points |
| c3 / c100 | 2.70 % / 4.13 % (floor-excluded same) |
| Planned time | path 1,768 s + sweep 620 s + 300 s serial = 2,688 s (44.8 min) |
| Peak RAM | score peak_working_set_mb 5,723; container sampled max 1.61 GiB |

Crane flew under 300 views, so run 7 follows on master HEAD (f662920 route ordering). Files: `prototype/outputs/server_b787_run6b/`.

## Run 7: job fba907a1 (image a8e80e5: f662920 route-aware ordering, e6fc7e6 probe). CANCELLED IN PLANNING
Started 00:00:07 EST; cancelled 02:45:57 EST (SIGKILL, runner exit -9, wall 9,945 s). Never left planning: out/ held only config_used.json. Container RAM flat 1.11 GiB. py-spy profile: 98 % in crane routing (route-aware hop/drop `_exit` retreats -> `_space_bad`), 0 % in the probe; see `docs/design/server_b787_run7_planning.md` (ccae0dd). An earlier run 7 attempt 17b6b258 on b30b216 was reset after ~2 min. Speedup fix: 52ac86c.

## Run 8: job 1a8493a12d304b4f98e5906ed45f7649 (image e9595ee = 61d3b93 + docs: 52ac86c routing speedup, bf90714 probe transit audit, e6fc7e6 probe, f662920 route ordering). QUALIFYING (exit 0). SUBMIT CANDIDATE

Same config as 6b (medium_h: P5 continuous, register on, unseen_space_legs on, gain/s on, rate stop off, step_m 0.1, crane_tls off, route_zones off, legs_follow_sweep off). Cube on this image: rc 0, 98 s.

| Item | Value |
|---|---|
| Started / done | 02:52:20 / 05:02 EST; wall 7,785 s. Capturing by 36 min; cloud written 04:37; audit ~19 min |
| Exit / acceptance | 0 / QUALIFYING, no reasons |
| failure_reasons | none; truth check 0 of 17,562 legs, 0 of 17,558 eyes |
| Contacts | 10, all planned (ground wheels on floor); 0 unplanned, 0 object, 0 hangar, 0 unit-unit |
| Separation | ok |
| search_move_check | ok, 2,571 poses, 0 bad |
| Routing | views in 3,105; unroutable 250; routed and captured 2,853 |
| Crane | 672 crane views (165 before the probe); crane0 4,350 path points, 1,128.6 m routed, 2,258 s |
| Ground | 2,181 views |
| crane_rejects.by_detour_rule_voxel | exit_B_blocked / unseen_space / UNKNOWN 249; exit_B_blocked / unseen_space / OCCUPIED 1 (n 250) |
| Probe | 101 targets, 91 walks (47 arrived, 44 blocked), 2 transits dropped, 690 probe eyes, 257,200 rays, probe time 1,781.8 s (mission), lowest probe z 2.12 m |
| Planning wall (routing timing) | route1 115.6 s + probe 8.8 s + route2 96.7 s |
| Sweep | 2,571 poses, 1,028,400 rays, 620 s |
| Captured | 18,675 captures (crane 7,498, ground 11,177), 67.8 M points |
| c3 / c100 | 16.55 % / 20.56 % (floor-excluded same) |
| RMS | sample-to-cloud 19.1 mm, point-to-mesh 0.68 mm |
| Mission time | path 2,258 s + sweep and probe 2,402 s + 300 s serial = 4,960 s (82.7 min) |
| Peak RAM | score peak_working_set_mb 5,722; container sampled max 2.49 GiB (scoring) |
| cloud.ply | 949,010,000 B (server stat; HEAD returns 405 on this app) |

Files (all but cloud.ply): `prototype/outputs/server_b787_run8/` (job.json, run_log, score, collision_log, regions, acceptance, playback, heatmap, battery_report, config_used, runner.log). Note: a VM reset clears the app's in-memory job list, so `/jobs/<id>` returns 404 afterwards; the files stay on disk under `/mnt/stateful_partition/jobs/<id>/`. Run 6b's files were recovered that way.
