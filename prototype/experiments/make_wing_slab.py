"""Underside-heavy small test shape: a 6 x 2 x 0.15 m wing-like slab with its underside at 1.6 m, on four 0.12 m legs,
plus a 0.6 m diameter, 1.5 m long nacelle hung 0.5 m under it on a pylon. Most of its area faces up or down; the down
faces (slab underside, nacelle belly) are reachable only from ground views below.
Writes prototype/experiments/wing_slab.stl. Usage: python prototype/experiments/make_wing_slab.py"""
from pathlib import Path

import numpy as np
import trimesh

OUT = Path(__file__).resolve().parent / "wing_slab.stl"


def build() -> trimesh.Trimesh:
    def box(ext, c):
        m = trimesh.creation.box(extents=ext)
        m.apply_translation(c)
        return m

    parts = [box((6.0, 2.0, 0.15), (0, 0, 1.675))]
    parts += [box((0.12, 0.12, 1.6), (sx * 2.8, sy * 0.85, 0.8)) for sx in (-1, 1) for sy in (-1, 1)]
    parts.append(box((0.6, 0.12, 0.3), (0.8, 0, 1.45)))                     # pylon
    nac = trimesh.creation.cylinder(radius=0.3, height=1.5, sections=24)
    nac.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    nac.apply_translation([0.8, 0, 1.0])
    parts.append(nac)
    return trimesh.util.concatenate(parts)


if __name__ == "__main__":
    m = build()
    m.export(OUT)
    down = m.area_faces[m.face_normals[:, 2] < -0.5].sum()
    print(OUT, m.bounds.round(2).tolist(), "area", round(float(m.area), 2), "down", round(float(down), 2))
