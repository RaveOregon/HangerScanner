import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "prototype"))
from simcore import World, load_world  # noqa: E402


@pytest.fixture(scope="module")
def world():
    hangar = trimesh.creation.box(extents=(20, 20, 10))      # centred at origin
    obj = trimesh.creation.box(extents=(2, 2, 2))
    obj.apply_translation((5, 0, 0))
    return World(hangar, obj)


def test_hits_and_ids(world):
    o = np.array([[0, 0, 0], [0, 0, 0]], float)
    d = np.array([[1, 0, 0], [0, 0, 2]], float)  # unnormalised ok
    h = world.raycast(o, d, 100)
    assert list(h.ray_ids) == [0, 1]
    np.testing.assert_allclose(h.distances, [4, 5], atol=1e-6)
    np.testing.assert_allclose(h.positions, [[4, 0, 0], [0, 0, 5]], atol=1e-6)
    assert h.triangle_ids[0] >= world.n_hangar_faces   # object
    assert h.triangle_ids[1] < world.n_hangar_faces    # hangar


def test_no_hit_and_max_range(world):
    o = np.array([[0, 0, 0], [0, 0, 0], [50, 0, 0]], float)
    d = np.array([[1, 0, 0], [0, 0, 1], [1, 0, 0]], float)
    h = world.raycast(o, d, 4.5)
    assert list(h.ray_ids) == [0]          # ray1 out of range, ray2 outside the room
    assert len(world.raycast(np.zeros((0, 3)), np.zeros((0, 3))).ray_ids) == 0
    assert len(world.raycast([0, 0, 0], [0, 0, 0]).ray_ids) == 0  # zero direction


def test_clearance(world):
    assert world.clearance([-5, 0, 0]) == pytest.approx(5, abs=0.3)  # wall at x=-10; object 9.. away
    assert world.clearance([0, 0, 0], max_range=1.0) == 1.0


def test_official_smoke():
    d = ROOT / "data" / "official"
    w = load_world(d / "Hangar_model.stl", d / "b787_10.stl")
    c = np.asarray(w.mesh.bounds).mean(0)
    dirs = np.random.default_rng(0).normal(size=(200, 3))
    h = w.raycast(np.tile(c, (200, 1)), dirs, 1e4)
    assert len(h.ray_ids) > 0
    assert np.all(h.distances > 0)
