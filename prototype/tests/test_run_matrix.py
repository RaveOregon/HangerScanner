import json
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import run_matrix as rm  # noqa: E402

FAKE = textwrap.dedent("""
    import argparse, json, sys, time
    from pathlib import Path
    ap = argparse.ArgumentParser()
    ap.add_argument("--object"); ap.add_argument("--mode"); ap.add_argument("--seed", type=int)
    ap.add_argument("--output-dir"); ap.add_argument("--sensor-mode"); ap.add_argument("--max-views", type=int)
    a = ap.parse_args()
    out = Path(a.output_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "args.json").write_text(json.dumps(sys.argv[1:]))
    if a.seed == 99: time.sleep(30)
    if a.seed == 13:
        (out / "run_log.json").write_text(json.dumps([{"event": "error", "error": "boom"}])); sys.exit(1)
    partial = a.seed == 7
    (out / 'cloud.ply').write_text('ply')
    (out / "run_log.json").write_text(json.dumps([{"event": "done", "result": {"partial": partial, "n_captures": 1}}]))
    (out / "score.json").write_text(json.dumps({"object": a.object, "mode": a.mode, "coverage_3mm": 0.5, "rms_mm": 1.0, "partial": partial}))
""")


@pytest.fixture
def fake(tmp_path):
    p = tmp_path / "fake_runner.py"
    p.write_text(FAKE)
    return p


def case(seed, out, **kw):
    return {"object": "b787_10", "mode": "stop_and_go", "seed": seed, "output": out, "name": out, **kw}


def test_load_matrix_validation(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"defaults": {"object": "o", "mode": "continuous"},
                             "cases": [{"seed": 1, "output": "a"}]}))
    assert rm.load_matrix(f)[0]["name"] == "a"
    for bad in ([], [{"object": "o", "mode": "x", "seed": 1, "output": "a"}],
                [{"object": "o", "mode": "continuous", "seed": 1}],
                [{"object": "o", "mode": "continuous", "seed": 1, "output": "a"}] * 2,
                [{"object": "o", "mode": "continuous", "seed": 1, "output": "a", "extra_args": "x"}]):
        f.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            rm.load_matrix(f)


def test_build_command_is_argv_list_no_shell_interpolation(tmp_path):
    c = case(1, "a; rm -rf /", extra_args=["--second-search"])
    cmd = rm.build_command(c, tmp_path / "o", max_views=3)
    assert isinstance(cmd, list) and "--max-views" in cmd and cmd[cmd.index("--max-views") + 1] == "3"
    assert cmd[-1] == "--second-search"
    assert c["object"] in cmd


def test_dry_run_runs_nothing(tmp_path, fake):
    res = rm.run_matrix([case(1, "a")], root=tmp_path / "r", runner=fake, dry_run=True)
    assert res["cases"][0]["state"] == "dry_run" and not (tmp_path / "r").exists()


def test_run_collect_partial_failure_and_resume(tmp_path, fake):
    cases = [case(1, "ok"), case(7, "part"), case(13, "bad")]
    root = tmp_path / "r"
    res = rm.run_matrix(cases, root=root, runner=fake, timeout_s=20, max_views=2)
    by = {c["name"]: c for c in res["cases"]}
    assert not by["ok"]["failed"] and not by["ok"]["partial"]
    assert by["ok"]["summary"]["coverage_3mm"] == 0.5
    assert by["part"]["partial"] and not by["part"]["failed"]
    assert by["bad"]["failed"] and by["bad"]["summary"]["status"] == "errored"
    assert res["failed"] == ["bad"] and res["n_partial"] == 1
    assert "--max-views" in json.loads((root / "ok" / "args.json").read_text())
    # resume: completed cases skipped, failed case re-run
    (root / "ok" / "args.json").unlink()
    res2 = rm.run_matrix(cases, root=root, runner=fake, timeout_s=20)
    st = {c["name"]: c["state"] for c in res2["cases"]}
    assert st == {"ok": "skipped_complete", "part": "skipped_complete", "bad": "ran"}
    assert not (root / "ok" / "args.json").exists()
    res3 = rm.run_matrix(cases[:1], root=root, runner=fake, timeout_s=20, resume=False)
    assert res3["cases"][0]["state"] == "ran"


def test_timeout_is_failed_and_partial(tmp_path, fake):
    res = rm.run_matrix([case(99, "slow", timeout_s=1)], root=tmp_path, runner=fake)
    c = res["cases"][0]
    assert c["state"] == "timeout" and c["failed"] and c["partial"]


def test_cli_dry_run_and_smoke(tmp_path, fake, capsys):
    m = tmp_path / "m.json"
    m.write_text(json.dumps([case(1, "a")]))
    assert rm.main([str(m), "--root", str(tmp_path / "r"), "--runner", str(fake), "--dry-run"]) == 0
    assert rm.main([str(m), "--root", str(tmp_path / "r"), "--runner", str(fake), "--max-views", "2"]) == 0
    s = json.loads((tmp_path / "r" / "matrix_summary.json").read_text())
    assert s["n_cases"] == 1 and s["max_views_override"] == 2
