# Hosting plan: shareable STL-to-PLY link (live 120 h)

Status: plan only. Nothing deployed, no account made, nothing built. Written 2026-12-18.
Goal (D5 in `docs/design/submission_readiness.md`): judges open a link, upload an STL, download a PLY. The link must stay live 120 h after submission. The gate deadline estimate is 2026-12-20 19:20 UTC, so plan to be live from about 2026-12-20 until at least 2026-12-26 (120 h plus margin). Re-check the deadline on the gate page.

## What the app needs (read from `prototype/web/app.py`)

| Item | Fact |
|---|---|
| Server | FastAPI. Start: `uvicorn prototype.web.app:app --host 0.0.0.0 --port $PORT --workers 1`. |
| Job model | `POST` upload, runs `run_small.py --stl ... --output-dir ...` as a child process, client polls status, then downloads the PLY. One job at a time (second upload gets 409 with Retry-After). Job state lives in memory. |
| Env vars | `SMALL_WEB_JOBS_DIR`, `SMALL_WEB_MAX_BYTES` (default 50 MB), `SMALL_WEB_TIMEOUT_S` (default 3600), `SMALL_WEB_TTL_S` (default 24 h), `SMALL_WEB_MAX_FACES` (default 2 M), `SMALL_WEB_TOKEN` (optional), `SMALL_WEB_RUNNER_CMD`, `SMALL_WEB_SEED`, `SMALL_WEB_CONFIG`. |
| Needs on disk | `prototype/` plus `data/official/Hangar_model.stl` (config `paths.hangar_stl`). The object STL (`b787_10.stl`) is not needed: the object comes from the upload. |
| Download | Browser downloads the PLY from the same service. No email path exists, and none is needed. |
| Code change for hosting | None. Port comes from the CMD. Job dir comes from `SMALL_WEB_JOBS_DIR`. No patch file was needed, so none is in `deploy/`. |

Three points the host must tolerate:

1. A job runs for minutes to tens of minutes, as a child process, after the HTTP request has returned. The host must not freeze the CPU between requests. All four hosts below allow this.
2. Job state is in memory and files are on local disk. A restart loses running jobs. Local disk is enough: files are short-lived (24 h TTL).
3. One worker only. Do not scale to two instances: a second instance would not know the first one's jobs.

## RAM: how much does a full 787 job need

Not measured. `submission_readiness.md` says wall time and peak memory of a full uncapped run are NOT TESTED. Known facts:

- A capped run wrote a 591 MB PLY (`prototype/outputs/small_coverage_stop/cloud.ply`).
- Four parallel b787 runs hit `MemoryError` on this laptop.
- The 787 mesh is 5.3 MB. The hangar mesh is 1.7 MB. The ray tracer and the score step hold the cloud, a stitched copy and the sampled surface in memory.

My estimate: about 2 to 4 GB peak for one 787-size job, with the Python process, the mesh tree and numpy copies. This is a guess. Plan for 4 GB as the floor and 8 GB as the safe size. Measure before you choose: run a 100-view job under `/usr/bin/time -v` (Linux) and read "Maximum resident set size". The `t5_end_to_end.csv` plan already lists a `peak_ram_gb` column.

Also check disk: a 591 MB PLY per job, times the jobs kept for 24 h. Give the host at least 5 GB of free disk, or lower `SMALL_WEB_TTL_S` to 3600.

## Hosts compared

Prices are USD, read from each host's docs on 2026-12-18, unless marked "from memory". Cost for 120 h is for 5 days of always-on use.

| | Hugging Face Spaces (Docker) | Fly.io Machines | Render web service | Small cloud VM (Hetzner, DigitalOcean) |
|---|---|---|---|---|
| Plan needed | Creating a Docker Space needs a paid plan (PRO, from memory $9/month). | Free plan gives $5 usage a month with a card. More use is billed. | Free plan exists. It cannot do this job (see below). | Pay as you go. |
| RAM / CPU | CPU Basic: 2 vCPU, 16 GB RAM. CPU Upgrade: 8 vCPU, 32 GB. | You choose. `shared-cpu-2x` 2 GB, or add RAM at $6/GB/month. `performance-2x` 4 GB. | Free: 512 MB (from memory). Paid plans 512 MB to 4 GB and up (from memory). | You choose. A 4 GB / 2 vCPU box is a few dollars a month (from memory). |
| Disk | 50 GB, not persistent. | Machine root disk. Volume $0.15/GB/month if wanted. | Ephemeral. Persistent disk on paid plans only. | 40 GB or more on the VM. |
| Max job runtime | No job limit stated for a running Space. The app's own child process runs on. | No limit on a running Machine. | No limit on a paid instance for a background child process. The free instance spins down after 15 min of no traffic. | No limit. |
| Idle / sleep | CPU Basic sleeps after 48 h without visitors. Paid (upgraded) hardware never sleeps by default. | Always on if auto-stop is off (`auto_stop_machines = false`, `min_machines_running = 1`). | Free: spins down after 15 min idle, about 1 min to wake, and local files are lost. Paid: always on. | Always on. |
| 120 h cost | CPU Basic: $0 hardware but sleeps after 48 h idle, so a judge may hit a cold start. CPU Upgrade 32 GB: $0.03 x 120 = $3.60. Plus the PRO fee. | `shared-cpu-2x` with 8 GB: $13.39 + 6 GB x $6 = $49.39/month, about $8.1 for 5 days. With 4 GB: about $25/month, about $4.1. Per-second billing. | Free: not usable. A 4 GB paid plan is about $85/month (from memory), about $14 for 5 days. | About $1 to $3 for 5 days on a 4 to 8 GB hourly-billed box (from memory). |
| Background job + download | Yes. Child process plus HTTP download work. Restart or rebuild loses the job. | Yes. Same. | Yes on a paid plan. | Yes. |
| Setup effort | Low. Push a repo with this Dockerfile. Must listen on 7860. | Low to medium. `fly launch`, one `fly.toml`, a card on file. | Low. Connect a Git repo or image. | Medium. You own the OS, TLS and restarts. |
| Docs | [Spaces overview](https://huggingface.co/docs/hub/spaces-overview), [Spaces GPU/sleep/billing](https://huggingface.co/docs/hub/spaces-gpus), [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker) | [Pricing](https://docs.fly.io/about/pricing), [Autostop](https://docs.fly.io/launch/autostop-autostart.md) | [Free instances](https://render.com/docs/free), [Pricing](https://render.com/pricing) | [Hetzner Cloud](https://docs.hetzner.com/cloud/), [DigitalOcean Droplets](https://docs.digitalocean.com/products/droplets/) |

Items marked "from memory" were not confirmed on the docs pages. Check the price page before you pay.

Render free is ruled out: 512 MB RAM cannot hold a 787 job, and the idle spin-down loses the files. The fetched Render page confirms the 15-minute spin-down and the loss of local files.

## Recommendation

**Primary: Fly.io, one `shared-cpu-2x` Machine with 8 GB RAM, always on.**

- Always on by setting, not by a plan tier. No 48 h sleep rule.
- 8 GB covers the 2 to 4 GB estimate with room for a second large PLY on disk.
- About $8 for 120 h, billed by the second. You can stop it the minute the window ends.
- Same Docker image as the other hosts.
- Cost: a card on file, and an account. The $5 free usage does not cover it.

**Fallback: Hugging Face Spaces, Docker SDK, CPU Basic (16 GB).**

- Most RAM for the least money, and a stable `*.hf.space` URL.
- Risks: needs the PRO plan to create a Docker Space. CPU Basic sleeps after 48 h idle. For a 120 h window, set the hardware to "CPU Upgrade" (about $3.60 for 120 h) so it never sleeps.
- Space repo is public by default. The Dockerfile copies only `Hangar_model.stl`, but the Space repo itself holds `prototype/` code. Check that is allowed. A "protected" Space hides the source but needs PRO.

A plain VM is a good third choice if you want the lowest cost and can keep an SSH session and a restart script.

## Open risks (apply to every host)

- Peak RAM is unmeasured. A job that dies with `MemoryError` shows the judge a failed run. Measure first.
- Wall time of a full run is unmeasured. The gate may have a 30 min limit (X4). The app's own timeout is 3600 s. A timeout currently gives no partial PLY (readiness doc: "graceful partial PLY on timeout" is not tested).
- `Hangar_model.stl` is an official asset. The readiness doc lists "may gated assets be redistributed" as an open decision. If not allowed, mount or download it at start (`scripts/fetch_official.py`) instead of `COPY`.
- `embreex` is the fast ray backend on Linux. If its wheel is missing for the image, trimesh falls back to a slow rtree ray tracer. Check the build log, and time one job.
- The Dockerfile was not built. First build may need a missing apt package. Fix on first run.
- Judges may upload at the same time: the second gets 409. That is by design. Say so on the page.

## Files in this folder

| File | Use |
|---|---|
| `deploy/Dockerfile` | Python 3.12 slim image. Installs pinned deps, copies `prototype/` and `Hangar_model.stl`, runs as user 1000, listens on `$PORT` (default 8787). |
| `deploy/requirements.txt` | Versions copied from `.venv` on 2026-12-18. `pyembree` is replaced by `embreex` (Linux wheels). `pytest` left out. |
| `deploy/.dockerignore` | Allow-list: drops everything except `prototype/` (minus `outputs`, `experiments`, `tests`) and `Hangar_model.stl`. So `data/official/b787_10.stl`, `scan.ply`, the BOM PDF, `.venv` and outputs never enter the image. |
| `deploy/Dockerfile.dockerignore` | Copy of the above. BuildKit uses it when the build is `-f deploy/Dockerfile .`. |

## Run / deploy checklist

Do these in order. Stop at any failure.

**A. Before any host (local, about 30 min)**

1. Confirm the gate deadline on the challenge page. Write down the end of the 120 h window.
2. Decide the `Hangar_model.stl` question (see risks).
3. Run a 100-view job on the real 787 STL. Record wall time and peak RAM. Set the host RAM from that number (4 GB floor).
4. Run tests: `.venv\Scripts\python -m pytest prototype/web/tests prototype/tests/test_boundaries.py -q`.
5. Build the image from the repo root: `docker build -f deploy/Dockerfile -t hangar-small .`
6. Check the image holds no object STL: `docker run --rm hangar-small ls -R /app/data` shows only `Hangar_model.stl`.
7. Run it: `docker run --rm -p 8787:8787 hangar-small`. Open `http://localhost:8787`, upload a small cube STL, download the PLY.
8. Upload the real 787 STL. Check the PLY opens in MeshLab or CloudCompare.

**B. Deploy to Fly.io (primary)**

1. Make a Fly account and add a card. This spends money: get the owner's go first.
2. `fly launch --no-deploy --dockerfile deploy/Dockerfile --name <app>` from the repo root.
3. In `fly.toml` set: `internal_port = 8787`, `auto_stop_machines = false`, `min_machines_running = 1`, and a `[[vm]]` block with `size = "shared-cpu-2x"` and `memory = "8gb"`.
4. `fly deploy`. Wait for the health check on `GET /`.
5. Do not set `SMALL_WEB_TOKEN` for a public judge link. If you do, give the judges the token.
6. Upload the cube STL and the 787 STL through the public URL. Download both PLYs.

**C. Deploy to Hugging Face Spaces (fallback)**

1. New Space, SDK Docker. Needs PRO.
2. Put the `Dockerfile` at the Space repo root, with the front matter `app_port: 7860` in its `README.md`. Set variable `PORT=7860` in Settings.
3. Copy `prototype/`, `data/official/Hangar_model.stl` and `deploy/requirements.txt` to the same paths in the Space repo.
4. Settings: set hardware to CPU Upgrade (never sleeps), or set a long custom sleep time.
5. Same upload test as B6.

**D. During the 120 h window**

1. Add an uptime monitor on `GET /` (any free pinger, 5 min interval).
2. Re-test with a cube STL at +24 h, +72 h and +119 h.
3. Check disk use and the job list once a day. Old jobs go after 24 h (`SMALL_WEB_TTL_S`).
4. If the app hangs or restarts, redeploy the same image tag. Keep the tag and git commit in `docs/submission/hosting_runbook.md`.

**E. After the window**

1. Stop the Machine or Space (`fly apps destroy <app>`, or pause the Space). This undoes the spend.
2. Delete uploads. Rotate or remove any token.
3. Note the final cost in the runbook.

## Build status

not built: no docker (checked 2026-12-19: docker is not installed on this host, so docker build -f deploy/Dockerfile . was not run). CI file: .github/workflows/ci.yml (not pushed; no git remote).
