import numpy as np
from prototype.sensors import ConstantAccelPose, Sensor, MOTIONCAM_LIKE, SNAPSHOT_MOTION


def test_snapshot_motion_matches_per_point_loop():
    rng = np.random.default_rng(0)
    T0 = np.eye(4)
    T0[:3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    T0[:3, 3] = [1.0, 2.0, 3.0]
    tr = ConstantAccelPose(T0, velocity=(0.5, -0.2, 0.1), accel=(0.1, 0.0, 0.05), yaw_rate=0.3)
    w = rng.uniform(-1, 1, (50, 3)) + [1.0, 2.0, 3.0]
    s = MOTIONCAM_LIKE
    frac = (np.arange(len(w)) + 0.5) / len(w)
    wh = np.c_[w, np.ones(len(w))]
    ref = np.array([(np.linalg.inv(tr.pose(4.0 + f * s.exposure_s)) @ wh[i])[:3] for i, f in enumerate(frac)])
    seen = {}
    spec = type(s)(**{**s.__dict__, "noise_sigma_m": 0.0}) if hasattr(s, "__dict__") else s
    orig = spec.observe
    object.__setattr__(spec, "observe", lambda ps, rng_: seen.setdefault("ps", ps) is None or orig(ps, rng_))
    Sensor(spec, "x").capture(w, tr, 4.0, SNAPSHOT_MOTION)
    assert np.allclose(seen["ps"], ref, atol=1e-9)
