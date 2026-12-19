"""Real-scale synthetic aircraft-like test scene (our own boxes and cylinders, not an official model):
a 5.5 m diameter, 55 m long cylinder fuselage with domed ends, two thin swept-free wings (about 54 m span), two engine
pods, a tail fin and a tail plane. Written to prototype/experiments/aircraft_scene.stl, in hangar coordinates
(fuselage along x, belly 1.75 m above the floor, centred on the origin like the official 787 STL).
Usage: python prototype/experiments/make_aircraft_scene.py"""
from pathlib import Path

import numpy as np
import trimesh

OUT = Path(__file__).resolve().parent / "aircraft_scene.stl"


def build() -> trimesh.Trimesh:
    R, L, zc = 2.75, 55.0, 4.5
    parts = []
    body = trimesh.creation.cylinder(radius=R, height=L, sections=48)
    body.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    body.apply_translation([0, 0, zc])
    parts.append(body)
    for sx in (-1, 1):                                    # domed ends
        cap = trimesh.creation.icosphere(subdivisions=2, radius=R)
        cap.apply_scale([1.0, 1.0, 1.0])
        cap.apply_translation([sx * L / 2, 0, zc])
        parts.append(cap)
    for sy in (-1, 1):                                    # wings: 27 m each side of the fuselage wall, 0.5 m thick
        w = trimesh.creation.box(extents=[7.0, 27.0, 0.5])
        w.apply_translation([-1.0, sy * (R + 13.0), 3.4])
        parts.append(w)
        e = trimesh.creation.cylinder(radius=1.1, height=4.5, sections=24)
        e.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
        e.apply_translation([2.0, sy * 10.0, 2.4])
        parts.append(e)
        hs = trimesh.creation.box(extents=[3.5, 7.0, 0.3])    # tail plane
        hs.apply_translation([-25.0, sy * 5.0, 5.0])
        parts.append(hs)
    fin = trimesh.creation.box(extents=[5.0, 0.4, 7.0])
    fin.apply_translation([-25.5, 0, zc + R + 3.0])
    parts.append(fin)
    return trimesh.util.concatenate(parts)


if __name__ == "__main__":
    m = build()
    m.export(OUT)
    print(OUT, m.bounds.round(2).tolist(), len(m.faces), "faces; area m2", round(float(m.area), 0))
