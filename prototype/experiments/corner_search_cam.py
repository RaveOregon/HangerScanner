"""Fixed corner cameras that roughly find the object at t=0 (background subtraction + visual hull).

Each camera is a pinhole (default 3840x2160, HFOV 90 deg) near the eave in an upper corner. An image is RAYCAST from the
hangar mesh + object mesh with simple Lambert shading (ambient + one tilted overhead light, object-cast shadows, albedos
per surface, Gaussian pixel noise, a global gain change). The empty-hangar image (known map, no object) is the background.
Changed pixels -> connected blobs -> backprojected into a voxel visual hull (voxel in every camera's blob mask and in
front of the empty-hangar depth at that pixel). Box = hull AABB + margin. TRUTH (object mesh) is used only to render the
image and, after the fact, to score the box; it never picks the box.

    .venv/Scripts/python prototype/experiments/corner_search_cam.py --out prototype/experiments/results/corner_search_cam.json
One process; ~20 s of raycasting per camera per shape. Needs about 1.5 GB.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import integration as I  # noqa: E402

SHAPES = ["small_cube_x1", "flat_plate_x1", "table_overhang_x2", "L_shape_x2", "tall_pole_x2", "hollow_side_cave_x2"]
LIGHT = np.array([0.3, 0.1, 0.95]); LIGHT /= np.linalg.norm(LIGHT)
AMBIENT, KEY, HANGAR_ALB = 0.3, 0.7, 0.5
SIGMA_DN = 3.0          # pixel noise, grey levels of 255 (assumption: indoor, 8 MP, short exposure)
TILE = 1_000_000


class Cam:
    def __init__(self, pos, target, w=3840, h=2160, hfov=90.0):
        self.pos = np.asarray(pos, float); self.w, self.h = w, h
        self.t = math.tan(math.radians(hfov) / 2)
        self.f = np.asarray(target, float) - self.pos; self.f /= np.linalg.norm(self.f)
        self.r = np.cross(self.f, [0, 0, 1.0]); self.r /= np.linalg.norm(self.r)
        self.u = np.cross(self.r, self.f)

    def rays(self, a, b):
        k = np.arange(a, b)
        i, j = k % self.w, k // self.w
        x = (i + 0.5 - self.w / 2) / (self.w / 2) * self.t
        y = (self.h / 2 - (j + 0.5)) / (self.w / 2) * self.t
        d = self.f[None] + x[:, None] * self.r[None] + y[:, None] * self.u[None]
        return d / np.linalg.norm(d, axis=1)[:, None]

    def project(self, X):
        p = X - self.pos
        zc = p @ self.f
        ok = zc > 0.1
        zc = np.where(ok, zc, 1.0)
        i = (p @ self.r) / zc / self.t * (self.w / 2) + self.w / 2 - 0.5
        j = self.h / 2 - 0.5 - (p @ self.u) / zc / self.t * (self.w / 2)
        ok &= (i >= 0) & (i < self.w - 1) & (j >= 0) & (j < self.h - 1)
        return i, j, ok, np.linalg.norm(p, axis=1)

    def ifov(self):
        return 2 * self.t / self.w


def render_hits(cam, world, n_hang):
    """Raycast the whole frame. Returns depth (float32), normal-z-and-shade inputs: cos to light, is_object (uint8)."""
    n = cam.w * cam.h
    depth = np.zeros(n, np.float32); cosl = np.zeros(n, np.float32); isobj = np.zeros(n, bool)
    pos = np.zeros((n, 3), np.float32)
    for a in range(0, n, TILE):
        b = min(n, a + TILE)
        d = cam.rays(a, b)
        h = world.raycast(cam.pos, d, 400.0)
        ids = a + h.ray_ids
        depth[ids] = np.linalg.norm(h.positions - cam.pos, axis=1)
        nrm = world.mesh.face_normals[h.triangle_ids]
        nrm = nrm * np.where(np.einsum("ij,ij->i", nrm, d[h.ray_ids]) > 0, -1.0, 1.0)[:, None]  # face the camera
        cosl[ids] = np.clip(nrm @ LIGHT, 0, None)
        isobj[ids] = h.triangle_ids >= n_hang
        pos[ids] = h.positions
    return depth, cosl, isobj, pos


def shade(cosl, isobj, shadowed, obj_alb):
    alb = np.where(isobj, obj_alb, HANGAR_ALB)
    key = np.where(shadowed, 0.0, KEY * cosl)
    return 255.0 * alb * (AMBIENT + key)


def shadow_mask(pos, depth, obj_mesh, isobj):
    """Object-cast shadow on every hit point (hangar structure is not allowed to shade: the lights are inside)."""
    lo, hi = obj_mesh.bounds
    o = pos.astype(float) + LIGHT[None] * 1e-3
    # slab test against the object AABB first
    inv = 1.0 / LIGHT
    t1, t2 = (lo[None] - o) * inv[None], (hi[None] - o) * inv[None]
    tmin, tmax = np.minimum(t1, t2).max(1), np.maximum(t1, t2).min(1)
    cand = (depth > 0) & (tmax >= np.maximum(tmin, 0)) & ~isobj
    sh = np.zeros(len(pos), bool)
    idx = np.flatnonzero(cand)
    for a in range(0, len(idx), 200_000):
        s = idx[a:a + 200_000]
        sh[s] = obj_mesh.ray.intersects_any(o[s], np.tile(LIGHT, (len(s), 1)))
    return sh


def blobs(mask, min_px):
    lab, n = ndi.label(mask)
    if n == 0:
        return mask & False
    sizes = ndi.sum(mask, lab, np.arange(1, n + 1))
    keep = np.zeros(n + 1, bool); keep[1:] = sizes >= min_px
    return keep[lab]


def detect(cam, bg_gray, live_gray, rng, min_px=5):
    """Background subtraction on the image only. Gain normalised by the median ratio (global lighting change)."""
    g = float(np.median(live_gray / np.maximum(bg_gray, 1.0)))
    diff = live_gray - g * bg_gray
    thr = 4.0 * SIGMA_DN + 0.03 * g * bg_gray
    m = (np.abs(diff) > thr).reshape(cam.h, cam.w)
    m = ndi.binary_opening(m, structure=np.ones((2, 2), bool)) if min_px > 1 else m
    return blobs(m, min_px), g


def hull(cams, masks, depths, lo, hi, vox, zmax, dil_px=2):
    """Voxel visual hull. A voxel survives when, in every camera that sees it, it projects inside (a dilated) blob and
    in front of the empty-hangar depth. Voxels no camera sees are dropped."""
    xs = np.arange(lo[0] + vox / 2, hi[0], vox); ys = np.arange(lo[1] + vox / 2, hi[1], vox)
    zs = np.arange(vox / 2, zmax, vox)
    X = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1).reshape(-1, 3)
    keep = np.ones(len(X), bool); seen = np.zeros(len(X), bool)
    for cam, m, dep in zip(cams, masks, depths):
        i, j, ok, rng_ = cam.project(X)
        r_px = np.maximum(dil_px, 0.87 * vox / np.maximum(rng_ * cam.ifov(), 1e-6))   # voxel half-diagonal in pixels
        dist = ndi.distance_transform_edt(~m) if m.any() else np.full(m.shape, 1e9)
        ii, jj = np.clip(np.round(i).astype(int), 0, cam.w - 1), np.clip(np.round(j).astype(int), 0, cam.h - 1)
        inside = dist[jj, ii] <= r_px
        front = rng_ <= dep[jj, ii] + vox
        keep &= np.where(ok, inside & front, True)
        seen |= ok
    keep &= seen
    return X[keep], (len(xs), len(ys), len(zs))


def cluster_box(P, vox):
    if len(P) == 0:
        return None, 0
    ijk = np.round(P / vox).astype(int)
    lab_shape = ijk.max(0) - ijk.min(0) + 3
    grid = np.zeros(lab_shape, bool); grid[tuple((ijk - ijk.min(0) + 1).T)] = True
    lab, n = ndi.label(grid, structure=np.ones((3, 3, 3)))
    cnt = np.bincount(lab[grid])
    best = int(np.argmax(cnt[1:]) + 1)
    sel = lab[tuple((ijk - ijk.min(0) + 1).T)] == best
    Q = P[sel]
    return (Q.min(0) - vox / 2, Q.max(0) + vox / 2), n


def two_level_hull(cams, masks, depths, hangar_lo, hangar_hi, zmax):
    P, _ = hull(cams, masks, depths, hangar_lo, hangar_hi, 0.5, zmax)
    box, ncomp = cluster_box(P, 0.5)
    if box is None:
        return None, 0, 0
    lo = box[0] - 0.5; hi = box[1] + 0.5
    P2, _ = hull(cams, masks, depths, lo, hi, 0.1, min(zmax, hi[2]))
    box2, _ = cluster_box(P2, 0.1)
    return (box2 if box2 is not None else box), ncomp, len(P)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default="prototype/config/medium_h.json")
    ap.add_argument("--shapes", nargs="+", default=SHAPES)
    ap.add_argument("--albedos", type=float, nargs="+", default=[0.5, 0.2])   # object albedo; 0.5 = same as floor (worst)
    ap.add_argument("--gain", type=float, default=0.93)                       # global lighting change vs the background
    ap.add_argument("--hfov", type=float, default=90.0)
    ap.add_argument("--res", type=int, nargs=2, default=[3840, 2160])
    ap.add_argument("--zmax", type=float, default=8.0)
    ap.add_argument("--margin", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    cfg = I.load_config(a.config)
    rng = np.random.default_rng(a.seed)
    sim0 = I.Simulator(cfg, "small_cube_x1")
    hlo, hhi = sim0.known_hangar["bounds_min"], sim0.known_hangar["bounds_max"]
    zc = 22.0
    P1 = np.array([hlo[0] + 2.0, hlo[1] + 2.0, zc]); P2 = np.array([hhi[0] - 2.0, hhi[1] - 2.0, zc])
    for p in (P1, P2):
        print("camera", p, "clearance", round(float(sim0._empty.clearance(p, max_range=5, n_dirs=64)), 2), flush=True)
    cams = [Cam(P1, [0, 0, 0], *a.res, a.hfov), Cam(P2, [0, 0, 0], *a.res, a.hfov)]
    for c in cams:   # pixel footprint on the floor at hangar centre (perpendicular and along the ray, mm)
        rr = np.linalg.norm(c.pos - [0, 0, 0]); el = math.asin(c.pos[2] / rr)
        print("floor-centre range %.1f m, elevation %.1f deg, pixel %.1f mm across, %.1f mm along" % (
            rr, math.degrees(el), rr * c.ifov() * 1e3, rr * c.ifov() * 1e3 / math.sin(el)), flush=True)
    t0 = time.time()
    bg = []
    sim0w = sim0._empty
    for c in cams:
        dep, cosl, isobj, pos = render_hits(c, sim0w, sim0.world.n_hangar_faces)
        gray = shade(cosl, isobj, np.zeros(len(dep), bool), 0.0)
        bg.append((dep, gray.astype(np.float32)))
        # floor visible fraction of the hangar floor (truth-free map check)
    print("empty renders %.0f s" % (time.time() - t0), flush=True)
    xs, ys = np.meshgrid(np.arange(hlo[0] + 1, hhi[0], 2.0), np.arange(hlo[1] + 1, hhi[1], 2.0))
    G = np.c_[xs.ravel(), ys.ravel(), np.full(xs.size, 0.0)]
    seen = [c.project(G)[2] & (np.abs(c.project(G)[3] - 0) > 0) for c in cams]
    floor_cov = {"cam1": float(seen[0].mean()), "cam2": float(seen[1].mean()), "either": float((seen[0] | seen[1]).mean()),
                 "both": float((seen[0] & seen[1]).mean())}
    print("floor in view", floor_cov, flush=True)
    rows = []
    for obj in a.shapes:
        sim = I.Simulator(cfg, obj)
        olo, ohi = sim.object_mesh.bounds
        renders = []
        for c in cams:
            dep, cosl, isobj, pos = render_hits(c, sim.world, sim.world.n_hangar_faces)
            sh = shadow_mask(pos, dep, sim.object_mesh, isobj)
            renders.append((dep, cosl, isobj, sh, int(isobj.sum())))
        for alb in a.albedos:
            masks, deps, info = [], [], []
            for c, (dep, cosl, isobj, sh, nobj), (bdep, bgray) in zip(cams, renders, bg):
                live = shade(cosl, isobj, sh, alb) * a.gain + rng.normal(0, SIGMA_DN, len(dep))
                m, g = detect(c, bgray, live.astype(np.float32), rng)
                masks.append(m); deps.append(bdep.reshape(c.h, c.w))
                info.append({"object_px": nobj, "changed_px": int(m.sum()), "gain_est": round(g, 3)})
            r = {"object": obj, "object_albedo": alb, "gain": a.gain, "cams": info,
                 "true_size_m": (ohi - olo).round(3).tolist()}
            for name, idx in (("two", [0, 1]), ("one", [0])):
                box, ncomp, nvox = two_level_hull([cams[k] for k in idx], [masks[k] for k in idx], [deps[k] for k in idx],
                                                  hlo, hhi, a.zmax)
                if box is None:
                    r[name] = {"detected": False}
                    continue
                lo, hi = box[0] - a.margin, box[1] + a.margin
                lo[2] = max(lo[2], 0.0)
                inside = bool(((lo <= olo + 1e-6) & (hi >= ohi - 1e-6)).all())
                ov = np.clip(np.minimum(hi, ohi) - np.maximum(lo, olo), 0, None)
                r[name] = {"detected": True, "box_size_m": (hi - lo).round(2).tolist(), "contains_object": inside,
                           "object_inside_frac": round(float(np.prod(ov) / max(np.prod(ohi - olo), 1e-12)), 3),
                           "box_vol_over_object_bbox_vol": round(float(np.prod(hi - lo) / np.prod(ohi - olo)), 1),
                           "centre_err_m": round(float(np.linalg.norm((lo + hi) / 2 - (olo + ohi) / 2)), 2),
                           "hull_components": int(ncomp), "box_min": lo.round(2).tolist(), "box_max": hi.round(2).tolist()}
            rows.append(r)
            print(json.dumps(r), flush=True)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"cameras": [c.pos.tolist() for c in cams], "floor_in_view": floor_cov, "rows": rows},
                                      indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
