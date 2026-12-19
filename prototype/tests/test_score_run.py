"""score_run CLI on a tiny saved PLY and a unit-cube STL."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.estimation import sample_surface, write_ply  # noqa: E402
from prototype.score_run import main  # noqa: E402


def test_cli_on_cube(tmp_path):
    import trimesh
    mesh = trimesh.creation.box(extents=(1, 1, 1))
    stl = tmp_path / "cube.stl"
    mesh.export(str(stl))
    pts = sample_surface(mesh, 20_000, np.random.default_rng(1))  # dense on the surface -> near-full coverage
    ply = tmp_path / "c.ply"
    write_ply(ply, pts, np.zeros(len(pts), dtype=np.uint16))
    out = tmp_path / "r.json"
    assert main(["--cloud", str(ply), "--object-stl", str(stl), "--samples", "2000", "--seed", "3",
                 "--chunk", "3000", "--out", str(out), "--warning", "w"]) == 0
    r = json.loads(out.read_text())
    assert r["n_points"] == 20_000 and r["n_samples"] == 2000 and r["chunk"] == 3000
    assert r["coverage_100mm"] == 1.0 and 0.02 < r["coverage_3mm"] < 0.5  # ~17 mm point spacing
    assert r["warning"] == "w" and r["peak_working_set_mb"] > 0 and r["total_seconds"] >= 0


def test_empty_cloud_scores_zero(tmp_path):
    import trimesh
    stl = tmp_path / "cube.stl"
    trimesh.creation.box().export(str(stl))
    ply = tmp_path / "e.ply"
    write_ply(ply, np.zeros((0, 3)), np.zeros(0, dtype=np.uint16))
    out = tmp_path / "r.json"
    main(["--cloud", str(ply), "--object-stl", str(stl), "--samples", "10", "--out", str(out)])
    r = json.loads(out.read_text())
    assert r["n_points"] == 0 and r["coverage_100mm"] == 0.0




def test_point_to_mesh_rms_known_offset(tmp_path):
    """Points on a plane 2 mm outside the +z face of a unit cube: point->mesh RMS = 2 mm."""
    import trimesh
    stl = tmp_path / "cube.stl"
    trimesh.creation.box(extents=(1, 1, 1)).export(str(stl))
    g = np.random.default_rng(0).uniform(-0.4, 0.4, (5000, 2))
    pts = np.column_stack([g, np.full(5000, 0.502)])
    ply = tmp_path / "o.ply"
    write_ply(ply, pts, np.zeros(len(pts), dtype=np.uint16))
    out = tmp_path / "o.json"
    args = ["--cloud", str(ply), "--object-stl", str(stl), "--samples", "2000", "--mesh-points", "1000",
            "--seed", "5", "--chunk", "1200", "--out", str(out)]
    main(args)
    r = json.loads(out.read_text())
    assert r["n_point_to_mesh_samples"] == 1000
    assert abs(r["rms_point_to_mesh_mm"] - 2.0) < 0.01
    assert r["rms_sample_to_cloud_mm"] is not None and r["rms_sample_to_cloud_mm"] != r["rms_point_to_mesh_mm"]
    main(args)
    assert json.loads(out.read_text())["rms_point_to_mesh_mm"] == r["rms_point_to_mesh_mm"]


def test_floor_contact_is_downward_faces_only_and_full_population():
    """A cube on the floor: only its bottom face is contact; vertical faces touching the floor stay in both figures."""
    import trimesh
    from prototype.score_run import floor_contact_faces, sample_surface_faces, score_population
    m = trimesh.creation.box((1, 1, 1))
    m.apply_translation([0, 0, 0.5 + 0.2])   # lowest elevation 0.2, not z=0
    c = floor_contact_faces(m)
    assert int(c.sum()) == 2 and (np.asarray(m.face_normals)[c][:, 2] < -0.5).all()
    s, fid = sample_surface_faces(m, 6000, np.random.default_rng(1))
    d = np.where(s[:, 2] > 0.25, 0.0, np.inf)   # cloud covers everything except the points near the floor
    r = score_population(m, fid, d)
    assert r["n_samples"] == 6000                                   # nothing pre-filtered
    assert r["coverage_3mm_excl_floor_contact"] > r["coverage_3mm"]
    assert r["n_floor_contact_samples"] == int(c[fid].sum())
    keep = ~c[fid]
    assert r["coverage_3mm_excl_floor_contact"] == pytest.approx(float(np.mean(d[keep] <= 0.003)))
