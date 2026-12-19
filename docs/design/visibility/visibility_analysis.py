#!/usr/bin/env python
"""Offline visibility-ceiling raycast study (design research only).

Ground truth (object meshes) is used HERE ONLY to measure what each carrier
could possibly see. Nothing in this file is autonomy code.

Run:  PYTHONPATH=<dir with embreex> python visibility_analysis.py [--help]
"""
import argparse, json, time, sys, os
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from trimesh.ray import ray_pyembree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
HANGAR = os.path.join(ROOT, "data", "official", "Hangar_model.stl")
B787 = os.path.join(ROOT, "data", "official", "b787_10.stl")

ap = argparse.ArgumentParser()
ap.add_argument("--max-incidence", type=float, default=60.0, help="deg")
ap.add_argument("--fine-rmin", type=float, default=0.3)
ap.add_argument("--fine-rmax", type=float, default=3.0, help="crane+ground sensor range, m")
ap.add_argument("--fine-halffov", type=float, default=30.0, help="cone half-angle deg")
ap.add_argument("--fixed-rmax", type=float, default=40.0)
ap.add_argument("--fixed-halffov", type=float, default=35.0)
ap.add_argument("--aircraft-samples", type=int, default=50000)
ap.add_argument("--synth-samples", type=int, default=10000)
ap.add_argument("--scales", type=float, nargs="+", default=[0.5, 1.0, 2.0, 4.0])
ap.add_argument("--deadline-min", type=float, default=15.0)
ap.add_argument("--only", nargs="*", default=None, help="run only these cases, e.g. L_shape@x2 (skips aircraft)")
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "visibility.json"))
A = ap.parse_args()
T0 = time.time()
DEADLINE = T0 + A.deadline_min * 60
rng = np.random.default_rng(A.seed)
COS_INC = np.cos(np.radians(A.max_incidence))
COS_FINE = np.cos(np.radians(A.fine_halffov))
COS_FIXED = np.cos(np.radians(A.fixed_halffov))

hangar = trimesh.load(HANGAR)

# ---------------------------------------------------------------- objects
def box(lo, hi):
    lo, hi = np.array(lo, float), np.array(hi, float)
    return (lo, hi)

def boxes_to_mesh(bs):
    ms = []
    for lo, hi in bs:
        m = trimesh.creation.box(extents=hi - lo)
        m.apply_translation((lo + hi) / 2)
        ms.append(m)
    return trimesh.util.concatenate(ms)

def sample_boxes(bs, n):
    """Area-weighted surface samples on the union of AABBs (interior faces dropped)."""
    faces = []  # (lo,hi,axis,sign,area)
    for bi, (lo, hi) in enumerate(bs):
        e = hi - lo
        for ax in range(3):
            o = [k for k in range(3) if k != ax]
            for sg in (-1, 1):
                faces.append((bi, ax, sg, e[o[0]] * e[o[1]]))
    areas = np.array([f[3] for f in faces])
    idx = rng.choice(len(faces), size=int(n * 1.6), p=areas / areas.sum())
    P, N = [], []
    for fi in idx:
        bi, ax, sg, _ = faces[fi]
        lo, hi = bs[bi]
        p = lo + rng.random(3) * (hi - lo)
        p[ax] = hi[ax] if sg > 0 else lo[ax]
        nn = np.zeros(3); nn[ax] = sg
        P.append(p); N.append(nn)
    P, N = np.array(P), np.array(N)
    keep = np.ones(len(P), bool)
    for bj, (lo, hi) in enumerate(bs):  # drop points buried in another box
        inside = np.all((P > lo + 1e-6) & (P < hi - 1e-6), axis=1)
        keep &= ~inside
    # points lying on a face shared inside another box's closed volume with opposite touching face
    P, N = P[keep], N[keep]
    return P[:n], N[:n]

def synth(kind, s):
    t = 0.05 * s
    if kind == "small_cube":
        bs = [box([-.25*s, -.25*s, 0], [.25*s, .25*s, .5*s])]
    elif kind == "flat_plate":
        bs = [box([-s, -.75*s, 0], [s, .75*s, .05*s])]
    elif kind == "tall_pole":
        bs = [box([-.2*s, -.2*s, 0], [.2*s, .2*s, 3*s])]
    elif kind == "hollow_open_top":  # box shell, open top
        a, h = .75*s, 1.0*s
        bs = [box([-a, -a, 0], [a, a, t]),
              box([-a, -a, 0], [-a+t, a, h]), box([a-t, -a, 0], [a, a, h]),
              box([-a, -a, 0], [a, -a+t, h]), box([-a, a-t, 0], [a, a, h])]
    elif kind == "hollow_side_cave":  # roofed shell open on +x side, raised floor plate
        a, h = .75*s, 1.0*s
        bs = [box([-a, -a, 0], [a, a, t]), box([-a, -a, h-t], [a, a, h]),
              box([-a, -a, 0], [-a+t, a, h]),
              box([-a, -a, 0], [a, -a+t, h]), box([-a, a-t, 0], [a, a, h])]
    elif kind == "table_overhang":  # plate on 4 legs, gap 0.3*s underneath
        g_, w = .3*s, .08*s
        bs = [box([-.8*s, -.5*s, g_], [.8*s, .5*s, g_+.08*s]),
              box([-.8*s, -.5*s, 0], [-.8*s+w, -.5*s+w, g_]), box([.8*s-w, -.5*s, 0], [.8*s, -.5*s+w, g_]),
              box([-.8*s, .5*s-w, 0], [-.8*s+w, .5*s, g_]), box([.8*s-w, .5*s-w, 0], [.8*s, .5*s, g_])]
    elif kind == "L_shape":
        bs = [box([-s, -.4*s, 0], [s, .4*s, .4*s]), box([-s, -.4*s, 0], [-.2*s, 1.6*s, .4*s]),
              box([-s, -.4*s, .4*s], [-.6*s, .4*s, 1.2*s])]
    else:
        raise ValueError(kind)
    return bs

KINDS = ["small_cube", "flat_plate", "tall_pole", "hollow_open_top", "hollow_side_cave", "L_shape", "table_overhang"]

# ---------------------------------------------------------------- poses
def look(pos, d):
    return np.asarray(pos, float), np.asarray(d, float) / np.linalg.norm(d)

def dir_from(az_deg, pitch_deg):
    a, p = np.radians(az_deg), np.radians(pitch_deg)
    return np.array([np.cos(p)*np.cos(a), np.cos(p)*np.sin(a), np.sin(p)])

def fixed_poses(c):
    P = []
    for x in (-30, -10, 10, 30):
        for y in (-18, 18):
            P.append(("ceiling", [x, y, 24.0], [0, 0, -1]))
    for x in (-27, -9, 9, 27):
        for y in (-35.5, 35.5):
            P.append(("wall_mid", [x, y, 10.0], c - np.array([x, y, 10.0])))
    for y in (-18, 18):
        for x in (-39.5, 39.5):
            P.append(("wall_low", [x, y, 2.0], c - np.array([x, y, 2.0])))
    return [(g, *look(p, d)) for g, p, d in P]

def make_poses(bmin, bmax, P, spacing, obj_int, scene_int, kind_is_air):
    """Return dict carrier-> list of (group, pos, dir)."""
    c = (bmin + bmax) / 2
    margin = 3.0 if kind_is_air else 1.2
    xs = np.arange(bmin[0]-margin, bmax[0]+margin+1e-9, spacing)
    ys = np.arange(bmin[1]-margin, bmax[1]+margin+1e-9, spacing)
    G = np.array([(x, y) for x in xs for y in ys])
    # local top of object around each cell (5-point max of downward hits)
    def top(xy):
        t = np.zeros(len(xy))
        for dx, dy in [(0, 0), (spacing/2, 0), (-spacing/2, 0), (0, spacing/2), (0, -spacing/2)]:
            o = np.c_[xy[:, 0]+dx, xy[:, 1]+dy, np.full(len(xy), bmax[2]+5)]
            L, ir, _ = obj_int.intersects_location(o, np.tile([0, 0, -1.], (len(o), 1)), multiple_hits=False)
            if len(L):
                t[ir] = np.maximum(t[ir], L[:, 2])
        return t
    tp = top(G)
    cr = []
    for (x, y), t0 in zip(G, tp):
        outside = t0 < 1e-3
        for so in (0.8, 1.2, 2.0):
            z = t0 + so
            pos = np.array([x, y, z])
            cr.append(("crane_down", pos, np.array([0, 0, -1.])))
            for az in (0, 90, 180, 270):
                cr.append(("crane_obl40", pos, dir_from(az, -50)))
            if outside:
                inw = c[:2] - pos[:2]
                cr.append(("crane_obl65_inward", pos, dir_from(np.degrees(np.arctan2(inw[1], inw[0])), -25)))
    # ground: ring + floor grid
    gr = []
    pts_xy = P[:, :2] - c[:2]
    ang = np.degrees(np.arctan2(pts_xy[:, 1], pts_xy[:, 0]))
    rad = np.hypot(pts_xy[:, 0], pts_xy[:, 1])
    naz = 72 if kind_is_air else 24
    edges = np.linspace(-180, 180, naz+1)
    for k in range(naz):
        m = (ang >= edges[k]) & (ang < edges[k+1])
        if not m.any():
            continue
        az = (edges[k] + edges[k+1]) / 2
        rmax = rad[m].max()
        for off in (1.0, 2.0):
            r = rmax + off
            for h in (0.4, 1.0, 2.0):
                pos = np.array([c[0]+r*np.cos(np.radians(az)), c[1]+r*np.sin(np.radians(az)), h])
                inward = az + 180
                gr.append((f"ground_ring_inward|{h}", pos, dir_from(inward, 0)))
                gr.append((f"ground_ring_up45|{h}", pos, dir_from(inward, 45)))
                gr.append((f"ground_ring_down45|{h}", pos, dir_from(inward, -45)))
    gg = []
    for x, y in G:
        for h in (0.4, 1.0, 2.0):
            pos = np.array([x, y, h])
            for az in (0, 90, 180, 270):
                gg.append((f"ground_grid_inward|{h}", pos, dir_from(az, 0)))
                gg.append((f"ground_grid_up45|{h}", pos, dir_from(az, 45)))
                gg.append((f"ground_grid_down45|{h}", pos, dir_from(az, -45)))
            gg.append((f"ground_grid_up90|{h}", pos, np.array([0, 0, 1.])))
    return cr, gr, gg

def clearance_ok(poses, scene_int, obj_int, need_cable):
    if not poses:
        return []
    pos = np.array([p[1] for p in poses])
    ok = np.ones(len(pos), bool)
    for ax in np.vstack([np.eye(3), -np.eye(3)]):
        L, ir, _ = scene_int.intersects_location(pos, np.tile(ax, (len(pos), 1)), multiple_hits=False)
        if len(L):
            d = np.linalg.norm(L - pos[ir], axis=1)
            ok[ir[d < 0.3]] = False
    if need_cable:  # crane hook needs the column above it free of object
        hit = obj_int.intersects_any(pos, np.tile([0, 0, 1.], (len(pos), 1)))
        ok &= ~hit
    return [p for p, k in zip(poses, ok) if k]

# ---------------------------------------------------------------- visibility
def visible(poses, S, Nrm, tree, scene_int, rmin, rmax, cosfov, cosinc=COS_INC, use_tree=True):
    """dict group -> bool vec of samples seen by >=1 pose of that group (batched ray casts)."""
    per = {}
    n = len(S)
    buf = {"o": [], "u": [], "r": [], "i": [], "g": []}
    cnt = [0]

    def flush():
        if not cnt[0]:
            return
        o = np.vstack(buf["o"]); u = np.vstack(buf["u"]); r = np.concatenate(buf["r"])
        i = np.concatenate(buf["i"]); g = np.concatenate(buf["g"])
        L, ir, _ = scene_int.intersects_location(o, u, multiple_hits=False)
        blocked = np.zeros(len(r), bool)
        if len(L):
            dh = np.linalg.norm(L - o[ir], axis=1)
            blocked[ir] = dh < r[ir] - (0.003 + 2e-4 * r[ir])
        for gi, name in enumerate(gnames):
            sel = (g == gi) & ~blocked
            if sel.any():
                per.setdefault(name, np.zeros(n, bool))[i[sel]] = True
        for k in buf:
            buf[k] = []
        cnt[0] = 0

    gnames = sorted({p[0] for p in poses})
    gid = {k: j for j, k in enumerate(gnames)}
    for g, pos, d in poses:
        if use_tree:
            idx = np.array(tree.query_ball_point(pos, rmax), dtype=int)
        else:
            idx = np.arange(n)
        if idx.size and g in per:
            idx = idx[~per[g][idx]]
        if idx.size == 0:
            continue
        v = S[idx] - pos
        r = np.linalg.norm(v, axis=1)
        u = v / np.maximum(r[:, None], 1e-9)
        m = (r >= rmin) & (r <= rmax) & (u @ d >= cosfov) & (-(u * Nrm[idx]).sum(1) >= cosinc)
        idx, u, r = idx[m], u[m], r[m]
        if idx.size == 0:
            continue
        buf["o"].append(np.tile(pos, (len(idx), 1))); buf["u"].append(u); buf["r"].append(r)
        buf["i"].append(idx); buf["g"].append(np.full(len(idx), gid[g]))
        cnt[0] += len(idx)
        if cnt[0] > 300000:
            flush()
    flush()
    return per
def area_frac(mask, sel):
    return float(mask[sel].sum() / max(sel.sum(), 1)) * 100.0

def analyse(name, mesh_obj, bs, S, Nrm, is_air):
    t_obj = time.time()
    scene = trimesh.util.concatenate([hangar, mesh_obj])
    scene_int = ray_pyembree.RayMeshIntersector(scene)
    obj_int = ray_pyembree.RayMeshIntersector(mesh_obj)
    # exclude floor-contact patch (unobservable by any carrier)
    contact = (S[:, 2] < 0.02) & (Nrm[:, 2] < -0.5)
    S, Nrm = S[~contact], Nrm[~contact]
    tree = cKDTree(S)
    bmin, bmax = S.min(0), S.max(0)
    c = (bmin + bmax) / 2
    ext = (bmax - bmin)
    spacing = float(np.clip(max(ext[0], ext[1]) / 20, 0.25, 3.0))
    tt = [time.time()]
    cr, gr, gg = make_poses(bmin, bmax, S, spacing, obj_int, scene_int, is_air)
    fx = fixed_poses(c)
    n_fx_all = len(fx)
    fx_ok = clearance_ok(fx, scene_int, obj_int, False)
    cr_n0, gr_n0, gg_n0 = len(cr), len(gr), len(gg)
    cr = clearance_ok(cr, scene_int, obj_int, True)
    gr = clearance_ok(gr, scene_int, obj_int, False)
    gg = clearance_ok(gg, scene_int, obj_int, False)
    tt.append(time.time())
    F = visible(fx_ok, S, Nrm, tree, scene_int, 1.0, A.fixed_rmax, COS_FIXED, use_tree=False)
    tt.append(time.time())
    C = visible(cr, S, Nrm, tree, scene_int, A.fine_rmin, A.fine_rmax, COS_FINE)
    tt.append(time.time())
    GRh = visible(gr, S, Nrm, tree, scene_int, A.fine_rmin, A.fine_rmax, COS_FINE)
    GGh = visible(gg, S, Nrm, tree, scene_int, A.fine_rmin, A.fine_rmax, COS_FINE)
    def merge(dh):
        o = {}
        for k, v in dh.items():
            b = k.split("|")[0]
            o[b] = o.get(b, np.zeros(len(v), bool)) | v
        return o
    GR, GG = merge(GRh), merge(GGh)
    tt.append(time.time())
    n = len(S)
    z0 = np.zeros(n, bool)
    def U(*ds):
        m = z0.copy()
        for d in ds:
            for v in d.values():
                m |= v
        return m
    f, cc, grm, ggm = U(F), U(C), U(GR), U(GG)
    gall = grm | ggm
    cdown = C.get("crane_down", z0)
    cobl = U({k: v for k, v in C.items() if k != "crane_down"})
    cf = f | cc
    allm = cf | gall
    cls = {"all": np.ones(n, bool),
           "top(nz>0.5)": Nrm[:, 2] > 0.5,
           "side(|nz|<=0.5)": np.abs(Nrm[:, 2]) <= 0.5,
           "underside(nz<-0.5)": Nrm[:, 2] < -0.5}
    out = {"n_samples": int(n), "bbox_min": bmin.round(3).tolist(), "bbox_max": bmax.round(3).tolist(),
           "pose_spacing_m": spacing,
           "poses": {"fixed": [len(fx_ok), n_fx_all], "crane": [len(cr), cr_n0], "ground_ring": [len(gr), gr_n0],
                     "ground_grid": [len(gg), gg_n0]},
           "class_share_pct": {k: round(float(v.sum()/n*100), 1) for k, v in cls.items()},
           "coverage_pct": {}}
    for k, sel in cls.items():
        if sel.sum() == 0:
            continue
        out["coverage_pct"][k] = {
            "fixed": area_frac(f, sel), "crane": area_frac(cc, sel),
            "crane_down_only": area_frac(cdown, sel), "crane_oblique_only": area_frac(cobl, sel),
            "ground_ring": area_frac(grm, sel), "ground_grid": area_frac(ggm, sel), "ground_all": area_frac(gall, sel),
            "crane+fixed": area_frac(cf, sel), "crane+fixed+ground": area_frac(allm, sel),
            "ground_add_over_crane+fixed_pp": area_frac(allm, sel) - area_frac(cf, sel),
            "ring_add_over_crane+fixed_pp": area_frac(cf | grm, sel) - area_frac(cf, sel),
            "crane_add_over_fixed_pp": area_frac(cf, sel) - area_frac(f, sel),
            "ground_only_samples": int((gall & ~cf & sel).sum()),
            "unseen_by_any_pct": 100 - area_frac(allm, sel),
        }
    # ablation: ground height / direction (ring+grid), additive over crane+fixed
    abl = {}
    allg = {}
    for d in (GR, GG):
        for g, v in d.items():
            allg[g] = v
    # re-run per height requires heights; derive from poses
    ph = {}
    for dct, pl in ((GR, gr), (GG, gg)):
        pass
    out["ground_group_alone_pct_all"] = {g: round(float(v.sum()/n*100), 2) for g, v in sorted(allg.items())}
    out["ground_group_add_over_crane+fixed_pp_all"] = {
        g: round(float(((v & ~cf).sum())/n*100), 2) for g, v in sorted(allg.items())}
    out["crane_group_alone_pct_all"] = {g: round(float(v.sum()/n*100), 2) for g, v in sorted(C.items())}
    out["fixed_group_alone_pct_all"] = {g: round(float(v.sum()/n*100), 2) for g, v in sorted(F.items())}
    # height ablation (from tagged groups)
    hs = {}
    for h in (0.4, 1.0, 2.0):
        V = np.zeros(n, bool)
        for dd in (GRh, GGh):
            for k, v in dd.items():
                if k.endswith("|" + str(h)):
                    V |= v
        hs[str(h)] = {"alone_pct": round(float(V.sum()/n*100), 2),
                      "add_over_crane+fixed_pp": round(float((V & ~cf).sum()/n*100), 2)}
    out["ground_by_height"] = hs
    out["gate_ground_adds_ge_5pp_total"] = bool(out["coverage_pct"]["all"]["ground_add_over_crane+fixed_pp"] >= 5.0)
    if "underside(nz<-0.5)" in out["coverage_pct"]:
        out["gate_ground_adds_ge_5pp_underside"] = bool(
            out["coverage_pct"]["underside(nz<-0.5)"]["ground_add_over_crane+fixed_pp"] >= 5.0)
    out["timing_s"] = {k: round(b-a,1) for k,a,b in zip(['mkposes+clear','fixed','crane','ground'], tt[:-1], tt[1:])}
    print(out['timing_s'])
    out["seconds"] = round(time.time() - t_obj, 1)
    print(f"[{time.time()-T0:6.0f}s] {name}: n={n} cf={area_frac(cf,cls['all']):.1f}% +g={area_frac(allm,cls['all']):.1f}% "
          f"poses fx{len(fx_ok)} cr{len(cr)} gr{len(gr)} gg{len(gg)} ({out['seconds']}s)", flush=True)
    return out

def main():
    results = {"config": {k: v for k, v in vars(A).items() if k != "out"}, "objects": {}, "status": "complete"}
    # aircraft
    air = trimesh.load(B787)
    S, fi = trimesh.sample.sample_surface(air, A.aircraft_samples, seed=A.seed)
    if A.only is None:
        results["objects"]["b787_10"] = analyse("b787_10", air, None, S, air.face_normals[fi], True)
    for sc in A.scales:
        for kind in KINDS:
            if time.time() > DEADLINE:
                results["status"] = "TIME CAP HIT: remaining objects skipped"
                break
            if A.only is not None and f"{kind}@x{sc:g}" not in A.only:
                continue
            bs = synth(kind, sc)
            mesh = boxes_to_mesh(bs)
            S, N = sample_boxes(bs, A.synth_samples)
            key = f"{kind}@x{sc:g}"
            try:
                results["objects"][key] = analyse(key, mesh, bs, S, N, False)
            except Exception as e:
                results["objects"][key] = {"error": repr(e)}
                print("ERR", key, repr(e), flush=True)
            results["elapsed_s"] = round(time.time() - T0, 1)
            results["status"] = "partial (in progress)"
            json.dump(results, open(A.out, "w"), indent=1)
    results["elapsed_s"] = round(time.time() - T0, 1)
    if results["status"].startswith("partial"):
        results["status"] = "complete"
    with open(A.out, "w") as fh:
        json.dump(results, fh, indent=1)
    print("wrote", A.out, results["elapsed_s"], "s")

main()




