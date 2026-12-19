"""Floor crop (sensed data only) and floor-contact scoring split. Small synthetic data, no b787."""
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import estimation, floor_crop as F, score_run  # noqa: E402


def _scene(floor_n=3000, z_floor=0.0, tilt_deg=0.0, seed=0):
    rng = np.random.default_rng(seed)
    xy = rng.uniform(-3, 3, (floor_n, 2))
    z = z_floor + np.tan(np.radians(tilt_deg)) * xy[:, 0] + rng.normal(0, 0.001, floor_n)
    floor = np.c_[xy, z]
    box = trimesh.creation.box(extents=(1, 1, 1))
    box.apply_translation([0, 0, 0.5])
    obj = box.sample(8000)
    obj = obj[obj[:, 2] > 0.01]          # the bottom face is never seen
    step = np.c_[rng.uniform(1.5, 2.5, (2500, 2)), np.full(2500, 0.26)]   # a big low horizontal object face
    return floor, np.vstack([obj, step]) + [0, 0, z_floor]   # the object stands on the floor


def test_plane_fit_finds_the_floor_not_a_low_object_face():
    floor, obj = _scene()
    pl = F.fit_floor_plane(np.vstack([floor, obj]))
    assert pl is not None and abs(pl["z_at_origin"]) < 0.005 and pl["n"][2] > 0.999


def test_tilted_floor_and_offset_height():
    floor, obj = _scene(z_floor=0.12, tilt_deg=0.3)       # 0.5 % slope; steeper floors need per-tile fits
    pl = F.fit_floor_plane(np.vstack([floor, obj]))
    assert pl is not None and abs(pl["z_at_origin"] - 0.12) < 0.005
    m = F.floor_mask(np.vstack([floor, obj]), pl, 0.02)
    assert m[:len(floor)].mean() > 0.99 and m[len(floor):].mean() < 0.01


def test_no_floor_points_means_nothing_is_cropped():
    _, obj = _scene()
    pl = F.fit_floor_plane(obj)
    assert pl is None or abs(pl["z_at_origin"]) < 0.05        # never the 0.26 m step
    if pl is None:
        assert not F.floor_mask(obj, None, 0.02).any()
    assert F.floor_mask(obj, None, 0.02, fallback_z=0.0).sum() == (obj[:, 2] <= 0.02).sum()


def test_streaming_floor_crop_matches_one_shot():
    floor, obj = _scene(seed=1)
    allp = np.vstack([floor, obj])
    rng = np.random.default_rng(3)
    allp = allp[rng.permutation(len(allp))]
    fc = F.FloorCrop(margin_m=0.02, reservoir=4000)
    for ch in np.array_split(allp, 7):
        fc.observe(ch)
    assert fc.fit() is not None
    keep = np.concatenate([fc.apply(ch) for ch in np.array_split(allp, 7)])
    one = ~F.floor_mask(allp, F.fit_floor_plane(allp), 0.02)
    assert (keep == one).mean() > 0.995
    rep = fc.report()
    assert rep["method"] == "ransac_plane" and rep["n_dropped"] == int((~keep).sum())


def test_floor_contact_faces_and_split_coverage():
    box = trimesh.creation.box(extents=(1, 1, 1))
    box.apply_translation([0, 0, 0.5])
    contact = score_run.floor_contact_faces(box)
    assert contact.sum() == 2 and np.allclose(box.triangles[contact][:, :, 2], 0)
    s, fid = score_run.sample_surface_faces(box, 6000, np.random.default_rng(0))
    s2 = estimation.sample_surface(box, 6000, np.random.default_rng(0))
    assert np.allclose(s, s2)                                   # same samples as the old scorer
    c = contact[fid]
    d = np.where(c, np.inf, 0.0)                               # a cloud that sees everything but the bottom
    r = score_run.floor_split_coverage(d, c)
    assert r["coverage_3mm_excl_floor_contact"] == 1.0
    assert r["coverage_3mm"] == pytest.approx(1 - c.mean()) and r["n_floor_contact_samples"] == int(c.sum())


def test_score_saved_reports_both_coverages(tmp_path):
    box = trimesh.creation.box(extents=(1, 1, 1))
    box.apply_translation([0, 0, 0.5])
    stl = tmp_path / "b.stl"
    box.export(stl)
    pts = box.sample(30000)
    pts = pts[pts[:, 2] > 0.001]
    ply = tmp_path / "c.ply"
    estimation.write_ply(ply, pts, np.ones(len(pts), np.uint16))
    r = score_run.score_saved(ply, stl, samples=5000, seed=1, mesh_points=2000)
    assert r["coverage_100mm_excl_floor_contact"] > 0.99 > r["coverage_100mm"] > 0.75
    assert r["coverage_3mm_excl_floor_contact"] > r["coverage_3mm"]
    assert r["n_floor_contact_samples"] > 0
