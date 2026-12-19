import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import paths as P  # noqa: E402


def look_at(eye, target, up=(0, 0, 1.0)):
    eye, target, up = (np.asarray(a, float) for a in (eye, target, up))
    z = target - eye
    z /= np.linalg.norm(z)
    if abs(z @ up) > 0.999:
        up = np.array([1.0, 0, 0])
    x = np.cross(z, up)
    x /= np.linalg.norm(x)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, np.cross(z, x), z, eye
    return T


def view(eye, target, **kw):
    d = dict(unit="crane", kind="top", sensor_id="s0",
             standoff=float(np.linalg.norm(np.subtract(target, eye))),
             pose=look_at(eye, target))
    d.update(kw)
    return d


def line_views(n=5, length=8.0, z=5.0):
    return [view((x, 0, z), (x, 0, 0)) for x in np.linspace(0, length, n)]


def check_finite(samples):
    for s in samples:
        assert np.all(np.isfinite(s.pose)) and np.isfinite(s.t) and np.isfinite(s.speed)
        assert np.allclose(s.pose[:3, :3] @ s.pose[:3, :3].T, np.eye(3), atol=1e-8)


def test_line_timing_spacing_limits():
    S = P.build_path(line_views(), rate_hz=10, max_speed=2.0, max_accel=1.0)
    check_finite(S)
    t = np.array([s.t for s in S])
    assert np.allclose(np.diff(t)[:-1], 0.1) and t[0] == 0
    pos = np.array([s.pose[:3, 3] for s in S])
    assert np.allclose(pos[-1], [8, 0, 5]) and np.allclose(pos[:, 1:], [0, 5])
    assert np.all(np.diff(pos[:, 0]) >= -1e-12)
    assert max(s.speed for s in S) <= 2.0 + 1e-9
    # trapezoid: accel 2s, cruise 4s, decel 2s => 4 + 8 / ... total = 8/2 + 2 = 6 s
    assert abs(t[-1] - 6.0) < 0.05
    v = np.array([s.speed for s in S])
    assert v[0] == 0 and v[-1] < 1e-6
    # step spacing never exceeds max_speed / rate
    assert np.max(np.linalg.norm(np.diff(pos, axis=0), axis=1)) <= 2.0 / 10 + 1e-9


def test_capture_gated_during_acceleration():
    S = P.build_path(line_views(), rate_hz=10, max_speed=2.0, max_accel=1.0)
    for s in S:
        if abs(s.accel) > 0.05:
            assert not s.capturing
    cruise = [s for s in S if abs(s.accel) < 1e-9 and s.speed > 1.9]
    assert cruise and all(s.capturing for s in cruise)


def test_boresight_on_target_and_standoff():
    S = P.build_path(line_views(), rate_hz=5)
    for s in S:
        z = s.pose[:3, 2]
        d = s.target - s.pose[:3, 3]
        assert np.allclose(z, d / np.linalg.norm(d), atol=1e-8)
        assert abs(s.standoff - 5.0) < 1e-6


def test_target_track_override():
    track = lambda f: (4.0, 10.0 * f, 0.0)  # noqa: E731
    S = P.build_path(line_views(), rate_hz=5, target_track=track)
    mid = S[len(S) // 2]
    d = mid.target - mid.pose[:3, 3]
    assert np.allclose(mid.pose[:3, 2], d / np.linalg.norm(d), atol=1e-8)
    assert S[-1].target[1] == 10.0


def test_slerp_orientation_midpoint_and_no_nan():
    R0, R1 = np.eye(3), P._quat_to_mat(np.array([np.cos(np.pi / 4), 0, 0, np.sin(np.pi / 4)]))
    M = P.slerp(R0, R1, 0.5)
    assert np.allclose(M[:2, 0], [np.cos(np.pi / 4) ** 0 * np.cos(np.pi / 4), np.sin(np.pi / 4)] if False else [np.cos(np.pi / 4), np.sin(np.pi / 4)])
    # opposite-hemisphere quaternion and 180 degree turn stay finite
    R180 = np.diag([-1.0, -1.0, 1.0])
    assert np.all(np.isfinite(P.slerp(R0, R180, 0.5)))
    assert np.allclose(P.slerp(R0, R1, 0.0), R0) and np.allclose(P.slerp(R0, R1, 1.0), R1)


def test_arc_stays_on_surface_and_curvature_limit():
    r, h = 6.0, 4.0
    ang = np.linspace(0, np.pi, 9)
    vs = [view((r * np.cos(a), r * np.sin(a), h), (0, 0, 0), unit="ground", kind="side") for a in ang]
    S = P.build_path(vs, rate_hz=10, max_speed=3.0, max_accel=0.5)
    check_finite(S)
    pos = np.array([s.pose[:3, 3] for s in S])
    rad = np.hypot(pos[:, 0], pos[:, 1])
    assert np.max(np.abs(rad - r)) < 0.1  # Hermite through 9 points stays near the circle
    v = np.array([s.speed for s in S])
    assert v.max() <= np.sqrt(0.5 * r) * 1.1  # centripetal cap v^2 <= a * R


def test_stop_and_go_and_conversion_to_continuous():
    vs = line_views(4, 6.0)
    sg = P.build_path(vs, rate_hz=10, mode="stop_and_go", dwell=0.5, max_speed=2.0, max_accel=1.0)
    ct = P.stop_and_go_to_continuous(vs, rate_hz=10, max_speed=2.0, max_accel=1.0)
    check_finite(sg)
    assert all(s.capturing == s.stopped for s in sg)
    stops = {round(s.s, 6) for s in sg if s.stopped}
    assert len(stops) == 4 and all(s.speed == 0 for s in sg if s.stopped)
    assert sg[-1].t > ct[-1].t + 4 * 0.5 - 0.2  # dwell + restarts cost time
    assert any(s.capturing for s in ct) and ct[-1].t < sg[-1].t


def test_out_of_range_marked_not_dropped():
    hangar = {"bounds_min": [0, 0, 0], "bounds_max": [6, 6, 12]}
    full = P.build_path(line_views(), rate_hz=10)
    S = P.build_path(line_views(), rate_hz=10, bounds=hangar)
    assert len(S) == len(full)
    bad = [s for s in S if not s.in_range]
    assert bad and all(not s.capturing for s in bad)
    assert all(s.pose[0, 3] > 6 for s in bad)
    S2 = P.build_path(line_views(), rate_hz=10, reach=lambda p: p[0] < 2)
    assert any(not s.in_range for s in S2) and any(s.capturing for s in S2)


def test_crane_lawnmower_order_and_path():
    vs = [view((x, y, 6), (x, y, 0)) for y in (0, 3, 6) for x in (0, 4, 8)]
    vs = vs[::-1]  # scramble
    o = P.order_views(vs, "crane")
    xs = [v["pose"][0, 3] for v in o]
    ys = [v["pose"][1, 3] for v in o]
    assert ys == [0, 0, 0, 3, 3, 3, 6, 6, 6]
    assert xs == [0, 4, 8, 8, 4, 0, 0, 4, 8]
    S = P.plan_unit_path(vs, "crane", rate_hz=5, max_speed=2.0)
    check_finite(S)
    assert S[0].pose[1, 3] == 0 and abs(S[-1].pose[1, 3] - 6) < 1e-9


def test_ground_perimeter_then_underside_with_objects():
    ring = [SimpleNamespace(unit="ground", kind="side", sensor_id="g", standoff=3.0,
                            pose=look_at((10 * np.cos(a), 10 * np.sin(a), 1), (0, 0, 1)))
            for a in np.linspace(0, 2 * np.pi, 8, endpoint=False)[::-1]]
    under = [SimpleNamespace(unit="ground", kind="underside", sensor_id="g", standoff=2.0,
                             pose=look_at((x, 0, 0.5), (x, 0, 3))) for x in (2, -2)]
    ctrl = P.order_views(ring + under, "ground", center=(0, 0))
    ang = [np.arctan2(v.pose[1, 3], v.pose[0, 3]) for v in ctrl[:8]]
    assert np.all(np.diff(np.unwrap(ang)) > 0)
    assert [v.kind for v in ctrl[8:]] == ["underside"] * 2
    assert ctrl[8].pose[0, 3] < ctrl[9].pose[0, 3]
    S = P.build_path(ctrl, rate_hz=5, max_speed=3.0, max_accel=1.0, smooth=True)
    check_finite(S)
    assert S[-1].kind == "underside"


def test_degenerate_inputs():
    assert P.build_path([]) == []
    one = P.build_path([view((0, 0, 5), (0, 0, 0))], mode="stop_and_go", rate_hz=10)
    assert one and all(s.capturing for s in one)
    dup = P.build_path(line_views(3) + [line_views(3)[-1]], rate_hz=10)
    check_finite(dup)
    try:
        P.build_path([dict(pose=np.full((4, 4), np.nan), standoff=1.0)])
        assert False
    except ValueError:
        pass
