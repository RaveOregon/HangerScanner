"""run_small._write_regions writes regions.json and heatmap.json next to cloud.ply (truth side)."""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import estimation, integration, run_small  # noqa: E402


def test_write_regions_writes_both_files(tmp_path):
    stl = tmp_path / "cube.stl"
    trimesh.creation.box((0.5, 0.5, 0.5)).export(stl)
    cfg = json.loads(Path(integration.DEFAULT_CONFIG).read_text(encoding="utf-8"))
    base = next(o for o in cfg["objects"] if o["source"] == "official_stl")
    cfg["objects"] = [{**base, "id": "cube"}]
    cfg["paths"]["object_stl"] = str(stl)
    cfg_f = tmp_path / "cfg.json"
    cfg_f.write_text(json.dumps(cfg), encoding="utf-8")
    out = tmp_path / "run"
    out.mkdir()
    pts = trimesh.creation.box((0.5, 0.5, 0.5)).sample(4000)  # cloud on the surface: everything covered
    estimation.write_ply(out / "cloud.ply", pts, np.zeros(len(pts), dtype=np.uint16))
    run_small._write_regions({"output_dir": str(out), "object": "cube", "mode": "stop_and_go", "seed": 3},
                             {"config_path": str(cfg_f)})
    reg = json.loads((out / "regions.json").read_text(encoding="utf-8"))
    heat = json.loads((out / "heatmap.json").read_text(encoding="utf-8"))
    assert {"regions", "total_area_m2", "total_3mm_pct", "total_100mm_pct", "kind", "object", "seed"} <= set(reg)
    assert reg["kind"] == "generic" and reg["object"] == "cube" and reg["total_100mm_pct"] > 99
    assert {"regions", "n_total", "n", "p", "c3", "c100", "r"} <= set(heat)
    assert heat["n"] == len(heat["p"]) == len(heat["c3"]) == len(heat["r"]) > 0


def test_write_regions_skips_without_cloud(tmp_path):
    run_small._write_regions({"output_dir": str(tmp_path), "object": "x"}, {})
    assert not (tmp_path / "regions.json").exists()


def _res(tmp_path, **kw):
    (tmp_path / "run_log.json").write_text("[]", encoding="utf-8")
    return {"output_dir": str(tmp_path), "found": True, "ground_separation": {"ok": True}, "unit_separation": {"ok": True}, **kw}


def test_gate_qualifies_only_with_clean_audit_and_separation(tmp_path):
    clean = {"audit": {"summary": {"n_unplanned": 0}}}
    assert run_small.write_gate(_res(tmp_path), clean)["qualifying"]
    bad = [({"audit": {"summary": {"n_unplanned": 2}}}, {}), ({"audit": None, "audit_error": "OSError: x"}, {}),
           ({"audit": None}, {}), (clean, {"ground_separation": {"ok": False}}), (clean, {"unit_separation": {"ok": False}})]
    for seen, kw in bad:
        g = run_small.write_gate(_res(tmp_path, **kw), seen)
        assert not g["qualifying"] and g["label"] == "NOT QUALIFYING" and g["reasons"], (seen, kw)
    assert json.loads((tmp_path / "acceptance.json").read_text(encoding="utf-8"))["qualifying"] is False
    log = json.loads((tmp_path / "run_log.json").read_text(encoding="utf-8"))
    assert log[-1]["event"] == "acceptance_gate" and log[-1]["label"] == "NOT QUALIFYING"
    assert run_small.write_gate(_res(tmp_path), {"audit": None}, allow=True)["diagnostic_run"] is True


def test_run_exit_code_follows_gate(monkeypatch):
    """integration.main succeeding is not enough: a failed gate exits 11, or 0 with --allow-non-qualifying."""
    def fake_main(argv):
        run_small_seen["gate"] = {"qualifying": False, "reasons": ["x"]}
        return 0
    run_small_seen = {}
    monkeypatch.setattr(run_small, "main", fake_main)
    monkeypatch.setattr(run_small, "_collision_hooks", lambda argv: (lambda: None, run_small_seen))
    assert run_small.run(["--object", "x"]) == run_small.EXIT_NOT_QUALIFYING == 11
    assert run_small.run(["--object", "x", "--allow-non-qualifying"]) == 0


def test_exit_3_mission_failed_passes_through(monkeypatch):
    """integration.main returning 3 stays 3, even with --allow-non-qualifying."""
    monkeypatch.setattr(run_small, "main", lambda argv: 3)
    monkeypatch.setattr(run_small, "_collision_hooks", lambda argv: (lambda: None, {}))
    assert run_small.EXIT_MISSION_FAILED == 3
    assert run_small.run(["--object", "x"]) == 3
    assert run_small.run(["--object", "x", "--allow-non-qualifying"]) == 3
