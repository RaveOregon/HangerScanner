"""Tests for prototype/physical_clearance.py (simulator-side). Analytic cube/slab cases run in a few seconds.
The b787 re-audit runs only when PHYS_CLEAR_B787_CACHE points to the pickle written by
prototype/experiments/body_clearance_plan.py (about 1-2 min): `PHYS_CLEAR_B787_CACHE=<pkl> pytest prototype/tests/test_physical_clearance.py`.
"""
import os
import pickle

import numpy as np
import pytest
import trimesh

from prototype import physical_clearance as PC


def _box(extents, center):
    m = trimesh.creation.box(extents=extents)
    m.apply_translation(center)
    return m


def _cube():  # x,y in [-1,1], z in [0,2]
    return _box((2, 2, 2), (0, 0, 1))


def _pose(eye, forward, x_axis):
    z = np.asarray(forward, float); x = np.asarray(x_axis, float)
    T = np.eye(4); T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, np.cross(z, x), z, eye
    return T


def test_exact_point_to_triangle_on_cube():
    md = PC.MeshDistance(_cube())
    P = np.array([[0, 0, 3], [3, 0, 1], [2, 2, 3], [0.5, 0.5, 2.0]], float)
    assert np.allclose(md.exact(P), [1.0, 2.0, np.sqrt(3.0), 0.0], atol=1e-9)  # face, face, corner, on the surface


def test_min_dist_matches_exact_and_caps():
    md = PC.MeshDistance(_cube())
    P = np.array([[0, 0, 3], [10, 0, 1], [0.2, 4, 1]], float)
    assert md.min_dist(P, cap=2.0) == pytest.approx(1.0, abs=1e-9)   # exact, not coarse
    assert md.min_dist(P[1:2], cap=2.0) == 2.0                      # far point returns the cap


def test_cylinder_envelope_distance():
    md = PC.MeshDistance(_cube())
    d = md.min_dist(PC.cylinder_points([3, 0, 1], 0.5, 0.7, 1.6, 0.05), cap=3.0)
    assert d == pytest.approx(1.5, abs=0.01)          # cube face x=1 to cylinder side x=2.5


def test_cable_clear_and_pierced():
    ceiling = 8.0
    near = {"views": [("crane0", _pose([1.3, 0, 1.0], [0, 0, -1], [1, 0, 0]))]}
    r = PC.audit_plan(near, _cube(), ceiling)["parts"]["crane_cable"]
    assert r["min_distance_m"] == pytest.approx(0.3 - 0.05, abs=0.01) and r["n_collisions"] == 0
    high = _box((2, 2, 2), (0, 0, 4))                 # slab body at z 3..5 above the eye
    hit = PC.audit_plan({"views": [("crane0", _pose([0, 0, 1.0], [1, 0, 0], [0, 1, 0]))]}, high, ceiling)["parts"]["crane_cable"]
    assert hit["n_collisions"] == 1 and hit["min_distance_m"] < 0.0   # cable radius makes the crossing a negative distance


def test_wheel_band_below_gate_start_is_caught():
    slab = _box((0.62, 2.0, 0.08), (0.69, 0, 0.04))   # x 0.38..1.00, z 0..0.08: below the 0.10 m gate start
    eye = [0, 0, 0.4]
    plan = {"views": [("ground0", _pose(eye, [1, 0, 0], [0, -1, 0]))]}
    res = PC.audit_plan(plan, slab, 8.0)
    assert res["parts"]["ground_wheels"]["n_collisions"] == 1            # wheel band z 0..0.10 reaches the slab
    assert res["parts"]["ground_chassis"]["min_distance_m"] < 0.03
    # the current gate cylinder (r0.5, z 0.1..1.0) sees only the 0.02 m vertical gap and would not call this a collision
    gate = PC.MeshDistance(slab).min_dist(PC.cylinder_points(eye, 0.5, 0.1, 1.0, 0.05), cap=2.0)
    assert 0.0 < gate == pytest.approx(0.02, abs=0.01)


def test_ground_sensor_body_depends_on_tilt():
    ceil = _box((6, 6, 1), (0, 0, 3.5))               # underside at z=3
    up = PC.audit_plan({"views": [("ground0", _pose([0, 0, 1], [0, 0, 1], [1, 0, 0]))]}, ceil, 9.0)["parts"]["ground_sensor_body"]
    dn = PC.audit_plan({"views": [("ground0", _pose([0, 0, 1], [0, 0, -1], [1, 0, 0]))]}, ceil, 9.0)["parts"]["ground_sensor_body"]
    assert up["min_distance_m"] == pytest.approx(2.0, abs=0.03)          # body sits below the eye when looking up
    assert dn["min_distance_m"] == pytest.approx(1.85, abs=0.03)         # body 0.15 m above the eye when looking down


def test_unmodeled_parts_are_explicit_not_clear():
    r = PC.audit_plan({"views": [("crane0", _pose([0, 0, 5], [0, 0, -1], [1, 0, 0]))]}, _cube(), 8.0)["parts"]
    for k in ("crane_arm", "crane_tracker", "ground_arm"):
        assert r[k]["modeled"] is False and r[k]["min_distance_m"] is None and "unmodeled" in r[k]["source"]


def test_segments_report_swept_parts():
    plan = {"views": [], "polylines": {"ground0": np.array([[-3, 3, 0.4], [3, 3, 0.4]]), "crane0": np.array([[3, -3, 3.0], [-3, -3, 3.0]])}}
    r = PC.audit_plan(plan, _cube(), 8.0)["segments"]
    assert r["ground_chassis_swept"]["min_distance_m"] == pytest.approx(3 - 1 - 0.29, abs=0.06)  # y gap 2 minus half width, any heading along x
    assert r["crane_head_swept"]["min_distance_m"] > 0.9


@pytest.mark.skipif("PHYS_CLEAR_B787_CACHE" not in os.environ, reason="needs the b787 plan cache (see module docstring)")
def test_b787_saved_plan_reaudit():
    from prototype import integration as I
    C = pickle.load(open(os.environ["PHYS_CLEAR_B787_CACHE"], "rb"))
    sim = I.Simulator(I.load_config(), "b787_10")
    res = PC.audit_plan({"views": C["views"], "polylines": C["polylines"]}, sim.object_mesh, float(sim.known_hangar["bounds_max"][2]),
                        leg_step_m=0.1, parts={"crane_head": {"radius_m": 0.5, "up_m": 0.6, "down_m": 0.3}})
    assert res["parts"]["crane_cable"]["n_collisions"] >= 40     # audit found 54 of 533 under 0 m
    assert res["segments"]["ground_head_swept"]["min_distance_m"] == pytest.approx(0.0959, abs=0.02)


def test_segments_check_swept_cable_and_mast():
    """Travel legs sample the cable column (crane) and the mast (ground), as collision_log.py does."""
    plan = {"views": [], "polylines": {"ground0": np.array([[-3, -1.4, 1.2], [3, -1.4, 1.2]]),
                                        "crane0": np.array([[-3, 1.5, 1.0], [3, 1.5, 1.0]])}}
    r = PC.audit_plan(plan, _cube(), 8.0)["segments"]
    mast_r, cable_r = PC.DEFAULT_PARTS["ground_mast"]["radius_m"], PC.DEFAULT_PARTS["crane_cable"]["radius_m"]
    assert r["ground_mast_swept"]["min_distance_m"] == pytest.approx(0.4 - mast_r, abs=0.06)
    assert r["crane_cable_swept"]["min_distance_m"] == pytest.approx(0.5 - cable_r, abs=0.06)
    # a cable leg that passes through the cube is a collision
    hit = PC.audit_plan({"views": [], "polylines": {"crane0": np.array([[-3, 0.0, 1.0], [3, 0.0, 1.0]])}}, _cube(), 8.0)["segments"]
    assert hit["crane_cable_swept"]["n_collisions"] > 0
