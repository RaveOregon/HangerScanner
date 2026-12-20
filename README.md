# Hangar Scan: STL in, stitched PLY out

Items marked **[TODO]** are still open. Commands were checked with `--help` or by reading the code. No mission was run to write this.

**Live demo:** http://34.122.83.14/ (upload an STL, get a stitched PLY).

## 1. What the system is

A simulated crane-and-ground-robot scanner for the GMR Hangar Scan Challenge. A hangar-ceiling crane carries two fine-scan sensors on a head. Four low ground robots carry fine-scan sensors for the underside of the object. A fixed laser scanner and a crane tracker give the world frame (candidate layout H: 13 perception sensors, 14 if the 6DoF target counts, under the limit of 20). Hardware products are **not final**. Sensor numbers in the config come from datasheets and some are marked `assumed`.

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

One command:

```powershell
.venv\Scripts\python prototype/run_small.py --stl path\to\object.stl --output-dir out --seed 11
```

```bash
.venv/bin/python prototype/run_small.py --stl path/to/object.stl --output-dir out --seed 11
```

- `--stl PATH` runs the mission on that STL. It copies the config to a per-run file and sets the object path there.
- Defaults: `--config prototype/config/small.json`, `--mode continuous`, `--planner coverage`, `--object b787_10` (ignored with `--stl`), no view cap, no mission time cap. Use `--mode stop_and_go` for the other mode. `--stl` needs `--output-dir` and writes `config_used.json` there. Run `prototype/run_small.py --help` for the other flags.
- Smoke test: add `--max-views 12 --max-rays 3000`.
- Run time is long for a large object. A full 787 run is not yet timed. **[TODO: add measured wall time and peak RAM.]**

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

Each job runs `run_small.py --stl <job>/input.stl --output-dir <job>/out --seed 11 --config prototype/config/small.json` as a child process. One job at a time. A second upload gets `409` with `Retry-After`. Job state is in memory. Old jobs are deleted after 24 h.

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

- Run config: `prototype/config/small.json` (layout, sensors, crane, ground bots, paths). Other layouts: `prototype/config/medium.json`, `medium_h.json`.
- Sensor models with datasheet links and field status (`sourced` or `assumed`): `prototype/config/sensor_models.json`. Every sensor is still `selected: false` and many prices are null. **[TODO: freeze the choice.]**
- BOM: `docs/submission/bom_h_draft.md` and `.pdf` (layout H), `bom_draft.md` and `.pdf` (earlier). Prices marked `[E]` are estimates.

## 8. Known limits

- This is a design prototype. Hardware is not final and the BOM is a draft.
- **787 results — Layout H is NO-GO.** The stop-and-go run in `prototype/outputs/step5_b787_medium_h/` used the object mesh to reject views and routes (`oracle: true`). Section 6 describes the required boundary. This run crossed it. Its sampled coverage of **60.6% at 3 mm and 75.2% at 100 mm** does not qualify. The scorer reported zero floor-contact samples, so the coverage denominator still needs verification.
- The earlier Small 787 attempt (59 coarse views, 0.28% at 3 mm) was incomplete. The separate cube smoke scores (68.3% / 85.5%) apply only to that cube.
- Qualifying submit run (server run 8, exit 0, 0 unplanned contacts, 672 crane views; crane routing through unseen space is still the open limit, 250 of 3,105 views unroutable): coverage within 3 mm 16.55% and within 100 mm 20.56%.
- H modeled 26.1 h of travel and stops, 26.3 h with overhead. The earlier 37–47 min continuous and roughly 170 min stop-and-go figures were estimates. See the [timing breakdown](docs/design/b787_time_breakdown.md). Qualifying modeled mission duration 1.39 h (83 min) including 300 s serial overhead (path 2258 s), hosted wall time 129.7 min, peak RAM 5.59 GiB (process peak working set sampled by run_small). Four parallel 787 attempts hit `MemoryError`. A timeout gives no partial PLY.
- H placed scans with noisy pose estimates. Registration was off. This supplies no measured tracker or SLAM accuracy.
- After mesh filtering, sampled object checks detected zero hits on 18,054 segments. The sampled separation check cannot establish continuous clearance. Unit separation, cable travel and the full collision audit remain open.
- No battery or charge model (rule R3).
- No real robot model files (URDF, MJCF, USD). The crane head is a placeholder cylinder. The viewer shows point clouds, not robots.
- The STL has no unit or placement check. A file in mm, or one not sitting on the floor, can make the search fail.
- Raycast sensors run at reduced pixel grids unless `--max-rays` is raised.
- Dockerfile and hosted link are not built or tested. The web app waits on safe routes.
- Licence: all rights reserved, with judging permission (`LICENSE`). Third-party libraries and model assets are in `THIRD_PARTY.md`. AI tools used are in `docs/provenance.md`.
