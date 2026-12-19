# Hosting runbook: STL-to-PLY web link

Status: nothing is deployed. No host is chosen, no account exists, no money is spent. Host options and prices are in `deploy/HOSTING.md`. This file is how to start the app, what it needs, and what was measured.

## Start command

Local (Windows, repo root):

    .venv\Scripts\python -m uvicorn prototype.web.app:app --host 127.0.0.1 --port 8787

Container (from `deploy/Dockerfile`):

    uvicorn prototype.web.app:app --host 0.0.0.0 --port ${PORT} --workers 1

Use exactly one worker. The app runs one job at a time and keeps job state in memory. A second upload while a job runs gets `409` with `Retry-After: 5`.

## Environment variables

| Name | Default | Meaning |
|---|---|---|
| `SMALL_WEB_JOBS_DIR` | `prototype/outputs/web_jobs` (Dockerfile: `/app/jobs`) | where uploads and outputs go |
| `SMALL_WEB_MAX_BYTES` | 50,000,000 | upload size cap, `413` above it |
| `SMALL_WEB_MAX_FACES` | 2,000,000 | triangle cap, `400` above it |
| `SMALL_WEB_TIMEOUT_S` | 3600 | job time limit, then the process tree is killed |
| `SMALL_WEB_TTL_S` | 86400 | finished job folders are deleted after this |
| `SMALL_WEB_TOKEN` | unset | if set, every route except `/` needs `Authorization: Bearer <token>` or cookie `small_token`. Leave unset for a public judge link. Set it at run time, never in the image. |
| `SMALL_WEB_SEED` | 11 | mission seed |
| `SMALL_WEB_CONFIG` | `prototype/config/small.json` | sensor and mission config |
| `SMALL_WEB_RUNNER_CMD` | run_small.py command | JSON list. `--no-truth-gate` and `--no-routing` are refused at start. |
| `PORT` | 8787 | container only |

## Where the hangar STL comes from

`prototype/config/small.json` points `paths.hangar_stl` at `data/official/Hangar_model.stl` (1.7 MB). The file is an official GMR asset. Get it with `scripts/fetch_official.py`, or copy it from a machine that has it. The Dockerfile copies only that file. Whether it may sit in a public repo or image is still an open decision (`deploy/HOSTING.md`, risks). The uploaded STL is the object. `data/official/b787_10.stl` is not needed on the host.

## Job timeout and cleanup

- Timeout: `SMALL_WEB_TIMEOUT_S`. On timeout the runner and its children are killed, status is `failed`, `error_code` is `timeout`.
- Cleanup: a sweeper runs every 60 s. It deletes job folders older than `SMALL_WEB_TTL_S` after they finish. It only touches direct children named like a 32-hex job id, never links, never the running job.
- Rejected uploads leave no folder.
- Shutdown kills any running runner.
- After a restart, job status is gone (memory only). Old folders are removed later by folder age.

## Upload checks (tests: `prototype/web/tests/test_web_bad_uploads.py`)

Rejected with `400`: wrong extension, non-STL bytes with an `.stl` name, empty or tiny file, binary header that lies about the triangle count, ASCII garbage, zero triangles, NaN coordinates, flat mesh, too many triangles. Rejected with `413`: over the size cap. The client file name never reaches disk (stored as `input.stl`). Binary STL with `solid` in its header is accepted. No hole was found in `app.py`, so it was not changed.

## Measured: one small job

Command: `.venv\Scripts\python prototype/web/measure_job.py` on 2026-12-19. It starts the real server, uploads a 0.5 m cube (12 triangles, 684 bytes), runs `run_small.py` with `--max-views 20 --max-rays 3000`, and samples the working set of the whole process tree (server plus runner) every 0.1 s.

| Item | Value |
|---|---|
| Status | done |
| Job wall time | 9.3 s (client saw 11.1 s) |
| Idle server RAM | 56 MB |
| Peak RAM, whole tree | 321 MB |
| PLY size | 57,656 bytes |

The peak is a floor, because sampling can miss a spike shorter than 0.1 s. This job is capped at 20 views and 3,000 rays per view. The web default has no view cap.

## What to watch for 120 hours

- Link answers: `GET /` returns `200`. Check every few hours.
- Real job: upload a small cube at +24 h, +72 h and +119 h. Download the PLY.
- Disk: job folders should disappear after 24 h. Watch the jobs folder size.
- RAM: host must stay under its limit. A killed process shows as a `failed` job with `runner exit` and no PLY.
- Sleep or restart: free tiers may sleep the app. Use a host that stays on (see `deploy/HOSTING.md`).
- Judge uploads two files at once: the second gets `409`. This is by design. Say so on the page or in the README.
- Time: the host clock and the deadline. Re-check the gate time.

## Still unknown for a 787-sized job

- Peak RAM. The 787 STL is 5.4 MB (about 107,000 triangles at 50 bytes each). Nobody has run it through the web path. The plan assumes 2 to 4 GB. Four parallel 787 runs hit `MemoryError` on this machine, so one job is safe and two are not.
- Wall time with no view cap. The 5 s crane settle and 4,624 crane views suggest hours (`docs/design/small_round2_review.md` estimates about 3.2 h). The default timeout is 3,600 s, so a full 787 job would be killed. Raise `SMALL_WEB_TIMEOUT_S`, or cap views, and tell judges what to expect.
- Whether the Linux `embreex` wheel installs. Without it ray tracing is slow.
- Whether a full uncapped run on a cube finishes in reasonable time. Only the 20-view run was measured.
- The 100-view 787 run in `deploy/HOSTING.md` step 3 is the next measurement. It was not run here (no 787, one process at a time).
