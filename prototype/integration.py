"""End-to-end Small pipeline: config -> world -> search -> plan -> capture -> stitch -> score.

Truth boundary. Only `Simulator` (hangar/object geometry, raycast, clearance), the second-search
raycast it hands to `search_pipeline` (planner-safe output only) and `evaluate`/`_bounded_score`
(ground-truth scoring) touch meshes or `actual_pose`. `search`, `plan`,
`stitch_estimated` and the planner/stitcher see world points, the known hangar bounds
and ESTIMATED poses only.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import sys
import time
import types
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

import heapq

from prototype import battery, chunk_score, coverage_planner, estimation, safety_eval, score_run, search_pipeline, sensors
from prototype import tls_ground_stations, unit_schedule
from prototype.estimation import registration
from prototype.planner import PathPoint, SmallPlanner, ViewPose, balance_units
from prototype.simcore import World, load_world

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "prototype" / "config" / "small.json"
OUTPUT_ROOT = ROOT / "prototype" / "outputs"
SENSOR_MODES = {"motioncam": "motioncam_like", "zivid": "zivid_like"}
CAPTURE_MODE = {"continuous": sensors.SNAPSHOT_MOTION, "stop_and_go": sensors.STOP_AND_GO}
TLS_RANGE_M = 120.0  # assumption: config gives no TLS range; covers the hangar diagonal (~109 m)
STITCH_BATCH = 100  # captures per Stitcher batch
MAX_ROI_PASSES = 4  # dense region-of-interest scans after the coarse dome
SEARCH_VOXEL_M = 1.0  # clustering cell; TLS spacing is ~0.1-0.5 m at 30-60 m, so 0.25 m fragments wings
STANDOFF_M = 1.0   # in both sensors' standoff_sweep_m; one stand-off, no sweep
TEST_ID = "small_run"


# ----------------------------------------------------------------- config / seeds
def load_config(path=DEFAULT_CONFIG) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def derive_rng(cfg: dict, seed: int, cell_id: str, stream: str = "") -> np.random.Generator:
    """config seeds.derive: sha256(master:seed:test:cell) mod 2**32, one Generator per stream."""
    key = f"{cfg['seeds']['master']}:{seed}:{TEST_ID}:{cell_id}{stream}"
    return np.random.default_rng(int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 ** 32)


def build_spec(cfg: dict, sensor_mode: str, max_rays: int) -> sensors.SensorSpec:
    """SensorSpec from config sensor_modes.*, evaluated at STANDOFF_M (dark, base sigma)."""
    name = SENSOR_MODES[sensor_mode]
    m = cfg["sensor_modes"][name]
    rng_m = (m["range_m"]["min"], m["range_m"]["max"])
    if "fov_deg" in m:
        fov = (m["fov_deg"]["h"], m["fov_deg"]["v"])
    else:
        fp = m["ref_footprint_m_at_ref_dist"]
        fov = tuple(2 * math.degrees(math.atan(s / 2 / fp["ref_dist_m"])) for s in (fp["w"], fp["h"]))
    if not rng_m[0] <= STANDOFF_M <= rng_m[1]:
        raise ValueError(f"stand-off {STANDOFF_M} outside {name} range {rng_m}")
    d_mm = STANDOFF_M * 1000
    pitch = m["angular_spacing_mm_per_mm"] * d_mm            # mm between pixels at stand-off
    nx = 2 * d_mm * math.tan(math.radians(fov[0] / 2)) / pitch
    ny = 2 * d_mm * math.tan(math.radians(fov[1] / 2)) / pitch
    # shortcut: pixel grid capped at max_rays so a raycast stays fast; native grid is ~2 Mpx.
    scale = min(1.0, math.sqrt(max_rays / (nx * ny)))
    res = (max(8, int(nx * scale)), max(8, int(ny * scale)))
    if name == "zivid_like":
        pts = m["sigma_range_mm"]["dark"]                      # log-log interp, 0.7-1.5 m
        ds = np.array([float(k) for k in pts]); ss = np.array(list(pts.values()))
        sigma_mm = float(np.exp(np.interp(np.log(STANDOFF_M), np.log(ds), np.log(ss))))
        exposure, settle = m["acquisition_s"]["base"], m["capture_s"]["base"]
    else:
        sigma_mm = m["sigma_range_mm"]["camera_mode"]["base"] * STANDOFF_M
        exposure, settle = m["acquisition_s"]["base"], 0.0
    return sensors.SensorSpec(
        name=name, sensor_type="fine", fov_deg=fov, range_m=rng_m, resolution=res,
        noise_sigma_m=sigma_mm / 1000, exposure_s=exposure, settle_s=settle,
        timestamp_offset_s=cfg["noise"]["timestamp_error_s"]["base"],
        assumption=bool(m["range_m"].get("assumed", False)))


def pose_sigmas(cfg: dict, scenario: str) -> tuple[float, float]:
    """(sigma_t metres per axis, sigma_r radians per axis) for a pose scenario.

    shortcut: inject_pose_noise is isotropic, so normal/lateral sigmas are merged
    into one per-axis RMS. Per-patch correlation and carrier drift are not modelled.
    """
    s = cfg["pose_scenarios"][scenario]
    if scenario == "P0_perfect":
        return 0.0, 0.0
    if scenario == "P4_stress":
        s, k = cfg["pose_scenarios"]["P1_tls_targets"], s["multiplier_on_P1"]
        deg = cfg["pose_scenarios"]["P4_stress"]["orientation_deg"]
    elif scenario == "P1_tls_targets":
        k, deg = 1.0, s["orientation_deg"]
    elif scenario == "P2_tracker_stop_and_go":
        k, deg = 1.0, s["orientation_deg"]
    elif scenario == "P5_tracker_continuous":
        k, deg = s["dynamic_factor"], s["orientation_deg"]  # v*sync error is not added: the sensor model applies noise.timestamp_error_s
    else:
        raise ValueError(f"unsupported pose scenario {scenario!r}")
    if scenario in ("P2_tracker_stop_and_go", "P5_tracker_continuous"):
        d = s["dist_to_tracker_m"]["base"]; n = lat = 0.35 + 0.01 * d
    else:
        d = s["dist_to_nearest_anchor_m"]["base"]
        n, lat = 0.35 + 0.04 * d, 0.50 + 0.06 * d
    rms_mm = k * math.sqrt((n ** 2 + 2 * lat ** 2) / 3)
    return rms_mm / 1000, math.radians(deg)


# ----------------------------------------------------------------- simulator (truth side)
def _boxes(parts, scale):
    """parts: (centre, extents) in unit-scale metres, base at z=0; returns one mesh."""
    ms = []
    for c, e in parts:
        b = trimesh.creation.box(extents=np.array(e) * scale)
        b.apply_translation(np.array(c) * scale)
        ms.append(b)
    return trimesh.util.concatenate(ms)


SYNTHETIC = {
    "table_overhang_x2": [((0, 0, .8), (1.2, .8, .08))] + [((sx * .5, sy * .3, .38), (.08, .08, .76))
                                                           for sx in (-1, 1) for sy in (-1, 1)],
    "hollow_side_cave_x2": [((0, -.4, .5), (1.2, .08, 1.0)), ((0, 0, 1.0), (1.2, .8, .08)),
                            ((-.56, 0, .5), (.08, .8, 1.0)), ((.56, 0, .5), (.08, .8, 1.0))],
    "tall_pole_x2": [((0, 0, 1.5), (.2, .2, 3.0))],
    "L_shape_x2": [((0, 0, .5), (1.0, .3, 1.0)), ((.35, .5, .15), (.3, .7, .3))],
    "small_cube_x1": [((0, 0, .25), (.5, .5, .5))],
    "flat_plate_x1": [((0, 0, .01), (1.0, 1.0, .02))],
}


def object_mesh(cfg: dict, object_id: str):
    ent = next((o for o in cfg["objects"] if o["id"] == object_id), None)
    if ent is None:
        raise ValueError(f"unknown object {object_id!r}; config lists {[o['id'] for o in cfg['objects']]}")
    if ent["source"] == "official_stl":
        return ent, ROOT / cfg["paths"]["object_stl"]
    return ent, _boxes(SYNTHETIC[object_id], ent["scale"])


class Simulator:
    """Owns geometry and truth. Everything it returns to the pipeline is sensor data."""

    def __init__(self, cfg: dict, object_id: str):
        self.entry, obj = object_mesh(cfg, object_id)
        hangar_path = ROOT / cfg["paths"]["hangar_stl"]
        if isinstance(obj, Path):
            self.world = load_world(hangar_path, obj)
        else:
            self.world = World(trimesh.load(str(hangar_path), force="mesh"), obj)
        n = self.world.n_hangar_faces
        f = len(self.world.mesh.faces)
        self.hangar_mesh = self.world.mesh.submesh([np.arange(n)], append=True)
        self.object_mesh = self.world.mesh.submesh([np.arange(n, f)], append=True)
        # truth_gate.contact_only_m (default off): the simulator proximity stop fires on contact, not on a near miss
        self.min_clearance = cfg.get("truth_gate", {}).get("contact_only_m", cfg["crane"]["min_clearance_m"])
        # Default-off (docs/design/crane_reach_test.md): z of an underhung crane runway/trolley; the cable runs from the eye up to it, not to the roof.
        self.runway_z = cfg["crane"].get("runway_z_m")
        # the hangar model is known a priori (as-built survey); this is all the planner gets
        self.known_hangar = {"bounds_min": self.hangar_mesh.bounds[0].copy(),
                             "bounds_max": self.hangar_mesh.bounds[1].copy(),
                             "floor_z": _map_floor_z(self.hangar_mesh)}  # walkable floor height from the map
        # empty-hangar world for the survey reference (a far-away dummy box stands in for "no object")
        dummy = trimesh.creation.box(extents=(.01, .01, .01))
        dummy.apply_translation(self.known_hangar["bounds_max"] + 1000)
        self._empty = World(self.hangar_mesh, dummy)

    def _roof_apex(self):
        """Highest roof top of the hangar map (ray down from above on a 2 m grid), cached."""
        if getattr(self, "_apex", None) is None:
            lo, hi = self.known_hangar["bounds_min"], self.known_hangar["bounds_max"]
            gx, gy = np.meshgrid(np.arange(lo[0], hi[0], 2.0), np.arange(lo[1], hi[1], 2.0))
            o = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, hi[2] + 1.0)]
            h = self._empty.raycast(o, np.array([[0.0, 0.0, -1.0]]), np.inf)
            self._apex = float(h.positions[:, 2].max()) if len(h.ray_ids) else float(hi[2])
        return self._apex

    def map_cable_clear(self, eyes, radius_m, anchor_m=1.0):
        """Per crane eye: True when the cable column straight up to the roof (radius_m, centre + 4 rim rays) meets no
        hangar structure below `anchor_m` under the ceiling. Uses the a-priori hangar MAP only (the empty-hangar world),
        never the object."""
        eyes = np.atleast_2d(np.asarray(eyes, float))
        if self.runway_z is not None:   # underhung runway: the cable ends at the trolley, so only map structure below it can block it
            rz = float(self.runway_z)
            off = np.array([[0, 0, 0], [radius_m, 0, 0], [-radius_m, 0, 0], [0, radius_m, 0], [0, -radius_m, 0]], float)
            o = (eyes[:, None, :] + off[None]).reshape(-1, 3)
            h = self._empty.raycast(o, np.array([[0.0, 0.0, 1.0]]), np.inf)
            blocked = np.zeros(len(o), bool)
            if len(h.ray_ids):
                blocked[h.ray_ids[h.positions[:, 2] < rz]] = True
            return ~blocked.reshape(len(eyes), len(off)).any(1) & (eyes[:, 2] < rz)
        top = float(self.known_hangar["bounds_max"][2]) - anchor_m
        off = np.array([[0, 0, 0], [radius_m, 0, 0], [-radius_m, 0, 0], [0, radius_m, 0], [0, -radius_m, 0]], float)
        o = (eyes[:, None, :] + off[None]).reshape(-1, 3)
        h = self._empty.raycast(o, np.array([[0.0, 0.0, 1.0]]), np.inf)
        # The roof is arched (Hangar_model.stl: apex 31.5 m, about 25 m at the walls): the anchor zone is `anchor_m` under the
        # ceiling, lowered by how far the LOCAL roof (ray down from above the apex) lies under the apex roof. A flat `top`
        # would call the roof itself an obstruction anywhere off the apex line. Same rule as collision_log.RoofHeight.
        roof = np.full(len(o), top)
        hd = self._empty.raycast(np.c_[o[:, :2], np.full(len(o), top + anchor_m + 1.0)], np.array([[0.0, 0.0, -1.0]]), np.inf)
        if len(hd.ray_ids):
            roof[hd.ray_ids] = top - (self._roof_apex() - hd.positions[:, 2])
        blocked = np.zeros(len(o), bool)
        if len(h.ray_ids):
            blocked[h.ray_ids[h.positions[:, 2] < roof[h.ray_ids]]] = True
        return ~blocked.reshape(len(eyes), len(off)).any(1)

    def map_ground_clear(self, eyes, radius_m, heights_m=(0.15, 0.7, 1.4, 2.2), n_dirs=12):
        """Per ground position: True when no hangar-map structure lies within `radius_m` (chassis + wheels + mast
        reach, inflated) at heights above the known floor. Horizontal rays go out from the centre and in from the
        ring (so a block that holds the centre is also seen). Uses the a-priori hangar MAP only (the empty-hangar
        world), never the object. shortcut: sampled rays, not an exact box test; n_dirs=12 leaves 0.26 R gaps."""
        eyes = np.atleast_2d(np.asarray(eyes, float))
        if not len(eyes):
            return np.ones(0, bool)
        th = np.linspace(0, 2 * np.pi, n_dirs, endpoint=False)
        d = np.c_[np.cos(th), np.sin(th), np.zeros(n_dirs)]
        fz = float(self.known_hangar.get("floor_z") or 0.0)
        zs = np.asarray([fz + h for h in heights_m], float)
        o = np.concatenate([np.c_[np.repeat(e[:2][None], len(zs), 0), zs] for e in eyes])        # (E*Z, 3)
        out_o, out_d, in_o, in_d = [], [], [], []
        for k in range(n_dirs):
            out_o.append(o)
            out_d.append(np.repeat(d[k][None], len(o), 0))
            in_o.append(o + d[k] * radius_m)
            in_d.append(np.repeat(-d[k][None], len(o), 0))
        O, D = np.vstack(out_o + in_o), np.vstack(out_d + in_d)
        h = self._empty.raycast(O, D, radius_m)
        blocked = np.zeros(len(O), bool)
        blocked[h.ray_ids] = True
        per = blocked.reshape(2 * n_dirs, len(eyes), len(zs))
        return ~per.any(axis=(0, 2))

    def tls_scan(self, station, d, rng, sigma_m, range_m, empty=False, normals=False):
        """TLS scan from `station` along unit rays `d`. Returns world-frame points (noisy). normals=True, allowed on the
        empty-hangar reference only, also returns the hangar MAP face normal at each return (a-priori map, never the object)."""
        w = self._empty if empty else self.world
        hits = w.raycast(station, d, range_m)
        dirs = d[hits.ray_ids]
        pts = hits.positions + dirs * rng.normal(0, sigma_m, (len(dirs), 1))
        if normals:
            if not empty:
                raise ValueError("normals are map data: only the empty-hangar reference scan returns them")
            return pts, w.mesh.face_normals[hits.triangle_ids]
        return pts

    def tls_cloud_scan(self, station, d, rng, sigma_m, range_m, inc_max_deg, angle_arcsec, bg_tol_m=None):
        """TLS returns that may go into the output cloud (truth side): range noise along the ray, angular noise
        (r * angle_arcsec, split over the two lateral axes), no return beyond `inc_max_deg` incidence. World frame.
        bg_tol_m: change detection against the as-built empty-hangar survey scanned along the same rays; a return within
        bg_tol_m of the survey return on its ray is hangar, not object, and is dropped (survey = the same data the
        planner gets as the hangar map; shortcut: perfect survey registration, tolerance is an assumption)."""
        hits = self.world.raycast(station, d, range_m)
        if not len(hits.ray_ids):
            return np.zeros((0, 3))
        dd = d[hits.ray_ids]
        cosi = np.abs(np.einsum("ij,ij->i", self.world.mesh.face_normals[hits.triangle_ids], dd))
        ok = cosi >= math.cos(math.radians(inc_max_deg))
        if bg_tol_m is not None:
            ref = np.full(len(d), np.inf)
            rh = self._empty.raycast(station, d, range_m)
            ref[rh.ray_ids] = np.linalg.norm(rh.positions - np.asarray(station, float), axis=1)
            live_r = np.linalg.norm(hits.positions - np.asarray(station, float), axis=1)
            ok &= live_r < ref[hits.ray_ids] - bg_tol_m
        pos, dd = hits.positions[ok], dd[ok]
        r = np.linalg.norm(pos - np.asarray(station, float), axis=1, keepdims=True)
        pos = pos + dd * rng.normal(0, sigma_m, (len(dd), 1))
        return pos + rng.normal(0, 1, (len(dd), 3)) * (r * math.radians(angle_arcsec / 3600.0) / math.sqrt(2))

    @staticmethod
    def _stamp(c, t):
        """The trajectory is p(0) = nominal pose, so the sensor is asked at local time 0 (ConstantAccelPose is
        p0 + v*t: passing the mission time put moving captures v*t metres away); only the stamp carries mission time."""
        c.timestamp += t
        return c

    def _too_close(self, sensor_id, e):
        """Simulator proximity stop (truth side). Closer than min_clearance to the world. For a ground unit the floor it
        drives on is not an obstacle: a sensor mounted below min_clearance (e.g. a low second sensor) is blocked only if
        the object or a hangar wall/structure is within min_clearance (walls checked at min_clearance above the floor)."""
        e = np.asarray(e, float)
        if self.world.clearance(e, max_range=5.0, n_dirs=64) >= self.min_clearance:
            return False
        fz = float(self.known_hangar.get("floor_z") or 0.0)
        if unit_schedule.kind_of(unit_schedule.unit_of(sensor_id)) != "ground" or e[2] - fz >= self.min_clearance:
            return True
        d_obj = float(trimesh.proximity.closest_point(self.object_mesh, e[None])[1][0])
        e2 = e.copy()
        e2[2] = fz + self.min_clearance + 0.01
        return d_obj < self.min_clearance or self._empty.clearance(e2, max_range=5.0, n_dirs=64) < self.min_clearance

    def capture(self, sensor: sensors.Sensor, nominal_pose, velocity, t, mode, rng,
                incidence_max_deg, dropout_frac):
        """Raycast from the true pose, then run the sensor model. Returns Capture or None.
        A pose closer than min_clearance to the world returns None with self.last_blocked = True: the simulator's
        collision stop. The run must stop execution there and record a failure, never skip on to another view."""
        traj = sensors.ConstantAccelPose(nominal_pose, velocity=tuple(velocity))
        self.last_blocked = False
        if self._too_close(sensor.sensor_id, nominal_pose[:3, 3]):
            self.last_blocked = True
            return None
        dirs_s = sensor.spec.ray_directions()
        dirs_w = dirs_s @ nominal_pose[:3, :3].T
        hits = self.world.raycast(nominal_pose[:3, 3], dirs_w, sensor.spec.range_m[1])
        if len(hits.ray_ids) == 0:
            return self._stamp(sensor.capture(np.zeros((0, 3)), traj, 0.0, mode), t)
        n = self.world.mesh.face_normals[hits.triangle_ids]
        cosi = np.abs(np.einsum("ij,ij->i", n, dirs_w[hits.ray_ids]))
        keep = cosi >= math.cos(math.radians(incidence_max_deg))
        keep &= rng.random(len(keep)) >= dropout_frac
        return self._stamp(sensor.capture(hits.positions[keep], traj, 0.0, mode), t)


# ----------------------------------------------------------------- pipeline (estimated data only)
def tls_stations(hangar: dict, clearance_fn, count: int, inset=2.5, height=1.5):
    lo, hi = hangar["bounds_min"], hangar["bounds_max"]
    cands = [(lo[0] + inset, lo[1] + inset), (hi[0] - inset, lo[1] + inset),
             (hi[0] - inset, hi[1] - inset), (lo[0] + inset, hi[1] - inset)]
    pts = [np.array([x, y, lo[2] + height]) for x, y in cands]
    return [p for p in pts if clearance_fn(p) >= 1.0][:count]


def _dirs(n, axis=None, half_angle=math.pi):
    """n Fibonacci unit rays covering a cone (full sphere by default) about `axis`."""
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - (1 - math.cos(half_angle)) * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
    if axis is None:
        return d
    z = np.asarray(axis, float) / np.linalg.norm(axis)
    x = np.cross(z, [0, 0, 1.0] if abs(z[2]) < 0.99 else [1.0, 0, 0])
    x /= np.linalg.norm(x)
    return d @ np.stack([x, np.cross(z, x), z])


def fit_floor_plane(bg, hangar, band_m=0.05, below_top_m=1.0, max_iter=3):
    """Floor plane z = a*x + b*y + c from LIVE TLS returns that matched the empty-hangar survey (background). Sensor
    data only. Seed = histogram mode of the background points in the lowest `below_top_m` above the hangar bottom;
    then least squares on points within `band_m` of the current plane, refit `max_iter` times.
    shortcut: one plane over the scanned area (a sloped or warped floor larger than the band needs a local fit).
    Returns dict(a, b, c, n, rms_mm) or None when fewer than 50 floor returns are found."""
    if bg is None or len(bg) == 0:
        return None
    z0 = float(np.asarray(hangar["bounds_min"], float)[2])
    low = bg[bg[:, 2] < z0 + below_top_m]
    if len(low) < 50:
        return None
    h, e = np.histogram(low[:, 2], bins=np.arange(low[:, 2].min(), low[:, 2].max() + 0.02, 0.01))
    coef = np.array([0.0, 0.0, float(e[int(np.argmax(h))]) + 0.005])
    sel = np.zeros(len(low), bool)
    for _ in range(max_iter):
        r = low[:, 2] - (low[:, 0] * coef[0] + low[:, 1] * coef[1] + coef[2])
        sel = np.abs(r) < band_m
        if sel.sum() < 50:
            return None
        A = np.c_[low[sel, :2], np.ones(sel.sum())]
        coef = np.linalg.lstsq(A, low[sel, 2], rcond=None)[0]
    r = low[sel, 2] - np.c_[low[sel, :2], np.ones(sel.sum())] @ coef
    return {"a": float(coef[0]), "b": float(coef[1]), "c": float(coef[2]), "n": int(sel.sum()),
            "rms_mm": float(np.sqrt(np.mean(r ** 2)) * 1000)}


def floor_or_known(plane, hangar):
    """The sensed floor plane, or (when the fit found none) a flat plane at the known hangar floor height from the
    hangar map (`floor_z`; never the object). One plane either way, so the cloud is cut once, not twice.
    shortcut: assumes a flat floor at the map height; a sloped floor needs the sensed fit."""
    if plane is not None:
        return plane
    z = hangar.get("floor_z")
    z = float(np.asarray(hangar["bounds_min"], float)[2]) if z is None else float(z)
    return {"a": 0.0, "b": 0.0, "c": z, "n": 0, "rms_mm": None, "source": "known_hangar_floor"}


def _map_floor_z(hangar_mesh):
    """Height of the hangar map's floor: the z with the most up-facing face area. The slab bottom (bounds_min z)
    sits below it: -0.5 m vs 0.0 m on the official model. None when the map has no up-facing faces."""
    up = hangar_mesh.face_normals[:, 2] > 0.99
    if not up.any():
        return None
    zs, inv = np.unique(np.round(hangar_mesh.triangles_center[up, 2], 3), return_inverse=True)
    return float(zs[np.argmax(np.bincount(inv, weights=hangar_mesh.area_faces[up]))])


# Per-ray TLS change noise. Leica RTC360 datasheet: range noise 0.4 mm @ 10 m and 0.5 mm @ 20 m (0.3 mm + 0.01 mm/m),
# angular accuracy 18". reg_mm: assumed live-vs-reference registration error (placeholder). k: sigmas per ray.
TLS_CHANGE_NOISE = {"range_mm": 0.3, "range_mm_per_m": 0.01, "angle_arcsec": 18.0, "reg_mm": 1.0, "k": 3.0}
# Extra coarse-search rays on the map floor, never denser than the scanner's step (tls.spacing_setting_mm_at_10m).
FLOOR_BAND = {"enabled": True, "r_near_m": 2.0, "along_m": 0.25, "across_m": 0.1, "max_rays": 200000}


def tls_height_sigma_m(r, cosi, noise=None):
    """1-sigma error (m) of a live return's HEIGHT above the reference surface (along the reference normal) for the
    difference of two independent returns, live and reference, at range r (m) and cos i = |ray . normal|. Range
    noise acts along the ray (x cos i on the normal); angular error moves a return sideways by r * theta (x sin i).
    At grazing incidence the angular term dominates: 4.4 mm per return at 51 m with 18"."""
    p = {**TLS_CHANGE_NOISE, **(noise or {})}
    r = np.asarray(r, float)
    c = np.clip(np.abs(np.asarray(cosi, float)), 0.0, 1.0)
    sr = p["range_mm"] + p["range_mm_per_m"] * r
    sa = r * math.radians(p["angle_arcsec"] / 3600.0) * 1000.0
    return 1e-3 * np.sqrt(2 * (sr * c) ** 2 + 2 * (sa * np.sqrt(1.0 - c ** 2)) ** 2 + p["reg_mm"] ** 2)


def floor_band_dirs(station, hangar, step_rad=6e-4, r_near_m=2.0, along_m=0.25, across_m=0.1, max_rays=200000):
    """Extra TLS rays that sample the MAP floor (hangar bounds and floor_z only, never the object) from `station`, row by
    row. A row is one elevation; it meets the floor at distance rho. Rows are `along_m` apart on the floor, but never
    closer than the scanner's own angular step `step_rad` (tls.spacing_setting_mm_at_10m): beyond rho = sqrt(along*h/
    step) (20 m from a 1 m tripod at 0.6 mrad) the row spacing is the RTC360's own, rho^2*step/h (1.56 m at 51 m), so
    the sim never sees the floor denser than the real scanner. Along a row, rays are max(step, across_m/rho) apart and
    only those that meet the floor inside the map footprint are kept. The row phase comes from the station position so
    stations at equal range do not share rows. The coarse search dome (150k rays, ~9 mrad) puts 0.1-0.2 rays on a
    1 m x 2 cm plate 51 m from a 1 m tripod. along/across grow when the band would exceed `max_rays`. Returns (N, 3)."""
    s = np.asarray(station, float)
    lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    fz = hangar.get("floor_z")
    fz = float(lo[2]) if fz is None else float(fz)
    h = float(s[2]) - fz
    if h <= 0 or max_rays <= 0:
        return np.zeros((0, 3))
    corners = np.array([[lo[0], lo[1]], [lo[0], hi[1]], [hi[0], lo[1]], [hi[0], hi[1]]])
    rho_max = float(np.linalg.norm(corners - s[:2], axis=1).max())
    phase = (s[0] * 12.9898 + s[1] * 78.233) % 1.0          # map/station data only
    for _ in range(8):
        out, r = [], r_near_m + phase * along_m
        while r < rho_max:
            dep = math.atan2(h, r)
            a = np.arange(0.0, 2 * np.pi, max(step_rad, across_m / r))
            x, y = s[0] + r * np.cos(a), s[1] + r * np.sin(a)
            a = a[(x >= lo[0]) & (x <= hi[0]) & (y >= lo[1]) & (y <= hi[1])]
            out.append(np.c_[math.cos(dep) * np.cos(a), math.cos(dep) * np.sin(a), np.full(len(a), -math.sin(dep))])
            r = max(r + along_m, h / math.tan(dep - step_rad)) if dep > step_rad else np.inf
        out = np.vstack(out) if out else np.zeros((0, 3))
        if len(out) <= max_rays:
            break
        f = math.sqrt(len(out) / max_rays)
        along_m, across_m, step_rad = along_m * f, across_m * f, step_rad * f
    return out


def floor_band_cfg(cfg):
    """floor_band_dirs kwargs from cfg tls_change.floor_band (code defaults FLOOR_BAND), or None when disabled."""
    b = {**FLOOR_BAND, **((cfg.get("tls_change") or {}).get("floor_band") or {})}
    if not b.pop("enabled"):
        return None
    b.setdefault("step_rad", cfg["sensor_modes"]["tls"].get("spacing_setting_mm_at_10m", 6) / 10000.0)
    return b


def _search_planner(hangar, **kw):
    """SmallPlanner for the TLS search. Its floor cut is `floor_tol` above bounds_min z: the slab bottom on the official
    map (-0.5 m, floor 0.0 m), but the floor itself on a map without a slab, where every return under 5 cm (a 2 cm
    plate) was cut. Here the cut is 5 cm UNDER the map floor height; background subtraction already removed the floor."""
    lo = float(np.asarray(hangar["bounds_min"], float)[2])
    fz = hangar.get("floor_z")
    fz = lo if fz is None else float(fz)
    return SmallPlanner(hangar, floor_tol=fz - 0.05 - lo, voxel=SEARCH_VOXEL_M, **kw)


def ray_changes(live, ref, station, range_tol_m=0.01, dir_tol=2e-4, ref_normals=None, noise=None, return_weak=False):
    """Change detection along the ray (sensor data only): the live and the empty-hangar reference scan share the
    station and the ray directions, so each live return is matched to the reference return of the same ray (unit
    directions within `dir_tol`) and flagged when it is SHORTER by more than `range_tol_m` (something now stands in
    front of the hangar surface). Catches objects within the 0.25 m distance tolerance of the floor or a wall (a 2 cm
    plate on the floor). Returns (changed, matched) masks over `live`.
    With `ref_normals` (hangar-map normal at each reference return) the live return's HEIGHT above the reference
    surface, h = (r_ref - r_live) * cos i, must also exceed k * tls_height_sigma_m(r, i) (`noise`, TLS_CHANGE_NOISE).
    A bare range threshold is unsafe at grazing incidence: two real scans' ranges on the floor differ by
    sigma_h / cos i there (~5 cm at 20 m from a 1 m tripod), so 1 cm alone would flag most of the floor.
    return_weak=True adds a third mask: the bare range rule alone (for hysteresis next to strong changes).
    shortcut: assumes the reference survey reuses the station positions and the dome (as the sim does)."""
    live, ref = np.asarray(live, float).reshape(-1, 3), np.asarray(ref, float).reshape(-1, 3)
    if not len(live) or not len(ref):
        return np.zeros(len(live), bool), np.zeros(len(live), bool)
    st = np.asarray(station, float)
    dl, dr = live - st, ref - st
    rl, rr = np.linalg.norm(dl, axis=1), np.linalg.norm(dr, axis=1)
    dd, j = cKDTree(dr / rr[:, None]).query(dl / rl[:, None])
    matched = dd < dir_tol
    weak = matched & (rl < rr[j] - range_tol_m)
    changed = weak.copy()
    if ref_normals is not None:
        n = np.asarray(ref_normals, float).reshape(-1, 3)[j]
        cosi = np.abs(np.einsum("ij,ij->i", n, dr[j] / rr[j, None]))
        k = {**TLS_CHANGE_NOISE, **(noise or {})}["k"]
        changed &= (rr[j] - rl) * cosi > k * tls_height_sigma_m(rr[j], cosi, noise)
    return (changed, matched, weak) if return_weak else (changed, matched)


def _foreground(sim, stations, dirs_for, rng, sigma, planner, change=None):
    ch = dict(range_tol_m=0.01, dir_tol=2e-4, enabled=True, noise_scaled=True, noise=None, grow_m=0.25)
    ch.update(change or {})
    dirs = [dirs_for(s) for s in stations]
    live = [sim.tls_scan(s, d_, rng, sigma, TLS_RANGE_M) for s, d_ in zip(stations, dirs)]
    refn = [sim.tls_scan(s, d_, rng, sigma, TLS_RANGE_M, empty=True, normals=True) for s, d_ in zip(stations, dirs)]
    ref = [r_ for r_, _ in refn]
    rc = [ray_changes(l_, r_, s_, ch["range_tol_m"], ch["dir_tol"], n_ if ch["noise_scaled"] else None, ch["noise"],
                      return_weak=True) if ch["enabled"] else (np.zeros(len(l_), bool),) * 3
          for l_, (r_, n_), s_ in zip(live, refn, stations)]
    changed = np.concatenate([c_[0] for c_ in rc])
    weak = np.concatenate([c_[2] for c_ in rc])
    sid = np.concatenate([np.full(len(x), i) for i, x in enumerate(live)])  # which station's scan each point is from
    live, ref = np.vstack(live), np.vstack(ref)
    d, _ = cKDTree(ref).query(live)
    # shortcut: 0.25 m background tolerance; objects within it of walls/floor are recovered by ray_changes only
    is_fg = (d > 0.25) | changed
    # Hysteresis: a return that passes only the bare range rule (an object's floor-contact band, h under k sigma) is
    # kept when it lies within grow_m of a return that passed the noise-scaled test; alone it never starts an object.
    lone = np.flatnonzero(weak & ~is_fg)
    if len(lone) and is_fg.any():
        is_fg[lone[cKDTree(live[is_fg]).query(live[lone], distance_upper_bound=ch["grow_m"])[0] <= ch["grow_m"]]] = True
    fg, fg_sid = live[is_fg], sid[is_fg]
    floor = fit_floor_plane(live[~is_fg], sim.known_hangar)  # live floor returns this run measured
    cap = {"sensor_id": "tls0", "points_sensor": fg, "pose": np.eye(4), "timestamp": 0.0,
           "sensor_type": "tls"}
    found = planner.extract_foreground([cap])
    if found.found and len(fg):  # extract_foreground keeps a subset of fg unchanged: map each kept point back to its scan
        dd, j = cKDTree(fg).query(found.points)
        if np.all(dd < 1e-9):
            found.station_ids = fg_sid[j]
            found.station_pos = np.asarray(stations, float).reshape(-1, 3)
    if found.found:
        found.floor_plane = floor
    return fg, len(live), found


def search(sim: Simulator, cfg: dict, rng, n_rays: int, log: list):
    """TLS search: coarse dome, subtract the known empty-hangar scan, then a dense scan of
    the region of interest around the first detection (a small object is a few dome points)."""
    tls = cfg["sensor_modes"]["tls"]
    stations = tls_stations(sim.known_hangar, sim._empty.clearance, tls["stations"]["count_max"])  # hangar map only, never the object
    if not stations:
        raise RuntimeError("no TLS station with 1 m clearance")
    sigma = tls["sigma_range_mm"] / 1000
    planner = _search_planner(sim.known_hangar, min_cluster_points=3)
    dome = _dirs(n_rays)
    fg, n_live, found = _foreground(sim, stations, lambda s: dome, rng, sigma, planner, cfg.get("tls_change"))
    band, n_band = floor_band_cfg(cfg), []
    if band and not found.found:
        # Nothing in the dome: rescan with the floor band added. A thin floor object at grazing range gets ~0.1-0.2 dome
        # rays per station (a 1 m x 2 cm plate 51 m from a 1 m tripod); the band gives it the scanner's real density.
        def coarse(s):
            b = floor_band_dirs(s, sim.known_hangar, **band)
            n_band.append(len(b))
            return np.vstack([dome, b])
        fg, n_live, found = _foreground(sim, stations, coarse, rng, sigma, planner, cfg.get("tls_change"))
    log.append({"event": "search_coarse", "stations": [s.tolist() for s in stations], "live_points": n_live,
                "foreground_points": len(fg), "found": bool(found.found), "floor_band_rays": n_band})
    for _ in range(MAX_ROI_PASSES if found.found else 0):
        pad = 1.0 + 0.25 * (found.bbox_max - found.bbox_min)   # grow the ROI so occluded parts are reached
        lo, hi = found.bbox_min - pad, found.bbox_max + pad
        c, r = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2

        def roi(s):
            v = c - s
            return _dirs(n_rays, v, min(math.pi / 2, math.asin(min(1.0, r / np.linalg.norm(v))) + 0.02))

        fg, n_live, new = _foreground(sim, stations, roi, rng, sigma, _search_planner(sim.known_hangar),
                                      cfg.get("tls_change"))
        grew = new.found and np.any(new.bbox_max - new.bbox_min > 1.02 * (found.bbox_max - found.bbox_min))
        found = new if new.found else found
        if not grew:
            break
    log.append({"event": "search", "roi_points": n_live, "foreground_points": len(fg),
                "found": bool(found.found), "bbox_min": found.bbox_min.tolist(),
                "bbox_max": found.bbox_max.tolist()})
    return found

def snap_views(views, points, standoff, z_min, z_max, radius=1.2):
    """Slide each view along its boresight so the nearest search point within `radius` of the
    boresight sits at `standoff`; drop views that see no search point. Uses search points only.

    The planner's bbox views assume a box-filled bbox; on a 787 nearly none are in sensor range.
    shortcut: pure boresight slide; radius 1.2 m because the search cloud is sparse (stand-off error up to ~0.3 m on sloped skin); no occlusion or clearance check beyond the capture-time one.
    """
    out = []
    for v in views:
        z, eye = v.pose[:3, 2], v.pose[:3, 3]
        rel = points - eye
        t = rel @ z
        perp = np.linalg.norm(rel - t[:, None] * z, axis=1)
        ok = (t > 0.05) & (perp <= radius)
        if not ok.any():
            continue
        eye2 = eye + z * (t[ok].min() - standoff)
        if not z_min <= eye2[2] <= z_max:
            continue
        pose = v.pose.copy()
        pose[:3, 3] = eye2
        out.append(dataclasses.replace(v, pose=pose))
    return out

def _offset_T(o):
    """4x4 sensor-in-carrier transform from {"xyz": [..], "rpy_deg": [..]} (identity when missing)."""
    T = np.eye(4)
    if not o:
        return T
    r, pch, y = (math.radians(a) for a in o.get("rpy_deg", (0, 0, 0)))
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(pch), math.sin(pch), math.cos(y), math.sin(y)
    T[:3, :3] = np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                          [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
                          [-sp, cp * sr, cp * cr]])
    T[:3, 3] = o.get("xyz", (0, 0, 0))
    return T


def fleet(cfg: dict) -> dict:
    """Carriers and their sensors from config.
    crane: `crane.heads` rigid heads, each carrying layout.crane_fine / heads sensors at `crane.head_offsets`
           (relative pose in the head frame, shared head pose). Without `crane.heads` every crane sensor is its own
           carrier (Small behaviour).
    ground: `ground.sensors_per_bot_list` (e.g. [1,1,1,1,2]); a bot with k sensors uses `ground.multi_head_offsets[:k]`.
           Without the list: layout.ground_fine bots with one sensor each (Small behaviour).
    Returns {"carriers": [{"id","kind","sensors":[{"id","T"}]}], "n_crane", "n_ground", "errors"}."""
    lay, cr, gr = cfg["layout"], cfg["crane"], cfg["ground"]
    errors, carriers = [], []
    n_cf = int(lay["crane_fine"])
    heads = cr.get("heads")
    if heads:
        per = n_cf // int(heads)
        if per * int(heads) != n_cf:
            errors.append(f"crane_fine {n_cf} not divisible by crane.heads {heads}")
        offs = cr.get("head_offsets") or [{}] * per
        if len(offs) != per:
            errors.append(f"crane.head_offsets has {len(offs)} entries, head carries {per} sensors")
        for h in range(int(heads)):
            carriers.append({"id": f"crane{h}", "kind": "crane",
                             "sensors": [{"id": f"crane{h}.s{k}", "T": _offset_T(offs[k] if k < len(offs) else {})}
                                         for k in range(per)]})
    else:
        for h in range(n_cf):
            carriers.append({"id": f"crane{h}", "kind": "crane", "sensors": [{"id": f"crane{h}", "T": np.eye(4)}]})
    spb = gr.get("sensors_per_bot_list")
    if spb is None:
        spb = [1] * int(lay["ground_fine"])
    if sum(spb) != int(lay["ground_fine"]):
        errors.append(f"sensors_per_bot_list sums to {sum(spb)}, layout.ground_fine is {lay['ground_fine']}")
    if "ground_bots" in lay and len(spb) != int(lay["ground_bots"]):
        errors.append(f"{len(spb)} bots in sensors_per_bot_list, layout.ground_bots is {lay['ground_bots']}")
    moff = gr.get("multi_head_offsets") or []
    for b, k in enumerate(spb):
        if k > 1 and len(moff) < k:
            errors.append(f"bot {b} carries {k} sensors but ground.multi_head_offsets has {len(moff)}")
        sens = ([{"id": f"ground{b}", "T": np.eye(4)}] if k == 1 else
                [{"id": f"ground{b}.s{j}", "T": _offset_T(moff[j] if j < len(moff) else {})} for j in range(k)])
        carriers.append({"id": f"ground{b}", "kind": "ground", "sensors": sens})
    return {"carriers": carriers, "n_crane": sum(c["kind"] == "crane" for c in carriers),
            "n_ground": sum(c["kind"] == "ground" for c in carriers), "errors": errors}


def carrier_scenarios(cfg: dict, pose_scenario: str | None) -> dict:
    """Pose scenario per carrier kind. An explicit pose_scenario applies to every carrier (old behaviour); None uses
    config pose_assignment {"ground": .., "crane_head": ..}, else P1_tls_targets for both."""
    if pose_scenario:
        return {"crane": pose_scenario, "ground": pose_scenario, "source": "cli"}
    pa = cfg.get("pose_assignment") or {}
    return {"crane": pa.get("crane_head", "P1_tls_targets"), "ground": pa.get("ground", "P1_tls_targets"),
            "source": "config.pose_assignment" if pa else "default"}


def tracker_stop_overhead_s(cfg: dict, scen: dict) -> float:
    """Extra dwell per crane stop when the crane head uses the tracker (P2): config tracker.stop_overhead_s, else
    pose_scenarios.P2_tracker_stop_and_go.per_stop_overhead_s.base. 0 when the crane is not on P2."""
    if scen["crane"] != "P2_tracker_stop_and_go":
        return 0.0
    t = (cfg.get("tracker") or {}).get("stop_overhead_s")
    if t is None:
        t = cfg["pose_scenarios"]["P2_tracker_stop_and_go"].get("per_stop_overhead_s", {}).get("base", 0.0)
    return float(t)


def placeholders(cfg: dict) -> dict:
    """Hardware that is configured but NOT simulated (reported in every result so nobody reads it as modeled)."""
    sl = cfg["crane"].get("safety_lidar") or {}
    tr = cfg.get("tracker") or {}
    return {"safety_lidar": {"configured": bool(sl), "carrier": sl.get("carrier"), "modeled": False,
                             "note": "no rays, no keep-out; not in the scored cloud; vendor geometry unmodeled"},
            "tracker": {"count": (cfg.get("pose_assignment") or {}).get("tracker_count", tr.get("count")),
                        "modeled": "pose noise sigma (P2) + stop overhead only",
                        "unmodeled": ["station placement", "line of sight / beam blocking", "SMR mounting", "warm-up"],
                        "stop_overhead_s": tr.get("stop_overhead_s")},
            "crane_head_offsets": {"modeled": "rigid relative poses, shared head pose", "unmodeled":
                                   ["head housing geometry beyond the keep-clear cylinder", "cable/hoist", "crosstalk"]},
            "two_head_bot": {"modeled": "two rigid sensor offsets on one bot, shared pose",
                             "unmodeled": ["mast/deck geometry", "payload", "crosstalk"]}}


def separation_check(path, min_sep_m: float, dt: float = 0.5, polylines=None, speed_mps=None) -> dict:
    """Pairwise ground-bot separation over time. Positions are linear between each bot's path points (all units start
    at t=0; a bot waits at its last point). shortcut: routed detour waypoints between path points are not timed, so
    a detour leg is checked as its straight chord. Reports the minimum and the time steps below `min_sep_m`."""
    by = {}
    for q in path:
        if q.sensor_id.startswith("ground"):
            by.setdefault(q.sensor_id.split(".")[0], []).append((q.t, q.pose[:3, 3]))
    ids = sorted(by)
    if len(ids) < 2:
        return {"n_bots": len(ids), "min_separation_m": None, "n_violations": 0, "ok": True, "min_required_m": min_sep_m}
    T = max(t for v in by.values() for t, _ in v)
    ts = np.arange(0.0, T + dt, dt)
    pos = {}
    if speed_mps:   # the audit's timing model (wait, then move along the routed polyline): what collision_log checks
        polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
        for b in ids:
            qs = [q for q in path if q.sensor_id.split(".")[0] == b]
            poly = polys.get(qs[0].sensor_id)
            if poly is None:
                poly = next((v for k, v in polys.items() if k.split(".")[0] == b), None)
            pos[b] = unit_schedule.UnitTrack(b, qs, poly, speed_mps).pos(ts)[:, :2]
    else:
        for b in ids:
            tt = np.array([t for t, _ in sorted(by[b], key=lambda x: x[0])])
            pp = np.array([p for _, p in sorted(by[b], key=lambda x: x[0])])
            pos[b] = np.stack([np.interp(ts, tt, pp[:, k]) for k in range(2)], 1)
    mins, viol, worst = [], 0, None
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            d = np.linalg.norm(pos[ids[i]] - pos[ids[j]], axis=1)
            k = int(d.argmin())
            mins.append(float(d[k]))
            viol += int((d < min_sep_m).sum())
            if worst is None or d[k] < worst[0]:
                worst = (float(d[k]), ids[i], ids[j], float(ts[k]))
    return {"n_bots": len(ids), "min_separation_m": min(mins), "min_required_m": min_sep_m,
            "n_violations": viol, "dt_s": dt, "worst": {"d_m": worst[0], "pair": [worst[1], worst[2]], "t_s": worst[3]},
            "ok": viol == 0, "timing": "audit (wait, then move along polyline)" if speed_mps else "linear between points",
            "note": "xy distance between carrier origins; footprint not subtracted"}


_FACES = {"top": (2, 1), "under": (2, -1), "+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1)}


def grid_space_ok(grid, cfg: dict, floor_z: float = 0.0, hit_pts=None, flown_eyes=None):
    """space_ok(eyes) on the SENSED search grid: the head cylinder (the larger of crane and ground head) inflated by the
    required clearance + the audit's sampling error touches no UNKNOWN or OCCUPIED voxel above the floor. Unseen space
    may hold surface anywhere in it (e.g. the inner wall of a cave only its outside of was seen). Eyes outside the grid
    are far from the object and pass. Floor-layer hits are not obstacles (sensed_state).
    hit_pts: sensed object points (background removed). Every voxel holding one is OCCUPIED here, whatever its log-odds:
    on grazing surfaces (fuselage flanks, crown) misses outnumber hits and the voxel turns FREE although it holds sensed
    surface, which let 787 crane eyes and legs pass within 0.3 m of the aircraft.
    flown_eyes: the KEPT sweep poses in flight order (they passed the sensed-only sweep check). The crane head physically
    went through the voxels its cylinder (no margin) swept along them, so those UNKNOWN voxels are FREE: the sweep path is
    a known-safe route. OCCUPIED voxels (and the hit_pts override below) stay as sensed."""
    from prototype.search_stage import FREE, OCCUPIED, UNKNOWN
    S = sensed_state(grid, floor_z)
    if flown_eyes is not None and len(flown_eyes):
        S = S.copy()
        mark_flown_free(grid, S, flown_eyes, head_kwargs(cfg))
    if hit_pts is not None and len(hit_pts):
        hp = np.asarray(hit_pts, float).reshape(-1, 3)
        hp = hp[hp[:, 2] > floor_z + float(grid.v)]          # floor contact stays as sensed_state decided
        jk, ins = grid.index(hp)
        S = S.copy()
        S[tuple(jk[ins].T)] = OCCUPIED
    hc, gc = head_kwargs(cfg), ground_head_kwargs(cfg)
    req = max(cfg["crane"]["min_clearance_m"],
              cfg.get("ground", {}).get("head_clearance", {}).get("min_clearance_m", cfg["crane"]["min_clearance_m"]))
    m = req + TRUTH_SAMPLE_ERR_M
    off = _head_offsets(max(hc["head_radius_m"], gc["head_radius_m"]) + m, max(hc["head_up_m"], gc["head_up_m"]) + m,
                        max(hc["head_down_m"], gc["head_down_m"]) + m, float(grid.v) / 2)

    fast = _DilatedHeadMask(grid, S, off, floor_z, (UNKNOWN, OCCUPIED))

    def space_ok(eyes):
        eyes = np.atleast_2d(np.asarray(eyes, float))
        ok = np.ones(len(eyes), bool)
        done = fast.lookup(eyes, ok)             # exact one-lookup answer where it applies; the rest falls through
        if done.all():
            return ok
        todo = np.flatnonzero(~done)
        ok[todo] = _space_ok_exact(grid, S, off, floor_z, eyes[todo], (UNKNOWN, OCCUPIED))
        return ok

    def space_ok_slow(eyes):
        eyes = np.atleast_2d(np.asarray(eyes, float))
        ok = np.ones(len(eyes), bool)
        step = max(1, 400000 // max(len(off), 1))
        for s0 in range(0, len(eyes), step):
            E = eyes[s0:s0 + step]
            P = (E[:, None, :] + off[None]).reshape(-1, 3)
            jk, ins = grid.index(P)
            ins &= P[:, 2] > floor_z + 1e-6
            bad = np.zeros(len(P), bool)
            bad[ins] = np.isin(S[tuple(jk[ins].T)], (UNKNOWN, OCCUPIED))
            ok[s0:s0 + step] = ~bad.reshape(len(E), -1).any(1)
        return ok

    def why(eye):
        """Voxel state behind a space_ok failure at one eye: counts of UNKNOWN and OCCUPIED voxels in its head volume."""
        P = np.asarray(eye, float).reshape(1, 3) + off
        jk, ins = grid.index(P)
        ins &= P[:, 2] > floor_z + 1e-6
        s = S[tuple(jk[ins].T)]
        return {"n_unknown": int((s == UNKNOWN).sum()), "n_occupied": int((s == OCCUPIED).sum())}
    space_ok.why = why
    space_ok.slow = space_ok_slow            # the per-point reference the fast path must equal (tests)
    return space_ok


def _space_ok_exact(grid, S, off, floor_z, eyes, states):
    """Reference space rule: every head-offset point of every eye, looked up one by one (the original grid_space_ok)."""
    ok = np.ones(len(eyes), bool)
    step = max(1, 400000 // max(len(off), 1))
    for s0 in range(0, len(eyes), step):
        E = eyes[s0:s0 + step]
        P = (E[:, None, :] + off[None]).reshape(-1, 3)
        jk, ins = grid.index(P)
        ins &= P[:, 2] > floor_z + 1e-6
        bad = np.zeros(len(P), bool)
        bad[ins] = np.isin(S[tuple(jk[ins].T)], states)
        ok[s0:s0 + step] = ~bad.reshape(len(E), -1).any(1)
    return ok


class _DilatedHeadMask:
    """One index lookup per eye instead of a head-offset point cloud, with the SAME answer as `_space_ok_exact`.
    The head offsets are a fixed set, so the voxels an eye touches depend only on its voxel index e and on which side of
    each carry threshold its fractional position f = frac((E - lo) / v) lies (offset o adds floor(f + frac(o/v)) to the
    index). Per axis the offsets have at most 2 distinct fractions, so at most 3 intervals of f, so at most 27 variants.
    For each variant the bad-voxel grid is dilated once with the exact offsets (zero padding = outside the grid passes,
    like `ins` in the reference) and cached. An eye falls back to the reference when it is outside the grid, within
    1e-6 of a carry threshold (float rounding could flip a voxel), or low enough that an offset point is below the floor
    (the reference skips those points by height, which is not a voxel property). Built per grid version: a probe that
    changes the grid makes a new grid_space_ok, hence a new mask; a rollback keeps the old closure and its mask."""
    EPS = 1e-6

    def __init__(self, grid, S, off, floor_z, states):
        self.g, self.S, self.floor_z, self.states = grid, S, floor_z, states
        self.off = np.asarray(off, float)
        q = self.off / grid.v
        self.n = np.floor(q).astype(np.int64)                    # integer part per offset and axis
        self.r = q - self.n                                      # fractional part in [0, 1)
        self.bp = []                                             # carry thresholds per axis (sorted, in (0, 1))
        for a in range(3):
            u = np.unique(np.round(self.r[:, a], 9))
            self.bp.append(np.sort(1.0 - u[u > 0]))
        self.zmin = float(self.off[:, 2].min())
        self.bad = None
        self.cache = {}

    def _variant_mask(self, var):
        if var in self.cache:
            return self.cache[var]
        if self.bad is None:
            self.bad = np.isin(self.S, self.states)
        carry = np.stack([(self.r[:, a] > 0) & (1.0 - self.r[:, a] <= (self.bp[a][var[a] - 1] + 1e-9 if var[a] > 0 else -1.0))
                          for a in range(3)], 1)        # offset carries when f >= 1 - frac(o/v), i.e. its threshold is passed
        disp = self.n + carry.astype(np.int64)
        sh = self.bad.shape
        m = np.zeros(sh, bool)
        for d in np.unique(disp, axis=0):                         # m[e] |= bad[e + d] for every distinct displacement
            sl_m, sl_b = [], []
            for a in range(3):
                lo, hi = max(0, -d[a]), min(sh[a], sh[a] - d[a])
                if lo >= hi:
                    break
                sl_m.append(slice(lo, hi))
                sl_b.append(slice(lo + d[a], hi + d[a]))
            else:
                m[tuple(sl_m)] |= self.bad[tuple(sl_b)]
        self.cache[var] = m
        return m

    def lookup(self, eyes, ok):
        """Fill ok[i] (False = unsafe) for the eyes the fast path covers. Returns the bool array of covered eyes."""
        g = self.g
        u = (eyes - g.lo) / g.v
        e = np.floor(u).astype(np.int64)
        f = u - e
        shp = np.array(g.shape)
        cover = ((e >= 0) & (e < shp)).all(1) & (eyes[:, 2] + self.zmin > self.floor_z + 1e-6)
        var = np.zeros((len(eyes), 3), np.int64)
        for a in range(3):
            b = self.bp[a]
            if len(b):
                var[:, a] = np.searchsorted(b, f[:, a], side="right")
                cover &= (np.abs(f[:, a][:, None] - b[None]) > self.EPS).all(1)
            cover &= (f[:, a] > self.EPS) & (f[:, a] < 1.0 - self.EPS)
        for v in {tuple(x) for x in var[cover]}:
            sel = np.flatnonzero(cover & (var == np.array(v)).all(1))
            m = self._variant_mask(v)
            ok[sel] = ~m[tuple(e[sel].T)]
        return cover


def mark_flown_free(grid, S, eyes, head):
    """In place: UNKNOWN voxels inside the head cylinder (radius/up/down, no margin) at points every voxel/2 along the
    straight moves between consecutive flown eyes become FREE."""
    from prototype.search_stage import FREE, UNKNOWN
    eyes = np.asarray(eyes, float).reshape(-1, 3)
    step = float(grid.v) / 2
    pts = [eyes[:1]]
    for a, b in zip(eyes, eyes[1:]):
        n = max(int(math.ceil(np.linalg.norm(b - a) / step)), 1)
        pts.append(a + (b - a) * np.linspace(0, 1, n + 1)[1:, None])
    pts = np.unique(np.round(np.vstack(pts) / step).astype(np.int64), axis=0) * step
    off = _head_offsets(head["head_radius_m"], head["head_up_m"], head["head_down_m"], step)
    for s0 in range(0, len(pts), max(1, 400000 // len(off))):
        P = (pts[s0:s0 + max(1, 400000 // len(off))][:, None, :] + off[None]).reshape(-1, 3)
        jk, ins = grid.index(P)
        idx = tuple(jk[ins].T)
        S[idx] = np.where(S[idx] == UNKNOWN, FREE, S[idx])


def probe_chord_ok(router, a, b, reach=None, map_cable_ok=None, cable_r=None):
    """A transit move between two flown positions is NOT itself flown: it gets the same sensed checks as every sweep or
    probe move (Router head + margin + cable column + walls on the sensed cells, crane reach, map cable). False = the
    probe that needs this transit is dropped, never flown unchecked."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if not router.seg_clear(a, b):
        return False
    n = max(int(math.ceil(float(np.linalg.norm(b - a)) / 0.25)), 1)
    P = a + np.linspace(0.0, 1.0, n + 1)[:, None] * (b - a)
    if reach is not None and not reach.ok(P).all():
        return False
    return not (map_cable_ok is not None and cable_r and not np.asarray(map_cable_ok(P, cable_r), bool).all())


def probe_unseen_lift(cfg, found, hangar, frontier, rejects, sense, map_cable_ok=None, reach=None):
    """Sense-before-move probing of the unseen space above rejected crane views (sensed data only).
    `rejects` = routing.crane_rejects: its views whose own lift (exit_B) failed on the unseen-space rule are the targets.
    One walk per 1 m xy cell (its lowest eye): from the nearest flown position above it, a steep diagonal and then a
    vertical drop to the eye, in 0.5 m steps (search_pipeline.probe_walks). Before each step the head casts the search
    sensor's rays along its heading and updates the search grid; the step is taken only when
      (1) the NEW head position passes the sweep's own sensed checks (Router head + 0.475 m margin + cable column on the
          sensed cells, crane reach, map cable), and
      (2) the leading half of the head cylinder, inflated by the clearance + audit error exactly as grid_space_ok does,
          holds no UNKNOWN or OCCUPIED voxel on the UPDATED grid (the half behind the motion is where the head just was;
          for a descent its voxels were seen from above on the way down).
    Nothing is assumed free: only ray returns free voxels. Walk time is added to the mission (descent at the search speed,
    return at the same speed, straight transit between walk starts at the crane speed).
    Returns stats with `eyes` (all probe positions, flown) or None when there is nothing to probe."""
    from prototype.search_stage import OCCUPIED, UNKNOWN
    pc = cfg.get("routing", {}).get("probe", {})
    grid, floor_z = frontier["grid"], float(frontier.get("floor_z", 0.0))
    tg = {}
    for e in (rejects or {}).get("views", []):
        ff = e.get("first_fail") or {}
        if e.get("detour") == "exit_B_blocked" and ff.get("rule") == "unseen_space":
            eye = np.asarray(e["eye"], float)
            k = (int(math.floor(eye[0])), int(math.floor(eye[1])))
            if k not in tg or eye[2] < tg[k][2]:
                tg[k] = eye
    if not tg:
        return None
    starts = np.asarray(frontier.get("flown_eyes"), float).reshape(-1, 3)
    if not len(starts):
        return None
    sensor = cfg["second_search"]["sensor"]
    speed = float(sensor["speed_mps"])
    crane_speed = float(cfg["crane"]["speed_mps"]["base"])
    r, _ = _sweep_router(cfg, found.points, np.zeros((1, 3)), hangar, map_cable_ok, reach)
    hc, gc = head_kwargs(cfg), ground_head_kwargs(cfg)
    req = max(cfg["crane"]["min_clearance_m"],
              cfg.get("ground", {}).get("head_clearance", {}).get("min_clearance_m", cfg["crane"]["min_clearance_m"]))
    m = req + TRUTH_SAMPLE_ERR_M
    off = _head_offsets(max(hc["head_radius_m"], gc["head_radius_m"]) + m, max(hc["head_up_m"], gc["head_up_m"]) + m,
                        max(hc["head_down_m"], gc["head_down_m"]) + m, float(grid.v) / 2)
    hp = np.asarray(found.points, float).reshape(-1, 3)
    hp = hp[np.isfinite(hp).all(1) & (hp[:, 2] > floor_z + float(grid.v))]
    hit_occ = np.zeros(grid.shape, bool)
    jk, ins = grid.index(hp)
    hit_occ[tuple(jk[ins].T)] = True
    cab = (planner_crane_cable(cfg) or {}).get("radius_m")

    tm = {"ok_fn_s": 0.0, "n_ok_fn": 0, "sense_s": 0.0, "chord_s": 0.0, "n_chord": 0}

    def sense_t(*a):
        t0 = time.perf_counter()
        try:
            return sense(*a)
        finally:
            tm["sense_s"] += time.perf_counter() - t0

    def ok_fn(pos, nxt, u):
        t0 = time.perf_counter()
        try:
            return ok_fn_(pos, nxt, u)
        finally:
            tm["ok_fn_s"] += time.perf_counter() - t0
            tm["n_ok_fn"] += 1

    def ok_fn_(pos, nxt, u):
        P = nxt[None]
        if r.blocked(P, cable=True).any() or not r.seg_clear(pos, nxt):
            return False
        if reach is not None and not reach.ok(P).all():
            return False
        if map_cable_ok is not None and cab and not np.asarray(map_cable_ok(P, cab), bool).all():
            return False
        S = sensed_state(grid, floor_z)
        Q = nxt + off[(off @ u) >= -1e-9]
        jk, ins = grid.index(Q)
        ins &= Q[:, 2] > floor_z + 1e-6
        idx = tuple(jk[ins].T)
        return not (np.isin(S[idx], (UNKNOWN, OCCUPIED)) | hit_occ[idx]).any()

    def chord_ok(a, b):
        t0 = time.perf_counter()
        try:
            return probe_chord_ok(r, a, b, reach, map_cable_ok, cab)
        finally:
            tm["chord_s"] += time.perf_counter() - t0
            tm["n_chord"] += 1

    pool, here = starts, None
    cur_end = starts[-1]                         # where the head is when probing starts: the end of the sweep
    left = sorted(tg.values(), key=lambda e: (e[0], e[1]))
    max_walks, max_time = int(pc.get("max_walks", 150)), float(pc.get("max_time_s", 1800.0))
    t_s, rays, eyes, stops, n_walks, no_start, n_drop_transit = 0.0, 0, [], {}, 0, 0, 0
    traj, traj_t = [cur_end.copy()], [0.0]       # the timed probe trajectory: transits, descents and returns
    while left and n_walks < max_walks and t_s < max_time:
        j = 0 if here is None else int(np.argmin([np.linalg.norm(b[:2] - here[:2]) for b in left]))
        B = left.pop(j)
        ok = pool[:, 2] > B[2] + 1.0
        if not ok.any():
            no_start += 1
            continue
        d_xy = np.where(ok, np.hypot(*(pool[:, :2] - B[:2]).T), np.inf)
        F = None
        for c in np.argsort(d_xy)[:8]:           # nearest start whose transit passes the checks; none: the probe is dropped
            if np.isfinite(d_xy[c]) and (np.allclose(pool[c], cur_end) or chord_ok(cur_end, pool[c])):
                F = pool[c]
                break
        if F is None:
            n_drop_transit += 1
            continue
        zg = F[2] - max(2.0, 1.5 * float(np.hypot(*(F[:2] - B[:2]))))
        way = [np.array([B[0], B[1], zg]), B] if zg > B[2] + 0.5 else [B]
        snap = grid.snapshot()
        res, nr = search_pipeline.probe_walks(sense_t, grid, [(F, way)], sensor=sensor, ok_fn=ok_fn,
                                              seed=int(pc.get("seed", 7)) + n_walks, step_m=float(pc.get("step_m", 0.5)))
        e = res[0]["eyes"]
        L = float(sum(np.linalg.norm(b - a) for a, b in zip(e, e[1:])))
        d_tr = float(np.linalg.norm(F - cur_end))
        if n_walks and t_s + d_tr / crane_speed + 2 * L / speed > max_time:
            grid.restore(snap)                   # over the time cap: this walk is not flown, its sensing is undone
            break
        if d_tr > 1e-9:
            traj.append(F.copy()), traj_t.append(traj_t[-1] + d_tr / crane_speed)
        for a, b in zip(e, e[1:]):               # down along the walk, then back up the same eyes
            traj.append(b.copy()), traj_t.append(traj_t[-1] + float(np.linalg.norm(b - a)) / speed)
        for a, b in zip(e[::-1], e[::-1][1:]):
            traj.append(b.copy()), traj_t.append(traj_t[-1] + float(np.linalg.norm(b - a)) / speed)
        t_s = traj_t[-1]
        cur_end, here, rays, n_walks = F, B, rays + nr, n_walks + 1
        stops[res[0]["stop"]] = stops.get(res[0]["stop"], 0) + 1
        eyes.append(e)
        pool = np.vstack([pool, e])             # a later walk may start from any position already flown
    if not eyes:
        return None
    allow = np.vstack(eyes)
    return {"n_targets": len(tg), "n_walks": n_walks, "n_no_start_above": no_start, "n_dropped_transit": n_drop_transit,
            "stops": stops, "rays_cast": int(rays), "time_s": round(t_s, 1), "n_probe_eyes": int(len(allow)), "eyes": allow,
            "timing_s": {k: round(v, 2) if isinstance(v, float) else v for k, v in tm.items()},
            "traj": np.array(traj), "traj_t": np.array(traj_t), "lowest_probe_z_m": round(float(allow[:, 2].min()), 2)}

def grid_frontier_targets(grid, cfg: dict, cell: float = 0.25, floor_z: float = 0.0):
    """Hypothesis surface on every face from the search occupancy grid (estimated data only): an UNKNOWN voxel that
    touches an OCCUPIED voxel and has a FREE neighbour across face f is surface the search never saw, facing f
    (tops, undersides, unseen sides). Each becomes a (voxel/cell)^2 grid of points on its mid-plane, normal = f.
    Ranked by unknown neighbours (as frontier_candidates), capped at second_search.max_target_voxels.
    eye_ok: a target's eye must be in a FREE voxel or outside the grid, and the head cylinder (the larger of crane and
    ground head) inflated by the required clearance + the audit's sampling error must touch no UNKNOWN or OCCUPIED voxel
    above the floor: unseen space may hold surface anywhere in it (an unseen inner wall beside the eye)."""
    from prototype.search_stage import FREE, OCCUPIED, UNKNOWN
    ssc = cfg.get("second_search", {})
    faces = ssc.get("target_faces", list(_FACES))
    st = grid.state()
    occ, unk = st == OCCUPIED, st == UNKNOWN
    pad = np.pad(occ, 1)
    nb_occ = np.zeros(st.shape, bool)
    for ax in range(3):
        for sg in (-1, 1):
            sl = [slice(1, -1)] * 3
            sl[ax] = slice(1 + sg, st.shape[ax] + 1 + sg)
            nb_occ |= pad[tuple(sl)]
    fpad = np.pad(st == FREE, 1)
    upad = np.pad(unk, 1).astype(np.int16)
    v = float(grid.v)
    k = max(1, int(round(v / cell)))
    off = (np.arange(k) + 0.5) / k * v - v / 2
    ga, gb = [a.ravel() for a in np.meshgrid(off, off)]
    rows, n_by = [], {}
    for name in faces:
        ax, sg = _FACES[name]
        sl = [slice(1, -1)] * 3
        sl[ax] = slice(1 + sg, st.shape[ax] + 1 + sg)
        idx = np.argwhere(unk & nb_occ & fpad[tuple(sl)])
        n_by[name] = int(len(idx))
        if not len(idx):
            continue
        score = sum(upad[idx[:, 0] + 1 + dx, idx[:, 1] + 1 + dy, idx[:, 2] + 1 + dz]
                    for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1))
        n = np.zeros(3); n[ax] = sg
        rows.append((score, grid.centre(idx), n))
    if not rows:
        return None
    score = np.concatenate([r[0] for r in rows])
    cen = np.vstack([r[1] for r in rows])
    nrm = np.vstack([np.tile(r[2], (len(r[1]), 1)) for r in rows])
    cap = int(ssc.get("max_target_voxels", 20000))
    o = np.argsort(-score, kind="stable")[:cap]
    cen, nrm = cen[o], nrm[o]
    pts, nn = [], []
    for ax in range(3):   # spread each voxel's points over its mid-plane perpendicular to the normal
        m = np.abs(nrm[:, ax]) > 0.5
        if not m.any():
            continue
        u, w = [a for a in range(3) if a != ax]
        d = np.zeros((len(ga), 3)); d[:, u], d[:, w] = ga, gb
        pts.append((cen[m][:, None, :] + d[None]).reshape(-1, 3))
        nn.append(np.repeat(nrm[m], len(ga), axis=0))
    shape = np.array(st.shape)

    head_ok = grid_space_ok(grid, cfg, floor_z) if ssc.get("target_eye_head_check", True) else None

    def eye_ok(eyes):
        eyes = np.atleast_2d(np.asarray(eyes, float))
        ijk, inside = grid.index(eyes)
        ok = ~inside
        ok[inside] = st[tuple(ijk[inside].T)] == FREE
        if head_ok is not None and ok.any():
            ok[ok] = head_ok(eyes[ok])
        return ok
    return {"points": np.vstack(pts), "normals": np.vstack(nn), "eye_ok": eye_ok, "n_voxels": int(len(cen)),
            "n_by_face": n_by, "grid_shape": shape.tolist()}


def planner_crane_head(cfg: dict):
    """Sensor-in-head transforms of the crane head (config crane.heads / crane.head_offsets, the same transforms the
    capture uses), so the planner credits the whole head footprint per pose. None when a crane carries one sensor or
    coverage_planner.credit_full_head is false."""
    if not cfg.get("coverage_planner", {}).get("credit_full_head", True):
        return None
    cr = [c for c in fleet(cfg)["carriers"] if c["kind"] == "crane"]
    if not cr or len(cr[0]["sensors"]) < 2:
        return None
    return [s_["T"] for s_ in cr[0]["sensors"]]


def planner_gain_time(cfg: dict, crane_dwell_s: float, ground_dwell_s: float, mode: str):
    """Unit-time model for the planner's gain-per-second pick (coverage_planner.gain_per_second): seconds one view costs its
    unit = dwell (stop_and_go only) + an assumed travel to the next view (travel_m x routed-detour factor / unit speed).
    shortcut: travel is a per-view constant, not the real routed leg; upgrade = the route-aware cost in the ordering step.
    rate_stop_cells_per_s: per unit kind, planner cells (0.25 m) per second below which that unit stops taking views
    (0 = off). Default OFF (enabled false returns None = old pick by cell count): turning it on changes the
    plan, so it is a config decision (coverage_planner.gain_per_second.enabled)."""
    g = cfg.get("coverage_planner", {}).get("gain_per_second", {})
    if not g.get("enabled", False):
        return None
    tm, det = g.get("travel_m", {}), float(g.get("detour_factor", 2.2))
    cs = float(cfg["crane"]["speed_mps"]["base"])
    gs = float(cfg["ground"]["speed_mps"]["base"])
    dw = (crane_dwell_s, ground_dwell_s) if mode == "stop_and_go" else (0.0, 0.0)
    return {"cost_s": {"crane": dw[0] + float(tm.get("crane", 1.0)) * det / cs,
                       "ground": dw[1] + float(tm.get("ground", 1.0)) * det / gs},
            "rate_stop": dict(g.get("rate_stop_cells_per_s", {})),
            "rate_stop_frac": dict(g.get("rate_stop_frac", {})),
            "down_weight": float(g.get("down_weight", 1.0)), "protect_down": bool(g.get("protect_down", False))}


def frontier_targets(frontier, cfg: dict, cell: float = 0.25):
    """Hypothesis surface for the planner from the second search (estimated data only). With the search grid in
    `frontier["grid"]`: every face (grid_frontier_targets). Without it: each top-frontier voxel (unknown, touching an
    occupied voxel, free above) becomes a (voxel/cell)^2 grid of target points at its centre height, normal +z.
    None when there is no frontier or second_search.frontier_targets is false."""
    ssc = cfg.get("second_search", {})
    if frontier is None or not ssc.get("frontier_targets", True):
        return None
    if frontier.get("grid") is not None and ssc.get("target_faces", True):
        return grid_frontier_targets(frontier["grid"], cfg, cell, float(frontier.get("floor_z", 0.0)))
    if not len(frontier.get("aims", ())):
        return None
    v = float(ssc.get("occupancy", {}).get("voxel", 0.5))
    aims = np.unique(np.round(np.asarray(frontier["aims"], float).reshape(-1, 3), 6), axis=0)
    k = max(1, int(round(v / cell)))
    off = (np.arange(k) + 0.5) / k * v - v / 2
    gx, gy = np.meshgrid(off, off)
    d = np.c_[gx.ravel(), gy.ravel(), np.zeros(gx.size)]
    pts = (aims[:, None, :] + d[None]).reshape(-1, 3)
    return {"points": pts, "normals": np.tile([0.0, 0.0, 1.0], (len(pts), 1)), "n_voxels": len(aims)}


def head_kwargs(cfg: dict, rule: dict | None = None) -> dict:
    """Planner args for the crane eye rule: config crane.head_clearance, overridden by `rule` (None values ignored)."""
    h = cfg["crane"].get("head_clearance", {})
    kw = {"crane_rule": h.get("rule", "head_clearance"), "head_radius_m": h.get("radius_m", 0.5),
          "head_up_m": h.get("up_m", 0.6), "head_down_m": h.get("down_m", 0.3),
          "head_raise_max_m": h.get("raise_max_m", 0.6)}
    kw.update({k: v for k, v in (rule or {}).items() if v is not None})
    return kw


SENSED_CELL_M = 0.25      # planner / router sensed-cell size (coverage_planner._cells)
TRUTH_SAMPLE_ERR_M = 0.05  # half the audit's 0.1 m surface sample spacing (safety_eval.TruthSafety.err_m)


def planner_skin_margin(cfg: dict) -> float:
    """Extra planner margin on top of a required clearance: a 0.25 m sensed cell centre sits up to half a cell inside
    the real skin, and the clearance audit subtracts its own sampling error. Never below cell*sqrt(3)/2 + that error (0.267 m; a cell's skin point can sit
    a half DIAGONAL from its centre. Run 5: ground eye 0.335 m, 0.293 after the audit error, was let through at 0.175);
    coverage_planner.ground_head_margin_m raises it. Same allowance for crane head, ground head, body and cable.
    Config and sensing resolution only, no truth."""
    return max(float(cfg.get("coverage_planner", {}).get("ground_head_margin_m", 0.0)),
               SENSED_CELL_M * math.sqrt(3) / 2 + TRUTH_SAMPLE_ERR_M)  # half DIAGONAL, not half edge


def planner_head(cfg: dict, rule: dict | None = None) -> dict:
    """Head args the coverage planner uses. The truth gate asks for `crane.min_clearance_m` between the head cylinder and
    the surface, so the planner keeps the cylinder INFLATED by that clearance free of sensed cells (same condition,
    judged on sensed data). Off with crane.head_clearance.inflate_by_min_clearance = false."""
    kw = head_kwargs(cfg, rule)
    if cfg["crane"].get("head_clearance", {}).get("inflate_by_min_clearance", True):
        m = cfg["crane"]["min_clearance_m"] + planner_skin_margin(cfg)    # the crane head gets the skin allowance too
        kw.update(head_radius_m=kw["head_radius_m"] + m, head_up_m=kw["head_up_m"] + m, head_down_m=kw["head_down_m"] + m)
    return kw


def planner_ground_head(cfg: dict) -> dict | None:
    """Ground head cylinder the coverage planner keeps free of sensed cells: ground.head_clearance inflated by its own
    min_clearance_m (the same condition the truth gate checks, judged on sensed data). None when the config turns the
    planner-side ground rule off (coverage_planner.ground_head_rule = false; diagnostic)."""
    if not cfg.get("coverage_planner", {}).get("ground_head_rule", False):
        return None
    g = ground_head_kwargs(cfg)
    m = cfg.get("ground", {}).get("head_clearance", {}).get("min_clearance_m", cfg["crane"]["min_clearance_m"])
    m += planner_skin_margin(cfg)  # sensed cells sit up to ~cell/2 inside the skin, and the audit subtracts its error
    return {"radius_m": g["head_radius_m"] + m, "up_m": g["head_up_m"] + m, "down_m": g["head_down_m"] + m}


def planner_ground_body(cfg: dict, floor_z: float) -> dict | None:
    """Ground chassis+wheels box and mast the coverage planner keeps free of sensed cells (coverage_planner.envelope,
    a copy of physical_clearance.DEFAULT_PARTS), inflated by the ground clearance + planner margin. None when
    coverage_planner.ground_body_rule is off. floor_z: sensed floor height (or the known map floor)."""
    cp = cfg.get("coverage_planner", {})
    if not cp.get("ground_body_rule", False):
        return None
    env = cp["envelope"]
    ch, wh = env["ground_chassis"], env["ground_wheels"]
    lo = np.minimum(ch["lo"], wh["lo"]).tolist()
    hi = np.maximum(ch["hi"], wh["hi"]).tolist()
    m = cfg.get("ground", {}).get("head_clearance", {}).get("min_clearance_m", cfg["crane"]["min_clearance_m"])
    m += planner_skin_margin(cfg)
    reach = float(np.hypot(max(abs(lo[0]), abs(hi[0])), max(abs(lo[1]), abs(hi[1]))))
    return {"lo": lo, "hi": hi, "mast_radius_m": float(env["ground_mast"]["radius_m"]), "clearance_m": m,
            "floor_z": float(floor_z), "wall_inset_m": reach}


def planner_crane_cable(cfg: dict) -> dict | None:
    """Crane cable column radius (envelope crane_cable + crane.min_clearance_m + planner margin), or None if off."""
    cp = cfg.get("coverage_planner", {})
    if not cp.get("crane_cable_rule", False):
        return None
    return {"radius_m": float(cp["envelope"]["crane_cable"]["radius_m"]) + cfg["crane"]["min_clearance_m"]
            + planner_skin_margin(cfg)}


class CraneReach:
    """Where the crane cable can hang, from the a-priori hangar MAP only (never the object): a 0.5 m xy grid of
    `map_cable_ok` at a low eye height (any crane eye is above it, so structure above it is above every eye), blocked
    cells dilated by one cell, then the 4-connected free region that holds `seed_xy` (the sensed object centre; the
    largest region when that cell is blocked). A crane eye or leg sample outside the region would pass its cable through
    hangar structure (e.g. the two beams at 21.5 m across Hangar_model.stl near x = -12 m) or cross it to get there."""

    def __init__(self, map_cable_ok, hangar, radius_m, seed_xy, z=2.0, cell=0.5):
        from scipy import ndimage
        lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
        self.lo, self.cell = lo[:2], float(cell)
        xs, ys = np.arange(lo[0] + cell / 2, hi[0], cell), np.arange(lo[1] + cell / 2, hi[1], cell)
        gx, gy = np.meshgrid(xs, ys, indexing="ij")
        self.shape = gx.shape
        free = np.asarray(map_cable_ok(np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, z)], radius_m), bool).reshape(gx.shape)
        free &= ~ndimage.binary_dilation(~free)
        lab, n = ndimage.label(free)
        i, j = self._ij(np.atleast_2d(seed_xy))
        k = int(lab[i[0], j[0]])
        if k == 0 and n:
            k = int(np.argmax(np.bincount(lab.ravel())[1:])) + 1
        self.mask = lab == k if k else np.zeros_like(free)
        self.n_regions, self.n_blocked = int(n), int((~free).sum())

    def _ij(self, xy):
        ij = np.floor((np.asarray(xy, float)[:, :2] - self.lo) / self.cell).astype(int)
        return np.clip(ij[:, 0], 0, self.shape[0] - 1), np.clip(ij[:, 1], 0, self.shape[1] - 1)

    def ok(self, pts):
        pts = np.atleast_2d(np.asarray(pts, float))
        i, j = self._ij(pts)
        return self.mask[i, j]

    def box(self):
        """xy bounding box (lo, hi) of the region (cell edges)."""
        ii, jj = np.nonzero(self.mask)
        if not len(ii):
            return None
        return (self.lo + np.array([ii.min(), jj.min()]) * self.cell, self.lo + np.array([ii.max() + 1, jj.max() + 1]) * self.cell)

    def stats(self):
        b = self.box()
        return {"n_regions": self.n_regions, "n_blocked_cells": self.n_blocked, "cell_m": self.cell,
                "box_xy": None if b is None else [np.round(b[0], 2).tolist(), np.round(b[1], 2).tolist()]}


def crane_reach(sim, cfg, seed_xy):
    """CraneReach on the simulator's hangar MAP, or None when routing.crane_map_reach is false or no map check exists."""
    if not cfg.get("routing", {}).get("crane_map_reach", True) or not hasattr(sim, "map_cable_clear"):
        return None
    cc = planner_crane_cable(cfg)
    r = float(cc["radius_m"]) if cc else float(head_kwargs(cfg)["head_radius_m"])
    return CraneReach(sim.map_cable_clear, sim.known_hangar, r, seed_xy)


def with_reach(map_cable_ok, reach):
    """map_cable_ok(eyes, r) that is also False outside the crane reach region."""
    if reach is None or map_cable_ok is None:
        return map_cable_ok
    return lambda eyes, r: np.asarray(map_cable_ok(eyes, r), bool) & reach.ok(eyes)


def staging_eye_ok(cfg, cells, floor_z, rule=None, map_cable_ok=None, map_ground_ok=None):
    """eye_ok(kind, eyes, aims) for staging legs: the planner's own sensed-cell rules (ground head + body + mast; crane
    head cylinder with no lift + cable column), plus the a-priori hangar MAP for a ground unit (map_ground_ok: chassis,
    wheels and mast reach). No object truth."""
    gh, gb, cc = planner_ground_head(cfg), planner_ground_body(cfg, floor_z), planner_crane_cable(cfg)
    hk = planner_head(cfg, rule)
    map_r = (gb["wall_inset_m"] + gb["clearance_m"]) if gb is not None else \
        (gh["radius_m"] if gh is not None else ground_head_kwargs(cfg)["head_radius_m"])

    def ok(kind, eyes, aims):
        eyes, aims = np.atleast_2d(eyes), np.atleast_2d(aims)
        if kind == "ground" and map_ground_ok is not None:   # hangar map: independent of what the TLS saw
            gm = np.asarray(map_ground_ok(eyes, map_r), bool)
            return gm & ok_sensed(kind, eyes, aims)
        return ok_sensed(kind, eyes, aims)

    def ok_sensed(kind, eyes, aims):
        if not len(cells):
            return np.ones(len(eyes), bool)
        if kind == "ground":
            good = np.ones(len(eyes), bool)
            if gh is not None:
                good &= coverage_planner.ground_head_check(eyes, cells, gh["radius_m"], gh["up_m"], gh["down_m"])[0]
            if gb is not None:
                good &= coverage_planner.ground_body_check(eyes, aims, cells, floor_z, gb) == 0
            return good
        good = coverage_planner.head_violations(eyes, cells, hk["head_radius_m"], hk["head_up_m"], hk["head_down_m"]) == 0
        if map_cable_ok is not None:   # hangar roof structure from the a-priori map (not the object)
            good &= map_cable_ok(eyes, cc["radius_m"] if cc is not None else hk["head_radius_m"])
        if cc is not None:
            t = cKDTree(cells[:, :2])
            for i, e in enumerate(eyes):
                ids = t.query_ball_point(e[:2], cc["radius_m"])
                good[i] &= not (ids and (cells[ids, 2] > e[2]).any())
        return good
    return ok


def unit_envelope(cfg, hangar, floor_z):
    env = unit_schedule.envelope(cfg)
    env.update(floor_z=float(floor_z), ceiling_z=float(np.asarray(hangar["bounds_max"], float)[2]))
    return env


def separate_units(path, polylines, found, hangar, cfg, rule=None, map_cable_ok=None, dwell_s=None, map_ground_ok=None):
    """Unit separation (unit_separation config): staging points outside the work zone, then waits so every pair of units
    keeps the envelope gap over time. Planner side (sensed cells, path, config). Returns (path, report)."""
    us = cfg.get("unit_separation", {})
    floor_z = floor_or_known(getattr(found, "floor_plane", None), hangar)["c"]
    env = unit_envelope(cfg, hangar, floor_z)
    speed = float(cfg["crane"]["speed_mps"]["base"])          # the audit's travel speed (collision_log, playback)
    rep = {"enabled": True, "envelope": env}
    if us.get("staging", True):
        cells = coverage_planner._cells(np.asarray(found.points, float), 0.25)
        lo_b, hi_b = np.asarray(found.bbox_min, float), np.asarray(found.bbox_max, float)
        centre = (lo_b + hi_b) / 2
        radius = float(np.hypot(*(hi_b[:2] - lo_b[:2])) / 2) + float(us.get("staging_extra_m", 3.0))
        eye_ok = staging_eye_ok(cfg, cells, floor_z, rule, map_cable_ok, map_ground_ok)
        path, rep["staging"] = unit_schedule.add_staging(path, centre[:2], radius, eye_ok, hangar, env)
        rep["staging_radius_m"] = radius
    else:
        cells = coverage_planner._cells(np.asarray(found.points, float), 0.25)
        lo_b, hi_b = np.asarray(found.bbox_min, float), np.asarray(found.bbox_max, float)
        centre = (lo_b + hi_b) / 2
        radius = float(np.hypot(*(hi_b[:2] - lo_b[:2])) / 2) + float(us.get("staging_extra_m", 3.0))
        eye_ok = staging_eye_ok(cfg, cells, floor_z, rule, map_cable_ok, map_ground_ok)
    ids = [c_["id"] for c_ in fleet(cfg)["carriers"]]
    top = float(hi_b[2])
    park_z = {"crane": min(top + 1.5 + cfg["crane"].get("head_clearance", {}).get("down_m", 0.3),
                           float(np.asarray(hangar["bounds_max"], float)[2]) - 2.0),
              "ground": float(min(cfg["ground"]["pose_heights_m"]))}
    dt = float(us.get("dt_s", 0.25))
    staged, grounded = list(path), []
    # A unit the scheduler cannot separate is never flown into a conflict: it is grounded (its views dropped, parked
    # like an idle unit) and the rest is scheduled again. Coverage is lost, never safety.
    max_rounds = int(us.get("max_ground_rounds", len(ids)))   # each round grounds >= 1 unit, so the loop always closes
    for _round in range(max_rounds + 1):
        pth = [q for q in staged if unit_schedule.unit_of(q.sensor_id) not in grounded]
        polys = {k: v for k, v in (polylines or {}).items() if unit_schedule.unit_of(k) not in grounded} if polylines else polylines
        idle = []
        if us.get("park_idle_units", True) or grounded:   # every fleet unit exists in the mission: one with no view is parked
            pth, rep["parked"] = unit_schedule.add_idle_units(pth, ids, centre[:2], radius, eye_ok, hangar, env, park_z,
                                                              coverage_planner.look_at, polylines=polys)
            idle = [u for u, v in rep["parked"].items() if v is not None]
        pth, rep["schedule"] = unit_schedule.schedule_units(pth, polys, speed, env, dt=dt, dwell_s=dwell_s)
        unres = [unit_schedule.unit_of(u) for u in rep["schedule"]["unresolved"]]
        if not unres or _round == max_rounds:
            break
        grounded += [u for u in unres if u not in grounded]
    if idle:
        pth = unit_schedule.stretch_idle(pth, set(idle), max(q.t for q in pth))
    rep["grounded_units"] = grounded
    rep["n_views_grounded"] = int(sum(q.capturing and unit_schedule.unit_of(q.sensor_id) in grounded for q in staged))
    rep["check"] = unit_schedule.separation_report(pth, polys, speed, env, dt=dt, expected_units=ids, dwell_s=dwell_s,
                                                    parked=rep.get("parked"), schedule=rep["schedule"])
    rep["verdict"] = separation_verdict(rep, ids, pth)
    rep["polylines"] = polys
    return pth, rep


def separation_verdict(rep, fleet_ids, path) -> dict:
    """C2: is the planned mission provably separated? ok only if the all-pairs separation report is ok, no conflict is
    left unresolved by the scheduler, and every fleet unit has a valid timed track (unit_schedule's untracked_units /
    unresolved_conflicts fields are honoured when present). A mission that is not ok is never executed."""
    sched, chk = rep.get("schedule") or {}, rep.get("check") or {}
    sched = {**sched, "untracked_units": list(sched.get("untracked_units", []) or []) + list(chk.get("untracked_units", []) or []),
             "unresolved_conflicts": list(sched.get("unresolved_conflicts", []) or []) + list(chk.get("unresolved_conflicts", []) or [])}
    have = {unit_schedule.unit_of(q.sensor_id) for q in path}
    untracked = sorted(set(fleet_ids) - have) + [u for u in sched.get("untracked_units", []) or [] if u not in have]
    untracked += [u for u, v in (rep.get("parked") or {}).items() if v is None and u not in untracked]
    unresolved = list(sched.get("unresolved", []) or [])
    conflicts = list(sched.get("unresolved_conflicts", []) or [])
    reasons = []
    if not chk.get("ok", False):
        reasons.append("separation_report_not_ok")
    if unresolved or conflicts:
        reasons.append("unresolved_conflicts")
    if untracked:
        reasons.append("units_without_valid_track")
    return {"ok": not reasons, "reasons": reasons, "untracked_units": sorted(set(untracked)),
            "unresolved_units": unresolved, "unresolved_conflicts": conflicts[:20],
            "worst": chk.get("worst")}


def plan(sim_hangar: dict, found, spec, mode: str, cfg: dict, log: list, snap: bool = True,
         planner: str = "coverage", stations=None, balance: bool = True, rule: dict | None = None, frontier=None,
         routing: bool | None = None, map_cable_ok=None, reach=None, map_ground_ok=None, probe_sense=None):
    p = SmallPlanner(sim_hangar)
    overlap = cfg["crane"]["overlap"]["base"]
    p.fov_half_deg = math.degrees(math.atan(math.tan(math.radians(spec.fov_deg[0] / 2)) * (1 - overlap)))
    p.travel_speed = cfg["crane"]["speed_mps"]["base"]
    fl = fleet(cfg)
    scen = carrier_scenarios(cfg, (cfg.get("_run") or {}).get("pose_scenario"))
    p.dwell_s = cfg["crane"]["settle_s"]["rigid"]["base"] + spec.settle_s + \
        (tracker_stop_overhead_s(cfg, scen) if mode == "stop_and_go" else 0.0)      # crane views only
    p.ground_dwell_s = cfg["ground"]["settle_s"]["base"] + spec.settle_s            # ground views only
    p.ground_sensor_z = cfg["layout"]["ground_min_pose_height_m"]
    cov = None
    cpc = cfg.get("coverage_planner", {})
    space_ok = (grid_space_ok(frontier["grid"], cfg, float(frontier.get("floor_z", 0.0)),
                              found.points if cpc.get("hit_voxels_occupied", True) else None,
                              frontier.get("flown_eyes") if cpc.get("flown_voxels_free", True) else None)
                if (frontier or {}).get("grid") is not None and cpc.get("unseen_space_rule", True) else None)
    if planner == "coverage":  # sensed search points + TLS stations only; no object geometry
        cov = coverage_planner.plan_coverage_views(
            found.points, sim_hangar, fov_deg=spec.fov_deg, range_m=spec.range_m, overlap=overlap,
            standoff=STANDOFF_M, incidence_max_deg=cfg["sensor_modes"][spec.name]["incidence"]["max_deg"],
            viewpoints=stations, ground_z=(p.ground_sensor_z, max(cfg["ground"]["pose_heights_m"])),
            pose_heights=tuple(cfg["ground"]["pose_heights_m"]), n_crane=fl["n_crane"],
            n_ground=fl["n_ground"], ring_azimuths=int(cfg["ground"].get("ring_azimuths", coverage_planner.RING_AZIMUTHS)), min_clearance=cfg["crane"]["min_clearance_m"],
            wall_margin=p.wall_margin, frontier=frontier, standoffs=tuple(cpc.get("standoffs_m", (STANDOFF_M,))),
            ground_head=planner_ground_head(cfg), overhang_probe_m=float(cpc.get("overhang_probe_m", 2.5)),
            overhang_band_m=float(cpc.get("overhang_band_m", 0.3)),
            occlusion_aware_normals=bool(cpc.get("occlusion_aware_normals", False)),
            point_station=getattr(found, "station_ids", None), station_pos=getattr(found, "station_pos", None),
            ground_body=planner_ground_body(cfg, floor_or_known(getattr(found, "floor_plane", None), sim_hangar)["c"]),
            crane_cable=planner_crane_cable(cfg), alt_angles_deg=tuple(cpc.get("alt_angles_deg", ())),
            targets=frontier_targets(frontier, cfg), crane_head=planner_crane_head(cfg),
            gain_time=planner_gain_time(cfg, p.dwell_s, p.ground_dwell_s, mode),
            space_ok=space_ok,
            **planner_head(cfg, rule))
        views = cov.views
    else:
        views = p.plan_views(found, standoffs=(STANDOFF_M,))
    n_raw = len(views)
    n_out_reach = 0
    if reach is not None:
        keep = [v.unit != "crane" or bool(reach.ok(v.pose[:3, 3][None])[0]) for v in views]
        n_out_reach = len(views) - int(sum(keep))
        views = [v for v, k in zip(views, keep) if k]
    n_crane_off = 0
    if not cfg.get("coverage_planner", {}).get("crane_fine_views", True):   # fallback: ground-only fine scan
        n_crane_off = sum(v.unit == "crane" for v in views)
        views = [v for v in views if v.unit != "crane"]
    if planner == "grid" and snap:
        views = snap_views(views, found.points, STANDOFF_M, p.ground_sensor_z,
                           sim_hangar["bounds_max"][2] - p.wall_margin)
    before = None
    if planner == "coverage" and balance and views:  # balance by estimated unit time, not view count
        before = _unit_times(p.plan_path(views, mode=mode))
        views = _balance(p, views, mode, cfg)
    rt = cfg.get("routing", {})
    use_routing = rt.get("enabled", False) if routing is None else routing
    polylines, route_stats = None, None
    if use_routing and planner == "coverage" and views:
        views_in = views
        t_r1 = time.perf_counter()
        views, path, polylines, route_stats = route_and_gate(p, views, found, sim_hangar, mode, cfg, head_kwargs(cfg, rule),
                                                                 space_ok=space_ok if rt.get("unseen_space_legs", False) else None,
                                                                 reach=reach, map_ground_ok=map_ground_ok,
                                                                 flown_eyes=(frontier or {}).get("flown_eyes"))
        if (probe_sense is not None and rt.get("probe_unseen_lift", True) and space_ok is not None
                and rt.get("unseen_space_legs", False) and (frontier or {}).get("grid") is not None):
            # sense-before-move probing of the unseen space above rejected crane views, then ONE re-route (sensed data only)
            g_snap = frontier["grid"].snapshot()
            t_pr = time.perf_counter()
            pr = probe_unseen_lift(cfg, found, sim_hangar, frontier, route_stats.get("crane_rejects"), probe_sense,
                                   map_cable_ok, reach)
            if pr is None:
                frontier["grid"].restore(g_snap)
            if pr is not None:
                fe = np.vstack([np.asarray(frontier["flown_eyes"], float).reshape(-1, 3), pr["eyes"]])
                sok2 = grid_space_ok(frontier["grid"], cfg, float(frontier.get("floor_z", 0.0)),
                                     found.points if cpc.get("hit_voxels_occupied", True) else None,
                                     fe if cpc.get("flown_voxels_free", True) else None)
                t_r2 = time.perf_counter()
                r2 = route_and_gate(p, views_in, found, sim_hangar, mode, cfg, head_kwargs(cfg, rule), space_ok=sok2,
                                    reach=reach, map_ground_ok=map_ground_ok, flown_eyes=fe)
                wall_s = {"route1": round(t_pr - t_r1, 1), "probe": round(t_r2 - t_pr, 1),
                          "route2": round(time.perf_counter() - t_r2, 1)}
                traj = (pr.pop("traj"), pr.pop("traj_t"))
                pr = {k: v for k, v in pr.items() if k != "eyes"}
                pr.update(wall_s=wall_s, views_before=len(views), views_after=len(r2[0]),
                          crane_before=sum(v.unit == "crane" for v in views), crane_after=sum(v.unit == "crane" for v in r2[0]))
                pr["accepted"] = bool(len(r2[0]) >= len(views))
                if pr["accepted"]:
                    views, path, polylines, route_stats = r2
                    space_ok = sok2
                    frontier["flown_eyes"], frontier["probe_eyes"] = fe, fe[len(fe) - pr["n_probe_eyes"]:]
                    frontier["probe_time_s"], frontier["probe_traj"] = pr["time_s"], traj
                else:
                    # M2: the re-route was rejected, so no probe is flown: its time and trajectory are not counted and its
                    # sensing is undone (grid restored), so nothing later reads space that was never sensed in flight.
                    frontier["grid"].restore(g_snap)
                route_stats["probe"] = pr
                log.append({"event": "probe_unseen_lift", **pr})
    else:
        path = p.plan_path(views, mode=mode)
    if mode == "stop_and_go":
        # H3: the planner emits arrival + departure per stop. Both are kept, so every motion model (scheduler, audit,
        # playback) has the unit travel BEFORE the dwell and sit at the view during it; the capture is at departure,
        # the arrival point is transit only (capturing=False).
        last = {(q.sensor_id, id(q.pose)): i for i, q in enumerate(path)}  # path is time-sorted across sensors
        path = [q if last[(q.sensor_id, id(q.pose))] == i else dataclasses.replace(q, capturing=False)
                for i, q in enumerate(path)]
    if mode == "continuous":
        cells_ = coverage_planner._cells(np.asarray(found.points, float), 0.25)
        fz_ = floor_or_known(getattr(found, "floor_plane", None), sim_hangar)["c"]
        sok_ = staging_eye_ok(cfg, cells_, fz_, rule, map_cable_ok, map_ground_ok)

        def pad_ok(kind, eyes, aims):   # the planner's own sensed rules + unseen space (no truth)
            g = np.asarray(sok_(kind, eyes, aims), bool)
            if space_ok is not None:
                g &= np.asarray(space_ok(eyes), bool)
            if kind == "crane" and reach is not None:
                g &= reach.ok(eyes)
            return g
        path = _pad_routes(path, cfg.get("continuous", {}).get("pad_m", 0.25), p.travel_speed, pad_ok)
    sep_rep, dwell = None, None
    if cfg.get("unit_separation", {}).get("enabled", False) and path:
        # stop_and_go: each stop has an arrival (transit) and a departure (capture) point, so the dwell is already AT the
        # stop; dwell_s is passed too (worker A's model) and is a no-op there, but guards any stop without an arrival
        dwell = {"crane": p.dwell_s, "ground": p.ground_dwell_s} if mode == "stop_and_go" else None
        path, sep_rep = separate_units(path, polylines, found, sim_hangar, cfg, rule, map_cable_ok, dwell_s=dwell,
                                       map_ground_ok=map_ground_ok)
        polylines = sep_rep.pop("polylines")
        sep_rep["n_views_lost_grounding"] = 0
        if sep_rep["grounded_units"]:   # views of grounded units are not flown (no reassignment: reported, run partial)
            kept = {id(q.pose) for q in path if q.capturing}
            n_before = len(views)
            views = [v for v in views if id(v.pose) in kept]
            sep_rep["n_views_lost_grounding"] = n_before - len(views)
    vids = {id(v.pose) for v in views}
    path = _Path(path)
    path.polylines = polylines
    path.separation = {"parked": (sep_rep or {}).get("parked"), "schedule": (sep_rep or {}).get("schedule"),
                       "dwell_s": dwell}    # for the run-end (score-side) separation_report: same inputs as the plan check
    path.view_idx = [i for i, q in enumerate(path) if id(q.pose) in vids and q.capturing]  # planned views (capture points)
    total = max((q.t for q in path), default=0.0)  # all units start at t=0; includes the first dwell
    after = None
    if cov is not None:  # planner coverage of what is actually flown: views dropped by routing/gates no longer count
        after = {"covered_frac": coverage_planner.covered_frac_of(cov, views), "n_views": len(views),
                 "n_views_dropped": len(cov.views) - len(views),
                 "n_targets_covered": coverage_planner.targets_covered_of(cov, views),   # H4: frontier stats after gates
                 "n_targets": cov.stats.get("n_targets", 0)}
    log.append({"event": "plan", "planner": planner, "coverage": cov.stats if cov else None,
                "coverage_after_gate": after,
                "views_raw": n_raw, "views": len(views), "snapped": snap and planner == "grid", "path_points": len(path), "full_path_time_s": total,
                "mode": mode, "fov_half_deg": p.fov_half_deg, "dwell_s": p.dwell_s,
                "ground_dwell_s": p.ground_dwell_s, "n_crane_views": sum(v.unit == "crane" for v in views),
                "n_ground_views": sum(v.unit == "ground" for v in views), "balanced": before is not None,
                "unit_time_s_before": before, "unit_time_s": _unit_times(path),
                "frontier_in": 0 if frontier is None else int(len(frontier["eyes"])), "routing": route_stats,
                "unit_separation": sep_rep, "plan_digest": plan_digest(path),
                "crane_reach": None if reach is None else {**reach.stats(), "n_crane_views_outside": n_out_reach},
                "n_crane_views_off": n_crane_off,
                "units": unit_route_stats(path, polylines, cfg)})
    return path, total


class UnsafeRouteError(RuntimeError):
    """A mission that must not fly: the frozen plan fails the unit-separation verdict (unresolved pair, a fleet unit
    with no valid track, parking impossible). Raised before execution; run_small maps it to exit 10."""


class Router:
    """Safe waypoints from SENSED cells and the known hangar bounds only (no mesh, no pose truth).
    The head is the vertical cylinder of the crane eye (radius/up/down + `margin`); a sensed cell inside it blocks.
    shortcut: unsensed geometry is invisible (tops, thin parts): `unknown_top_m` lifts crane transits that far above the
    highest sensed cell; truth_evaluate checks the frozen result afterwards (it never changes it). The hangar is its
    bounds box only."""

    def __init__(self, cells, hangar, head, *, margin=0.25, wall_margin=0.15, unknown_top_m=1.0, ground_z=(0.4, 2.0),
                 grid_m=0.25, retreat=(0.5, 1.0, 1.5, 2.0, 3.0), ground_head=None, cable_radius_m=None, ground_body=None,
                 space_ok=None, reach=None, space_exempt_above_top_m=None):
        # default off: unseen-space rule skipped for leg samples whose head is this far above the sensed top
        self.space_exempt_above_top_m = space_exempt_above_top_m
        self.reach = reach         # crane legs: every sample inside the crane reach region (hangar map)
        self.space_ok = space_ok   # crane legs: the same unseen-space rule an eye must pass (grid_space_ok), every 0.25 m
        r, up, down = head
        self.R, self.up, self.down, self.margin = r + margin, up + margin, down + margin, margin
        gr, gup, gdown = ground_head or head                # ground sensor head: its own numbers, not the crane's
        self.gR, self.gup, self.gdown = gr + margin, gup + margin, gdown + margin
        # ground body (chassis + wheels yawed any way, mast at the centre): every ground leg sweeps a floor-to-head-top
        # cylinder whose radius covers the chassis circumradius + body clearance (a superset of the real box).
        self.body_R = None
        if ground_body is not None:
            lo_b, hi_b = np.asarray(ground_body["lo"], float), np.asarray(ground_body["hi"], float)
            circ = float(np.hypot(max(abs(lo_b[0]), abs(hi_b[0])), max(abs(lo_b[1]), abs(hi_b[1]))))
            self.body_R = max(circ, float(ground_body.get("mast_radius_m", 0.0))) + float(ground_body.get("clearance_m", 0.0))
            self.gR = max(self.gR, self.body_R)
        # crane cable column from the head up to the roof: no sensed cell above the eye within this xy radius
        self.cable_R = None if cable_radius_m is None else float(cable_radius_m)
        c = np.asarray(cells, float).reshape(-1, 3)
        self.cells = c[np.isfinite(c).all(1)]
        self.tree = cKDTree(self.cells[:, :2]) if len(self.cells) else None
        self.lo = np.asarray(hangar["bounds_min"], float) + wall_margin
        self.hi = np.asarray(hangar["bounds_max"], float) - wall_margin
        self.zmax = float(self.cells[:, 2].max()) if len(self.cells) else float(self.lo[2])
        self.hs = min(float(self.hi[2]), self.zmax + self.up + unknown_top_m)
        self.g_lo, self.g_hi = ground_z
        self.grid, self.retreat = grid_m, tuple(retreat)
        self._gblock = None
        self.gmap = None   # ground legs: f(xy (N,2)) -> True where the hangar MAP blocks the body (ground_map_mask)
        self.flown_tree, self.flown_tol_eff = None, 0.0   # routing.legs_follow_sweep (set_flown_track); default off

    def blocked(self, P, down=None, up=None, R=None, cable=False):
        P = np.atleast_2d(P)
        out = np.zeros(len(P), bool)
        if self.tree is None:
            return out
        down = self.down if down is None else down
        up = self.up if up is None else up
        for i, ids in enumerate(self.tree.query_ball_point(P[:, :2], self.R if R is None else R)):
            if ids:
                z = self.cells[ids, 2]
                out[i] = bool(((z > P[i, 2] - down) & (z < P[i, 2] + up)).any())
        if cable and self.cable_R is not None:          # swept cable column: anything sensed above the eye blocks
            for i, ids in enumerate(self.tree.query_ball_point(P[:, :2], self.cable_R)):
                if ids and not out[i]:
                    out[i] = bool((self.cells[ids, 2] > P[i, 2]).any())
        return out

    def seg_clear(self, a, b, down=None, up=None, step=0.15, R=None, cable=None):
        """cable: check the swept cable column too (default: for crane legs, i.e. when no ground R/down is given)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = max(int(math.ceil(float(np.linalg.norm(b - a)) / step)), 1)
        P = a + np.linspace(0.0, 1.0, n + 1)[:, None] * (b - a)
        if (P < self.lo - 1e-9).any() or (P > self.hi + 1e-9).any():
            return False
        if self.gmap is not None and R is not None and self.gmap(P[:, :2]).any():   # ground leg: hangar map term
            return False
        cable = (R is None and down is None) if cable is None else cable
        if self.reach is not None and R is None and down is None and not self.reach.ok(P).all():
            return False
        if self.space_ok is not None and R is None and down is None:   # crane leg: no head cylinder in unseen space
            if len(self._space_bad(P, step)):
                return False
        return not self.blocked(P, down, up, R, cable).any()

    def _space_bad(self, P, step=0.15):
        """Indices (into P) of the 0.25 m leg samples whose head volume holds unseen/occupied voxels. With
        routing.legs_follow_sweep a sample within `flown_tol_m` of a KEPT sweep pose or of the straight move between two
        consecutive kept poses is exempt from this unseen-space rule only: the sweep pre-filter (sweep_prefilter) already
        checked those poses and moves with this Router's own head, margin, cable column, reach and wall margin on the
        same sensed cells. Every other check (bounds, reach, sensed cells, cable) still applies to the whole leg."""
        idx = np.unique(np.r_[0:len(P):max(1, int(round(0.25 / step))), len(P) - 1])
        if self.space_exempt_above_top_m is not None:   # head cylinder wholly above the highest sensed cell + margin
            idx = idx[P[idx, 2] - self.down > self.zmax + self.space_exempt_above_top_m]
        bad = idx[~np.asarray(self.space_ok(P[idx]), bool)]
        if len(bad) and self.flown_tree is not None:
            bad = bad[self.flown_tree.query(P[bad])[0] > self.flown_tol_eff]
        return bad

    def set_flown_track(self, eyes, tol_m=0.1, dens_m=0.05):
        """Exempt unseen-space samples near the checked sweep track. The track is sampled every `dens_m`, so a sample
        within tol_m - dens_m/2 of a track point is within tol_m of the real segment (conservative)."""
        eyes = np.asarray(eyes, float).reshape(-1, 3)
        if not len(eyes):
            return
        pts = [eyes[:1]]
        for a, b in zip(eyes, eyes[1:]):
            n = max(int(math.ceil(float(np.linalg.norm(b - a)) / dens_m)), 1)
            pts.append(a + (b - a) * np.linspace(0, 1, n + 1)[1:, None])
        self.flown_tree = cKDTree(np.vstack(pts))
        self.flown_tol_eff = float(tol_m) - dens_m / 2

    def first_fail(self, a, b, step=0.15):
        """Diagnostic (no effect on routing): the first sample of the straight crane move a->b that seg_clear refuses, with
        the rule and, for the unseen-space rule, the voxel state of its head volume. None when the move is clear."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = max(int(math.ceil(float(np.linalg.norm(b - a)) / step)), 1)
        P = a + np.linspace(0.0, 1.0, n + 1)[:, None] * (b - a)
        cand = []
        oob = np.flatnonzero(((P < self.lo - 1e-9) | (P > self.hi + 1e-9)).any(1))
        if len(oob):
            cand.append((int(oob[0]), "out_of_bounds"))
        if self.reach is not None:
            r = np.flatnonzero(~np.asarray(self.reach.ok(P), bool))
            if len(r):
                cand.append((int(r[0]), "out_of_reach"))
        if self.space_ok is not None:
            s = self._space_bad(P, step)
            if len(s):
                cand.append((int(s[0]), "unseen_space"))
        o = np.flatnonzero(self.blocked(P, cable=False))
        if len(o):
            cand.append((int(o[0]), "sensed_cell_in_head"))
        c = np.flatnonzero(self.blocked(P, cable=True))
        if len(c):
            cand.append((int(c[0]), "sensed_cell_in_cable_or_head"))
        if not cand:
            return None
        i, why = min(cand, key=lambda c_: (c_[0], 0 if c_[1] != "sensed_cell_in_cable_or_head" else 1))   # a head hit wins a tie
        out = {"rule": why, "sample": [round(float(x), 3) for x in P[i]], "frac_along": round(i / max(n, 1), 3)}
        if why == "unseen_space" and getattr(self.space_ok, "why", None):
            w = self.space_ok.why(P[i])
            out.update(w, voxel_state="OCCUPIED" if w["n_occupied"] else "UNKNOWN")
        elif why.startswith("sensed_cell"):
            out["voxel_state"] = "OCCUPIED"
        return out

    def diagnose_crane_leg(self, A, B, za, zb):
        """Why crane_leg(A, B) returned None: the straight move's first failing sample, then each detour part (exit of A,
        exit of B, transit plane) with its own first failing sample. Diagnostic only."""
        A, B = np.asarray(A, float), np.asarray(B, float)
        d = {"straight": self.first_fail(A, B)}
        hs = max(self.hs, A[2], B[2])
        d["lift_z"] = round(float(hs), 3)
        if hs > self.hi[2]:
            d["detour"] = "lift_above_ceiling"
            return d
        ex = {}
        for k, (P, ax) in (("exit_A", (A, za)), ("exit_B", (B, zb))):
            ex[k] = self._exit(P, ax, hs)
            if ex[k] is None:
                d[k] = self.first_fail(P, np.array([P[0], P[1], hs]))
                d["detour"] = k + "_blocked"
        if "detour" not in d:
            d["detour"] = "transit_blocked"
            d["transit"] = self.first_fail(ex["exit_A"][1], ex["exit_B"][1])
        return d

    # ---- crane
    def _exit(self, P, axis, hs):
        """(exit point at P's height, same xy at lift height): straight up, else retreat from the surface, else any azimuth.
        Cached per (position, axis, lift height): a Router never changes, and a stuck view is asked again for every later
        leg, hop and drop (the answer is the same, up to ~90 seg_clear calls each)."""
        key = (np.asarray(P, float).tobytes(), np.asarray(axis, float).tobytes(), float(hs))
        c = self.__dict__.setdefault("_exit_cache", {})
        if key not in c:
            c[key] = self._exit_uncached(P, axis, hs)
        return c[key]

    def _exit_uncached(self, P, axis, hs):
        up_pt = np.array([P[0], P[1], hs])
        if self.seg_clear(P, up_pt):
            return P, up_pt
        away = -np.asarray(axis, float)[:2]
        dirs = []
        if np.linalg.norm(away) > 0.2:
            dirs.append(away / np.linalg.norm(away))
        dirs += [np.array([math.cos(a), math.sin(a)]) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
        for d in self.retreat:
            for u in dirs:
                Q = np.array([P[0] + u[0] * d, P[1] + u[1] * d, P[2]])
                top = np.array([Q[0], Q[1], hs])
                if self.seg_clear(P, Q) and self.seg_clear(Q, top):
                    return Q, top
        return None

    def crane_leg(self, A, B, za, zb):
        if self.seg_clear(A, B):
            return [A, B]
        hs = max(self.hs, A[2], B[2])
        if hs > self.hi[2]:
            return None
        ea, eb = self._exit(A, za, hs), self._exit(B, zb, hs)
        if ea is None or eb is None or not self.seg_clear(ea[1], eb[1]):
            return None
        pts = [A]
        for q in (ea[0], ea[1], eb[1], eb[0], B):
            if np.linalg.norm(q - pts[-1]) > 1e-9:
                pts.append(q)
        return pts

    # ---- ground
    def _ground_grid(self):
        if self._gblock is None:
            zt = self.g_lo
            keep = self.cells[:, 2] < zt + self.gup
            lo = np.minimum(self.cells[:, :2].min(0), self.lo[:2]) if len(self.cells) else self.lo[:2]
            self._gblock = (cKDTree(self.cells[keep][:, :2]) if keep.any() else None, self.lo[:2], self.hi[:2])
        return self._gblock

    def ground_leg(self, A, B):
        zt = self.g_lo
        down_g = zt + self.margin                       # body from the floor up to the head (sensor height is configurable)
        A0, B0 = np.array([A[0], A[1], zt]), np.array([B[0], B[1], zt])
        kw = dict(down=down_g, up=self.gup, R=self.gR)
        v = [self.seg_clear(A, A0, **kw), self.seg_clear(B0, B, **kw)]
        if not all(v):
            return None
        if self.seg_clear(A0, B0, **kw):
            mid = [A0, B0]
        else:
            mid = self._astar(A0, B0, down_g)
            if mid is None:
                return None
        pts = [A]
        for q in mid + [B]:
            if np.linalg.norm(q - pts[-1]) > 1e-9:
                pts.append(q)
        return pts

    def _astar(self, A0, B0, down_g):
        tree, lo, hi = self._ground_grid()
        g = self.grid
        pad = 0.0
        ext_lo = np.minimum(np.minimum(A0[:2], B0[:2]), self.cells[:, :2].min(0) if len(self.cells) else A0[:2]) - 3.0
        ext_hi = np.maximum(np.maximum(A0[:2], B0[:2]), self.cells[:, :2].max(0) if len(self.cells) else A0[:2]) + 3.0
        ext_lo, ext_hi = np.maximum(ext_lo, lo), np.minimum(ext_hi, hi)
        nx, ny = (np.ceil((ext_hi - ext_lo) / g).astype(int) + 1)
        gx, gy = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
        xy = ext_lo + np.c_[gx.ravel(), gy.ravel()] * g
        blocked = np.zeros(len(xy), bool)
        if tree is not None:
            blocked = tree.query(xy)[0] <= self.gR
        if self.gmap is not None:
            blocked = blocked | self.gmap(xy)
        blocked = blocked.reshape(nx, ny)

        def node(p):
            return tuple(np.clip(np.round((np.asarray(p[:2]) - ext_lo) / g).astype(int), 0, [nx - 1, ny - 1]))
        s, t = node(A0), node(B0)
        blocked[s] = blocked[t] = False                  # endpoints are views; the view check already cleared them
        dist, prev, pq = {s: 0.0}, {}, [(0.0, 0.0, s)]
        steps = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if (i, j) != (0, 0)]
        while pq:
            _, d, u = heapq.heappop(pq)
            if u == t:
                break
            if d > dist.get(u, 1e18):
                continue
            for di, dj in steps:
                w = (u[0] + di, u[1] + dj)
                if not (0 <= w[0] < nx and 0 <= w[1] < ny) or blocked[w]:
                    continue
                if di and dj and (blocked[u[0] + di, u[1]] or blocked[u[0], u[1] + dj]):
                    continue                              # no corner cutting
                nd = d + math.hypot(di, dj)
                if nd < dist.get(w, 1e18):
                    dist[w], prev[w] = nd, u
                    heapq.heappush(pq, (nd + math.hypot(t[0] - w[0], t[1] - w[1]), nd, w))
        if t not in dist:
            return None
        cells_ = [t]
        while cells_[-1] != s:
            cells_.append(prev[cells_[-1]])
        way = [np.array([*(ext_lo + np.array(c) * g), A0[2]]) for c in cells_[::-1]]
        way[0], way[-1] = A0, B0
        out, i = [way[0]], 0                              # greedy line-of-sight shortcut, each shortcut re-checked
        while i < len(way) - 1:
            j = len(way) - 1
            while j > i + 1 and not self.seg_clear(way[i], way[j], down=down_g, up=self.gup, R=self.gR):
                j -= 1
            out.append(way[j])
            i = j
        return out

    def leg(self, v_from, v_to):
        A, B = v_from.pose[:3, 3], v_to.pose[:3, 3]
        if v_to.unit == "crane":
            return self.crane_leg(A, B, v_from.pose[:3, 2], v_to.pose[:3, 2])
        return self.ground_leg(A, B)


def _poly_len(pts):
    return float(sum(np.linalg.norm(b - a) for a, b in zip(pts, pts[1:])))


def _r3(x):
    return [round(float(c), 3) for c in x]


def _cannot_exit(routers, cur):
    """True when the unit at view `cur` cannot lift or retreat out of its position under ANY router (the exit part of a
    crane leg, Router._exit): every leg that has to leave `cur` by a detour then fails, whatever its destination."""
    P, z = cur.pose[:3, 3], cur.pose[:3, 2]
    return all(hasattr(r, "_exit") and r._exit(P, z, max(r.hs, float(P[2]))) is None for r in routers)


def _routed_path(p, views, mode, routers, route_aware=True):
    """plan_path with waypoints: stop-and-go dwells at views; continuous samples the polyline at capture_rate_hz.
    Route-aware ordering (route_aware, routing.route_aware_ordering): when a CRANE leg fails and the unit cannot exit its
    current view `cur`, the next view is not blamed. (a) HOP: the unit retraces to an earlier flown view it can leave
    from, then routes on (both parts are ordinary Router legs, so every check is the same); else (b) DROP: `cur` is
    un-flown (its capture, time, polyline and counters are removed) and the unit goes on from the view before it.
    (a) keeps both views and is preferred. Returns (path, polylines per unit, rejected views, stats)."""
    by = {}
    for v in views:
        by.setdefault(v.sensor_id, []).append(v)
    routers = list(routers) if isinstance(routers, (list, tuple)) else [routers]
    out, polylines, rejected = [], {}, []
    reasons, n_escalated = {"unroutable": 0}, 0
    crane_log = []
    n_direct = n_detour = 0
    straight = routed = 0.0
    n_retried = 0
    ordering = {"n_hop": 0, "n_drop": 0, "n_stuck_checks": 0, "events": []}
    tm = {"leg_ok_s": 0.0, "leg_fail_s": 0.0, "stuck_hop_s": 0.0, "diag_s": 0.0, "n_leg_ok": 0, "n_leg_fail": 0}
    pc_ = time.perf_counter
    stuck_c, leg_c = {}, {}       # per-pass caches (exact: a Router's answer for the same pair of views never changes)

    def leg_cached(ri, a, b):
        k = (ri, id(a.pose), id(b.pose))
        if k not in leg_c:
            leg_c[k] = routers[ri].leg(a, b)
        return leg_c[k]
    for sid, vs in by.items():
        t, cur, poly = 0.0, None, []
        hist = []                     # flown views of this unit: view + the state before it was added (for the drop undo)
        vs = list(vs)
        retry = set()                 # route-aware ordering: a view unroutable from here gets one more try at the end
        k_i = 0
        while k_i < len(vs):
            v = vs[k_i]
            k_i += 1
            pos = v.pose[:3, 3]
            if cur is not None:
                wp, why = None, "unroutable"
                t_l = pc_()
                for k, router in enumerate(routers):      # larger unknown-top margins are tried only when needed
                    cand = router.leg(cur, v)
                    if cand is None:
                        continue
                    wp, n_escalated = cand, n_escalated + (k > 0)
                    break
                tm["leg_ok_s" if wp is not None else "leg_fail_s"] += pc_() - t_l
                tm["n_leg_ok" if wp is not None else "n_leg_fail"] += 1
                if wp is None and route_aware and v.unit == "crane" and cur is not None:
                    t_s_ = pc_()
                    ordering["n_stuck_checks"] += 1
                    if id(cur.pose) not in stuck_c:       # a cascade asks about the same `cur` again and again
                        stuck_c[id(cur.pose)] = _cannot_exit(routers, cur)
                    stuck = stuck_c[id(cur.pose)]
                    if stuck:
                        # (a) hop back through an earlier flown view the unit can leave from. shortcut: the last 6 flown
                        # views only. Also trying the 4 flown views NEAREST to v (reorder by proximity) found 0 extra
                        # routes on wing_x3 and doubled the routing time, so it is not done.
                        for rec in reversed(hist[:-1][-6:]):
                            for ri in range(len(routers)):
                                w1 = leg_cached(ri, cur, rec["v"])
                                w2 = routers[ri].leg(rec["v"], v) if w1 is not None else None
                                if w2 is not None:
                                    wp = [*w1, *w2[1:]]
                                    break
                            if wp is not None:
                                ordering["n_hop"] += 1
                                ordering["events"].append({"unit": sid, "choice": "hop", "stuck_eye": _r3(cur.pose[:3, 3]),
                                                           "via": _r3(rec["v"].pose[:3, 3]), "to": _r3(pos)})
                                break
                        # (b) drop `cur`: undo its capture/time/route and continue from the view before it
                        if wp is None and stuck:
                            prev, w = (hist[-2]["v"] if len(hist) >= 2 else None), None
                            for router in routers:
                                w = router.leg(prev, v) if prev is not None else None
                                if w is not None:
                                    break
                            if prev is None or w is not None:
                                rec = hist.pop()
                                del out[rec["n_out"]:]
                                del poly[rec["n_poly"]:]
                                t, straight, routed = rec["t"], rec["straight"], rec["routed"]
                                n_direct, n_detour = rec["n_direct"], rec["n_detour"]
                                rejected.append(cur)
                                reasons["dropped_stuck"] = reasons.get("dropped_stuck", 0) + 1
                                ordering["n_drop"] += 1
                                ordering["events"].append({"unit": sid, "choice": "drop", "stuck_eye": _r3(cur.pose[:3, 3]),
                                                           "to": _r3(pos)})
                                cur, wp = prev, w
                                if cur is None:       # the dropped view was the unit's first: v becomes its first view
                                    k_i -= 1
                                    tm["stuck_hop_s"] += pc_() - t_s_
                                    continue
                    tm["stuck_hop_s"] += pc_() - t_s_
                if wp is None:
                    if why == "unroutable" and id(v) not in retry:
                        retry.add(id(v))
                        vs.append(v)
                        n_retried += 1
                        continue
                    rejected.append(v)
                    reasons[why] += 1
                    if v.unit == "crane" and hasattr(routers[-1], "diagnose_crane_leg"):
                        # per-view reason (diagnostic only, never feeds the plan): capped, summarised by rule below
                        t_d = pc_()
                        dg = routers[-1].diagnose_crane_leg(cur.pose[:3, 3], pos, cur.pose[:3, 2], v.pose[:3, 2])
                        tm["diag_s"] += pc_() - t_d
                        part = dg.get("transit") or dg.get("exit_A") or dg.get("exit_B") or dg["straight"] or {}
                        crane_log.append({"sensor": sid, "eye": [round(float(x), 3) for x in pos], "detour": dg.get("detour"),
                                          "lift_z": dg.get("lift_z"), "straight": dg["straight"],
                                          "first_fail": part})
                    continue
                snap = dict(n_out=len(out), n_poly=len(poly), t=t, straight=straight, routed=routed, n_direct=n_direct,
                            n_detour=n_detour)
                L = _poly_len(wp)
                straight += float(np.linalg.norm(pos - cur.pose[:3, 3]))
                routed += L
                n_direct += len(wp) == 2
                n_detour += len(wp) > 2
                dt = L / p.travel_speed
                if mode == "continuous" and dt > 0:
                    n = max(1, int(dt * p.capture_rate_hz))
                    cum = np.r_[0.0, np.cumsum([np.linalg.norm(b - a) for a, b in zip(wp, wp[1:])])]
                    for i in range(1, n):
                        s_ = i / n * L
                        k = int(np.searchsorted(cum, s_, side="right") - 1)
                        k = min(k, len(wp) - 2)
                        f = (s_ - cum[k]) / max(cum[k + 1] - cum[k], 1e-12)
                        pose = cur.pose.copy()
                        pose[:3, 3] = (1 - f) * wp[k] + f * wp[k + 1]
                        out.append(PathPoint(t + i / n * dt, pose, sid, True, v.standoff))
                t += dt
                poly.extend(wp[1:])
            else:
                snap = dict(n_out=len(out), n_poly=len(poly), t=t, straight=straight, routed=routed, n_direct=n_direct,
                            n_detour=n_detour)
                poly.append(pos)
            if mode == "stop_and_go":
                out.append(PathPoint(t, v.pose, sid, True, v.standoff))
                t += p.dwell_for(v)
                out.append(PathPoint(t, v.pose, sid, True, v.standoff))
            else:
                out.append(PathPoint(t, v.pose, sid, True, v.standoff))
            cur = v
            hist.append({"v": v, **snap})
        polylines[sid] = poly
    out.sort(key=lambda q: (q.t, q.sensor_id))
    return out, polylines, rejected, {"n_legs_direct": n_direct, "n_legs_detour": n_detour, "n_views_rejected": len(rejected),
                                      "rejected_reasons": reasons, "n_legs_escalated_margin": n_escalated, "n_retried_later": n_retried,
                                      "straight_len_m": straight, "routed_len_m": routed,
                                      "route_ordering": {**ordering, "events": ordering["events"][:100]},
                                      "timing_s": {k: round(v, 2) if isinstance(v, float) else v for k, v in tm.items()},
                                      "crane_rejects": _crane_reject_summary(crane_log)}


def _crane_reject_summary(log, cap=300):
    """Per rejected crane view: its eye, how the detour failed and the first failing leg sample with its rule and voxel
    state (UNKNOWN / OCCUPIED). Counts are over all rejects; `views` keeps the first `cap`."""
    by = {}
    for e in log:
        f = e["first_fail"] or {}
        k = f"{e['detour']}|{f.get('rule')}|{f.get('voxel_state')}"
        by[k] = by.get(k, 0) + 1
    return {"n": len(log), "by_detour_rule_voxel": dict(sorted(by.items(), key=lambda kv: -kv[1])), "views": log[:cap]}


def plan_digest(path) -> str:
    """sha1 of the frozen plan (unit, time, pose and capturing flag of every path point, rounded to 0.1 mm / 1 ms /
    1e-6), so two runs can be compared for an identical plan."""
    h = hashlib.sha1()
    for q in sorted(path, key=lambda q: (q.t, q.sensor_id)):
        h.update(f"{q.sensor_id}|{q.t:.3f}|{int(q.capturing)}|".encode())
        h.update(np.round(np.asarray(q.pose, float), 4).tobytes())
    return h.hexdigest()


def router_margin(cfg: dict, cell_m: float = 0.25) -> float:
    """Sensed-cell margin of the router's swept head. The truth audit asks for the configured clearance between the
    head and the surface (crane.min_clearance_m; the ground head's own value if larger); a sensed cell centre can sit up
    to half a cell from the real skin. So the margin is at least clearance + cell/2 (routing.cell_skin_m overrides the
    half cell), never below routing.margin_m. Sensed data and config only."""
    rt = cfg.get("routing", {})
    req = max(cfg["crane"]["min_clearance_m"],
              cfg.get("ground", {}).get("head_clearance", {}).get("min_clearance_m", cfg["crane"]["min_clearance_m"]))
    return max(float(rt.get("margin_m", 0.25)), req + float(rt.get("cell_skin_m", cell_m / 2 + TRUTH_SAMPLE_ERR_M)))


def _sweep_router(cfg, found_points, eyes, hangar, map_cable_ok, reach):
    """Router over the sensed TLS cells (same margins as every crane leg) and the per-pose unsafe mask of `eyes`."""
    cells = coverage_planner._cells(np.asarray(found_points, float), 0.25)
    h = head_kwargs(cfg)
    r = Router(cells, hangar, (h["head_radius_m"], h["head_up_m"], h["head_down_m"]),
               margin=router_margin(cfg),
               cable_radius_m=(planner_crane_cable(cfg) or {}).get("radius_m"), reach=reach)
    bad_p = r.blocked(eyes, cable=True)
    if reach is not None:
        bad_p |= ~reach.ok(eyes)
    if map_cable_ok is not None and (planner_crane_cable(cfg) or {}).get("radius_m"):
        bad_p |= ~np.asarray(map_cable_ok(eyes, planner_crane_cable(cfg)["radius_m"]), bool)
    return r, bad_p


def sweep_prefilter(cfg, found_points, sweep_eyes, hangar, map_cable_ok=None, reach=None):
    """Keep mask over the planned sweep poses, SENSED data only (same checks as search_move_check). A pose is dropped when
    it is unsafe itself or when the straight move from the last KEPT pose to it is unsafe, so every segment that flies
    is one search_move_check accepts. shortcut: greedy walk, no detour routing; a stretch behind a blocked move is
    dropped until a pose is reachable from the last kept one."""
    eyes = np.asarray(sweep_eyes, float).reshape(-1, 3)
    keep = np.zeros(len(eyes), bool)
    if not len(eyes):
        return keep
    r, bad_p = _sweep_router(cfg, found_points, eyes, hangar, map_cable_ok, reach)
    last = None
    for i in range(len(eyes)):
        if bad_p[i] or (last is not None and not r.seg_clear(eyes[last], eyes[i])):
            continue
        keep[i], last = True, i
    return keep


def search_move_check(cfg, found_points, sweep_eyes, hangar, step_m=1.0, map_cable_ok=None, reach=None):
    """H2: the second-search sweep moves checked like any crane leg, on SENSED data only (TLS cells: head cylinder +
    swept cable column; hangar map: cable to the roof). Consecutive sweep poses closer than 1.5 x step_m are one line
    segment and are checked along it; a jump between lines is checked as a straight leg too (shortcut: the sweep
    transition is a straight move). Returns {"ok", "n_poses", "n_segments", "n_bad_poses", "n_bad_segments"}."""
    eyes = np.asarray(sweep_eyes, float).reshape(-1, 3)
    if not len(eyes):
        return {"ok": True, "n_poses": 0, "n_segments": 0, "n_bad_poses": 0, "n_bad_segments": 0}
    r, bad_p = _sweep_router(cfg, found_points, eyes, hangar, map_cable_ok, reach)
    bad_s = sum(not r.seg_clear(a, b) for a, b in zip(eyes, eyes[1:]))
    return {"ok": bool(not bad_p.any() and bad_s == 0), "n_poses": int(len(eyes)), "n_segments": int(len(eyes) - 1),
            "n_bad_poses": int(bad_p.sum()), "n_bad_segments": int(bad_s)}


def truth_evaluate(oracle, path, polylines, speed_mps, contact_m=None):
    """TRUTH-SIDE evaluation of the FROZEN plan (never planner input, never changes the plan): every unit's driven legs
    (routed polyline between consecutive path points, staging and parking included) and every capture eye are checked
    against the object mesh. Returns the first violation time: execution stops there and the mission is a failure.
    {"t_first_violation_s" (None = clean), "n_legs", "n_legs_colliding", "n_eyes", "n_eyes_too_close", "events"[:20]}."""
    by = {}
    for q in path:
        by.setdefault(unit_schedule.unit_of(q.sensor_id), []).append(q)
    polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
    events, n_legs, n_col, n_eyes, n_close = [], 0, 0, 0, 0
    near = []     # contact_m set: near misses (clearance >= contact_m but under the required clearance) are warnings only
    for uid, qs in sorted(by.items()):
        kind = unit_schedule.kind_of(uid)
        ts, mc = oracle._pick(kind)
        poly = polys.get(qs[0].sensor_id)
        if poly is None:
            poly = next((v for k, v in polys.items() if unit_schedule.unit_of(k) == uid), None)
        tr = unit_schedule.UnitTrack(uid, qs, poly, speed_mps)
        wp, leg_of = [tr.P[:1]], []
        for k, leg in enumerate(tr.legs):
            wp.append(leg[1:])
            leg_of += [k] * (len(leg) - 1)
        wp = np.vstack(wp)
        if len(wp) > 1:
            r = ts.check_path(wp, mc)  # required clearance from config, not 0
            n_legs += len(tr.legs)
            bad = sorted({leg_of[j] for j in r["colliding_segments"] if j < len(leg_of)})
            n_col += len(bad)
            dk = {}
            for j, dj in zip(r["colliding_segments"], r["colliding_clearance_m"]):
                if j < len(leg_of):
                    dk[leg_of[j]] = min(dk.get(leg_of[j], np.inf), dj)
            ev = [{"t_s": float(tr.T0[k]), "unit": uid, "leg": int(k), "clearance_m": float(dk[k]),
                   "what": "leg_hits_mesh" if dk[k] <= 0 else "leg_below_min_clearance"} for k in bad]
            near += [e for e in ev if contact_m is not None and e["clearance_m"] >= contact_m]
            events += [e for e in ev if contact_m is None or e["clearance_m"] < contact_m]
        cap = [i for i, q in enumerate(tr.points) if q.capturing]
        if cap:
            d = ts.head_clearance(tr.P[cap])
            close = np.maximum(d - ts.err_m, 0.0) < mc
            n_eyes += len(cap)
            n_close += int(close.sum())
            ev = [{"t_s": float(tr.T0[cap[j]]), "unit": uid, "what": "eye_below_min_clearance",
                   "clearance_m": float(d[j])} for j in np.flatnonzero(close)]
            near += [e for e in ev if contact_m is not None and max(e["clearance_m"] - ts.err_m, 0.0) >= contact_m]
            events += [e for e in ev if contact_m is None or max(e["clearance_m"] - ts.err_m, 0.0) < contact_m]
    events.sort(key=lambda e: e["t_s"])
    return {"t_first_violation_s": events[0]["t_s"] if events else None, "n_legs": n_legs, "n_legs_colliding": n_col,
            "n_eyes": n_eyes, "n_eyes_too_close": n_close, "events": events[:20],
            "contact_m": contact_m, "n_near_miss_warnings": len(near), "near_miss_events": near[:20]}


class _TruthOracle:
    """Truth-side accept/reject (evaluation only, safety_eval.TruthSafety). It never hands geometry to the planner:
    a head too close to the mesh is dropped (the crane would not go there), a leg whose swept head touches the mesh is
    rejected. Crane and ground heads have their own numbers (the ground sensor height is configured separately)."""

    def __init__(self, mesh, head, min_clearance, sample_m=0.1, ground_head=None, ground_min_clearance=None):
        def mk(h):
            return safety_eval.TruthSafety(mesh, radius=h["head_radius_m"], up=h["head_up_m"], down=h["head_down_m"],
                                           sample_m=sample_m)
        self.ts = mk(head)
        same = ground_head is None or ground_head == head
        self.tsg = self.ts if same else mk(ground_head)
        self.min_clearance = min_clearance
        self.min_clearance_g = min_clearance if ground_min_clearance is None else ground_min_clearance
        self.last = None

    def _pick(self, unit):
        return (self.tsg, self.min_clearance_g) if unit == "ground" else (self.ts, self.min_clearance)

    def keep_views(self, views):
        keep = np.zeros(len(views), bool)
        detail = {"n_in": len(views), "n_touching": 0, "n_below_min_clearance": 0}
        for unit in ("crane", "ground"):
            idx = [i for i, v in enumerate(views) if (v.unit == "ground") == (unit == "ground")]
            if not idx:
                continue
            ts, mc = self._pick(unit)
            d = ts.head_clearance(np.array([views[i].pose[:3, 3] for i in idx]))
            ok = np.maximum(d - ts.err_m, 0.0) >= mc
            keep[idx] = ok
            detail[unit] = {"n_in": len(idx), "n_touching": int((d <= 0).sum()), "n_below_min_clearance": int((~ok).sum()),
                            "min_clearance_required_m": mc, "err_m": ts.err_m,
                            "z_of_rejected": sorted({round(float(views[i].pose[2, 3]), 2) for i, k in zip(idx, ok) if not k})[:6]}
            detail["n_touching"] += detail[unit]["n_touching"]
            detail["n_below_min_clearance"] += detail[unit]["n_below_min_clearance"]
        self.last = detail
        return [v for v, k in zip(views, keep) if k]

    def leg_ok(self, wp, unit):
        ts, mc = self._pick(unit)
        return ts.check_path(np.array(wp), mc)["n_colliding"] == 0

    def check(self, polylines):
        segs = n_col = 0
        min_c = None
        cols = []
        for sid, poly in polylines.items():
            if len(poly) < 2:
                continue
            ts, mc = self._pick("ground" if sid.startswith("ground") else "crane")
            r = ts.check_path(np.array(poly), mc)  # required clearance from config, not 0
            segs += r["n_segments"]
            n_col += r["n_colliding"]
            if r["min_clearance_m"] is not None:
                min_c = r["min_clearance_m"] if min_c is None else min(min_c, r["min_clearance_m"])
            cols += [{"unit": sid, "segment": i} for i in r["colliding_segments"]]
        return {"n_segments": segs, "n_colliding": n_col, "min_segment_clearance_m": min_c, "colliding": cols[:20]}


def ground_head_kwargs(cfg: dict) -> dict:
    """Ground sensor head cylinder (config ground.head_clearance), independent of the crane head and of the ground
    sensor HEIGHT (ground.pose_heights_m / layout.ground_min_pose_height_m, e.g. 0.36 m for a 0.3 m deck + camera)."""
    h = cfg.get("ground", {}).get("head_clearance")
    if not h:
        return head_kwargs(cfg)
    return {"head_radius_m": h.get("radius_m", 0.5), "head_up_m": h.get("up_m", 0.6), "head_down_m": h.get("down_m", 0.3)}


def ground_map_mask(map_ground_ok, hangar, radius_m, cell=0.5, chunk=2000):
    """f(xy) -> True where a ground body of `radius_m` would touch the hangar MAP (a-priori, never the object). One
    map_ground_ok call per `cell` over the hangar footprint, each inflated by the cell half-diagonal (conservative).
    shortcut: floor-level only (map_ground_clear heights), 2D cells; outside the footprint counts as blocked."""
    lo = np.asarray(hangar["bounds_min"], float)[:2]
    hi = np.asarray(hangar["bounds_max"], float)[:2]
    n = np.ceil((hi - lo) / cell).astype(int)
    gx, gy = np.meshgrid(np.arange(n[0]), np.arange(n[1]), indexing="ij")
    xy = lo + (np.c_[gx.ravel(), gy.ravel()] + 0.5) * cell
    r = radius_m + cell * 0.7072
    free = np.concatenate([np.asarray(map_ground_ok(np.c_[xy[i:i + chunk], np.zeros(len(xy[i:i + chunk]))], r), bool)
                           for i in range(0, len(xy), chunk)]).reshape(n[0], n[1])

    def blocked(q):
        q = np.atleast_2d(q)[:, :2]
        ij = np.floor((q - lo) / cell).astype(int)
        inside = ((ij >= 0) & (ij < n)).all(1)
        out = np.ones(len(q), bool)
        out[inside] = ~free[ij[inside, 0], ij[inside, 1]]
        return out
    return blocked


def route_and_gate(p, views, found, hangar, mode, cfg, head, router_cls=None, space_ok=None, reach=None,
                   map_ground_ok=None, flown_eyes=None):
    """Route every unit with the sensed-data router (sensed cells + hangar bounds only; larger unknown-top margins are
    tried only when a leg cannot be routed). No truth input: the result is the frozen plan that truth_evaluate later
    checks without changing it. Returns (views kept, path, polylines, stats)."""
    rt = cfg.get("routing", {})
    cells = coverage_planner._cells(np.asarray(found.points, float), 0.25)
    h = (head["head_radius_m"], head["head_up_m"], head["head_down_m"])
    gh = ground_head_kwargs(cfg)
    gh = (gh["head_radius_m"], gh["head_up_m"], gh["head_down_m"])
    n0 = len(views)
    routers = [(router_cls or Router)(cells, hangar, h, margin=router_margin(cfg), wall_margin=p.wall_margin,
                                      unknown_top_m=top, ground_z=(p.ground_sensor_z, max(cfg["ground"]["pose_heights_m"])),
                                      grid_m=rt.get("grid_m", 0.25), ground_head=gh,
                                      retreat=tuple(rt.get("retreat_m", (0.5, 1.0, 1.5, 2.0, 3.0))),
                                      cable_radius_m=(planner_crane_cable(cfg) or {}).get("radius_m"),
                                      ground_body=planner_ground_body(
                                          cfg, floor_or_known(getattr(found, "floor_plane", None), hangar)["c"]),
                                      space_ok=space_ok, reach=reach,
                                      space_exempt_above_top_m=rt.get("space_exempt_above_top_m"))
               for top in rt.get("unknown_top_margins_m", [1.0])]
    if map_ground_ok is not None and rt.get("ground_route_map_check", True) and views:
        gmap = ground_map_mask(map_ground_ok, hangar, routers[0].gR)   # same body radius for every router
        for r_ in routers:
            r_.gmap = gmap
    if flown_eyes is not None and len(flown_eyes) and rt.get("legs_follow_sweep", False):   # default off
        for r_ in routers:
            if hasattr(r_, "set_flown_track"):
                r_.set_flown_track(flown_eyes, float(rt.get("flown_tol_m", 0.1)))
    path, polylines, rejected, st = _routed_path(p, views, mode, routers, bool(rt.get("route_aware_ordering", True)))
    rej_ids = {id(v.pose) for v in rejected}
    kept = [v for v in views if id(v.pose) not in rej_ids]
    crane_rejects = st.pop("crane_rejects", None)
    a = {"unknown_top_margins_m": rt.get("unknown_top_margins_m", [1.0]), **st}
    return kept, path, polylines, {"views_in": n0, "views_rejected_unroutable": st["rejected_reasons"]["unroutable"],
                                   "views_routed": len(kept), "attempts": [a], "truth_input": False, "final": a,
                                   "legs_follow_sweep": bool(rt.get("legs_follow_sweep", False)
                                                             and flown_eyes is not None and len(flown_eyes)),
                                   "crane_rejects": crane_rejects}


def _head_offsets(R, up, dn, step):
    return np.array([[x, y, z] for x in np.arange(-R, R + 1e-9, step) for y in np.arange(-R, R + 1e-9, step)
                     for z in np.arange(-dn, up + 1e-9, step) if x * x + y * y <= R * R + 1e-12])


def sensed_state(grid, floor_z=0.0):
    """Occupancy state with the floor removed: floor hits fill the lowest voxel layer(s) everywhere. A floor-layer voxel
    (centre below floor_z + voxel) stays OCCUPIED only if the voxel above it is OCCUPIED too (a gear leg or tyre that
    rises off the floor); otherwise it becomes FREE. shortcut: an object part lower than one voxel with nothing above
    it is invisible here."""
    from prototype.search_stage import FREE, OCCUPIED
    S = grid.state().copy()
    zc = grid.centre(np.c_[np.zeros(grid.shape[2]), np.zeros(grid.shape[2]), np.arange(grid.shape[2])])[:, 2]
    for k in np.flatnonzero(zc < floor_z + grid.v):
        if k + 1 < grid.shape[2]:
            lay = S[:, :, k] == OCCUPIED
            S[:, :, k][lay & (S[:, :, k + 1] != OCCUPIED)] = FREE
    return S


def forbidden_grid(grid, S, head, inflate_m):
    """Bool grid: True where a head centre may not be. Not FREE, or an OCCUPIED voxel within the head cylinder
    (radius/up/down + inflate) of the voxel centre. Built by dilating OCCUPIED with the reflected cylinder (voxel
    quantised: offsets are rounded UP to whole voxels, so the test is conservative by up to one voxel)."""
    from prototype.search_stage import FREE, OCCUPIED
    v = grid.v
    R, up, dn = head[0] + inflate_m, head[1] + inflate_m, head[2] + inflate_m
    nr, nu, nd = int(math.ceil(R / v)), int(math.ceil(up / v)), int(math.ceil(dn / v))
    occ = S == OCCUPIED
    F = np.zeros_like(occ)
    pad = max(nr, nu, nd)
    P = np.pad(occ, pad)
    X, Y, Z = occ.shape
    for di in range(-nr, nr + 1):
        for dj in range(-nr, nr + 1):
            # a voxel whose nearest point is within R horizontally (one voxel of slack = conservative)
            if math.hypot(max(abs(di) - 1, 0), max(abs(dj) - 1, 0)) * v > R:
                continue
            for dk in range(-nd, nu + 1):   # occupied voxel dk layers above (up) or below (down) the head centre
                F |= P[pad + di:pad + di + X, pad + dj:pad + dj + Y, pad + dk:pad + dk + Z]
    return F | (S != FREE)


def sensed_point_clearance(points, eyes, head):
    """Exact distance from each head cylinder (radius, up, down) to the nearest SENSED point (raw hits, not voxels).
    Thin parts survive here: a 0.5 m voxel crossed by many miss rays can turn FREE in the log-odds grid even though
    a few rays hit a pole or gear leg inside it; the raw hit is still in `points`. Inf when no point is near."""
    pts = np.asarray(points, float).reshape(-1, 3)
    eyes = np.atleast_2d(np.asarray(eyes, float))
    out = np.full(len(eyes), np.inf)
    if not len(pts):
        return out
    R, up, dn = head
    tree = cKDTree(pts)
    reach = math.hypot(R, max(up, dn)) + 3.0
    for i, (e, ids) in enumerate(zip(eyes, tree.query_ball_point(eyes, reach))):
        if ids:
            P = pts[ids]
            dr = np.maximum(np.hypot(P[:, 0] - e[0], P[:, 1] - e[1]) - R, 0.0)
            dz = np.maximum(np.maximum((e[2] - dn) - P[:, 2], P[:, 2] - (e[2] + up)), 0.0)
            out[i] = float(np.hypot(dr, dz).min())
    return out


def occupancy_eye_ok(grid, eyes, aims, head, inflate_m, S=None, points=None, point_clearance_m=None):
    """SENSED-DATA eye rule (no mesh): (1) every sample of eye -> aim (short of the aim voxel) lies in a FREE voxel,
    i.e. a sensor ray has passed there, so the eye is not inside or behind unseen surface; (2) no OCCUPIED voxel touches
    the head cylinder inflated by `inflate_m` (the measured-surface clearance margin). Returns a bool mask."""
    from prototype.search_stage import FREE, OCCUPIED
    S = sensed_state(grid) if S is None else S
    off = _head_offsets(head[0] + inflate_m, head[1] + inflate_m, head[2] + inflate_m, grid.v / 2)
    ok = np.zeros(len(eyes), bool)
    for i, (e, a) in enumerate(zip(np.atleast_2d(eyes), np.atleast_2d(aims))):
        n = int(np.linalg.norm(a - e) / (grid.v / 2))
        P = e + (a - e) * (np.arange(max(n - 1, 1)) / max(n, 1))[:, None]
        ijk, inside = grid.index(P)
        if not inside.all() or (S[tuple(ijk.T)] != FREE).any():
            continue
        ijk, inside = grid.index(e + off)
        ok[i] = not (S[tuple(ijk[inside].T)] == OCCUPIED).any()
    if points is not None and ok.any():  # fine rule on raw sensed hits: catches thin parts the voxels lost
        need = inflate_m if point_clearance_m is None else point_clearance_m
        idx = np.flatnonzero(ok)
        ok[idx] = sensed_point_clearance(points, np.atleast_2d(eyes)[idx], head) >= need
    return ok


class OccupancyRouter(Router):
    """Router whose free space is the SENSED occupancy grid: a travelled point must sit in a FREE voxel (or outside the
    grid, i.e. far from the object), and its head cylinder, inflated by `inflate_m`, must touch no OCCUPIED voxel.
    The cell rule of Router still applies on top. No mesh, no truth."""

    def __init__(self, cells, hangar, head, grid=None, inflate_m=0.3, S=None, **kw):
        super().__init__(cells, hangar, head, **kw)
        from prototype.search_stage import FREE, OCCUPIED
        self.grid, self._FREE, self._OCC = grid, FREE, OCCUPIED
        self._S = (sensed_state(grid) if S is None else S) if grid is not None else None
        self._off = {}
        self.inflate = inflate_m

    def _occ_blocked(self, P, R, up, dn):
        key = (round(R, 3), round(up, 3), round(dn, 3))
        if key not in self._off:   # forbidden voxels: not FREE, or an OCCUPIED voxel inside the inflated head cylinder
            self._off[key] = forbidden_grid(self.grid, self._S, (R - self.margin, up - self.margin,
                                                                   max(dn - self.margin, 0.0)), self.inflate)
        F = self._off[key]
        out = np.zeros(len(P), bool)
        ijk, inside = self.grid.index(P)
        out[inside] = F[tuple(ijk[inside].T)]
        return out

    def blocked(self, P, down=None, up=None, R=None, cable=False):
        P = np.atleast_2d(P)
        out = super().blocked(P, down, up, R, cable)
        if self.grid is None:
            return out
        R = self.R if R is None else R
        up = self.up if up is None else up
        down = self.down if down is None else down
        rest = ~out
        if rest.any():
            # ground legs pass down = full body height; the occupancy check uses the head span only (body is the AMR)
            out[rest] = self._occ_blocked(P[rest], R, up, min(down, self.down))
        return out


class _Path(list):
    """Path points; `view_idx` lists the indices that are planned views (the rest are interpolation/padding)."""
    view_idx: list = []
    polylines: dict | None = None   # per unit: planned waypoints (what the crane/bot actually travels)


def _pad_routes(path, pad_m, speed, eye_ok=None):
    """Continuous mode: one extrapolated capture point before the first and after the last view of each unit,
    along the adjacent segment, so end views are interior points (two-sided velocity) and not route ends.
    eye_ok(kind, eyes, aims) -> bool (sensed data): a pad point that fails it is not added. The pad goes 0.25 m PAST
    the end view along the last leg, i.e. toward the surface when the leg descends onto the view."""
    by = {}
    for q in path:
        by.setdefault(q.sensor_id, []).append(q)
    extra = []
    for sid, qs in by.items():
        qs.sort(key=lambda q: q.t)
        if len(qs) < 2 or pad_m <= 0:
            continue
        for a, b, sign in ((qs[1], qs[0], -1), (qs[-2], qs[-1], 1)):  # (neighbour, end, direction)
            d = b.pose[:3, 3] - a.pose[:3, 3]
            n = float(np.linalg.norm(d))
            if n < 1e-9:
                continue
            pose = b.pose.copy()
            pose[:3, 3] = b.pose[:3, 3] + d / n * pad_m
            if eye_ok is not None:
                kind = "crane" if sid.startswith("crane") else "ground"
                if not bool(np.asarray(eye_ok(kind, pose[:3, 3][None], (pose[:3, 3] + pose[:3, 2])[None]), bool)[0]):
                    continue
            extra.append(dataclasses.replace(b, t=b.t + sign * pad_m / speed, pose=pose))
    out = list(path) + extra
    out.sort(key=lambda q: (q.t, q.sensor_id))
    return out


def unit_route_stats(path, polylines, cfg=None, turn_deg: float = 20.0) -> dict:
    """Per sensor unit: captures, routed length (planned polyline, m), turns (heading change > turn_deg) and modelled
    busy time (s, the unit's last path time). Reporting only."""
    times = _unit_times(path)
    cap = {}
    for q in path:
        if getattr(q, "capturing", True):
            cap[q.sensor_id] = cap.get(q.sensor_id, 0) + 1
    out = {}
    for sid in sorted(set(cap) | set(times)):
        poly = np.asarray((polylines or {}).get(sid, np.zeros((0, 3))), float).reshape(-1, 3)
        seg = np.diff(poly, axis=0)
        ln = np.linalg.norm(seg, axis=1)
        seg, ln = seg[ln > 1e-6], ln[ln > 1e-6]
        cosang = np.einsum("ij,ij->i", seg[:-1], seg[1:]) / (ln[:-1] * ln[1:]) if len(seg) > 1 else np.zeros(0)
        out[sid] = {"n_views": int(cap.get(sid, 0)), "routed_length_m": round(float(ln.sum()), 3),
                    "n_turns": int((cosang < math.cos(math.radians(turn_deg))).sum()),
                    "time_s": round(float(times.get(sid, 0.0)), 3)}
    return out


def _unit_times(path) -> dict:
    """Busy time per sensor unit (last path time; every unit starts at t=0). A unit with no capture point (parked idle)
    is not busy and is left out."""
    t1, busy = {}, set()
    for q in path:
        t1[q.sensor_id] = max(t1.get(q.sensor_id, q.t), q.t)
        if getattr(q, "capturing", True):
            busy.add(q.sensor_id)
    t1 = {k: v for k, v in t1.items() if k in busy}
    return {k: t1[k] for k in sorted(t1)}


def _strip_route(views, strip_m):
    """Boustrophedon order: strips `strip_m` wide across the zone's long xy axis, alternating direction along it.
    Returns the shorter (in straight-line length) of that order and a nearest-neighbour order."""
    from prototype.planner import _nn_route
    if len(views) < 3:
        return list(views)
    xy = np.array([v.pose[:2, 3] for v in views])
    ext = xy.max(0) - xy.min(0)
    ax = int(np.argmax(ext))
    cr = 1 - ax
    k = np.floor((xy[:, cr] - xy[:, cr].min()) / max(strip_m, 1e-6)).astype(int)
    order = sorted(range(len(views)), key=lambda i: (k[i], xy[i, ax] if k[i] % 2 == 0 else -xy[i, ax]))
    strip = [views[i] for i in order]
    nn = _nn_route(list(views))
    ln = lambda r: sum(float(np.linalg.norm(b.pose[:3, 3] - a.pose[:3, 3])) for a, b in zip(r, r[1:]))
    return strip if ln(strip) <= ln(nn) else nn


def zone_balance(views, n_units, prefix, settle_s, speed, strip_m=1.0):
    """Contiguous xy zones, one per unit, balanced on the slowest unit's estimated time (not on the sum): the view set
    is cut recursively along its longer xy axis, at the cut where the two sides' times per unit are closest (each
    side's time = its strip route: settle per view + straight travel / speed). Each zone is flown as strips
    (_strip_route). Returns (views with sensor_id set, per-unit estimated times).
    shortcut: straight-line travel estimate, the router's detours are not known here; upgrade = route-aware cost."""
    from prototype.planner import unit_time

    def t_of(vs):
        return unit_time(_strip_route(vs, strip_m), settle_s, speed)

    def split(vs, n):
        if n <= 1 or len(vs) <= 1:
            return [vs]
        xy = np.array([v.pose[:2, 3] for v in vs])
        ax = int(np.argmax(xy.max(0) - xy.min(0)))
        srt = [vs[i] for i in np.argsort(xy[:, ax], kind="stable")]
        n1 = n // 2
        n2 = n - n1
        lo_i, hi_i = 1, len(srt) - 1
        best = None
        while lo_i <= hi_i:                     # time per unit on the left grows with the cut index
            m = (lo_i + hi_i) // 2
            a, b = t_of(srt[:m]) / n1, t_of(srt[m:]) / n2
            if best is None or max(a, b) < best[0]:
                best = (max(a, b), m)
            if a < b:
                lo_i = m + 1
            else:
                hi_i = m - 1
        m = best[1]
        return split(srt[:m], n1) + split(srt[m:], n2)

    if not views:
        return [], []
    zones = split(list(views), max(1, min(n_units, len(views))))
    out, times = [], []
    for u, z in enumerate(zones):
        r = _strip_route(z, strip_m)
        for v in r:
            v.sensor_id = f"{prefix}{u}"
        out += r
        times.append(unit_time(r, settle_s, speed))
    return out, times


def _balance(p, views, mode, cfg):
    """Re-split crane and ground views across their units by estimated unit time. ground.route_zones.enabled: ground
    units get contiguous xy zones balanced on the slowest unit, flown as strips (zone_balance)."""
    out = []
    fl = fleet(cfg)
    rz = cfg.get("ground", {}).get("route_zones", {})
    for unit, n in (("crane", fl["n_crane"]), ("ground", fl["n_ground"])):
        settle = p.dwell_for(ViewPose(unit, 0.0, np.eye(4))) if mode == "stop_and_go" else 0.0
        vs = [v for v in views if v.unit == unit]
        if unit == "ground" and rz.get("enabled", False):
            # both splits on the same straight-line time model; the one with the smaller slowest unit is kept
            zr, zt = zone_balance(vs, n, unit, settle, p.travel_speed, float(rz.get("strip_m", 1.0)))
            zsid = [v.sensor_id for v in zr]
            br, bt = balance_units(vs, n, unit, settle, p.travel_speed)
            if max(zt, default=0.0) <= max(bt, default=0.0):
                for v, sid in zip(zr, zsid):
                    v.sensor_id = sid
                out += zr
            else:
                out += br
        else:
            out += balance_units(vs, n, unit, settle, p.travel_speed)[0]
    return out


def velocities(path):
    """Nominal velocity at each path point from its neighbours on the same sensor (continuous)."""
    by = {}
    for i, q in enumerate(path):
        if getattr(q, "capturing", True):   # transit points (staging, parking, arrivals) are not in the capture stream:
            by.setdefault(q.sensor_id, []).append(i)   # a staging point 1 us from a view would give a huge velocity
    v = [np.zeros(3)] * len(path)
    for ids in by.values():
        for k, i in enumerate(ids):
            a, b = (i, ids[k + 1]) if k + 1 < len(ids) else (ids[k - 1], i) if k else (i, i)
            dt = path[b].t - path[a].t
            v[i] = (path[b].pose[:3, 3] - path[a].pose[:3, 3]) / dt if dt > 1e-9 else np.zeros(3)
    return v


def stitch_estimated(captures, voxel: float, crop):
    """Stitch with estimated poses only. actual_pose is dropped before the stitcher sees a capture."""
    ids = {s: i + 1 for i, s in enumerate(sorted({c.sensor_id for c in captures}))}
    parts = []
    for b in range(0, max(len(captures), 1), STITCH_BATCH):  # batches bound peak memory; same result
        st = estimation.Stitcher(voxel=voxel)
        for c in captures[b:b + STITCH_BATCH]:
            st.add({"sensor_id": ids[c.sensor_id], "points_sensor": c.points_sensor, "pose_est": c.pose})
        parts.append(st.cloud())
    pts, sid = np.vstack([p for p, _ in parts]), np.concatenate([s for _, s in parts])
    if voxel and len(parts) > 1 and len(pts):  # merge batches: first point per voxel, voxel-lexicographic order
        v = np.floor(pts / voxel).astype(np.int64)
        v -= v.min(axis=0)
        key = (v[:, 0] << 42) | (v[:, 1] << 21) | v[:, 2]  # shortcut: 21 bits per axis, ok below ~2000 km at 1 mm
        _, idx = np.unique(key, return_index=True)
        pts, sid = pts[idx], sid[idx]
    if crop is not None and len(pts):
        lo, hi = crop
        m = ((pts >= lo) & (pts <= hi)).all(axis=1)
        pts, sid = pts[m], sid[m]
    return pts, sid, ids


# ----------------------------------------------------------------- evaluation (truth side)
def evaluate(cloud, obj_mesh, cfg, n_samples, rng, exclude_floor_contact=False, n_err=2000):
    cloud = np.asarray(cloud, float).reshape(-1, 3)
    tol = cfg["noise"]["tolerances_mm"]["coverage_distance"] / 1000
    samples = estimation.sample_surface(obj_mesh, n_samples, rng)
    # no pre-filter: score every sample (floor-contact exclusion is the separate score_run.score_population figure)
    out = {"n_points": int(len(cloud)), "n_samples": int(len(samples)), "tolerance_mm": tol * 1000}
    if len(cloud) == 0:
        return {**out, "coverage_3mm": 0.0, "coverage_100mm": 0.0, "rms_mm": None, "p95_mm": None,
                "points_within_10mm_of_surface": 0.0}
    d, _ = cKDTree(cloud).query(samples)
    sub = cloud[rng.choice(len(cloud), min(n_err, len(cloud)), replace=False)]
    _, e, _ = trimesh.proximity.closest_point(obj_mesh, sub)
    near = e <= 0.010
    return {**out, "coverage_3mm": float(np.mean(d <= tol)), "coverage_100mm": float(np.mean(d <= 0.1)),
            "rms_mm": float(np.sqrt(np.mean(e[near] ** 2)) * 1000) if near.any() else None,
            "p95_mm": float(np.percentile(e[near], 95) * 1000) if near.any() else None,
            "points_within_10mm_of_surface": float(near.mean()),
            "note": "coverage vs area-weighted surface samples; rms/p95 over cloud points within 10 mm of the surface"}


def _sample_with_normals(mesh, n, rng):
    """estimation.sample_surface (same rng stream) plus the face normal of every sample. Truth side."""
    tri = np.asarray(mesh.triangles, dtype=float)
    area = np.asarray(mesh.area_faces, dtype=float)
    f = rng.choice(len(tri), size=n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    a_, b_, c_ = tri[f, 0], tri[f, 1], tri[f, 2]
    return a_ + u[:, None] * (b_ - a_) + v[:, None] * (c_ - a_), np.asarray(mesh.face_normals)[f]


def _bounded_score(ply, obj_mesh, cfg, n_samples, rng, exclude_floor_contact, seed):
    """Bounded-memory score of a saved cloud: chunked sample->cloud distances + point->mesh RMS on a seeded
    cloud sample. Both RMS metrics, plus coverage of up-facing (normal.z > 0.5) and down-facing (< -0.5) samples
    so the tops can be judged separately. No full-cloud tree is built. Truth side."""
    sc = cfg.get("scoring", {})
    chunk, mesh_pts = int(sc.get("chunk", 1_000_000)), int(sc.get("mesh_points", 20_000))
    tol = cfg["noise"]["tolerances_mm"]["coverage_distance"] / 1000
    samples, fid = score_run.sample_surface_faces(obj_mesh, n_samples, rng)   # same rng stream as before
    nz = np.asarray(obj_mesh.face_normals)[fid][:, 2]
    contact = score_run.floor_contact_faces(obj_mesh)[fid]                   # faces lying on z=0: unscannable
    # M2: no pre-filter. Every score is over the full sample population; the floor-contact exclusion is only the
    # separate *_excl_floor_contact figures (faces lying on the floor). `exclude_floor_contact` is kept for callers.
    n = score_run.ply_vertex_count(ply)
    up, down = nz > 0.5, nz < -0.5
    out = {"n_points": int(n), "n_samples": int(len(samples)), "tolerance_mm": tol * 1000, "scorer": "bounded",
           "chunk": chunk, "mesh_points_cap": mesh_pts, "n_up_samples": int(up.sum()), "n_down_samples": int(down.sum())}
    if n == 0:
        return {**out, "coverage_3mm": 0.0, "coverage_100mm": 0.0, "coverage_3mm_up": 0.0, "coverage_100mm_up": 0.0,
                "coverage_3mm_down": 0.0, "rms_sample_to_cloud_mm": None, "rms_point_to_mesh_mm": None,
                "rms_mm": None, "n_point_to_mesh_samples": 0, "coverage_3mm_excl_floor_contact": 0.0,
                "coverage_100mm_excl_floor_contact": 0.0, "n_floor_contact_samples": int(contact.sum())}
    t0 = time.perf_counter()
    d, _ = chunk_score.chunk_min_dist(samples, chunk_score.ply_chunks(ply, chunk), max(0.1, tol))
    near = d <= 0.1

    def cov(m, t):
        return float(np.mean(d[m] <= t)) if m.any() else None

    allm = np.ones(len(d), bool)
    pts = score_run.sample_cloud_points(ply, mesh_pts, seed, chunk)
    p2m = score_run.point_to_mesh_rms_mm(obj_mesh, pts)
    return {**out, "coverage_3mm": cov(allm, tol) or 0.0, "coverage_100mm": cov(allm, 0.1) or 0.0,
            "coverage_3mm_up": cov(up, tol), "coverage_100mm_up": cov(up, 0.1),
            "coverage_3mm_down": cov(down, tol), "coverage_100mm_down": cov(down, 0.1),
            "rms_sample_to_cloud_mm": float(np.sqrt(np.mean(d[near] ** 2)) * 1000) if near.any() else None,
            "rms_point_to_mesh_mm": p2m, "rms_mm": p2m, "n_point_to_mesh_samples": int(len(pts)),
            "coverage_3mm_excl_floor_contact": cov(~contact, tol), "coverage_100mm_excl_floor_contact": cov(~contact, 0.1),
            "n_floor_contact_samples": int(contact.sum()),
            "score_seconds": round(time.perf_counter() - t0, 2), "peak_working_set_mb": score_run.peak_working_set_mb(),
            "note": "coverage vs area-weighted surface samples; rms_sample_to_cloud_mm over samples within 100 mm; "
                    "rms_point_to_mesh_mm over a seeded sample of cloud points (rms_mm is an alias of it); "
                    "up = face normal z > 0.5"}


class _CloudSink:
    """Stitch captures in batches (ESTIMATED poses only), crop, spill each batch to disk and stream one PLY at the
    end, so neither the Capture list nor the full cloud is ever held in memory.
    shortcut: voxel de-duplication is per batch (not across batches), so overlapping batches may keep duplicate
    points; harmless for coverage, larger file."""
    MAX_BATCH_POINTS = 4_000_000

    def __init__(self, out, voxel, crop, old_crop, floor=None, floor_margin_m=0.01, register=None):
        """floor: plane dict from `fit_floor_plane` (sensed) or None = no floor crop. Points with
        z <= plane + floor_margin_m are dropped (floor returns, and object surface within the margin of the floor)."""
        self.dir = Path(out) / "_parts"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.voxel, self.crop, self.old = voxel, crop, old_crop
        self.floor, self.floor_margin = floor, float(floor_margin_m)
        # register: None = trust estimated poses; {"floor": plane or None} = refine each batch (Rule 9)
        # shortcut: registration runs inside one batch (memory bound), not across batches; upgrade = keep a thinned global target
        self.register, self.sigmas, self.n_reg_blocks, self.n_reg_refined = register, [], 0, 0
        self.n_reg_failed = self.n_reg_final_refined = self.n_reg_graph_failed = self.n_reg_graph_pairs = 0
        self.n_removed_floor = 0
        self.buf, self.buf_pts, self.parts, self.ids = [], 0, [], {}
        self.n_stitched = self.n_kept = self.n_removed = self.n_removed_old = self.n_above_old_top = 0
        self.n_above_old_top_kept = self.n_batches = 0

    def add(self, c, sigma=(0.0, 0.0)):
        self.ids.setdefault(c.sensor_id, len(self.ids) + 1)
        self.buf.append(c)
        self.sigmas.append(sigma)
        self.buf_pts += len(c.points_sensor)
        if len(self.buf) >= STITCH_BATCH or self.buf_pts >= self.MAX_BATCH_POINTS:
            self.flush()

    def flush(self):
        if not self.buf:
            return
        st = estimation.Stitcher(voxel=self.voxel)
        poses = [c.pose for c in self.buf]
        if self.register is not None and len(self.buf) > 1 and all(s[0] > 0 and s[1] > 0 for s in self.sigmas):
            poses, rep = registration.register_blocks(
                [{"points_sensor": c.points_sensor, "pose": c.pose, "sigma_t": s[0], "sigma_r": s[1]}
                 for c, s in zip(self.buf, self.sigmas)], floor=self.register.get("floor"))
            self.n_reg_blocks += len(self.buf)
            self.n_reg_refined += rep["n_refined_sequential"]
            self.n_reg_failed += rep.get("n_failed", 0)
            self.n_reg_final_refined += rep.get("n_final_refined", rep["n_refined_sequential"])
            self.n_reg_graph_failed += int(rep.get("graph_failed", False))
            self.n_reg_graph_pairs += rep["graph_pairs"]
        for c, pose in zip(self.buf, poses):
            st.add({"sensor_id": self.ids[c.sensor_id], "points_sensor": c.points_sensor, "pose_est": pose})
        pts, sid = st.cloud()
        self.buf, self.sigmas, self.buf_pts = [], [], 0
        self.n_batches += 1
        self.n_stitched += len(pts)
        lo, hi = self.crop
        keep = ((pts >= lo) & (pts <= hi)).all(1)
        if self.floor is not None and len(pts):
            f = self.floor
            above = pts[:, 2] > pts[:, 0] * f["a"] + pts[:, 1] * f["b"] + f["c"] + self.floor_margin
            self.n_removed_floor += int((keep & ~above).sum())
            keep &= above
        olo, ohi = self.old
        old_keep = ((pts >= olo) & (pts <= ohi)).all(1)
        above = pts[:, 2] > ohi[2]
        self.n_above_old_top += int(above.sum())
        self.n_above_old_top_kept += int((above & keep).sum())
        self.n_removed += int((~keep).sum())
        self.n_removed_old += int((~old_keep).sum())
        pts, sid = pts[keep], sid[keep]
        self.n_kept += len(pts)
        rec = np.empty(len(pts), dtype=estimation._PLY_DTYPE)
        rec["x"], rec["y"], rec["z"], rec["sensor_id"] = pts[:, 0], pts[:, 1], pts[:, 2], sid
        f = self.dir / f"part_{len(self.parts):05d}.npy"
        np.save(f, rec)
        self.parts.append(f)

    def finish(self, ply):
        self.flush()
        header = ("ply\nformat binary_little_endian 1.0\n" f"element vertex {self.n_kept}\n"
                  "property float x\nproperty float y\nproperty float z\nproperty ushort sensor_id\nend_header\n")
        with open(ply, "wb") as f:
            f.write(header.encode("ascii"))
            for p_ in self.parts:
                f.write(np.load(p_, mmap_mode="r").tobytes())
                p_.unlink()
        self.dir.rmdir()
        return self.n_kept

    def report(self):
        return {"box_lo": self.crop[0].tolist(), "box_hi": self.crop[1].tolist(),
                "old_box_lo": self.old[0].tolist(), "old_box_hi": self.old[1].tolist(),
                "n_stitched": self.n_stitched, "n_kept": self.n_kept, "n_removed": self.n_removed,
                "n_removed_if_old_box": self.n_removed_old, "n_above_old_top": self.n_above_old_top,
                "n_above_old_top_kept": self.n_above_old_top_kept, "n_batches": self.n_batches,
                "floor_plane": self.floor, "floor_margin_m": self.floor_margin if self.floor is not None else None,
                "n_removed_floor": self.n_removed_floor,
                "registration": None if self.register is None else {"blocks": self.n_reg_blocks, "refined_sequential": self.n_reg_refined, "final_refined": self.n_reg_final_refined, "failed": self.n_reg_failed, "graph_failed_batches": self.n_reg_graph_failed, "graph_pairs": self.n_reg_graph_pairs},
                "floor_crop": "applied" if self.floor is not None else "off_or_no_plane"}


def add_tls_to_cloud(sim, cfg, sink, stations, seed, cell, spacing_mm_at_10m=6.0, inc_max_deg=80.0, chunk=2_000_000,
                     bg_tol_m=0.05):
    """Optional (cfg cloud_crop.tls_in_cloud): put the RTC360 station scans into the output cloud, so the cloud holds the
    returns of a sensor in the BOM at stations the mission already visits. Rays: a cone over the sink's crop box (estimated
    box), angular step = spacing_mm_at_10m / 10 m. The cloud points use the ESTIMATED station pose (P1_tls_targets error);
    the true station is used only to cast the rays. Same crop as every other capture (the sink). Own rng stream. Hangar returns are removed by ray-wise change detection against the empty-hangar survey
    (bg_tol_m; without it ~85% of the kept points were hangar structure inside the crop box, 787 run-8 study).
    shortcut: inc_max_deg 80 is an assumption; no registration refinement for the TLS block (sigma (0,0) skips it).
    Returns a dict for the run log."""
    step = float(spacing_mm_at_10m) * 1e-3 / 10.0
    sigma_m = cfg["sensor_modes"]["tls"]["sigma_range_mm"] / 1000
    st, sr = pose_sigmas(cfg, "P1_tls_targets")
    rng = derive_rng(cfg, seed, cell, "tls_cloud")
    lo, hi = sink.crop
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    sink.flush()                       # TLS gets its own batches
    rep = []
    for k, s in enumerate(np.asarray(stations, float).reshape(-1, 3)):
        v = corners - s
        vn = v / np.linalg.norm(v, axis=1, keepdims=True)
        cen = vn.mean(0)
        cen /= np.linalg.norm(cen)
        half = min(math.pi, float(np.arccos(np.clip(vn @ cen, -1, 1)).max()) + 0.02)
        n = max(1, int(2 * math.pi * (1 - math.cos(half)) / step ** 2))
        T = np.eye(4)
        T[:3, 3] = s
        Te = estimation.inject_pose_noise(T, st, sr, rng)      # the estimated station pose is what the cloud uses
        n_ret = 0
        for c0 in range(0, n, chunk):
            i = np.arange(c0, min(n, c0 + chunk)) + 0.5
            phi = np.arccos(1 - (1 - math.cos(half)) * i / n)
            th = np.pi * (1 + 5 ** 0.5) * i
            d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
            xax = np.cross(cen, [0, 0, 1.0] if abs(cen[2]) < 0.99 else [1.0, 0, 0])
            xax /= np.linalg.norm(xax)
            d = d @ np.stack([xax, np.cross(cen, xax), cen])
            w = sim.tls_cloud_scan(s, d, rng, sigma_m, TLS_RANGE_M, inc_max_deg, TLS_CHANGE_NOISE["angle_arcsec"], bg_tol_m)
            if len(w):
                n_ret += len(w)
                sink.add(types.SimpleNamespace(sensor_id=f"tls{k}", points_sensor=w - s, pose=Te))
                sink.flush()
        rep.append({"station": s.tolist(), "rays": int(n), "returns": int(n_ret)})
    return {"spacing_mm_at_10m": float(spacing_mm_at_10m), "inc_max_deg": inc_max_deg, "stations": rep}


def crop_box(found, hangar, wall_margin=0.15, m=0.5):
    """Estimated crop box. xy and floor follow the (merged) search bbox +/- m. The top of an object is unknown
    (TLS stands at ~1.5 m), so z is bounded only by the known hangar ceiling; the hangar shell guard is the
    inset of all faces by `wall_margin`. Estimated data and known bounds only."""
    # xy/floor follow the TLS search bbox only: second-search points can include hangar structure the empty-hangar survey missed
    lo = found.bbox_min - m
    hi = found.bbox_max + m
    hlo, hhi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    lo = np.maximum(lo, hlo + wall_margin)
    hi = np.minimum(np.array([hi[0], hi[1], hhi[2]]), hhi - wall_margin)
    return lo, hi


def _safety_truth(obj_mesh, path, cfg, head, min_clearance, n_mesh=300_000, seed=0):
    """TRUTH-SIDE oracle, evaluation only (never planner input): (1) distance from each planned crane head
    cylinder to the object surface, (2) planned straight-line travel segments (head radius, 5 rays) that hit the mesh.
    Surface distance uses a seeded surface sample (error <= half the sample spacing, subtracted: conservative).
    shortcut: object mesh only (hangar shell not checked); segments are straight lines as planned."""
    from prototype.simcore import World as _W
    r, up, down = head["head_radius_m"], head["head_up_m"], head["head_down_m"]
    pts = estimation.sample_surface(obj_mesh, n_mesh, np.random.default_rng(seed))
    spacing = math.sqrt(float(obj_mesh.area) / n_mesh)
    tree = cKDTree(pts)
    views = _view_points(path)
    eyes = np.array([q.pose[:3, 3] for q in views if q.sensor_id.startswith("crane")]).reshape(-1, 3)
    az = np.linspace(0, 2 * math.pi, 8, endpoint=False)
    rim = [(0.0, 0.0)] + [(rr * math.cos(a), rr * math.sin(a)) for rr in (r / 2, r) for a in az]
    zl = np.linspace(-down, up, 5)
    off = np.array([[x, y, z] for x, y in rim for z in zl])
    if len(eyes):
        dmin = np.full(len(eyes), np.inf)
        for k in range(0, len(eyes), 2000):
            e = eyes[k:k + 2000]
            q = (e[:, None, :] + off[None]).reshape(-1, 3)
            dmin[k:k + 2000] = tree.query(q)[0].reshape(len(e), -1).min(1)
        clear = np.maximum(dmin - spacing / 2, 0.0)
    else:
        clear = np.zeros(0)
    # swept travel: consecutive path points of each unit
    by = {}
    for q in path:
        by.setdefault(q.sensor_id, []).append(q)
    poly = getattr(path, "polylines", None)
    if poly:  # routed plan: the travelled polyline, not the straight line between views
        by = {sid: [PathPoint(float(i), _pose_at(pt), sid, True, 1.0) for i, pt in enumerate(pts)]
              for sid, pts in poly.items()}
    o, d, ln = [], [], []
    rays = [np.zeros(3)] + [np.array([x, y, 0.0]) for x, y in ((r, 0), (-r, 0), (0, r), (0, -r))]
    for qs in by.values():
        qs.sort(key=lambda q: q.t)
        for a, b in zip(qs, qs[1:]):
            v = b.pose[:3, 3] - a.pose[:3, 3]
            n = float(np.linalg.norm(v))
            if n < 1e-9:
                continue
            for off3 in rays:
                o.append(a.pose[:3, 3] + off3)
                d.append(v / n)
                ln.append(n)
    n_seg_rays_hit = 0
    n_segments = len(o) // len(rays) if o else 0
    seg_hit = np.zeros(n_segments, bool)
    if o:
        o, d, ln = np.array(o), np.array(d), np.array(ln)
        ray = _W._make_ray(obj_mesh)
        loc, idx, _ = ray.intersects_location(o, d, multiple_hits=False)
        if len(idx):
            dist = np.linalg.norm(loc - o[idx], axis=1)
            hit = idx[dist <= ln[idx]]
            seg_hit[np.unique(hit // len(rays))] = True
    return {"truth_side": True, "head_cylinder_m": {"radius": r, "up": up, "down": down, "placeholder": True},
            "min_clearance_required_m": min_clearance, "n_crane_eyes": int(len(eyes)),
            "min_head_clearance_m": float(clear.min()) if len(clear) else None,
            "n_eyes_below_min_clearance": int((clear < min_clearance).sum()),
            "surface_sample_spacing_m": spacing, "n_segments": int(n_segments),
            "n_segments_hit_mesh": int(seg_hit.sum()),
            "safe": bool((not len(clear) or clear.min() >= min_clearance) and not seg_hit.any()),
            "note": "object mesh only; clearance = sampled-surface distance minus half spacing; segments swept with 5 rays"}


def _pose_at(pt):
    T = np.eye(4)
    T[:3, 3] = pt
    return T


def _view_points(path):
    vi = getattr(path, "view_idx", None)
    return [path[i] for i in vi] if vi else list(path)


def _reach_sweep_poses(cfg, found, hangar, reach, n_heads):
    """Sweep poses planned like search_pipeline does, but with the xy bounds clipped to the crane reach box. None when
    the reach box does not cut the bounds the sweep would use (then the pipeline plans it as before)."""
    from prototype.search_stage import plan_sweep, sweep_poses
    c = cfg["second_search"]
    b = None if reach is None else reach.box()
    if b is None:
        return None, None
    lo, hi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    pts = np.asarray(found.points, float)
    pad = (pts.max(0) - pts.min(0)) * 0.25 / 2     # plan_sweep's bbox_pad_frac 0.25
    want_lo, want_hi = pts.min(0)[:2] - pad[:2] - 1.0, pts.max(0)[:2] + pad[:2] + 1.0
    rz = cfg["crane"].get("runway_z_m")   # default-off: underhung runway, the sweep flies under the hook limit
    if rz is None and (b[0] <= want_lo).all() and (b[1] >= want_hi).all():
        return None, None
    m = 0.15 + 0.5                                            # plan_sweep wall_margin + wall_extra (keep the same inset)
    top = hi[2] if rz is None else float(rz) - float(cfg["crane"]["head_clearance"]["up_m"])
    h = {"bounds_min": np.r_[np.maximum(lo[:2], b[0] - m + 0.5), lo[2]],
         "bounds_max": np.r_[np.minimum(hi[:2], b[1] + m - 0.5), top]}
    sen = c["sensor"]
    plan = plan_sweep(pts.min(0), pts.max(0), h, fov_deg=tuple(sen["fov_deg"]), range_m=float(sen["range_m"]),
                      speed_mps=sen["speed_mps"], rays_per_frame=int(sen["rays_per_frame"]), frame_hz=sen["frame_hz"],
                      occ_pts=pts, n_heads=n_heads)
    poses = []
    for a, bb in plan["lines"]:
        e, aim = sweep_poses({"lines": [(a, bb)]}, c.get("step_m", 1.0))
        poses += [search_pipeline.look_at(x, y) for x, y in zip(e, aim)]
    info = {k: plan[k] for k in ("n_lines", "path_len_m", "time_s", "height_m", "rays_planned", "events") if k in plan}
    return (np.array(poses) if poses else None), info


def second_search_fn(sim, cfg, found, stations, seed, ray_budget, log, tls_rays=150000):
    """Optional second search (crane sweep -> occupancy -> frontier). The simulator world is only handed to the
    raycast inside search_pipeline; what comes back is planner-safe (checked) estimated data."""
    c = cfg["second_search"]
    t_w = time.perf_counter()
    n_heads = sum(1 for c_ in fleet(cfg)["carriers"] if c_["kind"] == "crane") or 1
    reach = crane_reach(sim, cfg, (found.bbox_min[:2] + found.bbox_max[:2]) / 2)   # hangar map only (same as _run's)
    rposes, rinfo = _reach_sweep_poses(cfg, found, sim.known_hangar, reach, n_heads)
    out = search_pipeline.run_search_pipeline(
        sim.world, sim.known_hangar, found.points, np.asarray(stations, float), sensor=c["sensor"], poses=rposes,
        occupancy=c.get("occupancy"), step_m=c.get("step_m", 1.0),
        ray_budget=ray_budget if ray_budget is not None else c.get("ray_budget"), seed=seed,
        up_angle_max_deg=c.get("up_angle_max_deg", 60.0),
        sweep={"n_heads": sum(1 for c_ in fleet(cfg)["carriers"] if c_["kind"] == "crane") or 1},  # H5: real head count
        pose_filter=lambda e: sweep_prefilter(cfg, found.points, e, sim.known_hangar, sim.map_cable_clear, reach))
    wall = time.perf_counter() - t_w
    search_pipeline.assert_planner_safe(out)
    out["stats"]["replan_wall_s"] = wall  # occupancy update + frontier wall clock (search_stage_plan section 8)
    st = out["stats"]
    if rinfo is not None:   # sweep planned inside the crane reach box: keep its time and geometry in the stats
        st["sweep"] = {**st["sweep"], **rinfo, "clipped_to_crane_reach": True}
    log.append({"event": "second_search", "stats": st, "partial": out["partial"],
                "partial_reasons": out["partial_reasons"], "sensor": c["sensor"], "assumed": c.get("assumed")})
    # The sweep also sees the hangar shell. Subtract the as-built empty-hangar survey exactly as the TLS stage does
    # (same stations, same dome, tolerance `background_tol_m`), so floor/wall/ceiling hits are not planned as object.
    # shortcut: survey density limits this; interior hangar structure the survey misses would stay.
    tol = c.get("background_tol_m", 0.25)
    stn = np.asarray(next(e["stations"] for e in log if e["event"] == "search_coarse"), float)  # TLS stations only
    dome = _dirs(tls_rays)
    sig = cfg["sensor_modes"]["tls"]["sigma_range_mm"] / 1000
    ref = np.vstack([sim.tls_scan(s_, dome, derive_rng(cfg, seed, "second_search_ref", str(i)), sig, TLS_RANGE_M,
                                  empty=True) for i, s_ in enumerate(stn)])
    pts = out["points"]
    keep = cKDTree(ref).query(pts)[0] > tol if len(ref) and len(pts) else np.ones(len(pts), bool)
    low = ref[ref[:, 2] < sim.known_hangar["bounds_min"][2] + 1.0, 2]  # floor height = mode of the lowest survey points
    if len(low):
        h, e = np.histogram(low, bins=np.arange(low.min(), low.max() + 0.05, 0.05))
        floor_z = float(e[int(np.argmax(h))])
        keep &= pts[:, 2] > floor_z + c.get("floor_margin_m", 0.1) + 0.05
        log[-1]["floor_z_est"] = floor_z
    log[-1]["n_merged_dropped_background"] = int((~keep).sum())
    out = {**out, "points": pts[keep]}
    # Keep the TLS cloud as it is (density and measuring-station attribution) and ADD only what the sweep found that the
    # TLS did not: occupied-voxel points farther than one planner cell from every TLS point (tops, frontiers).
    # Each added point is attributed to the nearest sweep pose (the sweep looks down; shortcut: nearest, not the pose
    # whose ray hit it). The pipeline's merged cell centres are not used as the planner cloud any more: they replaced
    # 8-10k TLS points by ~130 centres and lost the station signs of the normals.
    tls_pts = np.asarray(found.points, float)
    add = out["points"]
    if len(add) and len(tls_pts):
        add = add[cKDTree(tls_pts).query(add)[0] > c.get("add_min_dist_m", 0.25)]
    eyes = np.asarray(out["viewpoints"], float)[len(np.asarray(stations).reshape(-1, 3)):]
    new = dataclasses.replace(found, points=np.vstack([tls_pts, add]) if len(add) else tls_pts)
    sid, spos = getattr(found, "station_ids", None), getattr(found, "station_pos", None)
    if sid is not None and spos is not None and len(sid) == len(tls_pts):
        if len(add) and len(eyes):
            new.station_ids = np.concatenate([np.asarray(sid), len(spos) + cKDTree(eyes).query(add)[1]])
            new.station_pos = np.vstack([np.asarray(spos, float), eyes])
        elif len(add):   # no sweep pose to attribute to: drop the attribution (planner falls back to visibility)
            new.station_ids = new.station_pos = None
        else:
            new.station_ids, new.station_pos = sid, spos
    log[-1]["n_added_to_tls"] = int(len(add))
    # crop box stays the TLS bbox: the captured cloud must not grow to the hangar shell
    return new, out


# ----------------------------------------------------------------- driver
def run(object_id="b787_10", mode="continuous", seed=11, sensor_mode="motioncam", max_views=None,
        output_dir=None, pose_scenario=None, max_rays=20000, tls_rays=150000,
        score_samples=200000, voxel=0.002, snap=True, config_path=DEFAULT_CONFIG, planner="coverage", time_budget_s=None,
        mission_time_cap_s=None, balance=True, rule=None, second_search=None,
        search_ray_budget=None, routing=None, truth_gate=True) -> dict:
    """time_budget_s: wall-clock cap on the capture loop. mission_time_cap_s: only path points with
    simulated mission time <= cap are captured. Both default to None = uncapped full path. A run that
    does not attempt every path point (either cap, or max_views) is flagged partial in result and score.
    run_log.json is always written, including when the run raises."""
    cfg = load_config(config_path)
    if second_search is None:   # None = config default (second_search.enabled)
        second_search = bool(cfg.get("second_search", {}).get("enabled", False))
    out = Path(output_dir) if output_dir else OUTPUT_ROOT / f"small_{object_id}_{mode}_{sensor_mode}_s{seed}"
    out.mkdir(parents=True, exist_ok=True)
    log: list = []
    try:
        return _run(cfg, out, log, object_id, mode, seed, sensor_mode, max_views, pose_scenario, max_rays,
                    tls_rays, score_samples, voxel, snap, planner, time_budget_s, mission_time_cap_s, balance, rule, second_search,
                    search_ray_budget, routing, truth_gate)
    except BaseException as e:
        log.append({"event": "error", "error": repr(e)})
        raise
    finally:
        (out / "run_log.json").write_text(json.dumps(log, indent=1, default=_json), encoding="utf-8")


def _run(cfg, out, log, object_id, mode, seed, sensor_mode, max_views, pose_scenario, max_rays, tls_rays,
         score_samples, voxel, snap, planner, time_budget_s, mission_time_cap_s, balance, rule=None, second_search=False,
         search_ray_budget=None, routing=None, truth_gate=True) -> dict:
    t0 = time.time()
    _sc = carrier_scenarios(cfg, pose_scenario)
    pose_scenario = pose_scenario or (_sc["crane"] if _sc["crane"] == _sc["ground"] else f"{_sc['ground']}+{_sc['crane']}")
    cell = f"{object_id}:{mode}:{sensor_mode}:{pose_scenario}"
    log.append({"event": "start", "args": {"object": object_id, "mode": mode, "seed": seed,
                                           "sensor_mode": sensor_mode, "max_views": max_views, "planner": planner,
                                           "time_budget_s": time_budget_s, "mission_time_cap_s": mission_time_cap_s,
                                           "balance": balance, "rule": rule, "second_search": second_search, "pose_scenario": pose_scenario,
                                           "max_rays": max_rays}})
    fl = fleet(cfg)
    if fl["errors"]:
        raise ValueError(f"fleet config: {fl['errors']}")
    scen = _sc
    cfg["_run"] = {"pose_scenario": pose_scenario if pose_scenario in cfg["pose_scenarios"] else None}
    if mode == "continuous" and "P2_tracker_stop_and_go" in (scen["crane"], scen["ground"]):
        raise ValueError("P2 tracker pose needs a stop per capture: continuous mode is rejected for a P2 carrier")
    log.append({"event": "fleet", "carriers": [{"id": c["id"], "kind": c["kind"],
                                                "sensors": [s_["id"] for s_ in c["sensors"]]} for c in fl["carriers"]],
                "pose_scenarios": scen, "tracker_stop_overhead_s": tracker_stop_overhead_s(cfg, scen),
                "placeholders": placeholders(cfg)})
    sim = Simulator(cfg, object_id)
    spec = build_spec(cfg, sensor_mode, max_rays)
    log.append({"event": "sensor", "spec": {k: (list(v) if isinstance(v, tuple) else v)
                                            for k, v in spec.__dict__.items()}})
    if mode == "continuous" and not cfg["sensor_modes"][spec.name]["motion_capable"]:
        raise ValueError(f"{spec.name} is not motion capable: continuous mode is rejected (use stop_and_go)")

    found = search(sim, cfg, derive_rng(cfg, seed, cell, "search"), tls_rays, log)
    result = {"second_search": bool(second_search), "object": object_id, "mode": mode, "sensor_mode": sensor_mode, "seed": seed,
              "pose_scenario": pose_scenario, "found": bool(found.found), "partial": False,
              "partial_reasons": []}
    pose_err = []
    sink = None
    if found.found:
        stations = next(e["stations"] for e in log if e["event"] == "search_coarse")
        frontier, ss_time, ss_replan = None, 0.0, 0.0
        tls_bbox = (found.bbox_min.copy(), found.bbox_max.copy())
        tls_points = np.asarray(found.points, float).copy()
        reach = crane_reach(sim, cfg, (found.bbox_min[:2] + found.bbox_max[:2]) / 2)   # hangar map only
        if second_search:
            found, ss = second_search_fn(sim, cfg, found, stations, seed, search_ray_budget, log, tls_rays)
            n_tls = len(np.asarray(stations).reshape(-1, 3))
            smc = search_move_check(cfg, tls_points, np.asarray(ss["viewpoints"], float)[n_tls:], sim.known_hangar,
                                    cfg["second_search"].get("step_m", 1.0), sim.map_cable_clear, reach)
            result["search_move_check"] = smc
            log.append({"event": "search_move_check", **smc})
            stations, frontier = ss["viewpoints"], {**ss["frontier"], "grid": ss.get("grid"),
                                                    "flown_eyes": np.asarray(ss["viewpoints"], float)[n_tls:]}
            ss_time = float(ss["stats"]["sweep"].get("time_s") or 0.0)  # sweep travel incl. planned hoist
            ss_replan = float(ss["stats"]["replan_wall_s"])
            result.update(second_search_partial=ss["partial"], second_search_partial_reasons=ss["partial_reasons"],
                          second_search_stats={k: ss["stats"][k] for k in ("n_found", "n_hit_points", "n_merged",
                                                                           "up_facing_before", "up_facing_after")},
                          second_search_rays_cast=ss["stats"]["sweep"]["rays_cast"],
                          second_search_frontier_candidates=ss["stats"]["frontier"]["n_frontier_candidates"],
                          second_search_time_s=ss_time, second_search_replan_wall_s=ss_replan)
        # the plan is frozen from sensed data only; truth is evaluated afterwards and can only stop execution
        def probe_sense(T, local, rng_m, sigma, sd):    # the caller owns the world; the planner gets ray returns only
            sc = search_pipeline.search_scan_poses(sim.world, T, local, rng_m, sigma, sd)
            return sc.origins, sc.points, ~sc.no_hit
        path, path_time = plan(sim.known_hangar, found, spec, mode, cfg, log, snap, planner,
                               stations, balance, rule, frontier, routing=routing, probe_sense=probe_sense,
                               map_cable_ok=with_reach(sim.map_cable_clear, reach), reach=reach,
                               map_ground_ok=sim.map_ground_clear if cfg.get("routing", {}).get("ground_map_check", True) else None)
        polylines = path.polylines
        t_stop, failures = math.inf, []
        if frontier and frontier.get("probe_time_s"):
            ss_time += float(frontier["probe_time_s"])      # sense-before-move probing is mission time
            result["probe_unseen_lift_time_s"] = float(frontier["probe_time_s"])
            result["probe_trajectory"] = {"points": np.asarray(frontier["probe_traj"][0], float).round(4).tolist(),
                                          "t_s": np.asarray(frontier["probe_traj"][1], float).round(3).tolist()}
        if result.get("search_move_check") and not result["search_move_check"]["ok"]:
            failures.append("search_move_unsafe")      # the sweep already flew: recorded as a failure, nothing re-planned
        sep_plan = next((e.get("unit_separation") for e in reversed(log) if e["event"] == "plan"), None)
        if cfg.get("unit_separation", {}).get("enabled", False) and path:
            verdict = (sep_plan or {}).get("verdict") or {"ok": False, "reasons": ["separation_not_planned"]}
            result["separation_verdict"] = verdict
            if not verdict["ok"]:     # C2: an unseparated mission is never flown
                failures += [f"unsafe_mission:{r}" for r in verdict["reasons"]]
                if cfg["unit_separation"].get("reject_unsafe", True):
                    msg = ("unit separation failed, mission rejected: " + "; ".join(verdict["reasons"])
                           + f" (untracked={verdict['untracked_units']}, unresolved={verdict['unresolved_units']}, "
                             f"conflicts={verdict['unresolved_conflicts'][:3]}, worst={verdict.get('worst')})")
                    log.append({"event": "mission_rejected", "reason": "unit_separation", "verdict": verdict})
                    raise UnsafeRouteError(msg)    # run_small / web: exit 10, a safety reject, not a crash
                # reject_unsafe = false (diagnostic): flown and audited, but the run is still a failed mission
        if truth_gate and planner == "coverage":
            gcfg = cfg.get("ground", {}).get("head_clearance", {})
            oracle = _TruthOracle(sim.object_mesh, head_kwargs(cfg, rule), cfg["crane"]["min_clearance_m"],
                                  ground_head=ground_head_kwargs(cfg), ground_min_clearance=gcfg.get("min_clearance_m"))
            if frontier and frontier.get("probe_traj") is not None and len(frontier["probe_traj"][0]) > 1:
                # truth check of the WHOLE timed probe trajectory (transits, descents, returns): every eye and every swept
                # segment against the object mesh, like truth_evaluate does for the mission legs
                tp0 = np.asarray(frontier["probe_traj"][0], float)
                tp = np.vstack([tp0[:1]] + [a + (b - a) * np.linspace(0, 1, max(int(math.ceil(float(np.linalg.norm(b - a)) / 0.25)), 1) + 1)[1:, None]
                                            for a, b in zip(tp0, tp0[1:])])      # a long transit chord is sampled every 0.25 m
                d_ = oracle.ts.head_clearance(tp)
                pm = cfg.get("truth_gate", {}).get("contact_only_m", oracle.min_clearance)
                bad_ = np.maximum(d_ - oracle.ts.err_m, 0.0) < pm
                cp = oracle.ts.check_path(tp, pm)
                result["probe_truth"] = {"n_eyes": int(len(d_)), "n_below_min_clearance": int(bad_.sum()),
                                         "n_segments": int(cp["n_segments"]), "n_segments_colliding": int(cp["n_colliding"]),
                                         "min_head_clearance_m": float(d_.min())}
                if bad_.any() or cp["n_colliding"]:
                    failures.append("probe_unsafe")
            cm = cfg.get("truth_gate", {}).get("contact_only_m")   # default off: a near miss fails the mission
            te = truth_evaluate(oracle, path, polylines, float(cfg["crane"]["speed_mps"]["base"]),
                                None if cm is None else float(cm))
            result["truth_evaluation"] = te
            log.append({"event": "truth_evaluation", **te})
            if te["t_first_violation_s"] is not None:
                t_stop = min(t_stop, te["t_first_violation_s"])
                failures.append("truth_violation")
        result["routing"] = next((e["routing"] for e in reversed(log) if e["event"] == "plan"), None)
        n_full = len(path)
        n_full_cap = sum(q.capturing for q in path)   # capture points; staging/park points are transit only
        is_view = np.zeros(n_full, bool)
        is_view[path.view_idx] = True
        keep_pts = np.ones(n_full, bool)
        if mission_time_cap_s:  # simulated mission-time cap: path points later than the cap are not captured
            keep_pts = np.array([q.t <= mission_time_cap_s for q in path])
        path = [q for q, k in zip(path, keep_pts) if k]
        is_view = is_view[keep_pts]
        view_ne = np.zeros(len(path), bool)  # a planned view whose capture returned points
        view_cap = np.zeros(len(path), bool)  # a planned view got a (collision-free) capture attempt
        vel = velocities(path) if mode == "continuous" else [np.zeros(3)] * len(path)
        order = np.arange(len(path))
        sig = {k: pose_sigmas(cfg, scen[k]) for k in ("crane", "ground")}
        sensors_of = {c["id"]: c["sensors"] for c in fl["carriers"]}
        rng_pose = derive_rng(cfg, seed, cell, "pose")
        rng_cap = derive_rng(cfg, seed, cell, "capture")
        sens = {}
        skipped = n_cap = n_cap_crane = n_cap_ground = 0
        cc = cfg.get("cloud_crop", {})
        sink = _CloudSink(out, voxel, crop_box(found, sim.known_hangar, 0.15),
                          (tls_bbox[0] - 0.5, tls_bbox[1] + 0.5),
                          floor=floor_or_known(found.floor_plane, sim.known_hangar) if cc.get("floor", False) else None,
                          floor_margin_m=cc.get("floor_margin_m", 0.01),
                          register={"floor": found.floor_plane} if cc.get("register", False) else None)
        if max_views:  # smoke test: random spread over the whole path, stop at max_views non-empty captures
            order = derive_rng(cfg, seed, cell, "select").permutation(len(path))[:max_views * 25]
        attempted, truncated, t_cap = 0, False, time.perf_counter()
        attempted_idx = []
        for i in order:
            if max_views and n_cap >= max_views:
                break
            if time_budget_s and time.perf_counter() - t_cap >= time_budget_s:
                truncated = True  # wall-clock cap on the capture loop; remaining path points are not captured
                break
            if not path[i].capturing:   # staging / transit point: the unit only passes here
                continue
            if path[i].t >= t_stop:     # execution stopped at a truth violation / simulator collision stop
                continue
            attempted += 1
            attempted_idx.append(int(i))
            q, v = path[i], vel[i]
            kind = "crane" if q.sensor_id.startswith("crane") else "ground"
            # one pose error per carrier stop, shared by every sensor on the carrier (rigid head / two-head bot)
            D = estimation.inject_pose_noise(q.pose, *sig[kind], rng_pose) @ np.linalg.inv(q.pose)
            for so in sensors_of.get(q.sensor_id, [{"id": q.sensor_id, "T": np.eye(4)}]):
                s = sens.setdefault(so["id"], sensors.Sensor(
                    spec, so["id"], seed=int(derive_rng(cfg, seed, cell, "sensor" + so["id"]).integers(2 ** 31))))
                c = sim.capture(s, q.pose @ so["T"], v, q.t, CAPTURE_MODE[mode], rng_cap,
                                cfg["sensor_modes"][spec.name]["incidence"]["dropout_above_deg"],
                                cfg["sensor_modes"][spec.name]["dropout_rate_frac"])
                if c is None:
                    skipped += 1
                    if getattr(sim, "last_blocked", False):   # simulator collision stop: stop here, record a failure
                        t_stop = min(t_stop, q.t)
                        if "simulator_collision_stop" not in failures:
                            failures.append("simulator_collision_stop")
                        break
                    continue
                view_cap[i] = view_cap[i] or is_view[i]
                truth = c.actual_pose                                   # simulator-only, logging
                c.pose = D @ c.pose
                if len(c.points_sensor):   # an empty capture carries no data; its true pose is taken at t, not mid-exposure
                    pose_err.append(float(np.linalg.norm(c.pose[:3, 3] - truth[:3, 3])))
                if len(c.points_sensor):
                    view_ne[i] = view_ne[i] or is_view[i]
                    n_cap += 1
                    n_cap_crane += kind == "crane"
                    n_cap_ground += kind == "ground"
                    sink.add(c, sig[kind])
        tls_ground_s = 0.0
        if cc.get("tls_in_cloud", {}).get("enabled", False):   # default off: nothing here runs and the cloud is unchanged
            tc = cc["tls_in_cloud"]
            result["tls_in_cloud"] = add_tls_to_cloud(
                sim, cfg, sink, next(e["stations"] for e in log if e["event"] == "search_coarse"), seed, cell,
                tc.get("spacing_mm_at_10m", 6.0), bg_tol_m=tc.get("background_tol_m", 0.05))
            gs = tc.get("ground_stations", {})
            if gs.get("enabled", False):   # extra ground RTC360 stations from SENSED points only (planner side), real dome time
                gp = tls_ground_stations.plan_ground_tls(found.points, sim.known_hangar,
                                                         **{k: v for k, v in gs.items() if k != "enabled"})
                result["tls_ground"] = {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in gp.items()
                                        if k not in ("settings",)}
                if len(gp["stations"]):
                    result["tls_ground"]["cloud"] = add_tls_to_cloud(
                        sim, cfg, sink, gp["stations"], seed, cell + ":tls_ground",
                        tls_ground_stations.SETTINGS[gp["dome_s"]], bg_tol_m=tc.get("background_tol_m", 0.05))
                tls_ground_s = float(gp["time_parallel_s"])   # shortcut: carriers work in parallel, before the camera path
                log.append({"event": "tls_ground", **result["tls_ground"]})
            log.append({"event": "tls_in_cloud", **result["tls_in_cloud"]})
        result["mission_failed"] = bool(failures)
        result["failure_reasons"] = list(failures)
        result["execution_stopped_at_s"] = None if math.isinf(t_stop) else float(t_stop)
        n_grounded_views = int((sep_plan or {}).get("n_views_lost_grounding", 0) or 0)
        reasons = [r for r, on in (("execution_stopped", not math.isinf(t_stop)),
                                   ("units_grounded", bool((sep_plan or {}).get("grounded_units"))),
                                   ("mission_time_cap", n_full > len(path)), ("wall_clock_budget", truncated),
                                   ("max_views", bool(max_views) and attempted < sum(q.capturing for q in path)),
                                   ("second_search_partial", second_search and bool(result.get("second_search_partial"))))
                   if on]
        if second_search:  # the cause of a partial search (e.g. search_budget) is kept in the reasons
            reasons += [f"search:{r}" for r in result.get("second_search_partial_reasons", [])]
        partial = bool(reasons)
        n_cloud = sink.finish(out / "cloud.ply")
        n_views = int(is_view.sum())
        # views the planner chose (before routing drops, grounding, caps): all_views_captured is judged against these
        _pe = next((e for e in reversed(log) if e["event"] == "plan"), {})
        n_views_planner = int(((_pe.get("coverage") or {}).get("n_views")) or n_views)
        view_idx_all = np.flatnonzero(is_view)
        attempted_set = set(attempted_idx)
        views_not_attempted = int(sum(i not in attempted_set for i in view_idx_all))
        views_captured = int(view_cap.sum())
        heads = head_kwargs(cfg, rule)
        pv = _Path(path)
        pv.view_idx = [int(i) for i in view_idx_all]
        pv.polylines = polylines
        safety = _safety_truth(sim.object_mesh, pv, cfg, heads, cfg["crane"]["min_clearance_m"], seed=seed) \
            if planner == "coverage" else None
        times_cfg = cfg["tests"]["T3_timing"]["serial_overhead_s"]
        serial = times_cfg["search"] + times_cfg["plan"] + times_cfg["register_base"]
        bat = battery.mission_battery(cfg, _unit_times(path))  # Rule 3: charge/swap stops lengthen the makespan
        result.update(n_captures=n_cap, n_skipped_collision=skipped, n_cloud_points=int(n_cloud),
                      path_time_s=path_time, serial_overhead_s=serial,
                      total_time_s=path_time + serial + ss_time + ss_replan + bat["added_time_s"] + tls_ground_s,
                      battery=battery.summary(bat),
                      time_terms_s={"path": path_time, "serial_search_plan_register": serial,
                                    "second_search_sweep_incl_planned_hoist": ss_time,
                                    "second_search_occupancy_replan_wall": ss_replan, "tls_ground_stations": tls_ground_s,
                                    "second_search_share_of_total": (ss_time + ss_replan) / max(
                                        path_time + serial + ss_time + ss_replan, 1e-9),
                                    "note": "hoist is 0 unless the sweep plan sets home_z; stop settle is inside path; "
                                            "no mid-run replan pass in this version"},
                      n_views_planned=n_views, n_views_captured=views_captured, n_views_not_attempted=views_not_attempted,
                      n_views_skipped_collision=int(n_views - views_captured - views_not_attempted),
                      n_path_points_per_view=(len(path) / n_views if n_views else None),
                      n_views_missed=int(n_views - views_captured), n_views_with_points=int(view_ne.sum()),
                      all_views_captured=bool(n_views and views_captured == n_views_planner),
                      n_views_planner=n_views_planner, n_views_lost_grounding=n_grounded_views,
                      grounded_units=list((sep_plan or {}).get("grounded_units", []) or []),
                      crop=sink.report(), safety_truth=safety,
                      peak_working_set_mb=score_run.peak_working_set_mb(),
                      n_attempted=attempted, n_path_points=sum(q.capturing for q in path), capture_truncated=truncated,
                      partial=partial, partial_reasons=reasons, n_planned_path_points=n_full_cap,
                      n_transit_points=sum(not q.capturing for q in path),
                      n_planned_crane=sum(q.capturing and q.sensor_id.startswith("crane") for q in path),
                      n_planned_ground=sum(q.capturing and q.sensor_id.startswith("ground") for q in path),
                      n_captured_crane=n_cap_crane, n_captured_ground=n_cap_ground,
                      time_is_full_path=not partial, planner=planner,
                      pose_err_mm={"mean": float(np.mean(pose_err) * 1000) if pose_err else None,
                                   "max": float(np.max(pose_err) * 1000) if pose_err else None,
                                   "sigma_t_mm_per_axis": {k: v_[0] * 1000 for k, v_ in sig.items()},
                                   "sigma_r_deg": {k: math.degrees(v_[1]) for k, v_ in sig.items()}},
                      pose_scenarios=scen, fleet={"carriers": len(fl["carriers"]), "crane_carriers": fl["n_crane"],
                                                  "ground_bots": fl["n_ground"],
                                                  "sensors": sum(len(c_["sensors"]) for c_ in fl["carriers"]),
                                                  "sensors_per_carrier": {c_["id"]: len(c_["sensors"]) for c_ in fl["carriers"]}},
                      ground_separation=separation_check(path, float(cfg["ground"].get("bot_separation_min_m", 1.0)),
                                                         polylines=polylines, speed_mps=float(cfg["crane"]["speed_mps"]["base"])),
                      unit_separation=unit_schedule.separation_report(
                          path, polylines, float(cfg["crane"]["speed_mps"]["base"]),
                          unit_envelope(cfg, sim.known_hangar, floor_or_known(found.floor_plane, sim.known_hangar)["c"]),
                          expected_units=[c_["id"] for c_ in fl["carriers"]],
                          **{k: v for k, v in (getattr(path, "separation", None) or {}).items() if v is not None}),
                      tracker_stop_overhead_s=tracker_stop_overhead_s(cfg, scen), placeholders=placeholders(cfg),
                      sensor_ids=sink.ids)
        if cfg.get("unit_separation", {}).get("enabled", False) and not result["unit_separation"]["ok"]:
            failures.append("separation_report_not_ok_at_run_end")   # C2: the flown path itself must pass too
            result["mission_failed"], result["failure_reasons"] = True, list(failures)
    else:
        estimation.write_ply(out / "cloud.ply", np.zeros((0, 3)), np.zeros(0, dtype=np.uint16))
    score = _bounded_score(out / "cloud.ply", sim.object_mesh, cfg, score_samples or cfg["scoring"]["samples"],
                           derive_rng(cfg, seed, cell, "score"), sim.entry.get("exclude_floor_contact", False), seed)
    score.update(second_search=bool(second_search))
    score.update({k: result[k] for k in ("object", "mode", "sensor_mode", "seed", "pose_scenario")})
    score["partial"] = result.get("partial", False)  # a capped/truncated score is not a full-mission score
    score["partial_reasons"] = result.get("partial_reasons", [])
    score["n_captures"] = result.get("n_captures")
    score["safety_truth"] = result.get("safety_truth")
    us_ = result.get("unit_separation")
    score["unit_separation"] = {"ok": us_["ok"], "pairs": us_["pairs"], "worst": us_["worst"], "rule": us_["rule"]} if us_ else None
    cr = result.get("crop") or {}
    score["floor_crop"] = {k: cr.get(k) for k in ("floor_crop", "floor_plane", "floor_margin_m", "n_removed_floor",
                                                  "n_stitched", "n_kept")} if cr else None
    # planner self-estimate on SENSED cells, after routing/gates dropped views (the pre-gate number is kept, labelled):
    # an upper bound on what the planner knows about, never a coverage score
    pe = next((e for e in log if e["event"] == "plan" and e.get("coverage")), None)
    score["covered_frac_planner"] = (pe.get("coverage_after_gate") or {}).get("covered_frac") if pe else None
    score["covered_frac_planner_pre_gate"] = pe["coverage"]["covered_frac"] if pe else None
    score["covered_frac_planner_note"] = "sensed-cell self-estimate after gates; upper bound, not a coverage score"
    score["time_terms_s"] = result.get("time_terms_s")
    score["n_planned_path_points"] = result.get("n_planned_path_points")
    result["score"] = score
    result["runtime_s"] = time.time() - t0
    result["peak_working_set_mb"] = score_run.peak_working_set_mb()
    log.append({"event": "capture_summary", **{k: result.get(k) for k in (
        "n_captures", "n_attempted", "n_planned_path_points", "n_path_points", "n_planned_crane", "n_planned_ground",
        "n_captured_crane", "n_captured_ground", "n_skipped_collision", "partial", "partial_reasons",
        "n_views_planned", "n_views_captured", "n_views_not_attempted", "n_views_skipped_collision",
        "peak_working_set_mb")}})
    log.append({"event": "done", "result": result})
    (out / "score.json").write_text(json.dumps(score, indent=1, default=_json), encoding="utf-8")
    result["output_dir"] = str(out)
    return result


def _json(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def build_parser():
    ap = argparse.ArgumentParser(description="Run the Small design prototype end to end.")
    ap.add_argument("--object", default="b787_10", dest="object_id")
    ap.add_argument("--mode", choices=["continuous", "stop_and_go"], default="continuous")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--sensor-mode", choices=sorted(SENSOR_MODES), default="motioncam")
    ap.add_argument("--max-views", type=int, default=None, help="cap captures (smoke tests)")
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--pose-scenario", default=None, help="one scenario for every carrier; default: config pose_assignment, else P1",
                    choices=["P0_perfect", "P1_tls_targets", "P2_tracker_stop_and_go", "P4_stress", "P5_tracker_continuous"])
    ap.add_argument("--max-rays", type=int, default=20000, help="pixel grid cap per capture")
    ap.add_argument("--tls-rays", type=int, default=150000)
    ap.add_argument("--score-samples", type=int, default=200000)
    ap.add_argument("--planner", choices=["grid", "coverage"], default="coverage")
    ap.add_argument("--time-budget-s", type=float, default=None, help="wall-clock cap on the capture loop")
    ap.add_argument("--mission-time-cap-s", type=float, default=None,
                    help="simulated mission-time cap; default none = full path")
    ap.add_argument("--crane-rule", choices=["head_clearance", "legacy"], default=None, help="default: config crane.head_clearance")
    ap.add_argument("--no-routing", dest="routing", action="store_false", default=None, help="straight lines between views (unsafe; diagnostics)")
    ap.add_argument("--no-truth-gate", dest="truth_gate", action="store_false", help="skip the truth-side route/eye gate")
    ap.add_argument("--second-search", dest="second_search", action="store_true", default=None,
                    help="crane sweep + frontier views (default: config second_search.enabled)")
    ap.add_argument("--no-second-search", dest="second_search", action="store_false")
    ap.add_argument("--search-ray-budget", type=int, default=None)
    ap.add_argument("--head-radius-m", type=float, default=None)
    ap.add_argument("--head-up-m", type=float, default=None)
    ap.add_argument("--head-down-m", type=float, default=None)
    ap.add_argument("--head-raise-max-m", type=float, default=None)
    ap.add_argument("--no-balance", dest="balance", action="store_false", help="keep equal-count unit split")
    ap.add_argument("--no-snap", dest="snap", action="store_false", help="use raw planner bbox views")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), dest="config_path")
    return ap


def main(argv=None) -> int:
    a = vars(build_parser().parse_args(argv))
    heads = ("head_radius_m", "head_up_m", "head_down_m", "head_raise_max_m")
    a["rule"] = {"crane_rule": a.pop("crane_rule"), **{k: a.pop(k) for k in heads}}  # None = config default
    r = run(**a)
    print(json.dumps({k: v for k, v in r.items() if k != "sensor_ids"}, indent=1, default=_json))
    if not r["found"]:
        return 2
    if r.get("mission_failed"):   # truth violation, simulator collision stop, or an unsafe/unseparated mission
        print("MISSION FAILED: " + ", ".join(r.get("failure_reasons", [])), file=sys.stderr)
        return 3
    return 0
