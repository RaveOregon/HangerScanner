"""Ground RTC360 station selection from SENSED data only (planner side: no STL, no truth world, no actual_pose).

Inputs: the sensed points of the object (found.points: TLS search + second search) and the hangar map bounds/floor_z.
Candidates: a floor grid around and under the sensed object, at two scanner heights (a lift column on the ground carrier).
Greedy by predicted NEW 3 mm area per second of work (dome scan + drive + settle), stop when the gain per second is low.

Prediction model (sensed cells only, so unseen undersides are NOT credited: shortcut, upgrade = credit frontier cells):
  cell    = 0.25 m voxel holding sensed points; its normal = PCA of the points in the 3x3x3 neighbourhood.
  visible = straight ray from the scanner to the cell centre crosses no other occupied voxel (0.125 m march).
  weight  = min(1, 28 mm2 / spacing^2), spacing = angular step * range (3 mm accuracy circle area ~ 28 mm2), zero beyond
            `range_3mm_m` (RTC360 point accuracy 2.9 mm at 20 m, 5.3 mm at 40 m: datasheet in config) or at incidence
            beyond `inc_max_deg`.
Dome time per setting (user figures; mapping of setting to spacing is an ASSUMPTION): 25 s = 12 mm@10 m, 50 s = 6 mm@10 m,
100 s = 3 mm@10 m.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial import cKDTree

SETTINGS = {25: 12.0, 50: 6.0, 100: 3.0}          # dome_s -> spacing mm at 10 m (assumed mapping)
DEFAULTS = dict(heights_m=(1.3, 2.5), grid_m=4.0, margin_m=10.0, voxel_m=0.25, clearance_m=1.0, range_3mm_m=20.0,
                inc_max_deg=70.0, dome_s=50, setup_s=10.0, settle_s=0.6, speed_mps=0.5, max_stations=12,
                min_gain_frac=0.1, max_cells=6000, max_carriers=3)


def _cells(points, vox, max_cells, rng):
    pts = np.asarray(points, float)
    key = np.floor(pts / vox).astype(np.int64)
    uk, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    cent = np.zeros((len(uk), 3))
    np.add.at(cent, inv, pts)
    cnt = np.bincount(inv, minlength=len(uk)).astype(float)
    cent /= cnt[:, None]
    tree = cKDTree(pts)
    nrm = np.zeros((len(uk), 3))
    nn = tree.query_ball_point(cent, vox * 1.5)
    for i, ix in enumerate(nn):
        if len(ix) < 4:
            nrm[i] = (0, 0, 1)
            continue
        q = pts[ix] - pts[ix].mean(0)
        nrm[i] = np.linalg.eigh(q.T @ q)[1][:, 0]
    sel = np.arange(len(uk))
    if len(sel) > max_cells:
        sel = np.sort(rng.choice(len(uk), max_cells, replace=False))
    return uk, cent[sel], nrm[sel], sel


def _code(k, kmin):
    k = np.asarray(k, np.int64) - kmin
    return (k[:, 0] * 4096 + k[:, 1]) * 4096 + k[:, 2]


def plan_ground_tls(points, hangar, cfg=None, **kw):
    """Return {"stations": [...], "time_s": ..., "carriers": {...}, ...}. points: sensed (N,3). hangar: known map dict."""
    p = {**DEFAULTS, **kw}
    rng = np.random.default_rng(0)
    pts = np.asarray(points, float)
    vox = p["voxel_m"]
    keys_all, cent, nrm, _ = _cells(pts, vox, p["max_cells"], rng)
    kmin = keys_all.min(0) - 400
    occ_codes = np.sort(_code(keys_all, kmin))
    lo, hi = pts.min(0) - p["margin_m"], pts.max(0) + p["margin_m"]
    hlo, hhi = np.asarray(hangar["bounds_min"], float), np.asarray(hangar["bounds_max"], float)
    fz = float(hangar.get("floor_z") if hangar.get("floor_z") is not None else hlo[2])
    xs = np.arange(max(lo[0], hlo[0] + 2.5), min(hi[0], hhi[0] - 2.5) + 1e-6, p["grid_m"])
    ys = np.arange(max(lo[1], hlo[1] + 2.5), min(hi[1], hhi[1] - 2.5) + 1e-6, p["grid_m"])
    cand = np.array([[x, y, fz + h] for x in xs for y in ys for h in p["heights_m"]])
    # clearance: no sensed cell within clearance_m of the scanner body (horizontal, any height up to the head)
    tr = cKDTree(pts[:, :2])
    ok = tr.query(cand[:, :2])[0] > p["clearance_m"]
    # a station under the object needs the column to fit: no sensed point inside the column below the scanner head
    cand = cand[ok]
    step = SETTINGS[p["dome_s"]] * 1e-3 / 10.0
    vis = []                                    # per candidate: weight vector over cells
    for s in cand:
        v = cent - s
        r = np.linalg.norm(v, axis=1)
        m = (r > 0.5) & (r <= p["range_3mm_m"])
        w = np.zeros(len(cent))
        if m.any():
            idx = np.flatnonzero(m)
            d = v[idx] / r[idx, None]
            cosi = np.abs(np.einsum("ij,ij->i", d, nrm[idx]))
            good = cosi >= math.cos(math.radians(p["inc_max_deg"]))
            idx, d = idx[good], d[good]
            if len(idx):
                nst = np.maximum(2, (r[idx] / (vox * 0.5)).astype(int))
                blocked = np.zeros(len(idx), bool)
                tmax = nst.max()
                for j in range(1, tmax):
                    f = j / nst
                    live = (j < nst) & ~blocked
                    if not live.any():
                        break
                    q = s + (cent[idx[live]] - s) * (f[live] * (1 - 0.0))[:, None]
                    # stop one voxel short of the target so its own voxel does not block it
                    short = (r[idx[live]] * (1 - f[live])) < vox * 1.2
                    kk = np.floor(q / vox).astype(np.int64)
                    cd = _code(kk, kmin)
                    pos_ = np.searchsorted(occ_codes, cd).clip(0, len(occ_codes) - 1)
                    hit = (occ_codes[pos_] == cd) & ~short
                    b = blocked[live]
                    b |= hit
                    blocked[np.flatnonzero(live)] = b
                idx = idx[~blocked]
                sp_mm = step * r[idx] * 1000
                w[idx] = np.minimum(1.0, 28.0 / np.maximum(sp_mm, 1e-6) ** 2)
        vis.append(w)
    vis = np.array(vis) if vis else np.zeros((0, len(cent)))
    cell_area = vox * vox                          # m2 of surface credited per cell (sensed-cell proxy)
    got = np.zeros(len(cent))
    dome = p["dome_s"] + p["setup_s"]
    chosen, gains, pos, first = [], [], None, 0.0
    for _ in range(p["max_stations"]):
        gain = (np.maximum(vis - got, 0) * cell_area).sum(1) if len(vis) else np.zeros(0)
        if not len(gain):
            break
        dist = np.zeros(len(cand)) if pos is None else np.linalg.norm(cand[:, :2] - pos[:2], axis=1)
        cost = dome + p["settle_s"] + dist / p["speed_mps"]
        score = gain / cost
        j = int(np.argmax(score))
        first = score[j] if not chosen else first
        if gain[j] <= 0 or score[j] < p["min_gain_frac"] * first:   # stop when the gain per second falls to 10% of the first pick
            break
        chosen.append(j)
        gains.append(float(gain[j]))
        got = np.maximum(got, vis[j])
        pos = cand[j]
    st = cand[chosen] if chosen else np.zeros((0, 3))
    # split over carriers (LPT on dome + settle; drive time between consecutive stops of one carrier)
    n_car = min(p["max_carriers"], max(1, len(st)))
    loads = [0.0] * n_car
    last = [None] * n_car
    assign = []
    for k in range(len(st)):
        c = int(np.argmin(loads))
        d = 0.0 if last[c] is None else float(np.linalg.norm(st[k][:2] - last[c][:2]))
        loads[c] += dome + p["settle_s"] + d / p["speed_mps"]
        last[c] = st[k]
        assign.append(c)
    return {"stations": st, "carrier": assign, "n_candidates": int(len(cand)), "n_cells": int(len(cent)),
            "predicted_gain_m2": gains, "predicted_covered_cells_frac": float((got > 0.5).mean()) if len(got) else 0.0,
            "dome_s": p["dome_s"], "spacing_mm_at_10m": SETTINGS[p["dome_s"]], "n_carriers": n_car,
            "time_total_s": float(sum(loads)), "time_parallel_s": float(max(loads) if loads else 0.0),
            "settings": p}
