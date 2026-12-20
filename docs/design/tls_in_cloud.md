# RTC360 returns in the output cloud, and ground RTC360 stations (787, run 8 base)

Status 2026-12-20 11:15 EST. Code: `c9d9b6b` (flag `cloud_crop.tls_in_cloud`, default off in `medium_h.json`; on in the new `medium_h_tls.json`). The flag code first landed inside `898d8cb` (another worker's commit swept it in). Not pushed.

**Verdict: GO.** Run 9b (full 787 run, flag on) qualified: c3 43.45%, c100 81.51%. Run 8 stays the fallback until the TLS-in-cloud rule is confirmed.

## 1. What the code does today (measured by reading)

- The 3 search RTC360 stations are `[-38,-34,1]`, `[38,-34,1]`, `[-38,34,1]` (run 8 `run_log.json`, event `search_coarse`). Coarse dome 150,000 rays per station (`integration.py` `search`, `tls_rays=150000`), plus ROI passes of the same size.
- Their returns become `found.points` and the second-search frontier. They are used for planning only (`integration.py` `_run`, `tls_points`, `second_search_fn`).
- `_CloudSink` is only fed in the capture loop (`sink.add(c, sig[kind])`). No TLS return reached the output cloud in run 8. Run 8 cloud: 67.8 M points from the cameras only.
- Booked TLS time: `sensor_modes.tls.stations.dome_s` = 120 s per station, inside the 300 s serial term.

## 2. Measured gain, TLS stations in the cloud (VM hangar-plan, 2026-12-20)

Method (`prototype/experiments/tls_in_cloud_measure.py`, raw numbers `docs/design/tls_in_cloud_measure_run8.json`): the 3 run-8 stations, RTC360 model of the repo (range noise 0.4 mm, angular noise 18 arcsec, no return beyond 80 deg incidence), cloud points placed with the estimated station pose (P1_tls_targets error, never the true pose), same crop and floor cut as the run. Hangar returns are removed by change detection against the empty-hangar survey on the same ray (5 cm). Union with run 8 uses the per-sample c3/c100 flags in run 8 `heatmap.json` (same 200,000 samples, re-projected on the mesh because the file rounds to 1 mm).

Without change detection, 85% of the kept points were hangar structure inside the crop box (point-to-mesh RMS 20.8 m). With it: 0.0% of points are more than 100 mm from the 787, point-to-mesh RMS 3.5 mm (4,000 sampled points; run 8 cameras: 0.68 mm). So TLS points would raise the cloud RMS from 0.7 to a few mm. Check this against the scoring rule before submitting.

| Case (6 mm at 10 m, about 0.4 M kept points per station) | c3 | c100 | down-facing c3 | down-facing c100 |
|---|---|---|---|---|
| Run 8 (measured, cameras) | 16.6% | 20.5% | 9.6% | 12.7% |
| 3 search stations only (TLS alone) | 0.8% | 61.6% | | 72.9% |
| Run 8 + 3 search stations | 17.2% (+0.6) | 69.3% (+48.7) | 10.2% | 73.4% |

(Heatmap flags give 16.6 / 20.5; `score.json` of run 8 says 16.55 / 20.56. The small gap is the 200k-sample draw.)

The search stations give a large c100 gain but almost no c3, because they are 50 to 100 m away: spacing at 50 m is 30 mm at the 6 mm setting.

## 3. Ground RTC360 stations (new, default off)

`prototype/tls_ground_stations.py`, planner side, sensed data only (`found.points`, hangar bounds, floor height; no STL):
- Candidates: a 4 m floor grid within 10 m of the sensed object, scanner heights 1.3 m and 2.5 m (lift column), 1 m horizontal clearance from sensed points.
- Prediction: 0.25 m voxels of sensed points; a cell counts if a straight ray reaches it through no other occupied voxel, within 20 m (RTC360 point accuracy 2.9 mm at 20 m), incidence under 70 deg, weight min(1, 28 mm2 / spacing2).
- Greedy by new predicted area per second (dome 50 s + 10 s setup + 0.6 s settle + drive at 0.5 m/s). Stops at 10% of the first pick's gain per second, or 12 stations.
- Up to 3 ground carriers carry an RTC360 (sensors 13 to 15, but only for these 9 stops). Stops are split by least load; the time added to the mission is the longest carrier.
- Dome times 25 / 50 / 100 s are the owner's figures. The mapping to spacing (12 / 6 / 3 mm at 10 m) is my assumption.
- Limit (shortcut): only cells the search already sensed are credited, so unseen undersides are not predicted. Station safety against the other units' paths is not checked in the plan (ground stations are driven before the camera path, shortcut: time added in series, no collision audit of these drives). Upgrade: route them through `unit_schedule`.

Test on a 0.5 m cube (small shape): 3 stations, 182 s total (`test_tls_ground_stations_small_shape`).

Result on the 787 (same measurement, 6 mm at 10 m, 50 s dome):

| Case | c3 | c100 | down-facing c3 | down-facing c100 |
|---|---|---|---|---|
| Ground stations only | 27.1% | 59.5% | | 91.3% (with the 3 search stations) |
| Run 8 + 3 search + 9 ground stations | **40.6% (+24.0)** | **80.6% (+60.1)** | **50.1%** | **91.4%** |
| Same, up-facing | 34.0% | 73.1% | | |

Stations: 9 (x, y, z): (22,2,2.5) (-22,-10,2.5) (-26,10,2.5) (-6,6,1.3) (-6,-10,1.3) (10,-6,1.3) (10,6,1.3) (-26,-6,2.5) (-18,10,2.5). 3 carriers. Time: 869 s of work, **325 s (5.4 min) added to the mission** with the carriers in parallel. Kept returns: 55 M ground points (+0.8 GB PLY).

BOM: 2 extra RTC360 (the third carrier already holds the search one): about $38k to $75k each, so **+$77k to +$150k** (price basis in `docs/design/hardware_shortlist.md`; dealer demo $75k, used $38k). Sensor count 13 to 15.

Not measured: the 100 s dome (3 mm at 10 m). Its ray count is 4x higher, about 100 min of simulation per run on the 2-vCPU VM, so it was stopped.

Estimated, not measured: dome time versus real scan time (RTC360 spec use), the 80 deg and 5 cm assumptions, no registration of the TLS block (cameras use floor registration; TLS has sigma 0, which skips it).

## 4. Memory and wall time on the server

- Measurement script: peak RSS 2.1 GB, 37 s per search station, 95 to 111 s per ground station on e2-standard-2 (cone of rays toward the crop box, 25 to 30 M rays per station).
- Run 9b: VM hangar-9b, see section 5.

## 5. Run 9b

Config `prototype/config/medium_h_tls.json` = `medium_h.json` + `tls_in_cloud` (enabled, 6 mm search stations, ground stations enabled, dome 50 s, up to 12 stations, 3 carriers). `medium_h_eased.json` was not merged: it drops safety margins, and this run isolates the TLS effect with the qualifying margins.

Results (measured, full run, local copy `prototype/outputs/server_b787_run9b/`, no cloud.ply locally; PLY on the VM disk: 1,593,089,647 bytes = 1.48 GiB, run 8 had no local size):

| | Run 8 (cameras) | Run 9b (cameras + TLS in cloud) |
|---|---|---|
| c3 / c100 overall | 16.55% / 20.56% | **43.45% / 81.51%** |
| c3 / c100 down-facing | 2.7% / 5.9% | **49.6% / 92.2%** |
| c3 / c100 up-facing | 22.7% / 28.3% | 24.2% / 57.6% |
| point-to-mesh RMS (score.json `rms_mm`) | 0.68 mm | 0.99 mm |
| sample-to-cloud RMS (within 100 mm) | 19.1 mm | 16.5 mm |
| cloud points | 67.8 M | 113.8 M |
| mission time (`total_time_s`) | 4,986 s (83 min) | 5,347 s (89 min): +368 s ground TLS |
| contacts | 10 planned (ground wheels on floor), 0 unplanned | 10 planned, 0 unplanned; 0 object, 0 hangar, 0 unit-unit |
| qualifying | yes | **yes** (`acceptance.json` QUALIFYING, exit 0, mission_failed false) |

Ground TLS in the run: 9 stations, 3 carriers, 899 s of work, 368 s added (the longest carrier). Search-station returns kept: 0.38 to 0.42 M each. Ground returns 2.9 to 8.5 M each. Point-to-mesh RMS stayed under 1 mm in the scored sample. Truth side: `safety_truth.safe` true, `unit_separation.ok` true. Predicted from section 3 (c3 40.6, c100 80.6) versus measured (43.4, 81.5): within 3 points.

Run 9b wall time 106.2 min on hangar-9b (e2-standard-4, 16 GB; container start 14:22:04 UTC, exit 16:08:14 UTC), process peak working set 5,810 MB (`score.json`, 5.67 GiB); VM kept running. (An earlier version of this line said 2 h 0 min and 1.7 GB; those were wrong.)

Limits not covered: the 9 ground stops are not run through `unit_schedule` (no unit-separation or collision audit of those drives), and the TLS scan time per dome (50 s) is the owner's figure. Whether the scored cloud may contain TLS points is an open organizer question (`sensor_modes.tls.use`, GMR Q3); run 8 stays the fallback if that is answered no.

## 6. Underside stations on the crane / extra ground carriers

Covered by section 3 (ground carriers with a 2.5 m column). No separate crane-side test (the crane side belongs to another worker).
