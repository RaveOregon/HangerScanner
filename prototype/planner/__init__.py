"""Small planner: search from captures and plan crane/ground views.

Consumes simulated captures and the known hangar only. It never sees object
geometry and never reads Capture.actual_pose (simulator truth).

Capture: any object or dict with sensor_id, points_sensor (Nx3), pose (4x4
estimated; "estimated_pose" also accepted), timestamp, sensor_type.
Hangar: any object or dict with bounds_min / bounds_max (3,) in metres.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

import numpy as np

STANDOFFS = (0.4, 1.0, 2.0)

# shortcut: fixed layout, no optimisation; revisit if Small is re-sized.
CANONICAL_SMALL = (
    [("tls0", "tls", "search")]
    + [(f"crane{i}", "fine", "crane") for i in range(2)]
    + [(f"ground{i}", "fine", "ground") for i in range(4)]
    + [("tracker0", "tracker", "crane")]
)


def _get(obj, *names):
    for n in names:
        if isinstance(obj, dict):
            if n in obj:
                return obj[n]
        elif hasattr(obj, n):
            return getattr(obj, n)
    raise KeyError(names[0])


def _hangar_bounds(hangar):
    lo = np.asarray(_get(hangar, "bounds_min"), float)
    hi = np.asarray(_get(hangar, "bounds_max"), float)
    return lo, hi


def capture_world_points(capture) -> np.ndarray:
    """Capture points in world frame using the ESTIMATED pose only."""
    pts = np.asarray(_get(capture, "points_sensor"), float).reshape(-1, 3)
    pose = np.asarray(_get(capture, "pose", "estimated_pose"), float)
    return pts @ pose[:3, :3].T + pose[:3, 3]


def look_at(eye, target, up=(0.0, 0.0, 1.0)) -> np.ndarray:
    """4x4 pose with +z forward (sensor boresight), x right, y down-ish."""
    eye = np.asarray(eye, float)
    z = np.asarray(target, float) - eye
    z /= np.linalg.norm(z)
    up = np.asarray(up, float)
    if abs(z @ up) > 0.999:
        up = np.array([1.0, 0.0, 0.0])
    x = np.cross(z, up)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, y, z, eye
    return T


@dataclass
class SearchResult:
    points: np.ndarray
    bbox_min: np.ndarray
    bbox_max: np.ndarray
    station_ids: np.ndarray | None = None   # per point: index of the TLS station whose scan measured it (sensor data)
    station_pos: np.ndarray | None = None   # (S,3) estimated station positions those indices refer to
    floor_plane: dict | None = None         # z = a*x + b*y + c fitted to live TLS floor returns (sensor data)

    @property
    def found(self) -> bool:
        return len(self.points) > 0

    @property
    def centroid(self) -> np.ndarray:
        return self.points.mean(axis=0)


@dataclass
class ViewPose:
    unit: str  # "crane" or "ground"
    standoff: float
    pose: np.ndarray
    sensor_id: str = ""
    kind: str = "side"  # "top", "side" or "underside"


@dataclass
class PathPoint:
    t: float
    pose: np.ndarray
    sensor_id: str
    capturing: bool
    standoff: float


@dataclass
class SmallPlanner:
    hangar: object
    floor_tol: float = 0.05  # drop points this close to floor
    wall_margin: float = 0.15  # drop points this close to walls/ceiling
    voxel: float = 0.25  # clustering grid
    min_cluster_points: int = 20
    fov_half_deg: float = 30.0
    ground_sensor_z: float = 0.2  # sensor height on a low bot
    travel_speed: float = 0.5  # m/s, both units
    capture_rate_hz: float = 2.0  # continuous mode sample rate
    dwell_s: float = 2.0  # stop-and-go dwell per view (crane views; ground too when ground_dwell_s is None)
    ground_dwell_s: float | None = None  # dwell per ground view; None = dwell_s
    layout: list = field(default_factory=lambda: list(CANONICAL_SMALL))

    # ---- search / foreground -------------------------------------------
    def extract_foreground(self, captures) -> SearchResult:
        """Largest voxel-connected cluster of non-hangar points."""
        lo, hi = _hangar_bounds(self.hangar)
        chunks = [capture_world_points(c) for c in captures]
        pts = np.vstack(chunks) if chunks else np.empty((0, 3))
        pts = pts[np.isfinite(pts).all(axis=1)]
        keep = np.ones(len(pts), bool)
        keep &= pts[:, 2] > lo[2] + self.floor_tol
        keep &= pts[:, 2] < hi[2] - self.wall_margin
        keep &= (pts[:, :2] > lo[:2] + self.wall_margin).all(axis=1)
        keep &= (pts[:, :2] < hi[:2] - self.wall_margin).all(axis=1)
        pts = pts[keep]
        empty = SearchResult(np.empty((0, 3)), np.zeros(3), np.zeros(3))
        if len(pts) == 0:
            return empty
        vox = np.floor(pts / self.voxel).astype(int)
        uniq, inv = np.unique(vox, axis=0, return_inverse=True)
        inv = inv.ravel()
        index = {tuple(v): i for i, v in enumerate(uniq)}
        parent = list(range(len(uniq)))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        offs = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                for dz in (-1, 0, 1) if (dx, dy, dz) != (0, 0, 0)]
        for v, i in index.items():
            for o in offs:
                j = index.get((v[0] + o[0], v[1] + o[1], v[2] + o[2]))
                if j is not None:
                    parent[find(i)] = find(j)
        roots = np.array([find(i) for i in range(len(uniq))])[inv]
        labels, counts = np.unique(roots, return_counts=True)
        best = labels[np.argmax(counts)]
        if counts.max() < self.min_cluster_points:
            return empty
        obj = pts[roots == best]
        return SearchResult(obj, obj.min(axis=0), obj.max(axis=0))

    # ---- layout --------------------------------------------------------
    def canonical_layout(self) -> list[dict]:
        return [dict(sensor_id=s, kind=k, unit=u) for s, k, u in self.layout]

    # ---- view poses ----------------------------------------------------
    def _swath(self, d: float) -> float:
        return 2.0 * d * math.tan(math.radians(self.fov_half_deg))

    @staticmethod
    def _stations(lo: float, hi: float, swath: float) -> np.ndarray:
        n = max(1, math.ceil((hi - lo) / swath))
        return lo + (np.arange(n) + 0.5) * (hi - lo) / n

    def crane_views(self, found: SearchResult, standoffs=STANDOFFS) -> list[ViewPose]:
        """Top-down views: standoff d above the bbox top, two crane lanes."""
        lo, hi = found.bbox_min, found.bbox_max
        hlo, hhi = _hangar_bounds(self.hangar)
        out = []
        for d in standoffs:
            z = hi[2] + d
            if z > hhi[2] - self.wall_margin:
                continue  # crane cannot get that high
            sw = self._swath(d)
            lanes = np.array([lo[1] + 0.25 * (hi[1] - lo[1]),
                              lo[1] + 0.75 * (hi[1] - lo[1])])
            for k, y in enumerate(lanes):
                for x in self._stations(lo[0], hi[0], sw):
                    out.append(ViewPose("crane", d, look_at([x, y, z], [x, y, hi[2]]),
                                        f"crane{k}", "top"))
        return out

    def ground_views(self, found: SearchResult, standoffs=STANDOFFS) -> list[ViewPose]:
        """Four low bots: one per bbox side at standoff d, plus underside
        views (bot below the object, looking up) when clearance allows."""
        lo, hi = found.bbox_min, found.bbox_max
        mid = (lo + hi) / 2
        out = []
        zs = self.ground_sensor_z
        for d in standoffs:
            sw = self._swath(d)
            aim_z = max(zs, min(mid[2], hi[2]))
            sides = [
                ("ground0", lambda s: ([lo[0] - d, s, zs], [lo[0], s, aim_z]), (lo[1], hi[1])),
                ("ground1", lambda s: ([hi[0] + d, s, zs], [hi[0], s, aim_z]), (lo[1], hi[1])),
                ("ground2", lambda s: ([s, lo[1] - d, zs], [s, lo[1], aim_z]), (lo[0], hi[0])),
                ("ground3", lambda s: ([s, hi[1] + d, zs], [s, hi[1], aim_z]), (lo[0], hi[0])),
            ]
            for sid, f, (a, b) in sides:
                for s in self._stations(a, b, sw):
                    eye, tgt = f(s)
                    out.append(ViewPose("ground", d, look_at(eye, tgt), sid, "side"))
            # underside: bot under footprint, sensor d below the lowest point
            if lo[2] - d >= zs:
                for x in self._stations(lo[0], hi[0], sw):
                    for y in self._stations(lo[1], hi[1], sw):
                        out.append(ViewPose("ground", d,
                                            look_at([x, y, lo[2] - d], [x, y, lo[2]]),
                                            "ground0", "underside"))
        return out

    def plan_views(self, found: SearchResult, standoffs=STANDOFFS) -> list[ViewPose]:
        if not found.found:
            return []
        return self.crane_views(found, standoffs) + self.ground_views(found, standoffs)

    def dwell_for(self, v: ViewPose) -> float:
        if v.unit == "ground" and self.ground_dwell_s is not None:
            return self.ground_dwell_s
        return self.dwell_s

    # ---- path output ---------------------------------------------------
    def plan_path(self, views: list[ViewPose], mode: str = "continuous",
                  start_time: float = 0.0) -> list[PathPoint]:
        """Timestamped path per sensor unit. Units run in parallel, so each
        sensor_id gets its own clock starting at start_time; result is
        sorted by time.

        continuous: sample along straight segments at capture_rate_hz while
        moving at travel_speed. stop_and_go: move, then dwell_s capturing.
        """
        if mode not in ("continuous", "stop_and_go"):
            raise ValueError(f"unknown mode {mode!r}")
        by_sensor: dict[str, list[ViewPose]] = {}
        for v in views:
            by_sensor.setdefault(v.sensor_id, []).append(v)
        out: list[PathPoint] = []
        for sid, vs in by_sensor.items():
            t = start_time
            prev = None
            for v in vs:
                dwell = self.dwell_for(v)
                p = v.pose[:3, 3]
                if prev is not None:
                    seg = float(np.linalg.norm(p - prev.pose[:3, 3]))
                    dt = seg / self.travel_speed
                    if mode == "continuous" and dt > 0:
                        n = max(1, int(dt * self.capture_rate_hz))
                        for i in range(1, n):
                            a = i / n
                            pose = prev.pose.copy()
                            pose[:3, 3] = (1 - a) * prev.pose[:3, 3] + a * p
                            out.append(PathPoint(t + a * dt, pose, sid, True, v.standoff))
                    t += dt
                if mode == "stop_and_go":
                    out.append(PathPoint(t, v.pose, sid, True, v.standoff))
                    t += dwell
                    out.append(PathPoint(t, v.pose, sid, True, v.standoff))
                else:
                    out.append(PathPoint(t, v.pose, sid, True, v.standoff))
                prev = v
        out.sort(key=lambda q: (q.t, q.sensor_id))
        return out

    @staticmethod
    def total_time(path: list[PathPoint]) -> float:
        return max((p.t for p in path), default=0.0) - min((p.t for p in path), default=0.0)


def unit_time(route: list[ViewPose], settle_s: float, speed: float, capture_s: float = 0.0) -> float:
    """Stop-and-go time of one unit visiting `route` in order: travel + (settle + capture) per view."""
    t = len(route) * (settle_s + capture_s)
    for a, b in zip(route, route[1:]):
        t += float(np.linalg.norm(b.pose[:3, 3] - a.pose[:3, 3])) / speed
    return t


def _nn_route(views: list[ViewPose]) -> list[ViewPose]:
    left = list(views)
    if not left:
        return []
    cur = left.pop(0)
    route = [cur]
    while left:
        pos = np.array([v.pose[:3, 3] for v in left])
        cur = left.pop(int(np.argmin(np.linalg.norm(pos - cur.pose[:3, 3], axis=1))))
        route.append(cur)
    return route


def balance_units(views: list[ViewPose], n_units: int, prefix: str, settle_s: float, speed: float,
                  capture_s: float = 0.0, axis: int = 0, max_iter: int = 200):
    """Assign views to `n_units` units so the slowest unit's estimated time is small.

    Views are cut into contiguous slabs along `axis` (keeps each unit's route local), then boundary
    views move from the slowest slab to a neighbour while the makespan drops. Each unit gets a
    nearest-neighbour route. Returns (routed views with sensor_id set, per-unit times in seconds).
    shortcut: greedy boundary moves, not an optimal partition; upgrade if the makespan gap stays large.
    """
    if not views:
        return [], []
    srt = sorted(views, key=lambda v: v.pose[axis, 3])
    n_units = max(1, min(n_units, len(srt)))
    cuts = [round(i * len(srt) / n_units) for i in range(n_units + 1)]  # equal-count start

    def times(c):
        return [unit_time(_nn_route(srt[c[i]:c[i + 1]]), settle_s, speed, capture_s) for i in range(n_units)]

    cur = times(cuts)
    step = max(1, len(srt) // (20 * n_units))
    for _ in range(max_iter):
        w = int(np.argmax(cur))
        best = None
        for nb in (w - 1, w + 1):
            if not 0 <= nb < n_units:
                continue
            c = list(cuts)
            if nb < w:
                c[w] = min(c[w] + step, c[w + 1] - 1)  # slowest slab gives its low end to the left neighbour
            else:
                c[w + 1] = max(c[w + 1] - step, c[w] + 1)
            if c == cuts:
                continue
            t = times(c)
            if max(t) < max(cur) - 1e-9 and (best is None or max(t) < max(best[1])):
                best = (c, t)
        if best is None:
            break
        cuts, cur = best
    out = []
    for u in range(n_units):
        for v in _nn_route(srt[cuts[u]:cuts[u + 1]]):
            out.append(dataclasses.replace(v, sensor_id=f"{prefix}{u}"))
    return out, cur
