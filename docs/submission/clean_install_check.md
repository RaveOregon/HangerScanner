# Clean install check

Date: 2026-12-19. Host: Windows x86-64, PowerShell.

## Result

A fresh venv installed from the repo-root `requirements.txt`. The README smoke run on a 1 m cube wrote a PLY and `run_log.json`. Web tests passed (37). Boundary tests had 1 fail on a missing package; after a fix to `requirements.txt` they passed (270).

## Environment

- Python 3.12.16 (CPython, win_amd64). `py -3.12` is NOT available on this host: the `py` launcher lists only 3.14. The venv was made with `uv venv --python 3.12 --seed .venv_clean`.
- The bundled Python in `C:\Program Files\KiroCrew\...\python.exe` has no `ensurepip`, so `python -m venv` made a venv without pip. That is a host quirk, not a repo bug.
- `.venv_clean/` was added to `.gitignore`. The venv was deleted after the check.

## Install

`.venv_clean\Scripts\python -m pip install -r requirements.txt`: success, about 97 s, all wheels (no compile). `embreex 4.4.0.post1` has a Windows cp312 wheel and imports. Installed set matches the pins (numpy 1.26.4, scipy 1.17.1, trimesh 3.23.5, shapely 2.2.0, fastapi 0.168.3, etc.). Unpinned extras resolved to psutil 7.2.2, reportlab 5.1.3, pytest 9.2.0.

Missing package found: **`websockets`**. `prototype/experiments/edge_check.py` imports it. It was not in `requirements.txt`, so `test_boundaries.py::test_module_imports[prototype/experiments/edge_check.py]` failed. Fix applied: added `websockets` (unpinned, in the extras block; resolved to 17.4). No other package failed or was missing.

## Commands that worked

```powershell
uv venv --python 3.12 --seed .venv_clean
.venv_clean\Scripts\python -m pip install -r requirements.txt
.venv_clean\Scripts\python -c "import trimesh;b=trimesh.creation.box((1,1,1));b.apply_translation((0,0,0.5));b.export(r'cube.stl')"
.venv_clean\Scripts\python prototype/run_small.py --stl cube.stl --output-dir out --seed 11 --max-views 12 --max-rays 3000
.venv_clean\Scripts\python -m pytest prototype/web/tests -q
.venv_clean\Scripts\python -m pytest prototype/tests/test_boundaries.py -q
```

## Smoke run (cube, 12 views)

Exit code 0. Wall time about 18 s (runtime_s 9.0). Output files in `--output-dir`:

| File | Bytes |
|---|---|
| cloud.ply | 256,527 |
| run_log.json | 17,009 |
| score.json | 2,497 |
| collision_log.json | 10,531 |
| config_used.json | 34,608 |
| heatmap.json | 4,956,480 |
| playback.json | 26,272 |
| regions.json | 1,788 |

The run used `data/official/Hangar_model.stl`. That file is gitignored, so a judge must fetch it first (README section 3).

## Tests

| Target | Result |
|---|---|
| `prototype/web/tests` | 37 passed, 1 warning |
| `prototype/tests/test_boundaries.py` | first run 269 passed, 1 failed (websockets); after fix 270 passed |

The one warning is a trimesh `pkgutil.find_loader` deprecation. It is harmless on 3.12.

## README steps that were wrong or need a change

1. Section 2 says `py -3.12 -m venv .venv`. On a host without 3.12 in the launcher this fails. Suggest adding: "or `uv venv --python 3.12 --seed .venv`".
2. Section 2 installs `deploy/requirements.txt`, but the tests need the root `requirements.txt` (adds pytest, psutil, reportlab, websockets). Suggest: for tests use the root file. The README does say the root file adds extras, but the install commands do not use it.
3. Section 2 says root adds `psutil`, `reportlab`, `pytest`. It now also adds `websockets`.
4. `deploy/requirements.txt` was not installed here. Not tested. It has no `websockets`, so the Docker image cannot run `edge_check.py` (an experiment, not needed for a run).
5. Section 3: the hangar STL is needed even for the cube run. State plainly that `run_small.py` fails without it. Not tested without it.
6. The smoke command works as written when `--stl` points at a valid STL.

## Not checked

Linux/macOS install, Docker build, the web server started by hand (only its tests), `deploy/requirements.txt`, run without the hangar STL. Memory was kept low: one process at a time, no 787.