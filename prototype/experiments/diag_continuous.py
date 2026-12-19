"""Diagnostic: per-capture estimated-vs-actual pose error and velocity during a Small run.
.venv/Scripts/python prototype/experiments/diag_continuous.py --object L_shape_x2 --mode continuous ... (same args as run_small)
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import sensors  # noqa: E402
from prototype import integration  # noqa: E402

REC = []
_orig = sensors.Sensor.capture


def cap(self, world_points, traj, t, mode=sensors.STOP_AND_GO):
    c = _orig(self, world_points, traj, t, mode)
    if len(c.points_sensor):
        dp = np.linalg.norm(c.pose[:3, 3] - c.actual_pose[:3, 3])
        dR = np.linalg.norm(c.pose[:3, :3] - c.actual_pose[:3, :3])
        w = np.asarray(world_points); fl = float((w[:, 2] < 0.02).mean()); ax = traj.pose0[:3, :3] @ np.array([0, 0, 1.0]); REC.append((self.sensor_id, float(np.linalg.norm(traj.velocity)), float(dp), float(dR), len(c.points_sensor), fl, tuple(np.round(traj.pose0[:3, 3], 2)), tuple(np.round(ax, 2))))
    return c


def main():
    sensors.Sensor.capture = cap
    rc = integration.main()
    a = np.array([r[1:5] for r in REC])
    print("n", len(REC))
    print("speed m/s  mean %.3f max %.3f" % (a[:, 0].mean(), a[:, 0].max()))
    print("est-actual pose dist mm  mean %.3f max %.3f" % (a[:, 1].mean() * 1e3, a[:, 1].max() * 1e3))
    print("est-actual rot frob  max %.2e" % a[:, 2].max())
    for r in REC:
        if True:
            print('%s v=%.2f n=%d floorfrac=%.2f eye=%s zaxis=%s' % (r[0], r[1], r[4], r[5], r[6], r[7]))
    for r in []:
        print(r)
    sys.exit(rc)


if __name__ == "__main__":
    main()
