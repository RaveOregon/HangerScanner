import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from estimation import Stitcher, inject_pose_noise, read_ply, score_cloud, write_ply, sample_surface


def _pose(t):
    p = np.eye(4)
    p[:3, 3] = t
    return p


class Cap:
    """Capture whose actual_pose is a trap: the stitcher must never read it."""

    def __init__(self, sid, pts, est):
        self.sensor_id, self.points_sensor, self.pose_est = sid, pts, est

    @property
    def actual_pose(self):
        raise AssertionError("stitcher read actual_pose")


def test_ply_roundtrip(tmp_path):
    pts = np.random.default_rng(0).random((50, 3))
    ids = np.arange(50) % 5
    f = tmp_path / "a.ply"
    write_ply(f, pts, ids)
    assert f.read_bytes().startswith(b"ply\nformat binary_little_endian")
    p2, i2 = read_ply(f)
    assert np.allclose(p2, pts, atol=1e-6) and (i2 == ids).all()


def test_pose_noise_zero_and_nonzero():
    p = _pose([1, 2, 3])
    assert np.allclose(inject_pose_noise(p, 0, 0), p)
    q = inject_pose_noise(p, 0.01, 0.01, np.random.default_rng(1))
    assert 0 < np.linalg.norm(q[:3, 3] - p[:3, 3]) < 0.1
    assert np.allclose(q[:3, :3] @ q[:3, :3].T, np.eye(3), atol=1e-9)


def test_stitcher_uses_estimated_pose_only():
    pts = np.zeros((2, 3))
    cloud, ids = Stitcher().stitch([Cap(3, pts, _pose([1, 0, 0])), Cap(7, pts, _pose([0, 2, 0]))])
    assert np.allclose(cloud, [[1, 0, 0], [1, 0, 0], [0, 2, 0], [0, 2, 0]])
    assert list(ids) == [3, 3, 7, 7]


class Box:
    """Minimal unit-cube triangle mesh (same attrs score_cloud needs as trimesh)."""

    def __init__(self):
        import trimesh
        m = trimesh.creation.box((1, 1, 1))
        self.triangles, self.area_faces = m.triangles, m.area_faces


def test_score_cloud_smoke():
    box = Box()
    full = sample_surface(box, 20000, np.random.default_rng(5))
    s = score_cloud(full, box, n_samples=2000, rng=np.random.default_rng(2))
    assert s["coverage_100mm"] > 0.99 and 0.02 < s["coverage_3mm"] < s["coverage_100mm"]
    half = full[full[:, 2] > 0]
    h = score_cloud(half, box, n_samples=2000, rng=np.random.default_rng(2))
    assert h["coverage_100mm"] < s["coverage_100mm"]
    assert score_cloud(np.zeros((0, 3)), box, n_samples=10)["coverage_3mm"] == 0.0
