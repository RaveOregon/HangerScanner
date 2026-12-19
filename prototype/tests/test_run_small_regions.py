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
