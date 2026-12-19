"""Sensor specs, noise, capture and motion models.

Sensor frame: +z forward (boresight), +x right, +y down. Poses are 4x4 numpy
arrays (sensor-to-world, metres). This module never reads object geometry: the
caller passes world points already produced by the simulator raycaster.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

SNAPSHOT_MOTION = "snapshot_motion"  # sensor keeps moving during the exposure
STOP_AND_GO = "stop_and_go"          # sensor is stationary during the exposure


@dataclass(frozen=True)
class SensorSpec:
    name: str
    sensor_type: str                      # e.g. "fine", "search", "tracker"
    fov_deg: tuple = (60.0, 45.0)         # (horizontal, vertical)
    range_m: tuple = (0.5, 3.0)           # (min, max) along the ray
    resolution: tuple = (640, 480)        # (nx, ny) pixels; caps points/capture
    noise_sigma_m: float = 0.0005         # Gaussian, along the ray
    exposure_s: float = 0.01              # motion window in snapshot_motion
    settle_s: float = 0.5                 # stop-and-go dwell before exposure
    timestamp_offset_s: float = 0.0       # stamp - true capture time
    assumption: bool = False              # True for candidate parameter sets

    def ray_directions(self) -> np.ndarray:
        """Unit rays (nx*ny, 3) of the pixel grid, sensor frame."""
        nx, ny = self.resolution
        th = np.tan(np.radians(self.fov_deg[0]) / 2)
        tv = np.tan(np.radians(self.fov_deg[1]) / 2)
        u = (np.arange(nx) + 0.5) / nx * 2 - 1
        v = (np.arange(ny) + 0.5) / ny * 2 - 1
        uu, vv = np.meshgrid(u * th, v * tv)
        d = np.stack([uu.ravel(), vv.ravel(), np.ones(uu.size)], axis=1)
        return d / np.linalg.norm(d, axis=1, keepdims=True)

    def observe(self, points_sensor: np.ndarray, rng: np.random.Generator):
        """Keep points in FOV and range, one (nearest) per pixel, add noise.

        Returns (points, index) where index maps back to the input rows.
        """
        p = np.asarray(points_sensor, float).reshape(-1, 3)
        r = np.linalg.norm(p, axis=1)
        z = p[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            ax = p[:, 0] / z / np.tan(np.radians(self.fov_deg[0]) / 2)
            ay = p[:, 1] / z / np.tan(np.radians(self.fov_deg[1]) / 2)
        ok = (z > 0) & (np.abs(ax) <= 1) & (np.abs(ay) <= 1) \
            & (r >= self.range_m[0]) & (r <= self.range_m[1])
        idx = np.flatnonzero(ok)
        if idx.size:
            nx, ny = self.resolution
            px = np.minimum(((ax[idx] + 1) / 2 * nx).astype(int), nx - 1)
            py = np.minimum(((ay[idx] + 1) / 2 * ny).astype(int), ny - 1)
            pix = py * nx + px
            order = np.lexsort((r[idx], pix))      # by pixel, then nearest first
            first = np.r_[True, pix[order][1:] != pix[order][:-1]]
            idx = np.sort(idx[order][first])
        q = p[idx]
        rr = r[idx][:, None]
        q = q + q / np.where(rr > 0, rr, 1) * rng.normal(0, self.noise_sigma_m, (len(idx), 1))
        return q, idx


@dataclass
class Capture:
    sensor_id: str
    points_sensor: np.ndarray             # Nx3, sensor frame
    pose: np.ndarray                      # ESTIMATED 4x4 sensor-to-world
    timestamp: float                      # stamp as reported by the sensor
    sensor_type: str
    actual_pose: np.ndarray = field(default=None, repr=False)  # simulator-only


def make_pose(R=None, t=(0.0, 0.0, 0.0)) -> np.ndarray:
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = R
    T[:3, 3] = t
    return T


def rot_z(a: float) -> np.ndarray:
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


@dataclass(frozen=True)
class ConstantAccelPose:
    """p(t) = p0 + v t + a t^2/2 ; yaw(t) = yaw_rate * t about world z, applied to R0."""
    pose0: np.ndarray
    velocity: tuple = (0.0, 0.0, 0.0)
    accel: tuple = (0.0, 0.0, 0.0)
    yaw_rate: float = 0.0

    def pose(self, t: float) -> np.ndarray:
        T = np.array(self.pose0, float)
        T[:3, 3] += np.asarray(self.velocity) * t + 0.5 * np.asarray(self.accel) * t * t
        T[:3, :3] = rot_z(self.yaw_rate * t) @ T[:3, :3]
        return T


class Sensor:
    def __init__(self, spec: SensorSpec, sensor_id: str, seed: int = 0):
        self.spec, self.sensor_id = spec, sensor_id
        self._seed = seed
        self._n = 0

    def _rng(self) -> np.random.Generator:
        # Deterministic per (seed, capture index), independent of call timing.
        rng = np.random.default_rng([self._seed, self._n])
        self._n += 1
        return rng

    def capture(self, world_points, trajectory: ConstantAccelPose, t: float,
                mode: str = STOP_AND_GO) -> Capture:
        """Capture visible world points (Mx3, from the simulator) at true time t.

        stop_and_go: all points seen from pose(t). snapshot_motion: the sensor
        moves through the exposure, point i is seen from pose(t + frac_i*exposure)
        (frac_i is deterministic, ordered by point index). Reported timestamp is
        t + timestamp_offset; the estimated pose is the trajectory pose at that
        stamp, so a nonzero offset gives a pose error of ~velocity * offset.
        """
        if mode not in (SNAPSHOT_MOTION, STOP_AND_GO):
            raise ValueError(f"unknown mode {mode!r}")
        s = self.spec
        rng = self._rng()
        w = np.asarray(world_points, float).reshape(-1, 3)
        wh = np.c_[w, np.ones(len(w))]
        if mode == STOP_AND_GO or len(w) == 0:
            actual = trajectory.pose(t)
            ps = (np.linalg.inv(actual) @ wh.T).T[:, :3]
        else:
            frac = (np.arange(len(w)) + 0.5) / len(w)
            # vectorised over points; pose0 is rigid, so inv(T) maps w to R^T (w - p)
            ts = t + frac * s.exposure_s
            T0 = np.asarray(trajectory.pose0, float)
            p_t = T0[:3, 3] + np.outer(ts, trajectory.velocity) + 0.5 * np.outer(ts * ts, trajectory.accel)
            cz, sz = np.cos(trajectory.yaw_rate * ts), np.sin(trajectory.yaw_rate * ts)
            Rz = np.zeros((len(ts), 3, 3))
            Rz[:, 0, 0], Rz[:, 0, 1], Rz[:, 1, 0], Rz[:, 1, 1], Rz[:, 2, 2] = cz, -sz, sz, cz, 1.0
            ps = np.einsum("nji,nj->ni", Rz @ T0[:3, :3], w - p_t)
            actual = trajectory.pose(t + 0.5 * s.exposure_s)
        pts, _ = s.observe(ps, rng)
        stamp = t + s.timestamp_offset_s
        est = trajectory.pose(stamp + (0.5 * s.exposure_s if mode == SNAPSHOT_MOTION else 0.0))
        return Capture(self.sensor_id, pts, est, stamp, s.sensor_type, actual)


def stop_and_go_duration(spec: SensorSpec, n_views: int, travel_s: float) -> float:
    """Total time for n views: travel between views plus settle + exposure at each."""
    return n_views * (spec.settle_s + spec.exposure_s) + max(n_views - 1, 0) * travel_s


# Candidate parameter sets. ASSUMPTIONS for design sweeps, NOT selections and
# not vendor datasheet values; replace with measured/datasheet numbers before use.
MOTIONCAM_LIKE = SensorSpec(
    name="motioncam_like", sensor_type="fine", fov_deg=(49.8, 37.2),
    range_m=(0.63, 1.574), resolution=(1680, 1200), noise_sigma_m=0.0001,
    exposure_s=0.002, settle_s=0.0, assumption=True)  # Photoneo MotionCam-3D Color M+, datasheet 2026-12-19
ZIVID_LIKE = SensorSpec(
    name="zivid_like", sensor_type="fine", fov_deg=(60.0, 40.0),
    range_m=(0.3, 2.0), resolution=(1944, 1200), noise_sigma_m=0.0003,
    exposure_s=0.15, settle_s=0.5, assumption=True)
CANDIDATES = {s.name: s for s in (MOTIONCAM_LIKE, ZIVID_LIKE)}
