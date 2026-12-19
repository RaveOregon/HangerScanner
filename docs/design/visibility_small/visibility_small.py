#!/usr/bin/env python
"""Canonical Small layout visibility study (offline design analysis only).

Adapts docs/design/visibility/visibility_analysis.py (copied logic: synthetic
shapes, pose generators, clearance, ray test). Differences: per-pose hit sets
(needed for count-limited selection), count-limited greedy for Small
(1 TLS, 2 crane fine on one head, 4 ground fine), tracker line-of-sight check,
ground pose heights compared (0.4 m vs higher). Ground truth meshes are used
HERE ONLY to measure what carriers could see. Not autonomy code, not timing or
accuracy.

Run: .venv\\Scripts\\python.exe docs\\design\\visibility_small\\visibility_small.py
"""
import argparse, json, time, os
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from trimesh.ray import ray_pyembree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
HANGAR = os.path.join(ROOT, "data", "official", "Hangar_model.stl")
B787 = os.path.join(ROOT, "data", "official", "b787_10.stl")

ap = argparse.ArgumentParser()
ap.add_argument("--max-incidence", type=float, default=60.0)
ap.add_argument("--fine-rmin", type=float, default=0.3)
ap.add_argument("--fine-rmax", type=float, default=3.0)
ap.add_argument("--fine-halffov", type=float, default=30.0)
ap.add_argument("--fixed-rmax", type=float, default=40.0)
ap.add_argument("--fixed-halffov", type=float, default=35.0)
ap.add_argument("--tracker-rmax", type=float, default=30.0, help="assumed tracker LOS range, m")
ap.add_argument("--aircraft-samples", type=int, default=10000)
ap.add_argument("--synth-samples", type=int, default=10000)
ap.add_argument("--scales", type=float, nargs="+", default=[2.0, 4.0])
ap.add_argument("--kinds", nargs="+", default=["tall_pole", "hollow_side_cave", "L_shape", "table_overhang"])
ap.add_argument("--no-aircraft", action="store_true")
ap.add_argument("--deadline-min", type=float, default=15.0)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--out", default=os.path.join(HERE, "visibility_small.json"))
A = ap.parse_args()
T0 = time.time()
DEADLINE = T0 + A.deadline_min * 60
rng = np.random.default_rng(A.seed)
COS_INC = np.cos(np.radians(A.max_incidence))
COS_FINE = np.cos(np.radians(A.fine_halffov))
COS_FIXED = np.cos(np.radians(A.fixed_halffov))
hangar = trimesh.load(HANGAR)


class Timeout(Exception):
    pass


def chk():
    if time.time() > DEADLINE:
        raise Timeout()

# ------------------------------------------------ objects (copied from visibility_analysis.py)
def box(lo, hi):
    return (np.array(lo, float), np.array(hi, float))

def boxes_to_mesh(bs):
    ms = []
    for lo, hi in bs:
        m = trimesh.creation.box(extents=hi - lo)
        m.apply_translation((lo + hi) / 2)
        ms.append(m)
    return trimesh.util.concatenate(ms)

def sample_boxes(bs, n):
    faces = []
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
    for lo, hi in bs:
        keep &= ~np.all((P > lo + 1e-6) & (P < hi - 1e-6), axis=1)
    P, N = P[keep], N[keep]
    return P[:n], N[:n]

def synth(kind, s):
    t = 0.05 * s
    if kind == "tall_pole":
        return [box([-.2*s, -.2*s, 0], [.2*s, .2*s, 3*s])]
    if kind == "hollow_side_cave":
        a, h = .75*s, 1.0*s
        return [box([-a, -a, 0], [a, a, t]), box([-a, -a, h-t], [a, a, h]),
                box([-a, -a, 0], [-a+t, a, h]),
                box([-a, -a, 0], [a, -a+t, h]), box([-a, a-t, 0], [a, a, h])]
    if kind == "table_overhang":
        g_, w = .3*s, .08*s
        return [box([-.8*s, -.5*s, g_], [.8*s, .5*s, g_+.08*s]),
                box([-.8*s, -.5*s, 0], [-.8*s+w, -.5*s+w, g_]), box([.8*s-w, -.5*s, 0], [.8*s, -.5*s+w, g_]),
                box([-.8*s, .5*s-w, 0], [-.8*s+w, .5*s, g_]), box([.8*s-w, .5*s-w, 0], [.8*s, .5*s, g_])]
    if kind == "L_shape":
        return [box([-s, -.4*s, 0], [s, .4*s, .4*s]), box([-s, -.4*s, 0], [-.2*s, 1.6*s, .4*s]),
                box([-s, -.4*s, .4*s], [-.6*s, .4*s, 1.2*s])]
    raise ValueError(kind)

# ------------------------------------------------ poses (copied)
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

def make_poses(bmin, bmax, P, spacing, obj_int, is_air):
    c = (bmin + bmax) / 2
    margin = 3.0 if is_air else 1.2
    xs = np.arange(bmin[0]-margin, bmax[0]+margin+1e-9, spacing)
    ys = np.arange(bmin[1]-margin, bmax[1]+margin+1e-9, spacing)
    G = np.array([(x, y) for x in xs for y in ys])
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
            pos = np.array([x, y, t0 + so])
            cr.append(("crane_down", pos, np.array([0, 0, -1.])))
            for az in (0, 90, 180, 270):
                cr.append(("crane_obl40", pos, dir_from(az, -50)))
            if outside:
                inw = c[:2] - pos[:2]
                cr.append(("crane_obl65_inward", pos, dir_from(np.degrees(np.arctan2(inw[1], inw[0])), -25)))
    gr = []
    pts_xy = P[:, :2] - c[:2]
    ang = np.degrees(np.arctan2(pts_xy[:, 1], pts_xy[:, 0]))
    rad = np.hypot(pts_xy[:, 0], pts_xy[:, 1])
    naz = 72 if is_air else 24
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
    return cr, gr + gg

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
    if need_cable:
        ok &= ~obj_int.intersects_any(pos, np.tile([0, 0, 1.], (len(pos), 1)))
    return [p for p, k in zip(poses, ok) if k]

# ------------------------------------------------ per-pose visibility
def visible_per_pose(poses, S, Nrm, tree, scene_int, rmin, rmax, cosfov, use_tree=True):
    """list (one per pose) of int index arrays of samples seen by that pose."""
    n = len(S)
    hits = [[] for _ in poses]
    buf = {"o": [], "u": [], "r": [], "i": [], "p": []}
    cnt = [0]
    def flush():
        if not cnt[0]:
            return
        o = np.vstack(buf["o"]); u = np.vstack(buf["u"]); r = np.concatenate(buf["r"])
        i = np.concatenate(buf["i"]); p = np.concatenate(buf["p"])
        L, ir, _ = scene_int.intersects_location(o, u, multiple_hits=False)
        blocked = np.zeros(len(r), bool)
        if len(L):
            dh = np.linalg.norm(L - o[ir], axis=1)
            blocked[ir] = dh < r[ir] - (0.003 + 2e-4 * r[ir])
        ok = ~blocked
        # split by pose
        pp, ii = p[ok], i[ok]
        if len(pp):
            order = np.argsort(pp, kind="stable")
            pp, ii = pp[order], ii[order]
            cuts = np.flatnonzero(np.diff(pp)) + 1
            for seg_p, seg_i in zip(np.split(pp, cuts), np.split(ii, cuts)):
                hits[int(seg_p[0])].append(seg_i)
        for k in buf:
            buf[k] = []
        cnt[0] = 0
        chk()
    for pi, (g, pos, d) in enumerate(poses):
        idx = np.array(tree.query_ball_point(pos, rmax), dtype=int) if use_tree else np.arange(n)
        if idx.size == 0:
            continue
        v = S[idx] - pos
        r = np.linalg.norm(v, axis=1)
        u = v / np.maximum(r[:, None], 1e-9)
        m = (r >= rmin) & (r <= rmax) & (u @ d >= cosfov) & (-(u * Nrm[idx]).sum(1) >= COS_INC)
        idx, u, r = idx[m], u[m], r[m]
        if idx.size == 0:
            continue
        buf["o"].append(np.tile(pos, (len(idx), 1))); buf["u"].append(u); buf["r"].append(r)
        buf["i"].append(idx); buf["p"].append(np.full(len(idx), pi))
        cnt[0] += len(idx)
        if cnt[0] > 300000:
            flush()
    flush()
    return [np.concatenate(h) if h else np.zeros(0, int) for h in hits]

def height_of(g):
    return float(g.split("|")[1]) if "|" in g else None

def union(idxs, n):
    m = np.zeros(n, bool)
    for a in idxs:
        m[a] = True
    return m

def pct(m, sel):
    return round(float(m[sel].sum() / max(sel.sum(), 1)) * 100, 2)

def greedy(units, quotas, n):
    """units: list of (cls, idx_array, label). Joint greedy with per-class quotas.
    Returns covered mask and chosen list."""
    cov = np.zeros(n, bool)
    left = dict(quotas)
    chosen = []
    used = set()
    for _ in range(sum(quotas.values())):
        best, bg = None, 0
        for ui, (cls, idx, lab) in enumerate(units):
            if left.get(cls, 0) <= 0 or ui in used:
                continue
            gain = int((~cov[idx]).sum())
            if gain > bg:
                best, bg = ui, gain
        if best is None:
            break
        cls, idx, lab = units[best]
        cov[idx] = True
        used.add(best)
        left[cls] -= 1
        chosen.append({"class": cls, "pose": lab, "gain_pct": round(bg / n * 100, 2)})
    return cov, chosen

def crane_head_units(cr, cr_hits, n):
    """one unit per head position: best 2 view directions (2 crane fine sensors, one rigid head)."""
    by = {}
    for pi, (g, pos, d) in enumerate(cr):
        by.setdefault(tuple(np.round(pos, 3)), []).append(pi)
    units = []
    for key, pis in by.items():
        cov = np.zeros(n, bool)
        pick = []
        for _ in range(2):
            bp, bg = None, 0
            for pi in pis:
                if pi in pick:
                    continue
                gn = int((~cov[cr_hits[pi]]).sum())
                if gn > bg:
                    bp, bg = pi, gn
            if bp is None:
                break
            pick.append(bp); cov[cr_hits[bp]] = True
        if pick:
            units.append(("crane", np.flatnonzero(cov), f"head@{list(key)}"))
    return units

def los_fraction(stations, targets, scene_int, rmax):
    """bool matrix [station, target]: clear line within rmax (target points, tracker needs LOS to head target)."""
    M = np.zeros((len(stations), len(targets)), bool)
    for si, s in enumerate(stations):
        v = targets - s
        r = np.linalg.norm(v, axis=1)
        u = v / np.maximum(r[:, None], 1e-9)
        o = np.tile(s, (len(targets), 1))
        L, ir, _ = scene_int.intersects_location(o, u, multiple_hits=False)
        blk = np.zeros(len(targets), bool)
        if len(L):
            blk[ir] = np.linalg.norm(L - o[ir], axis=1) < r[ir] - 0.05
        M[si] = (r <= rmax) & ~blk
        chk()
    return M

# ------------------------------------------------ one case
def analyse(name, mesh_obj, S, Nrm, is_air, save):
    t_obj = time.time()
    res = {"stage": "start"}
    scene = trimesh.util.concatenate([hangar, mesh_obj])
    scene_int = ray_pyembree.RayMeshIntersector(scene)
    obj_int = ray_pyembree.RayMeshIntersector(mesh_obj)
    contact = (S[:, 2] < 0.02) & (Nrm[:, 2] < -0.5)
    S, Nrm = S[~contact], Nrm[~contact]
    tree = cKDTree(S)
    n = len(S)
    bmin, bmax = S.min(0), S.max(0)
    c = (bmin + bmax) / 2
    ext = bmax - bmin
    spacing = float(np.clip(max(ext[0], ext[1]) / 20, 0.25, 3.0))
    cls = {"all": np.ones(n, bool), "top": Nrm[:, 2] > 0.5, "side": np.abs(Nrm[:, 2]) <= 0.5,
           "underside": Nrm[:, 2] < -0.5}
    cls = {k: v for k, v in cls.items() if v.any()}
    res.update(n_samples=int(n), bbox_min=bmin.round(3).tolist(), bbox_max=bmax.round(3).tolist(),
               pose_spacing_m=spacing, class_share_pct={k: pct(v, np.ones(n, bool)) for k, v in cls.items()})
    res["stage"] = "poses"; save(res)
    cr, gd = make_poses(bmin, bmax, S, spacing, obj_int, is_air)
    fx = fixed_poses(c)
    n0 = (len(fx), len(cr), len(gd))
    fx = clearance_ok(fx, scene_int, obj_int, False)
    cr = clearance_ok(cr, scene_int, obj_int, True)
    gd = clearance_ok(gd, scene_int, obj_int, False)
    res["poses_ok_of_total"] = {"fixed": [len(fx), n0[0]], "crane": [len(cr), n0[1]], "ground": [len(gd), n0[2]]}
    res["stage"] = "fixed"; save(res); chk()
    Fh = visible_per_pose(fx, S, Nrm, tree, scene_int, 1.0, A.fixed_rmax, COS_FIXED, use_tree=False)
    Th = visible_per_pose(fx, S, Nrm, tree, scene_int, 1.0, A.fixed_rmax, -1.01, use_tree=False)  # 360 deg TLS
    res["stage"] = "crane"; save(res)
    Ch = visible_per_pose(cr, S, Nrm, tree, scene_int, A.fine_rmin, A.fine_rmax, COS_FINE)
    res["stage"] = "ground"; save(res)
    Gh = visible_per_pose(gd, S, Nrm, tree, scene_int, A.fine_rmin, A.fine_rmax, COS_FINE)
    res["stage"] = "analysis"
    hs = np.array([height_of(p[0]) for p in gd])
    gh_sets = {"0.4": [0.4], "1.0+2.0": [1.0, 2.0], "all": [0.4, 1.0, 2.0]}
    F = union(Fh, n); T = union(Th, n); C = union(Ch, n)
    G = {k: union([Gh[i] for i in np.flatnonzero(np.isin(hs, v))], n) for k, v in gh_sets.items()}
    # --- ceilings (union over every candidate pose; unlimited counts)
    ceil = {}
    combos = {"fixed_cone35": F, "tls_360": T, "crane": C,
              "ground_0.4": G["0.4"], "ground_1.0+2.0": G["1.0+2.0"], "ground_all": G["all"],
              "crane+fixed": C | F, "crane+tls360": C | T,
              "crane+ground_0.4": C | G["0.4"], "crane+ground_all": C | G["all"],
              "crane+fixed+ground_0.4": C | F | G["0.4"], "crane+fixed+ground_all": C | F | G["all"],
              "crane+tls360+ground_all": C | T | G["all"]}
    for k, m in combos.items():
        ceil[k] = {c_: pct(m, s) for c_, s in cls.items()}
    gains = {}
    for lab, a, b in (("ground_all_over_crane+fixed", C | F | G["all"], C | F),
                      ("ground_0.4_over_crane+fixed", C | F | G["0.4"], C | F),
                      ("ground_1.0+2.0_over_crane+fixed", C | F | G["1.0+2.0"], C | F),
                      ("ground_all_over_crane+tls360", C | T | G["all"], C | T),
                      ("crane+ground_all_minus_crane+fixed", C | G["all"], C | F),
                      ("crane+ground_0.4_minus_crane+fixed", C | G["0.4"], C | F),
                      ("fixed_over_crane+ground_all", C | F | G["all"], C | G["all"]),
                      ("ground_0.4_only_samples_vs_all_else", G["0.4"] & ~(C | F | G["1.0+2.0"]), np.zeros(n, bool))):
        gains[lab] = {c_: round(pct(a, s) - pct(b, s), 2) for c_, s in cls.items()}
    res["ceiling_pct"] = ceil
    res["gain_pp"] = gains
    res["stage"] = "greedy"; save(res); chk()
    # --- count-limited one-shot Small (static: 1 TLS, 1 crane head w/ 2 sensors, 4 ground bots)
    fu = [("fixed", np.asarray(Fh[i]), f"{fx[i][0]}@{np.round(fx[i][1],1).tolist()}") for i in range(len(fx))]
    cu = crane_head_units(cr, Ch, n)
    def gu(hlist):
        return [("ground", np.asarray(Gh[i]), f"{gd[i][0]}@{np.round(gd[i][1],2).tolist()}")
                for i in range(len(gd)) if hs[i] in hlist]
    one = {}
    sel_for_tracker = {}
    cfgs = {
        "crane+fixed": ({"crane": 1, "fixed": 1}, fu + cu),
        "crane+ground4_all": ({"crane": 1, "ground": 4}, cu + gu(gh_sets["all"])),
        "crane+ground4_0.4": ({"crane": 1, "ground": 4}, cu + gu([0.4])),
        "crane+ground4_1.0+2.0": ({"crane": 1, "ground": 4}, cu + gu([1.0, 2.0])),
        "small_full_all": ({"crane": 1, "fixed": 1, "ground": 4}, fu + cu + gu(gh_sets["all"])),
        "small_full_ground0.4": ({"crane": 1, "fixed": 1, "ground": 4}, fu + cu + gu([0.4])),
    }
    for k, (q, units) in cfgs.items():
        cov, ch = greedy(units, q, n)
        one[k] = {"coverage_pct": {c_: pct(cov, s) for c_, s in cls.items()}, "chosen": ch}
        sel_for_tracker[k] = ch
        chk()
    res["one_shot_greedy_pct"] = one
    res["stage"] = "tracker"; save(res)
    # --- tracker candidate: LOS to crane head positions and to 0.4 m ground bot positions
    crp = np.unique(np.round(np.array([p[1] for p in cr]), 3), axis=0)
    g04 = np.unique(np.round(np.array([gd[i][1] for i in range(len(gd)) if hs[i] == 0.4]), 3), axis=0) \
        if (hs == 0.4).any() else np.zeros((0, 3))
    r = np.hypot(*(bmax[:2] - bmin[:2])) / 2 + 4
    ringst = [np.array([c[0] + r*np.cos(a), c[1] + r*np.sin(a), 1.5]) for a in np.radians(np.arange(0, 360, 45))]
    stations = [p[1] for p in fx] + ringst
    labels = [f"{p[0]}" for p in fx] + ["floor_tripod_1.5m"] * len(ringst)
    tr = {"assumed_rmax_m": A.tracker_rmax, "n_stations": len(stations)}
    for nm, tg in (("crane_head_positions", crp), ("ground_0.4_positions", g04)):
        if len(tg) == 0:
            continue
        M = los_fraction(stations, tg, scene_int, A.tracker_rmax)
        frac = M.mean(1)
        bi = int(frac.argmax())
        tr[nm] = {"n_targets": int(len(tg)), "best_single_station": f"{labels[bi]}@{np.round(stations[bi],1).tolist()}",
                  "best_single_los_pct": round(float(frac[bi]) * 100, 1),
                  "union_all_stations_los_pct": round(float(M.any(0).mean()) * 100, 1)}
    # LOS to the greedily chosen Small poses (any station, and best single station over all chosen)
    ch = sel_for_tracker["small_full_ground0.4"]
    tg, tl = [], []
    for ci, it in enumerate(ch):
        s = it["pose"]
        try:
            p = np.array(json_pos(s))
        except Exception:
            continue
        if it["class"] in ("crane", "ground"):
            tg.append(p); tl.append(it["pose"])
    if tg:
        M = los_fraction(stations, np.array(tg), scene_int, A.tracker_rmax)
        tr["small_full_ground0.4_chosen"] = {"targets": tl, "los_any_station": M.any(0).tolist(),
                                              "best_single_station_sees_n": int(M.sum(1).max())}
    res["tracker_los"] = tr
    res["stage"] = "done"
    res["seconds"] = round(time.time() - t_obj, 1)
    save(res)
    a = ceil
    print(f"[{time.time()-T0:6.0f}s] {name}: n={n} crane+fixed={a['crane+fixed']['all']} +g_all={a['crane+fixed+ground_all']['all']} "
          f"+g0.4={a['crane+fixed+ground_0.4']['all']} crane+ground_all={a['crane+ground_all']['all']} "
          f"poses fx{len(fx)} cr{len(cr)} gd{len(gd)} ({res['seconds']}s)", flush=True)
    return res

def json_pos(label):
    return json.loads(label.split("@", 1)[1])

def main():
    out = {"config": {k: v for k, v in vars(A).items() if k != "out"}, "objects": {}, "status": "running",
           "layout": "canonical Small: 1 TLS/search, 2 crane fine (one head), 4 ground fine on 4 bots, 1 tracker candidate"}
    def write():
        out["elapsed_s"] = round(time.time() - T0, 1)
        tmp = A.out + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(out, fh, indent=1)
        os.replace(tmp, A.out)
    cases = []
    for sc in A.scales:
        for kind in A.kinds:
            cases.append((f"{kind}@x{sc:g}", kind, sc))
    if not A.no_aircraft:
        cases.insert(0, ("b787_10", None, None))
    try:
        for name, kind, sc in cases:
            chk()
            def save(r, name=name):
                out["objects"][name] = dict(r); write()
            if kind is None:
                air = trimesh.load(B787)
                S, fi = trimesh.sample.sample_surface(air, A.aircraft_samples, seed=A.seed)
                analyse(name, air, S, air.face_normals[fi], True, save)
            else:
                bs = synth(kind, sc)
                S, N = sample_boxes(bs, A.synth_samples)
                analyse(name, boxes_to_mesh(bs), S, N, False, save)
        out["status"] = "complete"
    except Timeout:
        out["status"] = f"TIME CAP HIT ({A.deadline_min} min): cases not marked stage=done are partial; later cases not run"
        print("TIME CAP HIT")
    write()
    print("wrote", A.out, out["elapsed_s"], "s", out["status"])

main()
