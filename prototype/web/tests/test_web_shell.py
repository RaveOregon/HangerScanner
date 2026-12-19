import json
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest
import uvicorn

from prototype.web.app import Settings, create_app

FAKE = str(Path(__file__).with_name("fake_runner.py"))
EVIDENCE = []
ASCII_STL = (b"solid t\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\n"
             b"endloop\nendfacet\nendsolid t\n")


def stl_bin(n=1):
    """n valid non-degenerate triangles (tiny fixture)."""
    tri = struct.pack("<12fH", 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0)
    return b"\0" * 80 + struct.pack("<I", n) + tri * n


def req(base, method, path, body=None, headers=None):
    r = urllib.request.Request(base + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def upload(base, name, data):
    b = "XBOUND"
    body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f'Content-Type: application/octet-stream\r\n\r\n').encode() + data + f"\r\n--{b}--\r\n".encode()
    return req(base, "POST", "/jobs", body, {"Content-Type": f"multipart/form-data; boundary={b}"})


def job_id(resp):
    assert resp[0] == 202, resp
    return json.loads(resp[1])["job_id"]


def wait(base, jid, t=30):
    end = time.time() + t
    while time.time() < end:
        j = json.loads(req(base, "GET", f"/jobs/{jid}")[1])
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.1)
    raise AssertionError("timeout")


@pytest.fixture
def make_server(tmp_path):
    servers = []

    def make(mode="ok", cmd=None, **kw):
        st = Settings(jobs_dir=tmp_path / f"jobs{len(servers)}",
                      runner_cmd=cmd or ["{python}", FAKE, "{stl}", "{out}", mode], **kw)
        srv = uvicorn.Server(uvicorn.Config(create_app(st), host="127.0.0.1", port=0, log_level="error"))
        threading.Thread(target=srv.run, daemon=True).start()
        while not srv.started:
            time.sleep(0.02)
        servers.append(srv)
        return f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}", st

    yield make
    for s in servers:
        s.should_exit = True


def rec(name, **kw):
    EVIDENCE.append({"test": name, "passed": True, **kw})


def test_lifecycle_and_ply(make_server):
    base, _ = make_server()
    jid = job_id(upload(base, "wing.stl", stl_bin(2)))
    j = wait(base, jid)
    assert j["status"] == "done" and set(j["links"]) >= {"ply", "score", "run_log", "log"}
    s, ply = req(base, "GET", j["links"]["ply"])
    assert s == 200 and ply.startswith(b"ply") and b"element vertex 3" in ply
    assert json.loads(req(base, "GET", j["links"]["score"])[1])["stl_bytes"] == len(stl_bin(2))
    rec("lifecycle_and_ply", job_status=j["status"], ply_bytes=len(ply))


def test_ascii_stl_accepted(make_server):
    base, _ = make_server()
    assert wait(base, job_id(upload(base, "a.STL", ASCII_STL)))["status"] == "done"
    rec("ascii_stl_and_uppercase_ext")


def test_bad_inputs(make_server):
    base, st = make_server(max_upload_bytes=1000)
    codes = {
        "wrong_ext": upload(base, "a.txt", stl_bin())[0],
        "exe_traversal_name": upload(base, "..\\..\\evil.exe", stl_bin())[0],
        "empty": upload(base, "a.stl", b"")[0],
        "garbage": upload(base, "a.stl", b"x" * 200)[0],
        "too_large": upload(base, "a.stl", stl_bin(100))[0],
    }
    assert codes == {"wrong_ext": 400, "exe_traversal_name": 400, "empty": 400, "garbage": 400, "too_large": 413}
    assert list(st.jobs_dir.iterdir()) == []  # rejected uploads leave nothing
    rec("bad_inputs", codes=codes)


def test_traversal(make_server):
    base, st = make_server()
    jid = job_id(upload(base, "..\\..\\..\\pwn.stl", stl_bin()))
    wait(base, jid)
    assert not (st.jobs_dir.parent / "pwn.stl").exists()
    assert sorted(p.name for p in (st.jobs_dir / jid).iterdir()) == ["input.stl", "out", "runner.log"]
    codes = [req(base, "GET", f"/jobs/{x}")[0] for x in ("..", "%2e%2e%2f", "..%2fx", "A" * 32, uuid.uuid4().hex)]
    fcodes = [req(base, "GET", f"/jobs/{jid}/files/{x}")[0] for x in ("..%2finput.stl", "input", "input.stl", "runner.log")]
    assert all(c == 404 for c in codes + fcodes)
    rec("traversal", id_codes=codes, file_codes=fcodes)


def test_failed_runner(make_server):
    base, _ = make_server("fail")
    j = wait(base, job_id(upload(base, "a.stl", stl_bin())))
    assert j["status"] == "failed" and "exit 3" in j["error"] and "ply" not in j["links"]
    assert b"boom" in req(base, "GET", j["links"]["log"])[1]
    assert req(base, "GET", f"/jobs/{j['job_id']}/files/ply")[0] == 404
    base2, _ = make_server("noply")
    j2 = wait(base2, job_id(upload(base2, "a.stl", stl_bin())))
    assert j2["status"] == "failed" and "no cloud.ply" in j2["error"]
    rec("failed_runner", error=j["error"], noply_error=j2["error"])


def test_missing_runner_binary(make_server):
    base, _ = make_server(cmd=["definitely-not-a-binary-xyz", "{stl}"])
    j = wait(base, job_id(upload(base, "a.stl", stl_bin())))
    assert j["status"] == "failed" and "Error" in j["error"]
    rec("missing_runner", error=j["error"])


def test_isolation(make_server):
    base, st = make_server()
    a = job_id(upload(base, "a.stl", stl_bin(1)))
    wait(base, a)
    b = job_id(upload(base, "b.stl", stl_bin(3)))
    wait(base, b)
    sa = json.loads(req(base, "GET", f"/jobs/{a}/files/score")[1])["stl_bytes"]
    sb = json.loads(req(base, "GET", f"/jobs/{b}/files/score")[1])["stl_bytes"]
    assert a != b and (sa, sb) == (len(stl_bin(1)), len(stl_bin(3)))
    assert (st.jobs_dir / a / "out").resolve() != (st.jobs_dir / b / "out").resolve()
    rec("isolation", sizes=[sa, sb])


def test_no_shell_interpolation(make_server, tmp_path):
    base, _ = make_server()
    jid = job_id(upload(base, "x&echo hi>injected.stl", stl_bin()))
    wait(base, jid)
    assert not Path("injected").exists() and not (tmp_path / "injected").exists()
    rec("no_shell")


def test_zz_write_evidence():
    out = _evidence_path("web_shell_tests.json")
    doc = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "command": ".venv/Scripts/python -m pytest prototype/web/tests -q",
        "runner_used": "tests/fake_runner.py through the real subprocess adapter (no b787 mission launched)",
        "checks": EVIDENCE,
        "skipped": [
            "Real run_small.py not launched (tiny-fixture rule); default command only built, not executed.",
            "Runner has no STL input flag (only --object id): upload is stored but the default command does not consume it. A runner adapter is needed later.",
            "No httpx installed, so tests use a live uvicorn thread + urllib instead of TestClient.",
            "Concurrency limit, auth, job retention/cleanup and kill-on-shutdown not implemented.",
            "STL validation is structural only (binary size match or 'solid' header), not mesh watertightness.",
            "Browser UI page not exercised.",
        ],
    }
    out.write_text(json.dumps(doc, indent=2))
    assert out.stat().st_size > 500




def _evidence_path(name):
    """Evidence goes to SMALL_TEST_EVIDENCE_DIR or the system temp dir, never experiments/results."""
    import os, tempfile
    d = Path(os.environ.get("SMALL_TEST_EVIDENCE_DIR") or Path(tempfile.gettempdir()) / "small_test_evidence")
    d.mkdir(parents=True, exist_ok=True)
    return d / name



def test_not_qualifying_job_is_failed_but_downloadable(make_server):
    base, _ = make_server("notqual")
    j = wait(base, job_id(upload(base, "wing.stl", stl_bin(2))))
    assert j["status"] == "failed" and j["error_code"] == "not_qualifying"
    assert j["qualifying"] is False and "unplanned" in j["not_qualifying_reasons"][0]
    assert {"ply", "score", "acceptance"} <= set(j["links"])
    assert req(base, "GET", j["links"]["ply"])[0] == 200


def test_diagnostic_run_is_done_but_flagged_not_qualifying(make_server):
    base, _ = make_server("diag")
    j = wait(base, job_id(upload(base, "wing.stl", stl_bin(2))))
    assert j["status"] == "done" and j["qualifying"] is False
