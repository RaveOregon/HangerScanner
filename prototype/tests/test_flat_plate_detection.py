"""Thin flat object on the floor (flat_plate_x1, 1 m x 1 m x 2 cm) in a hangar-sized room.

The search sees only TLS returns, the empty-hangar reference and the hangar map. Truth (object bounds) is read in the
test only, to score what the search returned. The room's slab bottom is the floor (bounds_min z = floor = 0), the case
in which SmallPlanner's floor cut used to drop every return under 5 cm."""
import numpy as np
import pytest
import trimesh

from prototype import integration as I

RAYS = 3000   # dome and ROI rays per station; the floor band adds its own (about 50k per station here)


def _sim(monkeypatch, obj):
    room = trimesh.creation.box(extents=(81, 73, 20))   # official hangar footprint; stations 51 m from the centre
    room.apply_translation([0, 0, 10])
    room.invert()
    cfg = I.load_config()
    with monkeypatch.context() as m:
        m.setattr(trimesh, "load", lambda *a, **kw: room)
        sim = I.Simulator(cfg, obj)
    return sim, cfg


def _search(sim, cfg, monkeypatch, seed=11):
    """Run the real search; record every foreground array _foreground produced (coarse and ROI passes)."""
    fgs, real = [], I._foreground

    def spy(*a, **kw):
        out = real(*a, **kw)
        fgs.append(out[0])
        return out

    monkeypatch.setattr(I, "_foreground", spy)
    log = []
    found = I.search(sim, cfg, np.random.default_rng(seed), RAYS, log)
    return found, fgs, log


def _near_object(sim, pts, tol=0.02):
    lo, hi = sim.object_mesh.bounds
    pts = np.asarray(pts, float).reshape(-1, 3)
    return ((pts >= lo - tol) & (pts <= hi + tol)).all(axis=1)


def test_floor_band_samples_the_map_floor_no_denser_than_the_scanner():
    hangar = {"bounds_min": np.array([-40.5, -36.5, -0.5]), "bounds_max": np.array([40.5, 36.5, 31.5]), "floor_z": 0.0}
    st = np.array([-38.0, -34.0, 1.0])
    d = I.floor_band_dirs(st, hangar, 6e-4, max_rays=200000)
    assert 20000 < len(d) <= 200000
    assert np.allclose(np.linalg.norm(d, axis=1), 1) and (d[:, 2] < 0).all()
    p = st[:2] + d[:, :2] * (-st[2] / d[:, 2])[:, None]                  # where each ray meets the map floor
    assert ((p >= hangar["bounds_min"][:2] - 1e-6) & (p <= hangar["bounds_max"][:2] + 1e-6)).all()
    rows = np.unique(np.hypot(*(p - st[:2]).T).round(6))
    gap = np.diff(rows)
    assert gap.min() >= 0.25 - 1e-3                                     # rows at least along_m apart on the floor
    dep = np.arctan2(st[2], rows)
    assert (-np.diff(dep) >= 6e-4 - 1e-6).all()                          # never finer than the scanner's step
    g51 = gap[np.searchsorted(rows, 51.0) - 1]
    assert 1.3 < g51 < 1.8                                               # RTC360 at 6 mm @ 10 m: 51^2 * 0.6e-3 / 1 m
    assert len(I.floor_band_dirs([0, 0, -1.0], hangar)) == 0             # station not above the floor: no band
    assert len(I.floor_band_dirs(st, hangar, 6e-4, max_rays=10000)) <= 10000


def test_noise_scaled_change_ignores_grazing_range_jitter_but_keeps_a_2cm_plate():
    """A 1 cm range difference on a grazing floor ray is 0.3 mm of height: below real RTC360 noise, so not a change.
    A return 2 cm above the floor at 40 m is (15 mm threshold at 3 sigma)."""
    stn = np.array([0.0, 0.0, 1.5])
    floor = np.array([[40.0, 0.0, 0.0], [40.0, 1.0, 0.0]])
    d = (floor - stn) / np.linalg.norm(floor - stn, axis=1)[:, None]
    up = np.array([[0.0, 0.0, 1.0]] * 2)
    jitter = floor - d * 0.011                                  # 1.1 cm short along the ray: 0.4 mm of height
    plate = stn + d * ((0.02 - stn[2]) / d[:, 2])[:, None]      # ray meets a plate top at z = 0.02
    live = np.vstack([jitter[:1], plate[1:]])
    old, _ = I.ray_changes(live, floor, stn)
    new, matched = I.ray_changes(live, floor, stn, ref_normals=up)
    assert matched.all()
    assert old.tolist() == [True, True]                         # bare 1 cm range rule: jitter counts as an object
    assert new.tolist() == [False, True]
    assert 0.014 < 3 * float(I.tls_height_sigma_m(40.0, d[1, 2])) < 0.016


def test_flat_plate_is_found_51_m_from_every_station(monkeypatch):
    sim, cfg = _sim(monkeypatch, "flat_plate_x1")
    found, fgs, log = _search(sim, cfg, monkeypatch)
    coarse = next(e for e in log if e["event"] == "search_coarse")
    assert all(n > 20000 for n in coarse["floor_band_rays"])
    assert found.found
    assert len(found.points) >= 10
    assert _near_object(sim, found.points).all()
    lo, hi = sim.object_mesh.bounds
    assert (found.bbox_max[:2] - found.bbox_min[:2] > 0.5).all()  # the plate's extent, not one stray return
    assert np.all(found.bbox_min[:2] < hi[:2]) and np.all(found.bbox_max[:2] > lo[:2])
    assert all(_near_object(sim, f).all() for f in fgs)          # no foreground anywhere else


def test_without_the_floor_band_the_plate_is_missed(monkeypatch):
    """The cause: the dome alone puts well under one ray per station on the plate at 51 m (grazing 1.7 deg)."""
    sim, cfg = _sim(monkeypatch, "flat_plate_x1")
    cfg = {**cfg, "tls_change": {"floor_band": {"enabled": False}}}
    found, _, _ = _search(sim, cfg, monkeypatch)
    assert not found.found


def test_cube_found_and_nothing_else(monkeypatch):
    sim, cfg = _sim(monkeypatch, "small_cube_x1")
    found, fgs, _ = _search(sim, cfg, monkeypatch)
    assert found.found and _near_object(sim, found.points).all()
    assert sum(len(f) for f in fgs) > 0
    assert all(_near_object(sim, f).all() for f in fgs)          # zero false foreground points


def test_empty_hangar_finds_nothing(monkeypatch):
    sim, cfg = _sim(monkeypatch, "flat_plate_x1")
    sim.world = sim._empty                                     # live scan of the empty room
    found, fgs, _ = _search(sim, cfg, monkeypatch)
    assert not found.found
    assert all(len(f) == 0 for f in fgs)
