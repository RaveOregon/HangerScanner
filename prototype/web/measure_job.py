"""Measure peak RAM and wall time of one small job through the real web server (cube STL, no 787).

    .venv/Scripts/python prototype/web/measure_job.py [--max-views 20] [--max-rays 3000] [--size 0.5]

Starts uvicorn as a child with a temp jobs dir, uploads a cube, polls, and samples the working set of the whole
process tree (server + runner). shortcut: sampled every 0.1 s, so a shorter spike is missed (peak is a floor);
Windows tree walk via run_h_mission.rss_bytes, psutil if installed.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.experiments.run_h_mission import rss_bytes  # noqa: E402
from prototype.web.app import DEFAULT_CMD  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-views", type=int, default=20)
    ap.add_argument("--max-rays", type=int, default=3000)
    ap.add_argument("--size", type=float, default=0.5)
    ap.add_argument("--timeout-s", type=float, default=900)
    a = ap.parse_args()
    import trimesh
    box = trimesh.creation.box(extents=(a.size,) * 3).apply_translation((0, 0, a.size / 2))
    data = trimesh.exchange.stl.export_stl(box)
    tmp = Path(tempfile.mkdtemp(prefix="small_measure_"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    cmd = DEFAULT_CMD + ["--max-views", str(a.max_views), "--max-rays", str(a.max_rays)]
    env = dict(os.environ, SMALL_WEB_JOBS_DIR=str(tmp / "jobs"), SMALL_WEB_RUNNER_CMD=json.dumps(cmd))
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "prototype.web.app:app", "--port", str(port),
                            "--log-level", "warning"], cwd=str(ROOT), env=env)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "/", timeout=1); break
            except OSError:
                time.sleep(0.2)
        idle = rss_bytes(srv)
        b = "XB"
        body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="cube.stl"\r\n\r\n').encode() \
            + data + f"\r\n--{b}--\r\n".encode()
        r = urllib.request.Request(base + "/jobs", data=body, method="POST",
                                   headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        t0 = time.time()
        jid = json.loads(urllib.request.urlopen(r).read())["job_id"]
        peak, j = idle or 0, {}
        while time.time() - t0 < a.timeout_s:
            peak = max(peak, rss_bytes(srv) or 0)
            j = json.loads(urllib.request.urlopen(f"{base}/jobs/{jid}").read())
            if j["status"] in ("done", "failed"):
                break
            time.sleep(0.1)
        out = tmp / "jobs" / jid / "out"
        ply = out / "cloud.ply"
        res = {"status": j.get("status"), "error": j.get("error"), "wall_time_s": j.get("wall_time_s"),
               "client_wall_s": round(time.time() - t0, 2), "idle_server_mb": round((idle or 0) / 2**20, 1),
               "peak_tree_mb": round(peak / 2**20, 1), "ply_bytes": ply.stat().st_size if ply.is_file() else None,
               "cmd_extra": cmd[len(DEFAULT_CMD):], "stl_bytes": len(data), "faces": j.get("mesh", {}).get("faces")}
        print(json.dumps(res, indent=2))
    finally:
        subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True) if os.name == "nt" else srv.kill()


if __name__ == "__main__":
    main()
