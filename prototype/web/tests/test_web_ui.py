import json
import re
import time
from pathlib import Path

from prototype.web.tests.test_web_shell import job_id, make_server, req, stl_bin, upload, wait  # noqa: F401

RESULTS = []




def _evidence_path(name):
    """Evidence goes to SMALL_TEST_EVIDENCE_DIR or the system temp dir, never experiments/results."""
    import os, tempfile
    d = Path(os.environ.get("SMALL_TEST_EVIDENCE_DIR") or Path(tempfile.gettempdir()) / "small_test_evidence")
    d.mkdir(parents=True, exist_ok=True)
    return d / name

def rec(name, **kw):
    RESULTS.append({"test": name, "passed": True, **kw})


def test_page_served(make_server):
    base, _ = make_server()
    s, b = req(base, "GET", "/")
    html = b.decode()
    assert s == 200 and 'type="file"' in html and 'accept=".stl"' in html
    assert 'role="alert"' in html and "/jobs" in html
    rec("page_served", bytes=len(b))


def test_narrow_screen_markup(make_server):
    base, _ = make_server()
    html = req(base, "GET", "/")[1].decode()
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in html
    assert re.search(r"@media \(max-width:\s*480px\)", html)
    assert "min-height:44px" in html and "max-width:40rem" in html and "flex-wrap:wrap" in html
    rec("narrow_screen_markup", checks=["viewport meta", "480px media query", "44px touch targets", "wrapping links"])


def test_flow_status_and_downloads(make_server):
    base, _ = make_server()
    jid = job_id(upload(base, "wing.stl", stl_bin()))
    seen = set()
    end = time.time() + 30
    while time.time() < end:
        j = json.loads(req(base, "GET", f"/jobs/{jid}")[1])
        seen.add(j["status"])
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.02)
    assert j["status"] == "done" and "done" in seen
    L = j["links"]
    assert L["viewer"] == f"/viewer/index.html?run=../runs/{jid}&ply=1"
    for k in ("ply", "score", "run_log", "log"):
        assert req(base, "GET", L[k])[0] == 200
    for n in ("cloud.ply", "score.json", "run_log.json"):  # what the viewer fetches
        assert req(base, "GET", f"/runs/{jid}/{n}")[0] == 200
    s, ply = req(base, "GET", L["ply"])
    assert ply.startswith(b"ply")
    rec("flow_status_downloads", statuses_seen=sorted(seen), links=sorted(L))


def test_error_states_and_run_route_safety(make_server):
    base, _ = make_server("fail")
    s, b = upload(base, "a.txt", stl_bin())
    assert s == 400 and isinstance(json.loads(b)["detail"], str)  # UI shows detail
    j = wait(base, job_id(upload(base, "a.stl", stl_bin())))
    assert j["status"] == "failed" and j["error"] and "viewer" not in j["links"]
    jid = j["job_id"]
    codes = [req(base, "GET", f"/runs/{jid}/{n}")[0] for n in ("cloud.ply", "input.stl", "..%2finput.stl", "runner.log")]
    codes.append(req(base, "GET", "/runs/..%2f/cloud.ply")[0])
    assert all(c == 404 for c in codes)
    rec("error_states_and_run_route_safety", codes=codes)


def test_viewer_mounted(make_server):
    base, _ = make_server()
    s, b = req(base, "GET", "/viewer/index.html")
    assert s == 200 and b"URLSearchParams" in b
    assert req(base, "GET", "/viewer/../app.py")[0] in (400, 404)
    rec("viewer_mounted_readonly")


def test_zz_write_evidence():
    out = _evidence_path("web_ui_tests.json")
    doc = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "command": ".venv/Scripts/python -m pytest prototype/web/tests -q",
        "runner_used": "tests/fake_runner.py (no real STL simulation connected)",
        "checks": RESULTS,
        "skipped": [
            "No real browser run: JS in ui.html (submit, polling, error rendering) not executed; only served markup and the HTTP contract it uses are tested.",
            "No WebGL/three.js check: the viewer is only linked and its files served; rendering was not verified (viewer imports three via importmap, may need network).",
            "Narrow-screen layout checked as markup (viewport meta, media query, touch size), not as a screenshot.",
            "Viewer link assumes it resolves ?run=../runs/<id>/<file> relative to /viewer/; verified path shape only, not the viewer's fetch.",
            "Real runner still not connected: default command ignores the uploaded STL.",
        ],
    }
    out.write_text(json.dumps(doc, indent=2))
    assert out.stat().st_size > 500
