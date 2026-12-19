"""Analytic tests for prototype/collision_log.py (rule 17 per-event collision log, simulator side)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype import collision_log as CL  # noqa: E402

HANGAR = {"bounds_min": np.array([-20.0, -20.0, 0.0]), "bounds_max": np.array([20.0, 20.0, 10.0])}


def _box(extents, center):
    m = trimesh.creation.box(extents=extents)
    m.apply_translation(center)
    return m


def _pt(t, xyz, sid):
    pose = np.eye(4)
    pose[:3, 0], pose[:3, 1], pose[:3, 2] = (0, 1, 0), (0, 0, 1), (1, 0, 0)  # boresight +x, level
    pose[:3, 3] = xyz
    return SimpleNamespace(t=t, pose=pose, sensor_id=sid)


FAR_OBJECT = _box((0.5, 0.5, 0.5), (15, 15, 0.25))


def test_box_hits_box_event_with_time_and_penetration():
    cube = _box((2, 2, 2), (0, 0, 1))  # x,y in [-1,1], z in [0,2]
    path = [_pt(0.0, (5, 0, 1), "crane"), _pt(5.0, (0, 0, 1), "crane")]  # 1 m/s toward the cube
    r = CL.audit_trajectory(path, cube, HANGAR, speed_mps=1.0, ds_m=0.1)
    head = [e for e in r["events"] if e["part"] == "crane_head" and e["other"] == "object"]
    assert len(head) == 1
    e = head[0]
    # head radius 0.5 reaches the face x=1 when the eye is at x=1.5, i.e. t = 3.5 s
    assert 3.3 <= e["t_start"] <= 3.7
    assert e["unit"] == "crane" and not e["planned"]
    assert e["min_clearance_m"] < 0 and e["penetration_m"] > 0.9  # eye ends inside the cube: deep penetration
    assert abs(e["position_xyz"][1]) < 1e-9
    assert r["summary"]["n_object"] >= 1 and r["summary"]["n_unplanned"] >= 1


def test_no_event_when_clear():
    cube = _box((2, 2, 2), (0, 0, 1))
    r = CL.audit_trajectory([_pt(0.0, (8, 0, 1), "crane"), _pt(4.0, (4, 0, 1), "crane")], cube, HANGAR, speed_mps=1.0)
    assert r["events"] == []


def test_wheels_on_floor_are_planned():
    r = CL.audit_trajectory([_pt(0.0, (-5, 5, 0.5), "ground1"), _pt(4.0, (-2, 5, 0.5), "ground1")], FAR_OBJECT, HANGAR,
                            speed_mps=1.0)
    floor = [e for e in r["events"] if e["part"] == "ground_wheels" and e["other"] == "hangar:floor"]
    assert len(floor) == 1 and floor[0]["planned"] is True
    assert floor[0]["t_start"] == 0.0 and floor[0]["t_end"] == 4.0
    assert r["summary"]["n_unplanned"] == 0 and r["summary"]["n_planned"] == 1


def test_two_units_too_close():
    near = [_pt(0.0, (0, 0, 0.5), "ground1"), _pt(2.0, (0, 0, 0.5), "ground1"),
            _pt(0.0, (0.5, 0, 0.5), "ground2"), _pt(2.0, (0.5, 0, 0.5), "ground2")]  # footprints 0.8 m long overlap
    r = CL.audit_trajectory(near, FAR_OBJECT, HANGAR)
    uu = [e for e in r["events"] if e["other"] == "ground2"]
    assert uu and all(e["unit"] == "ground1" and not e["planned"] and e["other_part"] for e in uu)
    assert r["summary"]["n_unit_unit"] >= 1
    far = [_pt(0.0, (0, 0, 0.5), "ground1"), _pt(2.0, (0, 0, 0.5), "ground1"),
           _pt(0.0, (6, 0, 0.5), "ground2"), _pt(2.0, (6, 0, 0.5), "ground2")]
    assert CL.audit_trajectory(far, FAR_OBJECT, HANGAR)["summary"]["n_unit_unit"] == 0


def test_hangar_wall_contact_is_unplanned(tmp_path):
    r = CL.audit_trajectory([_pt(0.0, (19.9, 0, 5), "crane"), _pt(1.0, (19.9, 0, 5), "crane")], FAR_OBJECT, HANGAR)
    walls = [e for e in r["events"] if e["other"] == "hangar:wall_x_max" and e["part"] == "crane_head"]
    assert walls and not walls[0]["planned"]
    f = CL.write_collision_log(tmp_path, r, {"object": "t"})
    j = json.loads(f.read_text())
    assert f.name == "collision_log.json" and j["events"][0]["id"] == 0 and j["object"] == "t"


def test_run_small_help_lists_stl():
    import subprocess
    out = subprocess.run([sys.executable, str(ROOT / "prototype" / "run_small.py"), "--help"], capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0 and "--stl" in out.stdout
