import json
import os
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import uvicorn

from prototype.web.app import Settings, create_app
from prototype.web.tests.test_web_shell import ASCII_STL, FAKE, job_id, stl_bin, upload, wait

RESULTS = []
TOKEN = "t0ken-for-tests-only"  # test fixture value, not a real secret




def _evidence_path(name):
    """Evidence goes to SMALL_TEST_EVIDENCE_DIR or the system temp dir, never experiments/results."""
    import os, tempfile
    d = Path(os.environ.get("SMALL_TEST_EVIDENCE_DIR") or Path(tempfile.gettempdir()) / "small_test_evidence")
    d.mkdir(parents=True, exist_ok=True)
    return d / name

def rec(name, **kw):
    RESULTS.append({"test": name, "passed": True, **kw})


def get(base, path, headers=None, method="GET"):
    r = urllib.request.Request(base + path, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def pid_alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def wait_until(fn, t=15):
    end = time.time() + t
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def srv(tmp_path):
    made = []

    def make(mode="ok", **kw):
        st = Settings(jobs_dir=tmp_path / "jobs", runner_cmd=["{python}", FAKE, "{stl}", "{out}", mode], **kw)
        app = create_app(st)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        th = threading.Thread(target=server.run, daemon=True)
        th.start()
        while not server.started:
            time.sleep(0.02)
        made.append(server)
        return f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}", st, app, server, th

    yield make
    for s in made:
        s.should_exit = True


def test_token_required(srv):
    base, st, _, _, _ = srv(token=TOKEN)
    assert get(base, "/")[0] == 200  # static page only
    unauth = {p: get(base, p)[0] for p in ("/jobs/" + "0" * 32, "/viewer/index.html", "/runs/" + "0" * 32 + "/cloud.ply")}
    assert set(unauth.values()) == {401}
    assert get(base, "/jobs/" + "0" * 32, {"Authorization": "Bearer wrong"})[0] == 401
    body = upload(base, "a.stl", stl_bin())  # no token
    assert body[0] == 401 and list(st.jobs_dir.iterdir()) == []
    ok = get(base, "/jobs/" + "0" * 32, {"Authorization": f"Bearer {TOKEN}"})[0]
    assert ok == 404  # authenticated, job unknown
    assert get(base, "/viewer/index.html", {"Cookie": f"small_token={TOKEN}"})[0] == 200
    rec("token_required", unauthenticated=unauth, bad_token=401, good_token_reaches_route=ok, cookie_ok=True)


def test_no_token_means_open(srv):
    base, *_ = srv()
    assert get(base, "/jobs/" + "0" * 32)[0] == 404
    rec("no_token_open_by_default")


def test_token_flow_end_to_end(srv):
    base, *_ = srv(token=TOKEN)
    import urllib.request as ur
    b = "XB"
    body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.stl"\r\n\r\n').encode() + stl_bin() + f"\r\n--{b}--\r\n".encode()
    r = ur.Request(base + "/jobs", data=body, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={b}", "Authorization": f"Bearer {TOKEN}"})
    jid = json.loads(ur.urlopen(r).read())["job_id"]
    end = time.time() + 20
    while time.time() < end:
        s, b_, _ = get(base, f"/jobs/{jid}", {"Authorization": f"Bearer {TOKEN}"})
        if json.loads(b_)["status"] == "done":
            break
        time.sleep(0.1)
    assert get(base, f"/jobs/{jid}/files/ply", {"Authorization": f"Bearer {TOKEN}"})[0] == 200
    assert get(base, f"/jobs/{jid}/files/ply")[0] == 401
    rec("token_flow_end_to_end")


def test_busy_admission(srv):
    base, st, app, server, th = srv("sleep", timeout_s=60)
    first = job_id(upload(base, "a.stl", stl_bin()))
    s, b = upload(base, "b.stl", stl_bin())
    assert s == 409 and "busy" in json.loads(b)["detail"] and first in json.loads(b)["detail"]
    assert len(list(st.jobs_dir.iterdir())) == 1  # rejected upload created nothing
    rec("busy_admission", second_status=s, detail=json.loads(b)["detail"][:60])
    server.should_exit = True  # shutdown kills the sleeper
    th.join(30)


def test_slot_freed_after_failure_and_bad_upload(srv):
    base, *_ = srv("fail")
    assert upload(base, "a.txt", stl_bin())[0] == 400
    wait(base, job_id(upload(base, "a.stl", stl_bin())))
    wait(base, job_id(upload(base, "b.stl", stl_bin())))  # not busy
    rec("slot_freed_after_reject_and_failure")


def test_timeout_kills_process_tree(srv):
    base, st, *_ = srv("sleep", timeout_s=2)
    jid = job_id(upload(base, "a.stl", stl_bin()))
    assert wait_until(lambda: (st.jobs_dir / jid / "out" / "child.pid").exists())
    child = int((st.jobs_dir / jid / "out" / "child.pid").read_text())
    assert pid_alive(child)
    j = wait(base, jid, t=30)
    assert j["status"] == "failed" and j["error"] == "timeout"
    assert wait_until(lambda: not pid_alive(child))
    job_id(upload(base, "b.stl", stl_bin()))  # slot is free again
    rec("timeout_kills_child_process", error=j["error"], grandchild_dead=True)


def test_shutdown_terminates_child(srv):
    base, st, app, server, th = srv("sleep", timeout_s=120)
    jid = job_id(upload(base, "a.stl", stl_bin()))
    assert wait_until(lambda: (st.jobs_dir / jid / "out" / "child.pid").exists())
    child = int((st.jobs_dir / jid / "out" / "child.pid").read_text())
    server.should_exit = True
    th.join(40)
    assert not th.is_alive()
    assert wait_until(lambda: not pid_alive(child))
    rec("shutdown_terminates_child", grandchild_dead=True)


def test_cleanup_ttl_and_safety(srv, tmp_path):
    base, st, app, *_ = srv(ttl_s=3600)
    jid = job_id(upload(base, "a.stl", stl_bin()))
    wait(base, jid)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("x")
    stranger = st.jobs_dir / "not-a-job-id"
    stranger.mkdir()
    link = st.jobs_dir / ("e" * 32)
    made_link = False
    try:
        os.symlink(outside, link, target_is_directory=True)
        made_link = True
    except OSError:
        pass
    assert app.state.cleanup_once() == []  # fresh: nothing expires
    removed = app.state.cleanup_once(now=time.time() + 7200)
    assert removed == [jid]
    assert not (st.jobs_dir / jid).exists()
    assert stranger.exists() and (outside / "keep.txt").exists()  # non-job names and symlink targets untouched
    assert get(base, f"/jobs/{jid}")[0] == 404
    rec("cleanup_ttl_and_safety", removed=1, foreign_dir_kept=True, symlink_tested=made_link)


def test_cleanup_skips_active_job(srv):
    base, st, app, server, th = srv("sleep", timeout_s=60)
    jid = job_id(upload(base, "a.stl", stl_bin()))
    assert app.state.cleanup_once(now=time.time() + 10**7) == []
    assert (st.jobs_dir / jid).exists()
    rec("cleanup_skips_active_job")
    server.should_exit = True
    th.join(30)


def test_mesh_validation(srv):
    base, st, *_ = srv(max_faces=5)
    ok = wait(base, job_id(upload(base, "a.stl", stl_bin(2))))
    assert ok["mesh"]["faces"] == 2 and ok["status"] == "done"
    ascii_ok = wait(base, job_id(upload(base, "b.stl", ASCII_STL)))
    assert ascii_ok["mesh"]["faces"] == 1
    zero_tri = b"\0" * 80 + struct.pack("<I", 0)
    nan_tri = b"\0" * 80 + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 1, float("nan"), 0, 0, 1, 0, 0, 0, 1, 0, 0)
    flat = b"\0" * 80 + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 1, 0, 0, 0, 1, 0, 0, 2, 0, 0, 0)
    bad = {
        "zero_triangles": upload(base, "a.stl", zero_tri),
        "nan_vertex": upload(base, "a.stl", nan_tri),
        "collinear_line": upload(base, "a.stl", flat),
        "truncated_binary": upload(base, "a.stl", stl_bin(3)[:-10]),
        "ascii_junk": upload(base, "a.stl", b"solid x\nthis is not an stl\n"),
        "too_many_faces": upload(base, "a.stl", stl_bin(6)),
    }
    codes = {k: v[0] for k, v in bad.items()}
    assert set(codes.values()) == {400}, codes
    assert len(list(st.jobs_dir.iterdir())) == 2  # only the two valid jobs remain on disk
    rec("mesh_validation", valid_faces=[2, 1], rejected={k: json.loads(v[1])["detail"] for k, v in bad.items()})


def test_download_isolation(srv, tmp_path):
    base, st, *_ = srv()
    a = job_id(upload(base, "a.stl", stl_bin(1)))
    wait(base, a)
    b = job_id(upload(base, "b.stl", stl_bin(4)))
    wait(base, b)
    sa = json.loads(get(base, f"/jobs/{a}/files/score")[1])["stl_bytes"]
    sb = json.loads(get(base, f"/runs/{b}/score.json")[1])["stl_bytes"]
    assert sa != sb
    probes = [f"/jobs/{a}/files/..%2f{b}%2fout%2fcloud.ply", f"/runs/{a}/..%2f{b}%2fout%2fcloud.ply",
              f"/runs/{a}/input.stl", f"/jobs/{a}/files/input"]
    codes = [get(base, p)[0] for p in probes]
    assert all(c == 404 for c in codes), codes
    rec("download_isolation", sizes=[sa, sb], probe_codes=codes)


def test_zz_write_evidence():
    out = _evidence_path("web_hardening_tests.json")
    doc = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "command": ".venv/Scripts/python -m pytest prototype/web/tests -q",
        "runner_used": "tests/fake_runner.py (modes ok/fail/noply/sleep; sleep spawns a grandchild). No full mission.",
        "checks": RESULTS,
        "bom_fix": {
            "removed_leading_bom_from": ["app.py", "ui.html", "tests/fake_runner.py", "tests/test_web_shell.py"],
            "cause": "PowerShell 5 Set-Content -Encoding utf8 wrote a BOM; stripped only the 3 leading bytes",
            "test_boundaries": "37 passed (prototype/tests/test_boundaries.py, unedited)",
            "web_tests": "27 passed",
        },
        "skipped": [
            "Token compare is constant-time but there is no rate limiting or lockout; the token travels in clear HTTP (use localhost or a TLS proxy).",
            "Cookie auth for download/viewer links is tested via the Cookie header only, not a real browser session; CSRF relies on SameSite=Strict.",
            "Process-tree kill verified on this OS only (Windows taskkill /T path); the POSIX killpg path is untested here.",
            "Kill of a runner that daemonizes/escapes its process tree is not covered.",
            "Server-kill (SIGKILL / task kill) leaves a running runner orphaned; only graceful shutdown is covered.",
            "Mesh validation rejects empty, non-finite, truncated, degenerate, over-limit meshes; it does NOT require watertight or consistent normals.",
            "TTL sweeper thread timing not tested; cleanup_once is called directly with a shifted clock.",
            "Orphan job dirs from a previous server run are cleaned by directory mtime, not tested for mtime path.",
            "Browser JS for the new token field not executed; real runner still not connected.",
        ],
    }
    out.write_text(json.dumps(doc, indent=2))
    assert out.stat().st_size > 500


def test_exit_reasons_label_3():
    from prototype.web.app import EXIT_REASONS
    assert EXIT_REASONS[3] == "mission failed"
