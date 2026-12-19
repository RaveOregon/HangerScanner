import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import continuous_adapter as A  # noqa: E402
from prototype import paths as P  # noqa: E402
from prototype.sensors import MOTIONCAM_LIKE, ZIVID_LIKE  # noqa: E402

RESULT = Path(__file__).resolve().parents[1] / "experiments" / "results" / "continuous_adapter_tests.json"


def look_at(eye, target):
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    z = target - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, [1.0, 0, 0] if abs(z[2]) > 0.999 else [0, 0, 1.0])
    x /= np.linalg.norm(x)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, np.cross(z, x), z, eye
    return T


def view(eye, sid="c0", unit="crane"):
    return dict(unit=unit, kind="top", sensor_id=sid, standoff=5.0,
                pose=look_at(eye, (eye[0], eye[1], 0.0)))


def line(sid="c0", unit="crane", n=5, length=8.0, z=5.0, y=0.0):
    return [view((x, y, z), sid, unit) for x in np.linspace(0, length, n)]


# Fast exposure so blur cap (1 mm / 0.002 s = 0.5 m/s) is the binding speed limit.
def test_speed_capped_by_blur_and_gating():
    r = A.plan_adapted(line(), MOTIONCAM_LIKE, max_speed=2.0, max_accel=1.0)
    assert r.unit_mode == {"c0": "continuous"}
    vcap = 0.001 / MOTIONCAM_LIKE.exposure_s
    assert max(s.speed for s in r.samples) <= vcap + 1e-9
    assert all(s.speed * MOTIONCAM_LIKE.exposure_s <= 0.001 + 1e-9 for s in r.captures)
    assert r.captures and len(r.captures) > len(line())  # sweep, not one per view


def test_motion_limit_gates_capture_even_when_path_allows():
    path = P.build_path(P.order_views(line()), rate_hz=10, max_speed=2.0, max_accel=1.0,
                        capture_accel_max=10.0)
    fast = [q for q in path if q.capturing and q.speed * MOTIONCAM_LIKE.exposure_s > 0.001]
    assert fast  # raw path would capture while too fast
    rows = A.adapt_samples(path, MOTIONCAM_LIKE, blur_max_m=0.001)
    assert all(not r.capturing for r, q in zip(rows, path) if q.speed * MOTIONCAM_LIKE.exposure_s > 0.001 + 1e-12)


def test_stop_and_go_sensor_never_continuous():
    assert not A.motion_capable(ZIVID_LIKE)
    assert A.motion_capable(MOTIONCAM_LIKE)
    assert A.resolve_mode(ZIVID_LIKE, "continuous") == "stop_and_go"
    with pytest.raises(ValueError):
        A.resolve_mode(ZIVID_LIKE, "continuous", strict=True)
    r = A.plan_adapted(line(n=4), ZIVID_LIKE, mode="continuous")
    assert r.unit_mode["c0"] == "stop_and_go" and r.notes
    caps = r.captures
    assert len(caps) == 4  # one per view
    assert all(c.speed == 0.0 and c.mode == "stop_and_go" for c in caps)
    # each capture waited at least the settle time after arriving
    stopped = [s for s in r.samples if s.speed == 0.0]
    for c in caps:
        run = [s for s in stopped if np.allclose(s.pose[:3, 3], c.pose[:3, 3])]
        assert c.t - min(s.t for s in run) >= ZIVID_LIKE.settle_s - 1e-9


def test_timestamps_monotonic_and_start_at_t0():
    r = A.plan_adapted(line() + line("g0", "ground", y=3.0), MOTIONCAM_LIKE, t0=100.0)
    t = [s.t for s in r.samples]
    assert t == sorted(t) and t[0] == 100.0
    for sid in ("c0", "g0"):
        ts = [s.t for s in r.samples if s.sensor_id == sid]
        assert ts == sorted(ts) and ts[0] == 100.0 and len(set(ts)) == len(ts)
        assert abs(r.unit_time_s[sid] - (ts[-1] - 100.0)) < 1e-12


def test_per_unit_time_and_per_unit_spec():
    short, long_ = line("c0", n=3, length=2.0), line("c1", n=3, length=12.0, y=2.0)
    r = A.plan_adapted(short + long_, MOTIONCAM_LIKE)
    assert r.unit_time_s["c1"] > r.unit_time_s["c0"] > 0
    assert r.makespan_s == r.unit_time_s["c1"]
    mixed = A.plan_adapted(line("c0") + line("g0", "ground", y=3.0),
                           {"c0": MOTIONCAM_LIKE, "g0": ZIVID_LIKE})
    assert mixed.unit_mode == {"c0": "continuous", "g0": "stop_and_go"}
    # stop-and-go unit pays settle at every view, so it is slower than the sweep unit
    assert mixed.unit_time_s["g0"] > 5 * ZIVID_LIKE.settle_s


def test_empty_path():
    r = A.plan_adapted([], MOTIONCAM_LIKE)
    assert r.samples == [] and r.unit_time_s == {} and r.makespan_s == 0.0 and r.captures == []
    assert A.adapt_samples([], MOTIONCAM_LIKE) == []


def test_single_view_and_out_of_range_not_captured():
    r = A.plan_adapted([view((1, 1, 5))], MOTIONCAM_LIKE)
    assert len(r.samples) >= 1
    out = A.plan_adapted(line(), MOTIONCAM_LIKE, reach=lambda p: False)
    assert out.samples and not out.captures


def test_runner_fields_and_velocity():
    r = A.plan_adapted(line(), MOTIONCAM_LIKE)
    s = r.samples[len(r.samples) // 2]
    assert s.pose.shape == (4, 4) and s.sensor_id == "c0" and s.unit == "crane"
    assert abs(np.linalg.norm(s.velocity) - s.speed) < 0.05 + 0.1 * s.speed


# ---- evidence writer: python -m prototype.tests.test_continuous_adapter
def _write_evidence():
    results = {}

    class Plugin:
        def pytest_runtest_logreport(self, report):
            if report.when == "call":
                results[report.nodeid.split("::")[-1]] = {"outcome": report.outcome,
                                                          "duration_s": round(report.duration, 4)}

    t = time.perf_counter()
    rc = pytest.main([__file__, "-q", "-p", "no:cacheprovider"], plugins=[Plugin()])
    wall = time.perf_counter() - t
    timing = {}
    for name, spec, mode in (("motioncam_continuous", MOTIONCAM_LIKE, "continuous"),
                             ("zivid_stop_and_go", ZIVID_LIKE, "stop_and_go")):
        views = line("c0", n=9, length=16.0) + line("c1", n=9, length=16.0, y=3.0)
        t = time.perf_counter()
        r = A.plan_adapted(views, spec, mode=mode, max_speed=2.0, max_accel=1.0)
        timing[name] = {"plan_wall_s": round(time.perf_counter() - t, 4), "views": len(views),
                        "samples": len(r.samples), "captures": len(r.captures),
                        "unit_time_s": {k: round(v, 3) for k, v in r.unit_time_s.items()},
                        "makespan_s": round(r.makespan_s, 3), "unit_mode": r.unit_mode}
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps({
        "module": "prototype/continuous_adapter.py", "pytest_exit_code": int(rc),
        "passed": sum(v["outcome"] == "passed" for v in results.values()),
        "total": len(results), "pytest_wall_s": round(wall, 3), "tests": results,
        "simulated_mission_timing": timing,
        "note": "mission times are simulated seconds from synthetic 2x9-view lines (16 m), not a hangar run",
    }, indent=2), encoding="utf-8")
    return int(rc)


if __name__ == "__main__":
    sys.exit(_write_evidence())
