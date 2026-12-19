import numpy as np
import pytest

from prototype.sensors import (CANDIDATES, SNAPSHOT_MOTION, STOP_AND_GO,
                               ConstantAccelPose, Sensor, SensorSpec, make_pose,
                               stop_and_go_duration)

SPEC = SensorSpec("t", "fine", fov_deg=(60, 40), range_m=(0.5, 3.0),
                  resolution=(64, 48), noise_sigma_m=0.0, exposure_s=0.1,
                  timestamp_offset_s=0.0)
TRAJ0 = ConstantAccelPose(make_pose())


def test_constant_velocity_accel_pose():
    tr = ConstantAccelPose(make_pose(t=(1, 0, 0)), velocity=(2, 0, 0), accel=(0, 4, 0))
    assert np.allclose(tr.pose(0.5)[:3, 3], [2.0, 0.5, 0.0])
    tr = ConstantAccelPose(make_pose(), yaw_rate=np.pi / 2)
    assert np.allclose(tr.pose(1.0)[:3, :3] @ [1, 0, 0], [0, 1, 0])


def test_fov_range_filter():
    pts = [[0, 0, 1], [0, 0, 4], [0, 0, 0.2], [0, 0, -1], [1.0, 0, 1.0]]
    cap = Sensor(SPEC, "a").capture(pts, TRAJ0, 0.0)
    assert np.allclose(cap.points_sensor, [[0, 0, 1]])  # only the first is in FOV+range


def test_resolution_keeps_one_per_pixel():
    pts = [[0, 0, 1.0], [0, 0, 2.0]]  # same ray, same pixel
    cap = Sensor(SPEC, "a").capture(pts, TRAJ0, 0.0)
    assert np.allclose(cap.points_sensor, [[0, 0, 1.0]])


def test_noise_is_gaussian_along_ray_and_deterministic():
    spec = SensorSpec("n", "fine", fov_deg=(10, 10), range_m=(0.5, 3),
                      resolution=(4000, 4000), noise_sigma_m=0.01)
    th = np.linspace(-0.05, 0.05, 2000)
    pts = np.c_[th, np.zeros_like(th), np.full_like(th, 1.0)]
    a = Sensor(spec, "a", seed=7).capture(pts, TRAJ0, 0.0)
    b = Sensor(spec, "b", seed=7).capture(pts, TRAJ0, 0.0)
    c = Sensor(spec, "c", seed=8).capture(pts, TRAJ0, 0.0)
    assert np.array_equal(a.points_sensor, b.points_sensor)
    assert not np.array_equal(a.points_sensor, c.points_sensor)
    err = np.linalg.norm(a.points_sensor, axis=1) - np.linalg.norm(pts, axis=1)
    assert abs(err.mean()) < 0.001 and abs(err.std() - 0.01) < 0.001


def test_stop_and_go_exact_pose_and_timestamp_offset():
    tr = ConstantAccelPose(make_pose(), velocity=(1, 0, 0))
    spec = SensorSpec("o", "fine", noise_sigma_m=0.0, timestamp_offset_s=0.05)
    cap = Sensor(spec, "a").capture([[1.0, 0, 2.0]], tr, 1.0, STOP_AND_GO)
    assert cap.timestamp == pytest.approx(1.05)
    assert np.allclose(cap.actual_pose[:3, 3], [1.0, 0, 0])
    assert np.allclose(cap.pose[:3, 3], [1.05, 0, 0])      # error = v * offset
    assert np.allclose(cap.points_sensor, [[0.0, 0, 2.0]])  # seen from actual pose


def test_snapshot_motion_smears_points_by_velocity_times_exposure():
    tr = ConstantAccelPose(make_pose(), velocity=(1, 0, 0))
    spec = SensorSpec("m", "fine", noise_sigma_m=0.0, exposure_s=0.1)
    world = [[0.0, 0, 2.0], [0.0, 0.01, 2.0]]   # distinct pixels, same world x
    cap = Sensor(spec, "a").capture(world, tr, 0.0, SNAPSHOT_MOTION)
    # fractions 0.25 and 0.75 of the exposure -> sensor x = 0.025 and 0.075
    assert np.allclose(cap.points_sensor[:, 0], [-0.025, -0.075])
    assert np.allclose(cap.actual_pose[:3, 3], [0.05, 0, 0])


def test_candidates_are_flagged_assumptions_and_duration():
    assert all(s.assumption for s in CANDIDATES.values())
    assert stop_and_go_duration(SPEC.__class__("d", "fine", exposure_s=0.1, settle_s=0.4), 3, 2.0) \
        == pytest.approx(3 * 0.5 + 2 * 2.0)
    with pytest.raises(ValueError):
        Sensor(SPEC, "a").capture([[0, 0, 1]], TRAJ0, 0.0, "bogus")
