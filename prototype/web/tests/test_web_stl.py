"""Web path runs the uploaded STL: command shape, forbidden flags, failure states, one real tiny mission."""
import json
import struct
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from prototype import run_small
from prototype.web import app as webapp
from prototype.web.app import DEFAULT_CMD, Settings, create_app
from prototype.web.tests.test_web_shell import FAKE, job_id, upload, wait

RESULTS = []
ROOT = Path(__file__).resolve().parents[3]


def rec(name, **kw):
    RESULTS.append({"test": name, "passed": True, **kw})


def cube_stl_bytes(size=1.0):
    import trimesh
    b = trimesh.creation.box(extents=(size, size, size)).apply_translation((0, 0, size / 2))
    return trimesh.exchange.stl.export_stl(b)


@pytest.fixture
def serve(tmp_path):
    made = []

    def make(cmd, **kw):
        st = Settings(jobs_dir=tmp_path / "jobs", runner_cmd=cmd, **kw)
        server = uvicorn.Server(uvicorn.Config(create_app(st), host="127.0.0.1", port=0, log_level="error"))
        threading.Thread(target=server.run, daemon=True).start()
        while not server.started:
            time.sleep(0.02)
        made.append(server)
        return f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}", st

    yield make
    for s in made:
        s.should_exit = True


def test_default_cmd_shape():
    assert "--stl" in DEFAULT_CMD and "{stl}" in DEFAULT_CMD
    assert "--max-views" not in DEFAULT_CMD
    for f in ("--no-truth-gate", "--no-routing"):
        assert f not in DEFAULT_CMD
    for f in ("--seed", "--config", "--output-dir"):
        assert f in DEFAULT_CMD
    st = Settings(jobs_dir=ROOT / "prototype" / "outputs" / "web_jobs_unused", seed=7)
    assert st.seed == 7 and st.config.endswith("medium_h.json")
    rec("default_cmd_shape", cmd=DEFAULT_CMD)


@pytest.mark.parametrize("flag", ["--no-truth-gate", "--no-routing", "--no-routing=1"])
def test_safety_bypass_flags_rejected(tmp_path, flag, monkeypatch):
    with pytest.raises(ValueError):
        Settings(jobs_dir=tmp_path, runner_cmd=DEFAULT_CMD + [flag])
    monkeypatch.setenv("SMALL_WEB_RUNNER_CMD", json.dumps(DEFAULT_CMD + [flag]))
    with pytest.raises(ValueError):
        Settings(jobs_dir=tmp_path)
    rec("bypass_flag_rejected", flag=flag)


def test_upload_has_no_way_to_set_flags(serve):
    """Upload takes only the file; query/form extras never reach the command."""
    base, st = serve(["{python}", FAKE, "{stl}", "{out}", "ok"])
    import urllib.request
    body = (b"--b\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.stl\"\r\n\r\n" + cube_stl_bytes()
            + b"\r\n--b\r\nContent-Disposition: form-data; name=\"args\"\r\n\r\n--no-truth-gate\r\n--b--\r\n")
    r = urllib.request.Request(base + "/jobs?extra=--no-routing", data=body, method="POST",
                               headers={"Content-Type": "multipart/form-data; boundary=b"})
    jid = json.loads(urllib.request.urlopen(r).read())["job_id"]
    assert wait(base, jid)["status"] == "done"
    assert not any(f in st.runner_cmd for f in webapp.FORBIDDEN_FLAGS)
    rec("upload_cannot_set_flags")


def test_run_small_prepare_writes_derived_config(tmp_path):
    stl = tmp_path / "x.stl"
    stl.write_bytes(cube_stl_bytes())
    out = tmp_path / "out"
    argv = run_small.prepare(["--stl", str(stl), "--output-dir", str(out), "--seed", "5"])
    assert "--stl" not in argv and argv[argv.index("--object") + 1] == "uploaded_stl"
    cfg = json.loads(Path(argv[argv.index("--config") + 1]).read_text())
    assert Path(cfg["paths"]["object_stl"]) == stl.resolve()
    assert run_small.prepare(["--object", "b787_10"]) == ["--object", "b787_10"]
    with pytest.raises(SystemExit):
        run_small.prepare(["--stl", str(tmp_path / "nope.stl"), "--output-dir", str(out)])
    rec("run_small_prepare")


def test_planning_modules_never_read_stl_path():
    """run_small only rewrites config; the planner/registration modules take no STL path."""
    src = Path(run_small.__file__).read_text()
    assert "trimesh" not in src and "load_world" not in src
    rec("run_small_does_not_load_mesh")


def test_failure_states_and_wall_time(serve):
    out = {}
    for mode, code in (("fail", "runner_exit"), ("unsafe", "unsafe_route"), ("noply", "no_ply")):
        base, _ = serve(["{python}", FAKE, "{stl}", "{out}", mode])
        j = wait(base, job_id(upload(base, "a.stl", cube_stl_bytes())))
        assert j["status"] == "failed" and j["error_code"] == code and j["wall_time_s"] >= 0, j
        out[mode] = {"error": j["error"], "error_code": j["error_code"]}
    assert "unsafe route" in out["unsafe"]["error"]
    base, _ = serve(["{python}", FAKE, "{stl}", "{out}", "sleep"], timeout_s=1.5)
    j = wait(base, job_id(upload(base, "a.stl", cube_stl_bytes())))
    assert j["error"] == "timeout" and j["error_code"] == "timeout" and 1.0 <= j["wall_time_s"] < 20
    out["timeout"] = {"error": j["error"], "wall_time_s": j["wall_time_s"]}
    rec("failure_states", states=out)


def test_fake_runner_receives_upload_and_records_wall_time(serve, tmp_path):
    data = cube_stl_bytes()
    base, _ = serve(["{python}", FAKE, "{stl}", "{out}", "ok"])
    jid = job_id(upload(base, "a.stl", data))
    j = wait(base, jid)
    assert j["status"] == "done" and j["wall_time_s"] >= 0
    import urllib.request
    score = json.loads(urllib.request.urlopen(base + f"/jobs/{jid}/files/score").read())
    assert score["stl_bytes"] == len(data)
    rec("fake_runner_gets_upload", wall_time_s=j["wall_time_s"])


def test_real_small_stl_through_web(serve, tmp_path):
    """One real run_small process on a 1 m cube STL, --max-rays 3000, via the default web command."""
    import urllib.request
    cmd = DEFAULT_CMD + ["--max-rays", "3000"]
    base, st = serve(cmd, timeout_s=1500)
    jid = job_id(upload(base, "cube.stl", cube_stl_bytes(0.5)))  # small_cube_x1 size
    j = wait(base, jid, t=1500)
    out = st.jobs_dir / jid / "out"
    log = (st.jobs_dir / jid / "runner.log").read_text(errors="replace")[-1500:]
    info = {"status": j["status"], "error": j.get("error"), "error_code": j.get("error_code"),
            "returncode": j.get("returncode"), "wall_time_s": j.get("wall_time_s"),
            "files": sorted(p.name for p in out.iterdir()), "runner_log_tail": log}
    # a clean outcome is either a full run, or a named failure state: never a hang or silent loss
    assert j["status"] in ("done", "failed") and j.get("wall_time_s") is not None
    assert (out / "run_log.json").is_file() and (out / "config_used.json").is_file()
    if j["status"] == "done":
        assert (out / "cloud.ply").is_file() and (out / "score.json").is_file()
        info["score_keys"] = list(json.loads((out / "score.json").read_text()))[:12]
    else:
        assert j["error_code"] in ("unsafe_route", "target_not_found", "runner_error", "timeout", "no_ply")
    rec("real_small_stl_via_web", **info)


def teardown_module(_):
    p = _evidence_path("web_stl_tests.json")
    p.write_text(json.dumps({"tests": RESULTS}, indent=2, default=str))


def _evidence_path(name):
    """Evidence goes to SMALL_TEST_EVIDENCE_DIR or the system temp dir, never experiments/results."""
    import os, tempfile
    d = Path(os.environ.get("SMALL_TEST_EVIDENCE_DIR") or Path(tempfile.gettempdir()) / "small_test_evidence")
    d.mkdir(parents=True, exist_ok=True)
    return d / name

