# GCP deploy check (2026-12-19)

Live link: http://34.122.83.14/  (VM hangar-small, e2-standard-2, us-central1-a, project haangerscannerdemo). Nothing was deleted.

## Fixes
1. Commit 894cc5e: deploy/Dockerfile base pinned to python:3.12-slim-bookworm. python:3.12-slim is Debian trixie, where libspatialindex-c6 does not exist. Pinning keeps the package name unchanged.
2. Commit 4608265: deploy/gcp/startup.sh sets DOCKER_CONFIG=/var/lib/hangar-docker. On Container-Optimized OS /root is read-only, so docker login failed ("mkdir /root/.docker: read-only file system") and the image pull was denied as unauthenticated. The new startup script was also pushed to the VM metadata by hand (gcloud compute instances add-metadata) since 05-update.ps1 does not do that.

## Build
Built from a clean worktree of HEAD (894cc5e) with Hangar_model.stl copied in, so uncommitted edits in the main folder were not deployed. Cloud Build 8ce9a457: SUCCESS, 1m9s. Worktree removed. VM reset twice (after build, after startup fix).

## Health
First boot after the fix returned HTTP 200 on http://34.122.83.14/. Note 04-health.ps1 itself reported NOT UP before the startup fix (pull denied).

## Small upload
Uploaded a 2x2x2 cube STL (trimesh box) via POST /jobs. Job f38d7950c9aa4f5ab820a9151cd14e24 reached status=done, no error. Wall time from upload to done: 386 s (about 6.4 min, includes 5 s poll steps).

Outputs downloaded via /jobs/<id>/files/<kind> (all HTTP 200): ply 17.9 MB, score 2.6 KB, run_log 18.5 KB, collision_log 17.4 KB, playback 43 KB, regions 1.7 KB, heatmap 5.1 MB, log 9.9 KB. The viewer link is /viewer/index.html?run=../runs/<id>&ply=1 (page itself returns 200; not opened in a browser).

## Not checked
No b787 upload. Not tested: browser viewer rendering, concurrent uploads (409 busy by design), 120 h uptime. Rule 6 needs the VM left running; teardown is 99-teardown.ps1 after judging.
