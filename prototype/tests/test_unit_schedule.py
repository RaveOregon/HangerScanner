import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import unit_schedule as U  # noqa: E402
from prototype.planner import PathPoint  # noqa: E402

ENV = {"r_crane": 0.5, "crane_down_m": 0.3, "r_ground": 0.5, "ground_up_m": 0.6, "gap_m": 0.2, "min_center_m": 1.0,
       "floor_z": 0.0, "ceiling_z": 15.0}
HANGAR = {"bounds_min": np.array([-20.0, -20, 0]), "bounds_max": np.array([20.0, 20, 15])}


def _pose(p):
    T = np.eye(4)
    T[:3, 3] = p
    return T


def _route(sid, pts, dwell=2.0, speed=0.5):
    """stop_and_go style: one point per stop at its departure time (move, then dwell)."""
    out, t, prev = [], 0.0, None
    for p in pts:
        p = np.asarray(p, float)
        if prev is not None:
            t += np.linalg.norm(p - prev) / speed
        t += dwell
        out.append(PathPoint(t, _pose(p), sid, True, 1.0))
        prev = p
    return out


def test_pair_gap_uses_height_bands():
    g, c = U.pair_gap("ground", [[0, 0, 0.4]], "ground", [[1.0, 0, 0.4]], ENV)
    assert np.isclose(g[0], 0.0) and np.isclose(c[0], 1.0)
    g, _ = U.pair_gap("crane", [[0, 0, 5.0]], "ground", [[0.2, 0, 0.4]], ENV)   # crane far above a bot
    assert g[0] > 3.5
    g, _ = U.pair_gap("crane", [[0, 0, 1.5]], "ground", [[0.2, 0, 1.0]], ENV)   # same height band: xy only
    assert g[0] < 0
    g, _ = U.pair_gap("crane", [[0, 0, 5.0]], "crane", [[0.9, 0, 9.0]], ENV)    # cable column: xy only
    assert g[0] < 0.2


def test_trajectory_model_matches_the_audit():
    from prototype import collision_log
    path = _route("ground0", [[0, 0, 0.4], [3, 0, 0.4], [3, 2, 0.4]])
    poly = {"ground0": np.array([[0, 0, 0.4], [1.5, -1.0, 0.4], [3, 0, 0.4], [3, 2, 0.4]])}
    tr = U.UnitTrack("ground0", path, poly["ground0"], 0.5)
    au = collision_log.build_trajectories(path, poly, 0.5, ds_m=0.05)["ground0"]
    for t in np.linspace(0, path[-1].t + 3, 97):
        assert np.linalg.norm(tr.pos([t])[0] - au.at(t)[0]) < 0.06


def test_crossing_bots_are_delayed_until_the_gap_holds():
    a = _route("ground0", [[-4, 0, 0.4], [4, 0, 0.4]])
    b = _route("ground1", [[0, -4, 0.4], [0, 4, 0.4]])
    before = U.separation_report(a + b, None, 0.5, ENV)
    assert not before["ok"]
    t0 = time.perf_counter()
    out, rep = U.schedule_units(a + b, None, 0.5, ENV)
    assert time.perf_counter() - t0 < 5
    after = U.separation_report(out, None, 0.5, ENV)
    assert after["ok"] and rep["n_unresolved"] == 0
    assert after["pairs"]["ground-ground"]["min_gap_m"] >= 0.2 and after["pairs"]["ground-ground"]["min_center_m"] >= 1.0
    assert sum(rep["delay_s"].values()) > 0
    # waits only: every unit visits the same points in the same order, never sooner than planned
    for sid, src in (("ground0", a), ("ground1", b)):
        got = sorted([q for q in out if q.sensor_id == sid], key=lambda q: q.t)
        assert [tuple(q.pose[:3, 3]) for q in got] == [tuple(q.pose[:3, 3]) for q in src]
        assert all(g.t >= s.t - 1e-9 for g, s in zip(got, src))
        assert all(np.diff([q.t for q in got]) >= np.diff([q.t for q in src]) - 1e-9)


def test_three_unit_kinds_all_pairs_checked():
    c0 = _route("crane0", [[-3, 0, 1.2], [3, 0, 1.2]])
    c1 = _route("crane1", [[0.4, -3, 6.0], [0.4, 3, 6.0]])     # crosses crane0 in xy: its cable would hit
    g0 = _route("ground0", [[0, -3, 0.4], [0, 3, 0.4]])        # crosses crane0's low head band
    out, rep = U.schedule_units(c0 + c1 + g0, None, 0.5, ENV)
    chk = U.separation_report(out, None, 0.5, ENV)
    assert chk["ok"] and rep["n_unresolved"] == 0
    assert set(chk["pairs"]) == {"crane-crane", "crane-ground"}  # one ground unit: no ground-ground pair


def test_staging_points_are_outside_the_work_zone_and_apart():
    a = _route("ground0", [[1, 0, 0.4], [0, 1, 0.4]])
    b = _route("ground1", [[1.2, 0.2, 0.4], [-1, 0, 0.4]])
    ok = lambda kind, e, aim: np.ones(len(np.atleast_2d(e)), bool)
    path, rep = U.add_staging(a + b, (0, 0), 4.0, ok, HANGAR, ENV)
    st = [q for q in path if not q.capturing]
    assert len(st) == 4 and all(np.hypot(*q.pose[:2, 3]) >= 4.0 - 1e-9 for q in st)
    xyz = np.array([q.pose[:3, 3] for q in st])
    for i in range(4):
        for j in range(i + 1, 4):
            assert U.pair_gap("ground", xyz[i], "ground", xyz[j], ENV)[0][0] >= 0.2
    out, srep = U.schedule_units(path, None, 0.5, ENV)
    assert U.separation_report(out, None, 0.5, ENV)["ok"] and srep["n_unresolved"] == 0
    blocked = lambda kind, e, aim: np.atleast_2d(e)[:, 0] < 2.0     # only legs heading to -x pass
    _, rep2 = U.add_staging(a, (0, 0), 4.0, blocked, HANGAR, ENV)
    assert all(v is None or v["xyz"][0] < 2.0 for v in rep2["ground0"].values())


def test_head_on_swap_cannot_be_fixed_by_waiting_and_is_reported():
    c0 = _route("crane0", [[-3, 0, 1.2], [3, 0, 1.2]])
    c1 = _route("crane1", [[3, 0.4, 6.0], [-3, 0.4, 6.0]])     # same corridor, opposite way: no wait resolves it
    out, rep = U.schedule_units(c0 + c1, None, 0.5, ENV)
    assert rep["n_unresolved"] == 1 and not U.separation_report(out, None, 0.5, ENV)["ok"]


def test_long_delay_on_a_multi_stop_route_keeps_later_times_ordered():
    # bot a must wait at its start much longer than its later legs take; the check must see the whole shifted route
    a = _route("ground0", [[-4, 0, 0.4], [0, 0, 0.4], [0, 1.5, 0.4], [1.5, 1.5, 0.4]], dwell=0.5)
    b = _route("ground1", [[0, -6, 0.4], [0, 6, 0.4], [0, -6, 0.4], [0, 6, 0.4]], dwell=0.5)  # sweeps x=0 three times
    out, rep = U.schedule_units(a + b, None, 0.5, ENV)
    chk = U.separation_report(out, None, 0.5, ENV)
    assert rep["n_unresolved"] == 0 and chk["ok"], (rep, chk["worst"])
    ts = sorted(q.t for q in out if q.sensor_id == "ground0")
    assert ts == sorted(ts) and sum(rep["delay_s"].values()) > 0


def test_idle_units_are_parked_outside_routes_and_held_to_the_end():
    from prototype.planner import look_at
    a = _route("ground0", [[1, 0, 0.4], [0, 1, 0.4]])
    ok = lambda kind, e, aim: np.ones(len(np.atleast_2d(e)), bool)
    path, rep = U.add_idle_units(a, ["crane0", "crane1", "ground0"], (0, 0), 4.0, ok, HANGAR, ENV,
                                 {"crane": 3.0, "ground": 0.4}, look_at)
    assert set(rep) == {"crane0", "crane1"} and all(v is not None for v in rep.values())
    parked = [q for q in path if q.sensor_id.startswith("crane")]
    assert len(parked) == 4 and not any(q.capturing for q in parked)
    assert all(np.hypot(*q.pose[:2, 3]) >= 4.0 - 1e-9 and abs(q.pose[2, 3] - 3.0) < 1e-9 for q in parked)
    out, srep = U.schedule_units(path, None, 0.5, ENV)
    out = U.stretch_idle(out, {"crane0", "crane1"}, max(q.t for q in out))
    assert srep["n_unresolved"] == 0 and U.separation_report(out, None, 0.5, ENV)["ok"]
    t_end = max(q.t for q in out)
    for sid in ("crane0", "crane1"):
        ts = sorted(q.t for q in out if q.sensor_id == sid)
        assert ts[0] == 0.0 and ts[-1] == t_end                         # a timed pose from start to mission end


def test_unresolved_unit_is_grounded_not_flown(monkeypatch):
    """separate_units: a unit the scheduler cannot separate (head-on swap) loses its views and is parked; the
    remaining plan passes the separation check."""
    from prototype import integration as I
    from prototype.planner import SearchResult
    a = _route("ground0", [[-3, 0, 0.4], [3, 0, 0.4]])
    b = _route("ground1", [[3, 0, 0.4], [-3, 0, 0.4]])
    pts = np.array([[0.0, 5.0, 0.5], [0.2, 5.2, 0.8]])
    found = SearchResult(pts, pts.min(0), pts.max(0))
    cfg = {**I.load_config(I.DEFAULT_CONFIG)}
    cfg["unit_separation"] = {**cfg["unit_separation"], "staging": False}
    cfg["layout"] = {**cfg["layout"], "crane_fine": 0, "ground_fine": 2}
    cfg["ground"] = {**cfg["ground"], "sensors_per_bot_list": [1, 1]}
    cfg["crane"] = {k: v for k, v in cfg["crane"].items() if k not in ("heads", "head_offsets")}
    path, rep = I.separate_units(a + b, None, found, HANGAR, cfg)
    assert rep["grounded_units"] and rep["n_views_grounded"] >= 2 and rep["check"]["ok"]
    g = rep["grounded_units"][0]
    assert not any(q.capturing for q in path if q.sensor_id == g) and any(q.sensor_id == g for q in path)
