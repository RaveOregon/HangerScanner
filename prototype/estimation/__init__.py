"""Estimation: pose-noise injection, stitching, binary PLY export, offline scoring.

Runtime path (inject_pose_noise, Stitcher, write_ply) never reads the object STL
or a capture's actual_pose. Only score_cloud may see ground-truth geometry, and
it is for offline evaluation.
"""
import numpy as np
from scipy.spatial import cKDTree

__all__ = ["inject_pose_noise", "Stitcher", "write_ply", "read_ply", "score_cloud"]


def _rotvec_to_matrix(v):
    th = np.linalg.norm(v)
    if th < 1e-12:
        return np.eye(3)
    k = v / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def inject_pose_noise(pose, sigma_t=0.0, sigma_r=0.0, rng=None):
    """Return a copy of a 4x4 pose with Gaussian translation (m) and rotation (rad) noise.

    The rotation error is applied in the world frame; translation is added in the world frame.
    """
    rng = np.random.default_rng() if rng is None else rng
    out = np.array(pose, dtype=float)
    out[:3, :3] = _rotvec_to_matrix(rng.normal(0.0, sigma_r, 3)) @ out[:3, :3]
    out[:3, 3] += rng.normal(0.0, sigma_t, 3)
    return out


def _get(cap, *names):
    for n in names:
        v = cap.get(n) if isinstance(cap, dict) else getattr(cap, n, None)
        if v is not None:
            return v
    raise KeyError(names[0])


class Stitcher:
    """Merges captures into one world cloud using ESTIMATED poses only.

    Captures are dicts or objects with sensor_id, points_sensor (Nx3) and an
    estimated pose (`pose_est`, `estimated_pose` or `pose`). actual_pose is never read.
    `refine(points_world, cloud_so_far, pose) -> pose` is an optional registration
    hook (e.g. ICP); the default trusts the estimated pose.
    """

    def __init__(self, refine=None, voxel=None):
        self.refine = refine
        self.voxel = voxel
        self._pts = []
        self._ids = []

    def add(self, capture):
        pts = np.asarray(_get(capture, "points_sensor"), dtype=float).reshape(-1, 3)
        pose = np.asarray(_get(capture, "pose_est", "estimated_pose", "pose"), dtype=float)
        sid = int(_get(capture, "sensor_id"))
        if self.refine is not None and self._pts:
            pose = np.asarray(self.refine(pts, self.cloud()[0], pose), dtype=float)
        self._pts.append(pts @ pose[:3, :3].T + pose[:3, 3])
        self._ids.append(np.full(len(pts), sid, dtype=np.uint16))

    def cloud(self):
        """Return (points Nx3, sensor_ids N)."""
        if not self._pts:
            return np.zeros((0, 3)), np.zeros(0, dtype=np.uint16)
        pts, ids = np.vstack(self._pts), np.concatenate(self._ids)
        if self.voxel:
            _, idx = np.unique(np.floor(pts / self.voxel).astype(np.int64), axis=0, return_index=True)
            pts, ids = pts[idx], ids[idx]
        return pts, ids

    def stitch(self, captures):
        for c in captures:
            self.add(c)
        return self.cloud()


_PLY_DTYPE = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("sensor_id", "<u2")])


def write_ply(path, points, sensor_ids):
    """Write a binary little-endian PLY with float32 xyz and uint16 sensor_id."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    ids = np.asarray(sensor_ids)
    if len(ids) != len(points):
        raise ValueError("sensor_ids length must match points")
    rec = np.empty(len(points), dtype=_PLY_DTYPE)
    rec["x"], rec["y"], rec["z"] = points[:, 0], points[:, 1], points[:, 2]
    rec["sensor_id"] = ids
    header = (
        "ply\nformat binary_little_endian 1.0\n"
        f"element vertex {len(points)}\n"
        "property float x\nproperty float y\nproperty float z\n"
        "property ushort sensor_id\nend_header\n"
    )
    with open(path, "wb") as f:
        f.write(header.encode("ascii"))
        f.write(rec.tobytes())


def read_ply(path):
    """Read a PLY written by write_ply. Returns (points Nx3 float32, sensor_ids)."""
    with open(path, "rb") as f:
        data = f.read()
    end = data.index(b"end_header\n") + len(b"end_header\n")
    n = int([l for l in data[:end].decode("ascii").splitlines() if l.startswith("element vertex")][0].split()[2])
    rec = np.frombuffer(data, dtype=_PLY_DTYPE, count=n, offset=end)
    return np.stack([rec["x"], rec["y"], rec["z"]], axis=1), rec["sensor_id"].copy()


def sample_surface(mesh, n, rng=None):
    """Area-weighted uniform samples on a triangle mesh (needs .triangles, .area_faces)."""
    rng = np.random.default_rng(0) if rng is None else rng
    tri = np.asarray(mesh.triangles, dtype=float)
    area = np.asarray(mesh.area_faces, dtype=float)
    f = rng.choice(len(tri), size=n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    a, b, c = tri[f, 0], tri[f, 1], tri[f, 2]
    return a + u[:, None] * (b - a) + v[:, None] * (c - a)


def score_cloud(points, mesh, n_samples=100_000, tol_fine=0.003, tol_coarse=0.100, rng=None):
    """OFFLINE score against the ground-truth mesh (never call from the runtime path).

    Coverage = fraction of area-weighted surface samples with a cloud point within
    tol (cKDTree nearest neighbour). Also reports cloud-to-surface-sample error.
    """
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    samples = sample_surface(mesh, n_samples, rng)
    if len(points) == 0:
        return {"coverage_3mm": 0.0, "coverage_100mm": 0.0, "median_err_m": float("nan"),
                "n_points": 0, "n_samples": n_samples}
    d, _ = cKDTree(points).query(samples)
    return {
        "coverage_3mm": float(np.mean(d <= tol_fine)),
        "coverage_100mm": float(np.mean(d <= tol_coarse)),
        "median_err_m": float(np.median(d)),
        "n_points": int(len(points)),
        "n_samples": int(n_samples),
    }
