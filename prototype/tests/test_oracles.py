"""Oracle objects: dimensions, watertightness, ground clearance, underside/curved surfaces."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.experiments import oracles as O  # noqa: E402

ALL = {o.name: o for o in O.all_oracles()}


@pytest.mark.parametrize("name", list(ALL))
def test_dims_watertight_ground(name):
    o = ALL[name]
    m = o.mesh
    assert np.allclose(m.extents, o.dims, atol=1e-6)
    assert m.is_watertight and m.is_winding_consistent
    assert abs(m.bounds[0][2]) < 1e-9           # rests on ground z=0
    assert abs(m.bounds[0][0] + m.bounds[1][0]) < 1e-9  # centred x
    assert m.volume > 0


def test_hollow_box_volume_and_cavity():
    o = ALL["hollow_box"]
    assert o.mesh.volume == pytest.approx(1.0 - 0.8 ** 3)
    assert o.mesh.area == pytest.approx(6.0 + 6 * 0.8 ** 2)


def test_table_underside():
    o = ALL["table_with_underside"]
    a, h = O.down_area(o.mesh, above=1e-6)
    assert h == pytest.approx(0.6)
    assert a > 0.9 * o.features["underside_area"]
    # cube/plate undersides sit on the ground: no raised underside
    assert O.down_area(ALL["cube"].mesh, above=1e-6)[0] == 0.0


def test_tall_pole_needs_crane():
    assert ALL["tall_pole"].mesh.bounds[1][2] > 2.0  # above a 0.4 m ground sensor reach


def test_curved_cases():
    assert O.curved_fraction(ALL["cylinder"].mesh) > 0.7
    for n in ("cube", "flat_plate", "tall_pole", "table_with_underside"):
        assert O.curved_fraction(ALL[n].mesh) < 1e-6


def test_export_roundtrip(tmp_path):
    import trimesh
    for name, p in O.export_all(tmp_path).items():
        m = trimesh.load(p)
        assert m.is_watertight
        assert np.allclose(m.extents, ALL[name].dims, atol=1e-5)


def test_write_baseline_assets():
    O.export_all()
    assert len(list(O.OUT_DIR.glob("*.stl"))) == 6

