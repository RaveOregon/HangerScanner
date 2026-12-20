# Hangar Scan: STL in, stitched PLY out

Items marked **[TODO]** are still open. Commands were checked with `--help` or by reading the code. The 787 numbers come from run 9b (runs 8 and 6b are earlier runs).

**Live demo:** http://34.122.83.14/ (upload an STL, get a stitched PLY).

## 1. What the system is

A simulated crane-and-ground-robot scanner for the GMR Hangar Scan Challenge. A hangar-ceiling crane carries four fine-scan sensors on one rigid head. Five low ground robots carry six fine-scan sensors for the underside of the object. Laser scanners (one searches, two more ride ground carriers) give the world frame and most of the 3 mm detail, and a crane tracker gives the crane pose (candidate layout H with scanner points in the cloud: 15 perception sensors, 16 if the 6DoF target counts, under the limit of 20). Sensor numbers in the config come from datasheets and some are marked `assumed` in `prototype/config/sensor_models.json`.

You give it one STL of an unknown object. It searches from simulated sensor returns only, plans views, simulates the captures with noise, stitches them with estimated poses in one world frame, and writes one PLY. The STL is read only by the simulator, the collision check and the scorer.

## 2. Install

Python 3.12. Run from the repo root.

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r deploy/requirements.txt
```

Linux / macOS:

```bash
sudo apt-get install -y libspatialindex-c6 libgomp1   # Debian/Ubuntu; needed by rtree and numpy wheels
python3.12 -m venv .venv
.venv/bin/python -m pip install -r deploy/requirements.txt
```

`deploy/requirements.txt` is pinned. It holds `fastapi`, `uvicorn`, `python-multipart`, `starlette`, `pydantic`, `numpy`, `scipy`, `trimesh`, `rtree`, `shapely`, `networkx`, `lxml`, `pillow` and `embreex`. The repo-root `requirements.txt` adds `psutil`, `reportlab` and `pytest` for the prototype extras and tests.

**embreex (pyembree):** it is the fast ray tracer. If no wheel exists for your Python or OS, trimesh falls back to a much slower rtree tracer. A full mission may then take hours. Check with `.venv/bin/python -c "import embreex"`. Use Linux x86-64 or Windows x86-64 with Python 3.12 to get the wheel. **[TODO: confirm wheel on a clean Linux box.]**

Docker alternative: `docker build -f deploy/Dockerfile -t hangar-small .` then `docker run --rm -p 8787:8787 hangar-small`. The image was built with Cloud Build for the live demo (see `docs/design/gcp_deploy_check.md`). The gated official STL is not in git.

## 3. Get the hangar STL

The simulator loads `data/official/Hangar_model.stl` (config key `paths.hangar_stl`). It is an organizer asset and is **not** in this repo. Download it with your own participant login:

```powershell
$env:HSC_ID = "<your participant id>"
$env:HSC_EMAIL = "<your email>"
.venv\Scripts\python scripts\fetch_official.py
```

(Linux: `export HSC_ID=... HSC_EMAIL=...` then `.venv/bin/python scripts/fetch_official.py`.) The script takes no options. Without both variables it stops with "Set HSC_ID and HSC_EMAIL first." It writes into `data/official/`. It does not start the 48-hour window and stores no credentials.

The object STLs (for example `b787_10.stl`) never ship with this repo. You supply the STL you want to scan.

## 4. Run a mission on any STL

Entry setup (run 9b: layout H, scanner points in the cloud, continuous mode, seed 11). One command:

```powershell
.venv\Scripts\python prototype/run_small.py --stl path\to\object.stl --output-dir out --seed 11 --config prototype/config/medium_h_tls.json --mode continuous
```

```bash
.venv/bin/python prototype/run_small.py --stl path/to/object.stl --output-dir out --seed 11 --config prototype/config/medium_h_tls.json --mode continuous
```

The result is `out/cloud.ply`, the stitched PLY. `out/config_used.json` of run 9b is in `prototype/outputs/server_b787_run9b/`, with `run_log.json` and `score.json`. The scanner stations, second search, tracker pose and camera mode are set inside `medium_h_tls.json`, so no other flag is needed. Needs `data/official/Hangar_model.stl` (section 3).

Fast demo (small config, 7 sensors, much shorter run, for a small object): drop `--config` and `--mode`, and add `--max-views 12 --max-rays 3000` for a smoke test.

- `--stl PATH` runs the mission on that STL. It copies the config to a per-run file and sets the object path there.
- Defaults when a flag is left out: `--config prototype/config/small.json`, `--mode continuous`, `--planner coverage`, `--object b787_10` (ignored with `--stl`), no view cap, no mission time cap. Use `--mode stop_and_go` for the other mode. `--stl` needs `--output-dir` and writes `config_used.json` there. Run `prototype/run_small.py --help` for the other flags.
- Smoke test: add `--max-views 12 --max-rays 3000`.
- Run time is long for a large object. A full 787 run (run 9b) took 106.2 min wall time on a 4-vCPU VM with 16 GB RAM, with a process peak of 5.67 GiB. Run 8 took 129.7 min on a 2-vCPU VM with 7.76 GiB RAM (peak 5.59 GiB). Use a machine with 8 GB or more.

Outputs land in `--output-dir`:

| File | What |
|---|---|
| `cloud.ply` | The stitched point cloud, one world frame. |
| `run_log.json` | Planned and captured view counts (crane and ground), timing, skipped views (`n_skipped_collision`), partial flag and reasons. Written even on error. |
| `collision_log.json` | One event per contact (time, unit, part, other body, clearance, position), from the truth-side audit `prototype/collision_log.py`. A summary event is also appended to `run_log.json`. |
| `score.json` | Our local stand-in for the judge: coverage at 3 mm and 100 mm, RMS. |

**Collision log:** written next to `cloud.ply` by `run_small.py`. A failure of the audit never fails the run.

Exit codes: 0 ok, 2 target not found, 4 runner error, 10 unsafe route.

Score a saved cloud without re-running: `prototype/score_run.py --cloud CLOUD --object-stl STL --out OUT` (bounded memory). Run `--help` for the other options.

## 5. Web app: upload an STL, download a PLY

Start (from the repo root):

```powershell
.venv\Scripts\python -m uvicorn prototype.web.app:app --port 8787
```

Open `http://127.0.0.1:8787/`. Choose an STL (max 50 MB, 2 M faces), press upload. The page polls the job and shows links to the PLY, `run_log.json`, `score.json` and the log. `/viewer` shows the run in a 3D point-cloud viewer.

API: `POST /jobs` (file upload, returns `job_id`), `GET /jobs/{id}` (status), `GET /jobs/{id}/files/{ply|score|run_log|log}`.

The live link runs `prototype/config/medium_h_tls.json`, the same config as run 9b. Each job runs `run_small.py --stl <job>/input.stl --output-dir <job>/out --seed 11 --config prototype/config/medium_h_tls.json --mode continuous` as a child process. Set `SMALL_WEB_CONFIG` to change the config. One job at a time. A second upload gets `409` with `Retry-After`. Job state is in memory. Old jobs are deleted after 24 h.

Settings (environment): `SMALL_WEB_JOBS_DIR`, `SMALL_WEB_MAX_BYTES`, `SMALL_WEB_TIMEOUT_S` (default 3600), `SMALL_WEB_TTL_S`, `SMALL_WEB_MAX_FACES`, `SMALL_WEB_TOKEN` (optional bearer token), `SMALL_WEB_SEED`, `SMALL_WEB_CONFIG`. Hosting notes: `deploy/HOSTING.md`.

## 6. The truth boundary

The object STL is the answer key. Autonomy must never see it.

| May read the object STL | Never read it |
|---|---|
| Simulator (`prototype/simcore`, ray casting) | Planner (`prototype/planner`, `coverage_planner.py`, `search_*.py`, `paths.py`) |
| Collision / clearance check (truth side) | Registration and stitching (`prototype/estimation`) |
| Scorer (`score_run.py`, `chunk_score.py`) | Cloud generation and PLY export |

Every PLY point comes from a simulated sensor measurement. The stitcher receives **estimated** poses only. `actual_pose` is dropped before stitching. The hangar STL is the map and may be read everywhere.

Enforced by `prototype/tests/test_boundaries.py`, an AST import and name check:

```powershell
.venv\Scripts\python -m pytest prototype/tests/test_boundaries.py
```

The test covers `estimation/` and `planner/`. The top-level planner files are not all in its list yet, and `integration.py` holds both simulator and autonomy calls. **[TODO: extend the test to those files; add a runtime file-access trace.]**

## 7. Sensor config and BOM

- Sensor configuration file for the judges: `docs/submission/sensor_config_draft.json` (final despite the file name). For each of the 15 sensors of the entry (3 Leica RTC360, 1 Hesai XT32, 1 Leica AT960-XR with a T-Mac target, 10 Photoneo MotionCam-3D Color M+) it gives field of view, range, resolution, noise and a datasheet link.
- Run config of the entry: `prototype/config/medium_h_tls.json` (layout H with scanner points in the cloud: sensors, crane, ground bots, scanner stations, paths). Fast demo config: `prototype/config/small.json`. Other layouts: `medium.json`, `medium_h.json`.
- Sensor models with datasheet links and field status (`sourced` or `assumed`): `prototype/config/sensor_models.json`. This is the simulator's model table. The final product choice and the datasheet links for the entry are in `docs/submission/sensor_config_draft.json`.
- BOM: `docs/submission/bom_h_draft.md` and `.pdf` (layout H), `bom_draft.md` and `.pdf` (earlier). Prices marked `[E]` are estimates.

## 8. Known limits

- This is a design prototype. BOM prices are estimates and dealer figures, not quotes.
- **787 results.** The entry is run 9b (qualifying: exit 0, 0 unplanned contacts, 0 truth flags, `acceptance.json` QUALIFYING). An older saved stop-and-go run in `prototype/outputs/step5_b787_medium_h/` used the object mesh to reject views and routes (`oracle: true`). It crossed the boundary in section 6 and does not qualify. Its 60.6% and 75.2% figures are not the entry's score.
- The earlier Small 787 attempt (59 coarse views, 0.28% at 3 mm) was incomplete. The separate cube smoke scores (68.3% / 85.5%) apply only to that cube.
- Qualifying submit run (run 9b, exit 0, 0 unplanned contacts, 672 crane views, 2,853 camera viewpoints): coverage within 3 mm 43.45% and within 100 mm 81.51%. Down-facing surface: 49.6% and 92.2%. Up-facing: 24.2% and 57.6%. The laser scanner points now go into the cloud and do most of the 3 mm work: 3 search stations plus 9 extra ground stations on 3 carriers (the search scanner and 2 more). The cameras fill gaps. The camera path is the same as run 8, which scored 16.55% and 20.56% without scanner points (earlier run, kept for the record; run 6b scored 2.70% and 4.13%). Limits: the crane cannot reach aft of x = -9.5 m (roof beams; 548 m2, about 26% of the aircraft), 250 of 3,105 in-reach views were unroutable over unseen space, and the weakest regions are htail_upper (0.9% at 3 mm, 22.7% at 100 mm), fin (22.9% at 3 mm) and wing_upper (55.0% at 100 mm). Details: [tls_in_cloud.md](docs/design/tls_in_cloud.md), [run9_coverage_fix.md](docs/design/run9_coverage_fix.md). Future work, not in the entry: [crane_tls_v2.md](docs/design/crane_tls_v2.md), [corner_search.md](docs/design/corner_search.md), [run9_probe_nn.md](docs/design/run9_probe_nn.md).
- Run 9b mission time 89.1 min in simulation (5,347 s = path 2,258 s + sweep and probe 2,402 s + 300 s serial overhead + 19 s replan + 368 s for the 9 ground scanner stops, 3 carriers in parallel; run 8 was 4,986 s by the same sum). Run 9b ran on its own 4-vCPU, 16 GB VM, not on the public link: wall time 106.2 min, peak RAM 5.67 GiB (process peak working set 5,810 MB). Run 8: hosted wall time 129.7 min, 5.59 GiB. The earlier 37-47 min, 170 min and 26.1 h figures were estimates or an older run and are not results. Four parallel 787 attempts hit `MemoryError`. A timeout gives no partial PLY.
- Run 9b placed scans with simulated pose estimates (tracker and TLS-target noise models). Registration was on for the camera scans (18,675 blocks, 4 failed). The scanner blocks use the estimated station pose and are not registered. Scanner returns carry 0.4 mm range noise and 18 arcsec angle noise, and hangar returns are removed against the empty-hangar survey (5 cm). Point-to-mesh RMS is 0.99 mm (run 8: 0.68 mm). This supplies no measured tracker or SLAM accuracy.
- Run 9b's collision audit logged 0 unplanned contacts over the full planned camera path (10 planned: ground wheels on the floor; 0 with the object, the hangar or another unit). Minimum head-to-object clearance 0.478 m, minimum unit separation 0.48 m (same camera plan as run 8). The 9 ground scanner stops are not in the audited path and are not checked against the other units. The checks are sampled. The crane arm, tracker, ground arms and cable sway are not modeled.
- No battery or charge model (rule R3).
- No real robot model files (URDF, MJCF, USD). The crane head is a placeholder cylinder. The viewer shows point clouds, not robots.
- The STL has no unit or placement check. A file in mm, or one not sitting on the floor, can make the search fail.
- Raycast sensors run at reduced pixel grids unless `--max-rays` is raised.
- The live link runs `medium_h_tls.json`. The Dockerfile has not been re-run for this config. The web app waits on safe routes.
- Licence: all rights reserved, with judging permission (`LICENSE`). Third-party libraries and model assets are in `THIRD_PARTY.md`. AI tools used are in `docs/provenance.md`.
- Design ideas were informed by studying public entries; no code was copied (Rule 12).
