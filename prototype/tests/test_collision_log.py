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


# ---------------------------------------------------------------- deliberate collisions, one per contact type
def _only_unplanned(r, **match):
    out = [e for e in r["events"] if all(e.get(k) == v for k, v in match.items())]
    assert out, f"no event {match} in {[(e['unit'], e['part'], e['other']) for e in r['events']]}"
    for e in out:
        assert e["planned"] is False and e["t_start"] <= e["t"] <= e["t_end"] and e["part"] and e["unit"]
    return out


def test_deliberate_unit_part_vs_object():
    cube = _box((2, 2, 2), (0, 0, 1))
    path = [_pt(0.0, (6, 0, 0.5), "ground1"), _pt(6.0, (0, 0, 0.5), "ground1")]  # ground bot drives into the cube
    r = CL.audit_trajectory(path, cube, HANGAR, speed_mps=1.0, ds_m=0.1)
    ev = _only_unplanned(r, unit="ground1", other="object")
    assert {e["part"] for e in ev} & {"ground_chassis", "ground_wheels", "ground_sensor_body"}
    assert min(e["t_start"] for e in ev) > 1.0  # not at the start, the bot is still 6 m away
    assert r["summary"]["n_object"] == len(ev) and all(e["detection"] == "inside_test" for e in ev)


def test_deliberate_unit_vs_hangar_mesh_structure():
    # a pillar that exists only in the hangar MESH (the bounding box is far larger), plus a thin open wall panel
    pillar = _box((1, 1, 8), (10, 0, 4))
    panel = trimesh.Trimesh(vertices=[[0, 8, 0], [6, 8, 0], [6, 8, 6], [0, 8, 6]], faces=[[0, 1, 2], [0, 2, 3]])
    hangar_mesh = trimesh.util.concatenate([pillar, panel])
    assert not hangar_mesh.is_watertight
    r = CL.audit_trajectory([_pt(0.0, (4, 0, 5), "crane"), _pt(6.0, (10, 0, 5), "crane")], FAR_OBJECT, HANGAR,
                            speed_mps=1.0, ds_m=0.1, hangar_mesh=hangar_mesh)
    ev = _only_unplanned(r, unit="crane", other="hangar:mesh")
    assert any(e["part"] == "crane_head" for e in ev) and all(e["detection"] == "nearest_surface" for e in ev)
    assert r["summary"]["n_hangar"] == len(r["events"])  # the box alone sees nothing here
    box_only = CL.audit_trajectory([_pt(0.0, (4, 0, 5), "crane"), _pt(6.0, (10, 0, 5), "crane")], FAR_OBJECT, HANGAR,
                                   speed_mps=1.0, ds_m=0.1)
    assert box_only["events"] == []
    # a bot touching the panel is caught too, wheels on the floor stay planned/not duplicated as mesh contacts
    g = CL.audit_trajectory([_pt(0.0, (3, 6, 0.5), "ground1"), _pt(4.0, (3, 8, 0.5), "ground1")], FAR_OBJECT, HANGAR,
                            speed_mps=1.0, ds_m=0.1, hangar_mesh=hangar_mesh)
    _only_unplanned(g, unit="ground1", other="hangar:mesh")
    assert not [e for e in g["events"] if e["other"] == "hangar:mesh" and e["part"] == "ground_wheels" and e["planned"]]


def test_deliberate_unit_vs_hangar_wall_box_still_works():
    r = CL.audit_trajectory([_pt(0.0, (10, 0, 5), "crane"), _pt(4.0, (19.8, 0, 5), "crane")], FAR_OBJECT, HANGAR,
                            speed_mps=3.0, ds_m=0.1)
    ev = _only_unplanned(r, unit="crane", other="hangar:wall_x_max")
    assert r["summary"]["n_hangar"] == len(ev) and ev[0]["t_start"] > 0.0


def test_deliberate_unit_vs_unit_ground_ground():
    path = [_pt(0.0, (-4, 0, 0.5), "ground1"), _pt(4.0, (0, 0, 0.5), "ground1"),
            _pt(0.0, (4, 0, 0.5), "ground2"), _pt(4.0, (0.6, 0, 0.5), "ground2")]  # head-on, they meet
    r = CL.audit_trajectory(path, FAR_OBJECT, HANGAR, speed_mps=2.0, ds_m=0.1)
    ev = _only_unplanned(r, unit="ground1", other="ground2")
    assert all(e["other_part"] for e in ev) and 2.0 < min(e["t_start"] for e in ev) <= 4.0
    assert r["summary"]["n_unit_unit"] == len(ev)


def test_deliberate_crane_head_vs_ground_unit():
    ground = [_pt(0.0, (0, 0, 0.5), "ground1"), _pt(8.0, (0, 0, 0.5), "ground1")]
    crane = [_pt(0.0, (0, 0, 6.0), "crane"), _pt(8.0, (0, 0, 0.8), "crane")]  # head lowered onto the bot
    r = CL.audit_trajectory(ground + crane, FAR_OBJECT, HANGAR, speed_mps=1.0, ds_m=0.1)
    ev = _only_unplanned(r, unit="crane", other="ground1")
    assert {"crane_head"} <= {e["part"] for e in ev} and all(e["other_part"].startswith("ground") for e in ev)
    assert 0.0 < min(e["t_start"] for e in ev) <= 8.0
    # same crane path with the bot parked far away: no unit-unit event
    far = [_pt(0.0, (12, 12, 0.5), "ground1"), _pt(8.0, (12, 12, 0.5), "ground1")]
    assert CL.audit_trajectory(far + crane, FAR_OBJECT, HANGAR, speed_mps=1.0, ds_m=0.1)["summary"]["n_unit_unit"] == 0


def test_nonwatertight_object_uses_nearest_surface_threshold():
    cube = _box((2, 2, 2), (0, 0, 1))
    open_box = trimesh.Trimesh(cube.vertices, cube.faces[~np.isin(np.arange(len(cube.faces)), [i for i, n in enumerate(cube.face_normals) if n[2] > 0.5])])
    assert not open_box.is_watertight
    # crane eye 2 cm clear of the x=+1 face (head radius 0.5): a gap, not a penetration
    path = [_pt(0.0, (1.52, 0, 1), "crane"), _pt(2.0, (1.52, 0, 1), "crane")]
    r = CL.audit_trajectory(path, open_box, HANGAR, hangar_mesh=None)
    ev = _only_unplanned(r, unit="crane", other="object", part="crane_head")
    assert all(e["detection"] == "nearest_surface" and e["min_clearance_m"] >= 0 for e in ev)
    assert 0.0 <= ev[0]["min_clearance_m"] < 0.05 and r["summary"]["object_watertight"] is False
    # threshold off (contact_tol only): 2 cm gap is not a collision
    off = CL.audit_trajectory(path, open_box, HANGAR, nonwatertight_clearance_m=0.0)
    assert not [e for e in off["events"] if e["other"] == "object"]
    # a farther gap (20 cm) is clear with the default threshold
    far = CL.audit_trajectory([_pt(0.0, (1.7, 0, 1), "crane"), _pt(2.0, (1.7, 0, 1), "crane")], open_box, HANGAR)
    assert not [e for e in far["events"] if e["other"] == "object"]


def test_hangar_mesh_cable_anchor_is_not_a_collision_but_a_beam_is():
    roof = _box((40, 40, 1), (0, 0, 10))  # roof slab z 9.5..10.5, hangar box top is 10
    beam = _box((4, 0.4, 0.4), (0, 0, 6))  # a girder across the cable's path
    path = [_pt(0.0, (0, 0, 3), "crane"), _pt(1.0, (0, 0, 3), "crane")]
    r = CL.audit_trajectory(path, FAR_OBJECT, HANGAR, hangar_mesh=roof)
    assert not [e for e in r["events"] if e["other"] == "hangar:mesh"]  # cable top sits in the roof by design
    r = CL.audit_trajectory(path, FAR_OBJECT, HANGAR, hangar_mesh=trimesh.util.concatenate([roof, beam]))
    ev = _only_unplanned(r, unit="crane", other="hangar:mesh", part="crane_cable")
    assert all(e["contact_point_xyz"][2] < 9.0 for e in ev)

def test_hangar_near_prefilter_matches_full_mesh_check():
    from prototype import physical_clearance as PC
    # solid slab "wall" 1 m thick plus a floor slab; points near, far, inside and deep inside
    mesh = trimesh.util.concatenate([_box((1, 40, 10), (20.5, 0, 5)), _box((40, 40, 1), (0, 0, -0.5))])
    md = PC.MeshDistance(mesh, coarse_m=2.0)
    hn = CL.HangarNear(mesh, 0.2)
    rng = np.random.default_rng(3)
    for scale in (0.05, 0.4, 3.0, 12.0):
        for _ in range(30):
            c = np.array([19.5, 0, 3.0]) + rng.normal(0, scale, 3) * [1, 1, 1]
            pts = c + rng.normal(0, 0.3, (60, 3))
            c0, p0 = CL._mesh_check(md, mesh, True, pts, 2.0)
            c1, p1 = CL._hangar_mesh_check(hn, lambda: md, mesh, True, pts, 2.0)
            if c0 < 0.2:  # contacts (and penetrations) must agree exactly
                assert c1 == c0 and np.array_equal(p1, p0)
            else:
                assert c1 >= 0.2


def _open_box():
    m = _box((2, 2, 2), (0, 0, 1))
    keep = m.triangles_center[:, 2] < 1.9  # drop the two top triangles: not watertight, like the 787
    return trimesh.Trimesh(m.vertices, m.faces[keep], process=False)


def test_near_prefilter_nonwatertight_matches_full_mesh_check():
    from prototype import physical_clearance as PC
    mesh = _open_box()
    assert not mesh.is_watertight
    md = PC.MeshDistance(mesh)
    hn = CL.HangarNear(mesh, 0.3)
    rng = np.random.default_rng(5)
    n_contact = 0
    for scale in (0.1, 0.5, 2.0):
        for _ in range(40):
            pts = rng.normal(0, scale, (50, 3)) + [0, 0, 1] + rng.normal(0, 1.2, 3)
            c0, p0 = CL._mesh_check(md, mesh, False, pts, 2.0)
            c1, p1 = CL._hangar_mesh_check(hn, lambda: md, mesh, False, pts, 2.0)
            if c0 < 0.3:
                n_contact += 1
                assert c1 == c0 and np.array_equal(p1, p0)
            else:
                assert c1 >= 0.3
    assert n_contact > 10


def test_audit_object_events_equal_full_mesh_reference(monkeypatch):
    """Object broad phase vs the old per-sample full-mesh check: the same events (a contact is never dropped)."""
    path = [_pt(0.0, (5, 0.3, 1.2), "crane"), _pt(6.0, (0.5, 0.3, 1.2), "crane"),
            _pt(0.0, (-6, -5, 1.0), "ground"), _pt(9.0, (-1.4, -0.2, 1.0), "ground")]
    for obj in (_box((2, 2, 2), (0, 0, 1)), _open_box()):
        kw = dict(speed_mps=1.0, ds_m=0.1, step_m=0.1)
        new = CL.audit_trajectory(path, obj, HANGAR, **kw)
        with monkeypatch.context() as mp:
            mp.setattr(CL, "_hangar_mesh_check", lambda hn, get_md, mesh, wt, pts, cap: CL._mesh_check(get_md(), mesh, wt, pts, cap))
            ref = CL.audit_trajectory(path, obj, HANGAR, **kw)
        assert any(e["other"] == "object" for e in new["events"])
        assert json.dumps(new["events"], default=str) == json.dumps(ref["events"], default=str)


def _arched_roof():
    """Two sloped slabs: roof top 10 m at y=0 falling to about 6 m at y=+-10 (the hangar box top stays 10)."""
    a = np.arctan(4.0 / 10.0)
    out = []
    for sy in (-1, 1):
        m = _box((40, 10.8, 0.5), (0, 0, 0))
        m.apply_transform(trimesh.transformations.rotation_matrix(sy * a, [1, 0, 0]))
        m.apply_translation([0, sy * 5.0, 7.8])
        out.append(m)
    return trimesh.util.concatenate(out)


def test_cable_anchor_follows_the_arched_roof_and_a_truss_is_still_a_contact():
    roof = _arched_roof()
    path = [_pt(0.0, (0, 8, 2), "crane"), _pt(1.0, (0, 8, 2), "crane")]
    r = CL.audit_trajectory(path, FAR_OBJECT, HANGAR, hangar_mesh=roof)
    assert not [e for e in r["events"] if e["other"] == "hangar:mesh"]     # cable ends in the roof at y=8 (top ~7 m)
    truss = _box((4, 0.4, 0.4), (0, 8, 4.5))                              # 2.5 m under the local roof, across the cable
    r = CL.audit_trajectory(path, FAR_OBJECT, HANGAR, hangar_mesh=trimesh.util.concatenate([roof, truss]))
    ev = _only_unplanned(r, unit="crane", other="hangar:mesh", part="crane_cable")
    assert ev and all(4.0 < e["contact_point_xyz"][2] < 5.0 for e in ev)
