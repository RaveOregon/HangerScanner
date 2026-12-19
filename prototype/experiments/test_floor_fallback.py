"""Light test for integration.floor_or_known / _map_floor_z (fallback floor plane). Needs the combined patch applied.
Run: python -m pytest prototype/experiments/test_floor_fallback.py -q"""
import numpy as np
import trimesh

from prototype import integration

HANGAR = {"bounds_min": [-10.0, -10.0, -0.5], "bounds_max": [10.0, 10.0, 12.0], "floor_z": 0.37}


def test_none_falls_back_to_known_hangar_floor():
    p = integration.floor_or_known(None, HANGAR)
    assert (p["a"], p["b"], p["c"]) == (0.0, 0.0, 0.37)
    assert p["source"] == "known_hangar_floor"


def test_no_floor_z_uses_bounds_min():
    p = integration.floor_or_known(None, {"bounds_min": [0, 0, -0.5], "bounds_max": [1, 1, 1]})
    assert p["c"] == -0.5


def test_map_floor_z_is_floor_not_slab_bottom():
    slab = trimesh.creation.box((20, 20, 0.5))
    slab.apply_translation([0, 0, -0.25])          # top at z=0, bottom at -0.5
    post = trimesh.creation.box((0.2, 0.2, 3))
    post.apply_translation([5, 5, 1.5])            # small up face at z=3
    assert integration._map_floor_z(trimesh.util.concatenate([slab, post])) == 0.0


def test_fitted_plane_is_returned_unchanged_so_no_second_cut():
    fit = {"a": 1e-5, "b": 2e-5, "c": 0.0004, "n": 500, "rms_mm": 3.0}
    assert integration.floor_or_known(fit, HANGAR) is fit


def test_fallback_plane_cuts_floor_points_once():
    p = integration.floor_or_known(None, HANGAR)
    z = np.array([0.37, 0.375, 0.379, 0.40, 1.0])           # three floor returns, then object points
    pts = np.c_[np.zeros(5), np.zeros(5), z]
    above = pts[:, 2] > pts[:, 0] * p["a"] + pts[:, 1] * p["b"] + p["c"] + 0.01   # same test as _CloudSink.flush
    assert above.tolist() == [False, False, False, True, True]
