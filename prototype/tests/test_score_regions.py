"""score_regions on a box: top/bottom/sides split, area sums, heatmap export."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.score_regions import (GENERIC_REGIONS, label_samples, region_coverage,  # noqa: E402
                                     write_heatmap)
from prototype.score_run import sample_surface_faces  # noqa: E402


def _box():
    import trimesh
    mesh = trimesh.creation.box(extents=(2, 1, 0.5))
    s, fid = sample_surface_faces(mesh, 20_000, np.random.default_rng(0))
    return mesh, s, fid


def test_box_regions_and_areas():
    mesh, s, fid = _box()
    lab, kind = label_samples(mesh, s, fid)
    assert kind == "generic"
    assert set(lab) == set(GENERIC_REGIONS)
    nz = mesh.face_normals[fid][:, 2]
    assert (lab[nz > 0.5] == "up").all() and (lab[nz < -0.5] == "down").all() and (nz > 0.5).any()
    cov = s[:, 0] > 0  # +x half covered
    res = region_coverage(lab, fid, mesh, cov, np.ones(len(s), bool), GENERIC_REGIONS)
    r = res["regions"]
    assert abs(sum(v["area_m2"] for v in r.values()) - mesh.area) < 1e-9
    assert abs(r["up"]["area_m2"] - 2.0) < 0.1 and abs(r["side_+x"]["area_m2"] - 0.5) < 0.05
    assert r["side_+x"]["covered_3mm_pct"] == 100.0 and r["side_-x"]["covered_3mm_pct"] == 0.0
    assert abs(r["up"]["covered_3mm_pct"] - 50) < 3
    assert abs(sum(v["share_of_total_3mm_pct"] for v in r.values()) - res["total_3mm_pct"]) < 1e-9
    assert res["total_100mm_pct"] == 100.0


def test_heatmap_downsample(tmp_path):
    mesh, s, fid = _box()
    lab, _ = label_samples(mesh, s, fid)
    names = list(GENERIC_REGIONS)
    c = np.zeros(len(s), bool)
    out = tmp_path / "h.json"
    assert write_heatmap(out, s, c, c, lab, names, max_samples=1000, seed=1) == 1000
    h = json.loads(out.read_text())
    assert h["n"] == 1000 and h["n_total"] == 20_000 and len(h["p"]) == len(h["c3"]) == len(h["r"]) == 1000
    assert h["regions"] == names and max(h["r"]) < len(names)
