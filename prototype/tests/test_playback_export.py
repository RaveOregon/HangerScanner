"""playback_export: 2 Hz poses, capture windows, planned path, gaps (no mission)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype import playback_export as PE  # noqa: E402


def test_demo_export_has_poses_captures_paths_and_gaps(tmp_path):
    p, polys = PE.demo_path()
    d = json.loads(PE.write_playback(tmp_path, p, polys, speed_mps=0.5, synthetic=True).read_text())
    assert set(d["tracks"]) == {"crane0", "ground0", "ground1"} and d["synthetic"]
    g = d["tracks"]["ground0"]
    assert g["poses"][1]["t"] - g["poses"][0]["t"] == 0.5 and len(g["captures"]) == 3
    assert g["planned_path"]["source"] == "routed polyline" and g["captures"][0]["dwell_s"] == 0.6
    assert any("passive targets" in s for s in d["gaps"])


def test_stub_says_no_trajectory(tmp_path):
    d = json.loads(PE.write_playback_stub(tmp_path).read_text())
    assert d["tracks"] == {} and "no trajectory" in d["gaps"][0]