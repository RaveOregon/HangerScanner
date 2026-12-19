"""F6 (render rate): the sim clock must not depend on the playback sample rate `hz`.

Runs the same small synthetic mission (playback_export.demo_path, no STL, no b787) at 2 Hz and 10 Hz and
asserts that run duration, capture times and dwell, planned path and shared pose samples match.
Scope: hz is the only rate/timestep setting in the export. The coverage planner and scorer take no
rate setting (they read capture poses, not frames), so there is nothing else to vary.
Run: python -m pytest prototype/experiments/test_render_rate.py
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype import playback_export as PE  # noqa: E402

TOL_S = 1e-3   # time tolerance, s
TOL_M = 1e-3   # position tolerance, m


def _export(tmp_path, hz):
    d = tmp_path / f"hz{hz}"
    d.mkdir()
    p, polys = PE.demo_path()
    return json.loads(PE.write_playback(d, p, polys, speed_mps=0.5, hz=hz, synthetic=True).read_text())


def test_sim_clock_independent_of_render_rate(tmp_path):
    lo, hi = _export(tmp_path, 2.0), _export(tmp_path, 10.0)
    assert hi["hz"] == 10.0 and lo["hz"] == 2.0
    assert abs(lo["t_end_s"] - hi["t_end_s"]) <= TOL_S
    assert set(lo["tracks"]) == set(hi["tracks"])
    for sid, a in lo["tracks"].items():
        b = hi["tracks"][sid]
        assert len(b["poses"]) > 4 * len(a["poses"]) * 0.9          # rate really changed
        assert [c["t"] for c in a["captures"]] == [c["t"] for c in b["captures"]]
        assert [c["dwell_s"] for c in a["captures"]] == [c["dwell_s"] for c in b["captures"]]
        assert a["planned_path"] == b["planned_path"]
        by_t = {q["t"]: q for q in b["poses"]}
        shared = [q for q in a["poses"] if q["t"] in by_t]
        assert len(shared) >= 3
        for q in shared:
            assert np.allclose(q["p"], by_t[q["t"]]["p"], atol=TOL_M)
