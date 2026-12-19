import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import continuous_adapter as A  # noqa: E402
from prototype.experiments import scan_modes as M  # noqa: E402

RESULT = Path(__file__).resolve().parents[1] / "experiments" / "results" / "scan_modes_tests.json"
SWEEP = M.sweep()


def test_same_route_both_modes_and_modes_used():
    r = M.compare(10, 10.0)
    assert r["continuous"]["unit_mode"] == {"crane": "continuous", "ground": "continuous"}
    assert r["stop_and_go"]["unit_mode"] == {"crane": "stop_and_go", "ground": "stop_and_go"}
    assert r["n_units"] == 2


def test_continuous_faster_than_stop_and_go_everywhere():
    assert all(r["speedup"] > 1.0 for r in SWEEP)


def test_blur_and_speed_limits_hold():
    for r in SWEEP:
        c = r["continuous"]
        assert c["blur_ok"] and c["max_capture_blur_m"] <= c["blur_limit_m"] + 1e-9
        assert c["max_speed_mps"] <= c["speed_limit_mps"] + 1e-9


def test_stop_and_go_captures_once_per_view_per_unit():
    for r in SWEEP:
        assert r["stop_and_go"]["captures"] == r["n_views"] * r["n_units"]


def test_completeness_stop_full_continuous_misses_at_most_two_views_per_unit():
    # Measured: continuous gates capture on accel/blur, so end views of each row can be
    # missed (the path accelerates/decelerates there). Stop-and-go covers every view.
    for r in SWEEP:
        n, u = r["n_views"], r["n_units"]
        assert r["stop_and_go"]["completeness"] == 1.0
        assert r["continuous"]["completeness"] >= 1 - 2 / n - 1e-9


def test_makespan_is_max_unit_time():
    for r in SWEEP:
        for m in ("continuous", "stop_and_go"):
            assert r[m]["makespan_s"] == pytest.approx(max(r[m]["unit_time_s"].values()))


def test_stop_time_grows_with_view_count_and_length_monotone():
    by = {(r["n_views"], r["length_m"]): r["stop_and_go"]["makespan_s"] for r in SWEEP}
    assert by[(40, 10.0)] > by[(5, 10.0)]
    assert by[(10, 20.0)] > by[(10, 5.0)]


def test_zero_settle_stop_still_one_capture_per_view():
    up = {u: dict(p, settle_s=0.0) for u, p in M.UNIT_DEFAULTS.items()}
    r = M.run_mode(M.synthetic_route(8, 8.0), A.STOP_AND_GO, unit_params=up)
    assert r["captures"] == 16


def test_write_report():
    results = pytest.importorskip("pytest")  # keep import side-effect free
    cases = {k: v for k, v in globals().items() if k.startswith("test_") and k != "test_write_report"}
    outcome = {}
    for name, fn in cases.items():
        try:
            fn()
            outcome[name] = "passed"
        except Exception as e:  # noqa: BLE001
            outcome[name] = f"failed: {e!r}"
    rep = dict(
        suite="test_scan_modes", synthetic_only=True,
        claim="Synthetic like-for-like comparison; not a hangar result; no 787 mission was run.",
        tests=outcome, passed=sum(v == "passed" for v in outcome.values()), total=len(outcome),
        method=dict(
            route="straight rows, 2 units (crane, ground), n_views per unit over length_m, standoff 2 m",
            sensor="MOTIONCAM_LIKE (exposure 0.002 s); stop_and_go adds per-unit settle_s",
            unit_defaults=M.UNIT_DEFAULTS, rate_hz=10.0, blur_max_m=0.001, cover_radius_m=0.5,
            note="speed/accel are the min across units in both modes; speed also capped by blur/exposure in continuous"),
        parameter_table=M.table(SWEEP))
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(rep, indent=2))
    assert rep["passed"] == rep["total"]


