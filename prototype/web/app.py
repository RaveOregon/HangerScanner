"""Local web shell for the Small runner.

    .venv/Scripts/python -m uvicorn prototype.web.app:app --port 8787

Runner is pluggable: set SMALL_WEB_RUNNER_CMD to a JSON list. Placeholders
{stl} {out} {job_dir} {python} are substituted per argument (no shell).
Default runs prototype/run_small.py with --stl {stl} --output-dir {out}.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import unquote

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIR = ROOT / "prototype" / "viewer"
JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
ARTIFACTS = {"ply": "cloud.ply", "score": "score.json", "run_log": "run_log.json",
             "collision_log": "collision_log.json", "playback": "playback.json",
             "regions": "regions.json", "heatmap": "heatmap.json", "acceptance": "acceptance.json"}
# The web path runs the full mission on the upload: no --max-views cap, seed and config fixed by Settings.
DEFAULT_CMD = ["{python}", str(ROOT / "prototype" / "run_small.py"), "--stl", "{stl}", "--output-dir", "{out}",
               "--seed", "{seed}", "--config", "{config}", "--mode", "continuous"]
# Safety bypasses: never allowed in a web runner command, whoever configures it.
FORBIDDEN_FLAGS = ("--no-truth-gate", "--no-routing")
EXIT_REASONS = {2: "target not found", 3: "mission failed", 10: "unsafe route", 4: "runner error", 11: "not qualifying"}  # run_small.py exit codes


class Settings:
    def __init__(self, jobs_dir=None, runner_cmd=None, max_upload_bytes=None, timeout_s=None,
                 token=None, ttl_s=None, max_faces=None, cleanup_interval_s=60.0, seed=None, config=None):
        self.jobs_dir = Path(jobs_dir or os.environ.get("SMALL_WEB_JOBS_DIR") or ROOT / "prototype" / "outputs" / "web_jobs")
        env_cmd = os.environ.get("SMALL_WEB_RUNNER_CMD")
        self.runner_cmd = list(runner_cmd or (json.loads(env_cmd) if env_cmd else DEFAULT_CMD))
        bad = [a for a in self.runner_cmd for f in FORBIDDEN_FLAGS if a == f or a.startswith(f + "=")]
        if bad:
            raise ValueError(f"runner command may not contain {bad}")
        self.seed = int(seed if seed is not None else os.environ.get("SMALL_WEB_SEED") or 11)
        self.config = str(config or os.environ.get("SMALL_WEB_CONFIG") or ROOT / "prototype" / "config" / "medium_h_tls.json")
        self.max_upload_bytes = int(max_upload_bytes or os.environ.get("SMALL_WEB_MAX_BYTES") or 50_000_000)
        self.timeout_s = float(timeout_s or os.environ.get("SMALL_WEB_TIMEOUT_S") or 3600)
        self.token = token if token is not None else os.environ.get("SMALL_WEB_TOKEN") or None  # never hard-coded
        self.ttl_s = float(ttl_s or os.environ.get("SMALL_WEB_TTL_S") or 86400)
        self.max_faces = int(max_faces or os.environ.get("SMALL_WEB_MAX_FACES") or 2_000_000)
        self.cleanup_interval_s = cleanup_interval_s


def _valid_stl(head: bytes, size: int) -> bool:
    """Structural check only: ASCII 'solid' header, or binary size == 84 + 50*n."""
    if head[:5].lower() == b"solid":
        return size > 5
    if len(head) < 84:
        return False
    return size == 84 + 50 * int.from_bytes(head[80:84], "little")

def validate_mesh(path: Path, max_faces: int) -> dict:
    """Parse with trimesh and reject empty/degenerate/non-finite meshes. Raises ValueError."""
    import numpy as np
    import trimesh
    try:
        m = trimesh.load(str(path), file_type="stl", force="mesh", process=False)
    except Exception as e:
        raise ValueError(f"STL could not be parsed: {type(e).__name__}") from e
    if not isinstance(m, trimesh.Trimesh) or len(m.faces) == 0:
        raise ValueError("STL has no triangles")
    if len(m.faces) > max_faces:
        raise ValueError(f"STL has too many triangles ({len(m.faces)} > {max_faces})")
    v = np.asarray(m.vertices, dtype=float)
    if not np.isfinite(v).all():
        raise ValueError("STL has non-finite coordinates")
    ext = v.max(axis=0) - v.min(axis=0)
    if not (ext > 0).sum() >= 2 or float(m.area) <= 0:
        raise ValueError("STL is degenerate (zero area or flat line)")
    return {"faces": int(len(m.faces)), "extents": [float(x) for x in ext]}


def kill_tree(proc: subprocess.Popen) -> None:
    """Terminate the runner and its children (Windows: taskkill /T; POSIX: process group)."""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        pass

def create_app(settings: Settings | None = None) -> FastAPI:
    st = settings or Settings()
    jobs: dict[str, dict] = {}
    procs: dict[str, subprocess.Popen] = {}
    lock = threading.Lock()
    state = {"active": None, "stopping": False}  # one job at a time
    stop_evt = threading.Event()
    threads: list[threading.Thread] = []
    st.jobs_dir.mkdir(parents=True, exist_ok=True)
    jobs_root = st.jobs_dir.resolve()

    def job_dir(jid: str) -> Path:
        if not JOB_ID_RE.match(jid):
            raise HTTPException(404, "unknown job")
        return st.jobs_dir / jid

    def get_job(jid: str) -> dict:
        job_dir(jid)
        with lock:
            j = jobs.get(jid)
            if j is None:
                raise HTTPException(404, "unknown job")
            return dict(j)

    def update(jid, **kw):
        with lock:
            jobs[jid].update(kw)
            if kw.get("status") in ("done", "failed") and state["active"] == jid:
                jobs[jid]["finished"] = time.time()
                state["active"] = None  # free the slot in the same step the client sees the end

    def release(jid):
        with lock:
            if state["active"] == jid:
                state["active"] = None

    def run_job(jid: str, stl: Path, out: Path):
        d = st.jobs_dir / jid
        subs = {"stl": str(stl), "out": str(out), "job_dir": str(d), "python": sys.executable,
                "seed": str(st.seed), "config": st.config}
        t_start = time.time()
        update(jid, status="running", started=t_start)
        try:
            if state["stopping"]:
                raise RuntimeError("server shutting down")
            cmd = [a.format(**subs) for a in st.runner_cmd]
            kw = {"start_new_session": True} if os.name != "nt" else {}
            with open(d / "runner.log", "wb") as log:
                p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(ROOT), shell=False, **kw)
                with lock:
                    procs[jid] = p
                try:
                    p.wait(timeout=st.timeout_s)
                except subprocess.TimeoutExpired:
                    kill_tree(p)
                    update(jid, status="failed", error="timeout", error_code="timeout", returncode=p.returncode)
                    return
                finally:
                    with lock:
                        procs.pop(jid, None)
            if state["stopping"]:
                update(jid, status="failed", error="server shutdown", returncode=p.returncode)
                return
            ok = p.returncode == 0 and (out / ARTIFACTS["ply"]).is_file()
            code = None if ok else ("no_ply" if p.returncode == 0 else EXIT_REASONS.get(p.returncode, "runner_exit").replace(" ", "_"))
            err = None if ok else ("no cloud.ply produced" if p.returncode == 0 else
                                   f"runner exit {p.returncode}" + (f" ({EXIT_REASONS[p.returncode]})" if p.returncode in EXIT_REASONS else ""))
            update(jid, status="done" if ok else "failed", returncode=p.returncode, error=err, error_code=code)
        except Exception as e:  # runner missing, bad template, shutdown, etc.
            update(jid, status="failed", error=f"{type(e).__name__}: {e}", error_code="launch_error")
        finally:
            update(jid, finished=time.time(), wall_time_s=round(time.time() - t_start, 3))
            release(jid)

    def cleanup_once(now: float | None = None) -> list[str]:
        """Delete expired job dirs. Only direct children of jobs_dir named like a job id,
        never symlinks/junctions, never the active job."""
        now = time.time() if now is None else now
        removed = []
        for child in list(st.jobs_dir.iterdir()):
            jid = child.name
            try:
                if (not JOB_ID_RE.match(jid) or child.is_symlink() or not child.is_dir()
                        or child.resolve().parent != jobs_root):
                    continue
                with lock:
                    if state["active"] == jid:
                        continue
                    j = jobs.get(jid)
                    if j and j["status"] in ("queued", "running"):
                        continue
                    ts = (j or {}).get("finished") or child.stat().st_mtime
                    if now - ts < st.ttl_s:
                        continue
                    jobs.pop(jid, None)
                shutil.rmtree(child, ignore_errors=True)
                removed.append(jid)
            except OSError:
                continue
        return removed

    def sweeper():
        while not stop_evt.wait(st.cleanup_interval_s):
            cleanup_once()

    def shutdown():
        state["stopping"] = True
        stop_evt.set()
        with lock:
            running = list(procs.values())
        for p in running:
            kill_tree(p)
        for t in threads:
            t.join(timeout=15)

    @asynccontextmanager
    async def lifespan(_app):
        t = threading.Thread(target=sweeper, daemon=True)
        t.start()
        yield
        shutdown()

    app = FastAPI(title="Small web shell", lifespan=lifespan)
    app.state.cleanup_once = cleanup_once
    app.state.shutdown = shutdown

    @app.middleware("http")
    async def auth(request: Request, call_next):
        if st.token and request.url.path != "/":  # "/" is the static page; it holds no data
            sent = request.headers.get("authorization", "")
            sent = sent[7:] if sent.lower().startswith("bearer ") else unquote(request.cookies.get("small_token", ""))
            if not hmac.compare_digest(sent.encode(), st.token.encode()):
                return JSONResponse({"detail": "unauthorized"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    def index():
        return (Path(__file__).with_name("ui.html")).read_text(encoding="utf-8")

    @app.get("/runs/{jid}/{name}")
    def run_file(jid: str, name: str):
        """Run-folder view for the viewer: ?run=../runs/<jid> reads these three names only."""
        get_job(jid)
        if name not in ARTIFACTS.values():
            raise HTTPException(404, "unknown file")
        p = job_dir(jid) / "out" / name
        if not p.is_file():
            raise HTTPException(404, "not available yet")
        return FileResponse(p)

    @app.post("/jobs", status_code=202)
    async def create_job(file: UploadFile = File(...)):
        name = Path((file.filename or "").replace("\\", "/")).name
        if not name.lower().endswith(".stl"):
            raise HTTPException(400, "only .stl files accepted")
        jid = uuid.uuid4().hex
        with lock:  # admission: reserve the single slot before touching disk
            if state["stopping"]:
                raise HTTPException(503, "server shutting down")
            if state["active"]:
                raise HTTPException(409, f"busy: job {state['active']} is still running, try again later",
                                    headers={"Retry-After": "5"})
            state["active"] = jid
        d = st.jobs_dir / jid
        queued = False
        try:
            (d / "out").mkdir(parents=True)
            stl = d / "input.stl"  # fixed name: client filename never touches disk
            size, head = 0, b""
            with open(stl, "wb") as f:
                while chunk := await file.read(1 << 20):
                    size += len(chunk)
                    if size > st.max_upload_bytes:
                        raise HTTPException(413, "file too large")
                    if len(head) < 84:
                        head = (head + chunk)[:84]
                    f.write(chunk)
            if size == 0 or not _valid_stl(head, size):
                raise HTTPException(400, "not a valid STL")
            try:
                mesh = await run_in_threadpool(validate_mesh, stl, st.max_faces)
            except ValueError as e:
                raise HTTPException(400, str(e))
            with lock:
                jobs[jid] = {"job_id": jid, "status": "queued", "filename": name, "bytes": size,
                             "created": time.time(), "error": None, "mesh": mesh}
            t = threading.Thread(target=run_job, args=(jid, stl, d / "out"), daemon=True)
            threads.append(t)
            t.start()
            queued = True
        except BaseException:
            shutil.rmtree(d, ignore_errors=True)
            raise
        finally:
            if not queued:
                release(jid)
        return {"job_id": jid, "status": "queued", "status_url": f"/jobs/{jid}"}

    @app.get("/jobs/{jid}")
    def status(jid: str):
        j = get_job(jid)
        out = job_dir(jid) / "out"
        j["links"] = {k: f"/jobs/{jid}/files/{k}" for k, fn in ARTIFACTS.items() if (out / fn).is_file()}
        j["links"]["log"] = f"/jobs/{jid}/files/log"
        ac = out / ARTIFACTS["acceptance"]  # acceptance gate written by run_small.py (audit + separation)
        if ac.is_file():
            try:
                g = json.loads(ac.read_text(encoding="utf-8-sig"))
                j["qualifying"], j["not_qualifying_reasons"] = bool(g.get("qualifying")), g.get("reasons", [])
            except (OSError, ValueError, AttributeError):
                j["qualifying"] = None
        cl = out / ARTIFACTS["collision_log"]
        if cl.is_file():
            try:
                evs = json.loads(cl.read_text(encoding="utf-8-sig")).get("events", [])
                j["collisions_unplanned"] = sum(1 for e in evs if not e.get("planned"))
                j["collisions_planned"] = sum(1 for e in evs if e.get("planned"))
            except (OSError, ValueError, AttributeError):
                j["collisions_unplanned"] = None
        if "run_log" in j["links"]:
            j["links"]["viewer"] = f"/viewer/index.html?run=../runs/{jid}&ply=1"
        return j

    @app.get("/jobs/{jid}/files/{kind}")
    def files(jid: str, kind: str):
        get_job(jid)
        d = job_dir(jid)
        if kind == "log":
            p = d / "runner.log"
        elif kind in ARTIFACTS:
            p = d / "out" / ARTIFACTS[kind]
        else:
            raise HTTPException(404, "unknown file")
        if not p.is_file():
            raise HTTPException(404, "not available yet")
        return FileResponse(p, filename=p.name)

    if VIEWER_DIR.is_dir():  # existing viewer, read-only, linked not edited
        app.mount("/viewer", StaticFiles(directory=VIEWER_DIR, html=True), name="viewer")
    return app


app = create_app()



