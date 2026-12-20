# Live link on the run 9b setup

Link: http://34.122.83.14/ (VM hangar-small, us-central1-a, static IP hangar-small-ip, project haangerscannerdemo).
Redeployed 2026-12-20 about 12:30 to 12:37 EST.

## What changed
- Web default config is now prototype/config/medium_h_tls.json. Chosen way: edit prototype/web/app.py line 55 (commit 218c5f3), not SMALL_WEB_CONFIG in startup.sh, so the default holds on any host. Mode stays --mode continuous (same as run 9b config_used.json and run_log.json).
- Image built by Cloud Build from a clean git worktree of 218c5f3 (master e6485d7 plus that one commit), with data/official/Hangar_model.stl copied in. Build 2233b106-be74-4d1b-9072-ae278db2b5cb, 1m06s, SUCCESS.
- Machine type e2-standard-2 (8 GB) to e2-standard-4 (16 GB). Run 9b peak working set was 5,810 MB (docs/design/tls_in_cloud.md), too close to 8 GB with the OS and container. Stop, set-machine-type, start. Static IP unchanged.

## Image
- New: us-central1-docker.pkg.dev/haangerscannerdemo/hangar/hangar-small:latest, digest sha256:b3d6536db47a8f82ad137007059ff90846016d517dd61196d1d1a1d2001e34be
- Rollback: tag pre9b, digest sha256:0f4f38f0c34043df9626ece519238563e387d08006096149fbe4ef2bec482dfa (the old latest, built 2026-12-20 02:48 UTC, medium_h.json).
- Roll back with: gcloud artifacts docker tags add <image>@<pre9b digest> <image>:latest, then gcloud compute instances reset hangar-small --zone=us-central1-a. The VM start script pulls :latest on every boot.

## Smoke test (through the web, like a judge)
- Upload: prototype/outputs/h_smoke/cube.stl (684 bytes, 12 faces, 0.5 m cube) via POST /jobs at 12:34:23 EST.
- Job id: b6f61c6aba614b23b6e2627353d9120f
- Status done, returncode 0 (exit code 0), wall time 135 s, finished about 12:36:40 EST.
- acceptance.json: QUALIFYING, no reasons. collisions_unplanned 0, collisions_planned 5.
- PLY downloaded: 2,019,562 bytes, 144,244 points (header vertex count).
- score.json: coverage 3 mm 65.8 %, 100 mm 94.1 %, RMS point to mesh 1.16 mm.
- Config in the run log: pose scenario P1_tls_targets+P5_tracker_continuous, tls_in_cloud and tls_ground blocks present, so medium_h_tls.json is in effect.
- Viewer link (/viewer/index.html?run=...&ply=1) and /runs/<id>/playback.json both returned HTTP 200.

## Not checked
- The page has one upload form and no live or background mode switch. The viewer and playback files are the live view; both load.
- No 787-size upload was run on the new VM. Expect about 106 min (run 9b on e2-standard-4) and the 4 h job timeout (SMALL_WEB_TIMEOUT_S=14400) covers it.
