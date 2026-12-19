"""Synthetic repro for the continuous-vs-stop RMS gap (M2).
The gap was floor returns in the cloud, not motion skew: at the real exposure (1e-5 s) and speed (0.5 m/s) the
motion skew is 0.005 mm and est-vs-actual pose error is ~0."""
import numpy as np

from prototype import sensors


def _plane_points(n=400):
    g = np.linspace(-0.3, 0.3, 20)
    x, y = np.meshgrid(g, g)
    return np.c_[x.ravel(), y.ravel(), np.full(x.size, 1.0)]  # wall 1 m in front of sensor (z forward)


def _rms_plane(mode, v):
    spec = sensors.SensorSpec("t", "fine", noise_sigma_m=0.0, exposure_s=1e-5, settle_s=0.0)
    s = sensors.Sensor(spec, "s")
    traj = sensors.ConstantAccelPose(np.eye(4), velocity=(v, 0, 0))
    w = _plane_points()
    c = s.capture(w, traj, 0.0, mode)
    est = c.pose
    back = (est @ np.c_[c.points_sensor, np.ones(len(w))].T).T[:, :3]
    return float(np.sqrt(np.mean((back - w) ** 2))) * 1000, c


def test_motion_skew_negligible_at_design_speed():
    rms_c, c = _rms_plane(sensors.SNAPSHOT_MOTION, 0.5)
    rms_s, _ = _rms_plane(sensors.STOP_AND_GO, 0.0)
    assert rms_c < 0.01 and abs(rms_c - rms_s) < 0.01  # mm
    assert np.linalg.norm(c.pose[:3, 3] - c.actual_pose[:3, 3]) < 1e-5


