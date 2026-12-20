"""Measure the coverage the RTC360 would add if its returns went into the output cloud (787, run 8).

    python prototype/experiments/tls_in_cloud_measure.py --config config_used.json --run-log run_log.json
        --heatmap heatmap.json --out tls_in_cloud.json --stl b787_10.stl [--spacing-mm 6] [--ground-dome-s 50 100]

A: the 3 search stations of the run (from run_log.json) scanned at --spacing-mm.
B: extra GROUND stations chosen by prototype/tls_ground_stations.py from SENSED points only (found.points), scanned at
   the dome setting's spacing. Both through Simulator.tls_cloud_scan (estimated poses P1_tls_targets, hangar returns removed
   by change detection against the empty-hangar survey, same crop and floor cut as the run).
Judge side (raycasts the truth world, scores against it). Union with run 8 uses the per-sample flags in heatmap.json.
shortcut: no registration refinement of the TLS blocks, grazing cut-off 80 deg and bg tolerance 5 cm are assumptions,
heatmap samples are re-projected onto the mesh (they are stored rounded to 1 mm), "down" = region not *_upper/fin/nacelle/pylon.
"""
import argparse
import json
import math
import resource
import sys
import time
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import chunk_score, estimation, integration as I, tls_ground_stations as G  # noqa: E402

CHUNK = 2_000_000
INC_MAX_DEG = 80.0
BG_TOL = 0.05


def rss_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def scan(sim, cfg, stations, spacing_mm, lo, hi, fl, fm, rng, sig_t, sig_r, tag):
    step = spacing_mm * 1e-3 / 10.0
    sigma_m = cfg["sensor_modes"]["tls"]["sigma_range_mm"] / 1000
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    kept, rep = [], []
    for s in np.asarray(stations, float).reshape(-1, 3):
        v = corners - s
        vn = v / np.linalg.norm(v, axis=1, keepdims=True)
        cen = vn.mean(0)
        cen /= np.linalg.norm(cen)
        half = min(math.pi, float(np.arccos(np.clip(vn @ cen, -1, 1)).max()) + 0.02)
        n = int(2 * math.pi * (1 - math.cos(half)) / step ** 2)
        T = np.eye(4)
        T[:3, 3] = s
        Te = estimation.inject_pose_noise(T, sig_t, sig_r, rng)
        D = Te @ np.linalg.inv(T)
        xax = np.cross(cen, [0, 0, 1.0] if abs(cen[2]) < 0.99 else [1.0, 0, 0])
        xax /= np.linalg.norm(xax)
        Rm = np.stack([xax, np.cross(cen, xax), cen])
        n_ret = n_keep = 0
        t1 = time.time()
        for c0 in range(0, n, CHUNK):
            i = np.arange(c0, min(n, c0 + CHUNK)) + 0.5
            phi = np.arccos(1 - (1 - math.cos(half)) * i / n)
            th = np.pi * (1 + 5 ** 0.5) * i
            d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1) @ Rm
            w = sim.tls_cloud_scan(s, d, rng, sigma_m, I.TLS_RANGE_M, INC_MAX_DEG, I.TLS_CHANGE_NOISE["angle_arcsec"], BG_TOL)
            n_ret += len(w)
            est = w @ D[:3, :3].T + D[:3, 3]
            k = ((est >= lo) & (est <= hi)).all(1)
            k &= est[:, 2] > est[:, 0] * fl["a"] + est[:, 1] * fl["b"] + fl["c"] + fm
            kept.append(est[k].astype(np.float32))
            n_keep += int(k.sum())
        rep.append({"station": s.tolist(), "rays_in_cone": n, "rays_full_dome": int(4 * math.pi / step ** 2),
                    "returns_after_bg": n_ret, "kept_after_crop": n_keep, "wall_s": round(time.time() - t1, 1)})
        print(tag, rep[-1], "rss", rss_mb(), flush=True)
    return kept, rep


def mindist(p, kept):
    return chunk_score.chunk_min_dist(p, (k.astype(float) for k in kept), 0.1)[0]


def p2m(mesh, kept, n=4000):
    allk = np.vstack(kept)
    sm = allk[np.random.default_rng(5).choice(len(allk), min(n, len(allk)), replace=False)].astype(float)
    dm = np.concatenate([trimesh.proximity.closest_point(mesh, sm[i:i + 250])[1] for i in range(0, len(sm), 250)])
    return {"n_sampled": len(sm), "rms_mm": float(np.sqrt(np.mean(dm ** 2)) * 1000),
            "frac_over_20mm": float((dm > 0.02).mean()), "frac_over_100mm": float((dm > 0.1).mean()),
            "rms_mm_within_100mm": float(np.sqrt(np.mean(dm[dm <= 0.1] ** 2)) * 1000) if (dm <= 0.1).any() else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--run-log", required=True)
    ap.add_argument("--heatmap", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stl", default=None, help="787 STL path (the run-8 config points at a server job file)")
    ap.add_argument("--spacing-mm", type=float, default=6.0)
    ap.add_argument("--ground-dome-s", type=int, nargs="*", default=[])
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    log = json.loads(Path(a.run_log).read_text())
    stations = np.asarray(next(e["stations"] for e in log if e["event"] == "search_coarse"), float)
    start = next(e for e in log if e["event"] == "start")["args"]
    cell = f"uploaded_stl:{start['mode']}:{start['sensor_mode']}:{start['pose_scenario']}"
    if a.stl:
        cfg["paths"]["object_stl"] = a.stl
    t0 = time.time()
    sim = I.Simulator(cfg, "uploaded_stl")
    found = I.search(sim, cfg, I.derive_rng(cfg, a.seed, cell, "search"), 150000, [])
    lo, hi = I.crop_box(found, sim.known_hangar, 0.15)
    fl = I.floor_or_known(found.floor_plane, sim.known_hangar)
    fm = cfg.get("cloud_crop", {}).get("floor_margin_m", 0.01)
    h = json.loads(Path(a.heatmap).read_text())
    c3_8, c100_8 = np.asarray(h["c3"], bool), np.asarray(h["c100"], bool)
    reg, names = np.asarray(h["r"], int), h["regions"]
    mesh = sim.object_mesh
    p = trimesh.proximity.closest_point(mesh, np.asarray(h["p"], float))[0]
    up = np.array([("upper" in names[i]) or names[i] in ("fin", "nacelle", "pylon") for i in reg])
    sig_t, sig_r = I.pose_sigmas(cfg, "P1_tls_targets")
    rng = np.random.default_rng(a.seed)

    def summary(tag, d3, d100, extra=None):
        t3, t100 = d3, d100
        u3, u100 = c3_8 | t3, c100_8 | t100
        r = {"tag": tag, "tls_c3": float(t3.mean()), "tls_c100": float(t100.mean()),
             "union_c3": float(u3.mean()), "union_c100": float(u100.mean()),
             "gain_c3_pts": float((u3.mean() - c3_8.mean()) * 100), "gain_c100_pts": float((u100.mean() - c100_8.mean()) * 100),
             "up": {"run8_c3": float(c3_8[up].mean()), "run8_c100": float(c100_8[up].mean()),
                    "union_c3": float(u3[up].mean()), "union_c100": float(u100[up].mean())},
             "down": {"run8_c3": float(c3_8[~up].mean()), "run8_c100": float(c100_8[~up].mean()),
                      "union_c3": float(u3[~up].mean()), "union_c100": float(u100[~up].mean()),
                      "tls_c100": float(t100[~up].mean())},
             "by_region_c100": {names[i]: {"run8": float(c100_8[reg == i].mean()), "union": float(u100[reg == i].mean())}
                                for i in range(len(names))}}
        r.update(extra or {})
        print(json.dumps({k: v for k, v in r.items() if k != "by_region_c100"}), flush=True)
        return r

    res = {"run8_c3": float(c3_8.mean()), "run8_c100": float(c100_8.mean()), "crop_lo": lo.tolist(), "crop_hi": hi.tolist(),
           "bg_tol_m": BG_TOL, "inc_max_deg": INC_MAX_DEG, "results": []}
    kA, repA = scan(sim, cfg, stations, a.spacing_mm, lo, hi, fl, fm, rng, sig_t, sig_r, "A")
    dA = mindist(p, kA)
    res["results"].append(summary("A_search_stations", dA <= 0.003, dA <= 0.1,
                                  {"per_station": repA, "tls_point_to_mesh": p2m(mesh, kA), "peak_rss_mb": rss_mb()}))
    Path(a.out).write_text(json.dumps(res, indent=1))
    pts_sensed = np.asarray(found.points, float)
    for dome in a.ground_dome_s:
        tp = time.time()
        plan = G.plan_ground_tls(pts_sensed, sim.known_hangar, dome_s=dome)
        plan_wall = time.time() - tp
        print("ground plan", dome, len(plan["stations"]), plan["time_total_s"], plan["time_parallel_s"], flush=True)
        if not len(plan["stations"]):
            continue
        kB, repB = scan(sim, cfg, plan["stations"], G.SETTINGS[dome], lo, hi, fl, fm, rng, sig_t, sig_r, f"B{dome}")
        dB = mindist(p, kB)
        d = np.minimum(dA, dB)
        res["results"].append(summary(f"A+B_ground_dome{dome}s", d <= 0.003, d <= 0.1, {
            "ground_only_c3": float((dB <= 0.003).mean()), "ground_only_c100": float((dB <= 0.1).mean()),
            "ground_stations": plan["stations"].tolist(), "carrier": plan["carrier"], "n_carriers": plan["n_carriers"],
            "ground_time_total_s": plan["time_total_s"], "ground_time_parallel_s": plan["time_parallel_s"],
            "predicted_gain_m2": plan["predicted_gain_m2"], "plan_wall_s": round(plan_wall, 1),
            "per_station": repB, "tls_point_to_mesh": p2m(mesh, kA + kB), "peak_rss_mb": rss_mb()}))
        Path(a.out).write_text(json.dumps(res, indent=1))
        del kB
    res["wall_s"] = round(time.time() - t0, 1)
    Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
