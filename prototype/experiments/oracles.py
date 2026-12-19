"""Independent oracle objects for planner tests (truth side; units m, world z up, ground z=0).

Not used by planner/registration code. Every object sits on the ground plane (min z == 0)
and is centred at x=y=0. STL export is for the simulator/judge side only.
"""
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh

OUT_DIR = Path(__file__).resolve().parents[1] / "outputs" / "oracles"


@dataclass
class Oracle:
    name: str
    mesh: trimesh.Trimesh
    dims: tuple          # expected (dx, dy, dz) bounding size
    features: dict = field(default_factory=dict)  # expected surface features


def _box(size, z0=0.0, cx=0.0, cy=0.0):
    m = trimesh.creation.box(extents=size)
    m.apply_translation([cx, cy, z0 + size[2] / 2])
    return m


def flat_plate():
    m = _box((1.0, 1.0, 0.01))
    return Oracle("flat_plate", m, (1.0, 1.0, 0.01),
                  {"up_area": 1.0, "down_area": 1.0})


def cube():
    m = _box((1.0, 1.0, 1.0))
    return Oracle("cube", m, (1.0, 1.0, 1.0),
                  {"area": 6.0, "up_area": 1.0, "down_area": 1.0, "curved": False})


def tall_pole():
    m = _box((0.1, 0.1, 3.0))
    return Oracle("tall_pole", m, (0.1, 0.1, 3.0),
                  {"top_height": 3.0, "needs_crane_for_top": True, "side_area": 4 * 0.1 * 3.0})


def table_with_underside():
    top_z, t, leg = 0.6, 0.05, 0.06
    top = _box((1.2, 0.8, t), z0=top_z)
    parts = [top]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(_box((leg, leg, top_z), cx=sx * (0.6 - leg / 2), cy=sy * (0.4 - leg / 2)))
    m = trimesh.util.concatenate(parts)
    return Oracle("table_with_underside", m, (1.2, 0.8, top_z + t),
                  {"underside_height": top_z, "underside_area": 1.2 * 0.8 - 4 * leg * leg,
                   "needs_low_ground_pose": True})


def cylinder():
    r, h = 0.3, 1.0
    m = trimesh.creation.cylinder(radius=r, height=h, sections=128)
    m.apply_translation([0, 0, h / 2])
    return Oracle("cylinder", m, (2 * r, 2 * r, h),
                  {"radius": r, "curved": True, "side_area": 2 * np.pi * r * h})


def hollow_box():
    outer, wall = 1.0, 0.1
    o = _box((outer, outer, outer))
    i = _box((outer - 2 * wall,) * 2 + (outer - 2 * wall,), z0=wall)
    i.invert()  # sealed cavity: inward-facing normals
    m = trimesh.util.concatenate([o, i])
    return Oracle("hollow_box", m, (outer, outer, outer),
                  {"cavity_unreachable": True,
                   "cavity_volume": (outer - 2 * wall) ** 3,
                   "outer_area": 6.0})


def all_oracles():
    return [f() for f in (flat_plate, cube, tall_pole, table_with_underside, cylinder, hollow_box)]


def export_all(out_dir=OUT_DIR):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for o in all_oracles():
        p = out / f"{o.name}.stl"
        o.mesh.export(p)
        paths[o.name] = p
    return paths


def down_area(mesh, thresh=0.7, above=-1.0):
    """Area of faces whose normal points down (n_z < -thresh), plus their min height."""
    sel = (mesh.face_normals[:, 2] < -thresh) & (mesh.triangles[:, :, 2].min(axis=1) > above)
    if not sel.any():
        return 0.0, None
    return float(mesh.area_faces[sel].sum()), float(mesh.triangles[sel][:, :, 2].min())


def curved_fraction(mesh, tol=1e-6):
    """Area fraction whose normal is not within tol of a world axis."""
    n = np.abs(mesh.face_normals)
    flat = (n.max(axis=1) > 1 - tol)
    return float(mesh.area_faces[~flat].sum() / mesh.area_faces.sum())


def stats(o):
    m = o.mesh
    da, dh = down_area(m, above=1e-6)  # raised undersides only (ground contact excluded)
    return {
        "bounds_min": m.bounds[0].round(6).tolist(),
        "bounds_max": m.bounds[1].round(6).tolist(),
        "size": m.extents.round(6).tolist(),
        "faces": int(len(m.faces)),
        "area": round(float(m.area), 6),
        "volume": round(float(m.volume), 6),
        "watertight": bool(m.is_watertight),
        "winding_consistent": bool(m.is_winding_consistent),
        "ground_clearance": round(float(m.bounds[0][2]), 9),
        "down_area": round(da, 6),
        "down_min_height": dh,
        "curved_area_fraction": round(curved_fraction(m), 6),
        "expected": {k: (bool(v) if isinstance(v, (bool, np.bool_)) else v) for k, v in o.features.items()},
    }

