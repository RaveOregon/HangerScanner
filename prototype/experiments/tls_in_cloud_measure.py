"""Measure the coverage the RTC360 search stations would add if their returns went into the output cloud (787, run 8).

    python prototype/experiments/tls_in_cloud_measure.py --config config_used.json --run-log run_log.json
        --heatmap heatmap.json --out tls_in_cloud.json [--spacing-mm 6 3]

Judge/simulator side only (raycasts the truth world and scores against it). Estimated station poses are used for the
output points (P1_tls_targets error), never actual_pose. Crop = the run's own crop (crop_box + sensed floor plane).
Union with run 8 uses the per-sample c3/c100 flags in heatmap.json (same 200k samples).
shortcut: no registration refinement of the TLS block, grazing cut-off 80 deg is an assumption, heatmap samples are
re-projected onto the mesh (they are stored rounded to 1 mm).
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
from prototype import chunk_score, estimation, integration as I  # noqa: E402

CHUNK = 2_000_000
INC_MAX_DEG = 80.0          # assumption: no real RTC360 grazing limit in the repo's TLS model
ANGLE_ARCSEC = I.TLS_CHANGE_NOISE["angle_arcsec"]   # existing repo TLS angular noise (18")


def rss_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--run-log", required=True)
    ap.add_argument("--heatmap", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--spacing-mm", type=float, nargs="+", default=[6.0])
    ap.add_argument("--stl", default=None, help="787 STL path (the run-8 config points at a server job file)")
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
    scratch = []
    found = I.search(sim, cfg, I.derive_rng(cfg, a.seed, cell, "search"), 150000, scratch)
    lo, hi = I.crop_box(found, sim.known_hangar, 0.15)
    cc = cfg.get("cloud_crop", {})
    fl = I.floor_or_known(found.floor_plane, sim.known_hangar)
    fm = cc.get("floor_margin_m", 0.01)
    st2 = np.asarray(scratch[0]["stations"], float)
    print("stations run_log", stations.tolist(), "stations re-search", st2.tolist(), "crop", lo, hi, flush=True)

    h = json.loads(Path(a.heatmap).read_text())
    p = np.asarray(h["p"], float)
    c3_8, c100_8 = np.asarray(h["c3"], bool), np.asarray(h["c100"], bool)
    reg = np.asarray(h["r"], int)
    names = h["regions"]
    mesh = sim.object_mesh
    p = trimesh.proximity.closest_point(mesh, p)[0]     # undo the 1 mm rounding in heatmap.json
    up = np.array(["upper" in names[i] or names[i] in ("fin", "nacelle", "pylon") for i in reg])
    print("run8 flags: c3", c3_8.mean(), "c100", c100_8.mean(), flush=True)

    sig_t, sig_r = I.pose_sigmas(cfg, "P1_tls_targets")
    sigma_r_m = cfg["sensor_modes"]["tls"]["sigma_range_mm"] / 1000
    res = {"stations": stations.tolist(), "crop_lo": lo.tolist(), "crop_hi": hi.tolist(),
           "pose_sigma_t_m": sig_t, "pose_sigma_r_rad": sig_r, "run8_c3": float(c3_8.mean()),
           "run8_c100": float(c100_8.mean()), "settings": []}
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    for sp in a.spacing_mm:
        step = sp * 1e-3 / 10.0                         # rad, spacing_setting_mm_at_10m
        rng = np.random.default_rng(a.seed + int(sp * 10))
        kept, per_station = [], []
        for si, s in enumerate(stations):
            v = corners - s
            cen = v.mean(0)
            cen /= np.linalg.norm(cen)
            vn = v / np.linalg.norm(v, axis=1, keepdims=True)
            half = float(np.arccos(np.clip(vn @ cen, -1, 1)).max()) + 0.02
            full_dome = 4 * math.pi / step ** 2
            n = int(2 * math.pi * (1 - math.cos(half)) / step ** 2)
            T = np.eye(4)
            T[:3, 3] = s
            Te = estimation.inject_pose_noise(T, sig_t, sig_r, rng)
            D = Te @ np.linalg.inv(T)
            n_hit = n_keep = 0
            t1 = time.time()
            for c0 in range(0, n, CHUNK):
                m = min(CHUNK, n - c0)
                d = I._dirs(n, cen, half)[c0:c0 + m] if n <= CHUNK else _dirs_chunk(n, cen, half, c0, m)
                hits = sim.world.raycast(s, d, I.TLS_RANGE_M)
                if not len(hits.ray_ids):
                    continue
                dd = d[hits.ray_ids]
                nrm = sim.world.mesh.face_normals[hits.triangle_ids]
                cosi = np.abs(np.einsum("ij,ij->i", nrm, dd))
                ok = cosi >= math.cos(math.radians(INC_MAX_DEG))
                pos, dd = hits.positions[ok], dd[ok]
                r = np.linalg.norm(pos - s, axis=1, keepdims=True)
                pos = pos + dd * rng.normal(0, sigma_r_m, (len(dd), 1))                      # range noise
                pos = pos + rng.normal(0, 1, (len(dd), 3)) * (r * math.radians(ANGLE_ARCSEC / 3600) / math.sqrt(2))  # angular
                n_hit += len(pos)
                est = pos @ D[:3, :3].T + D[:3, 3]                                           # estimated station pose
                k = ((est >= lo) & (est <= hi)).all(1)
                k &= est[:, 2] > est[:, 0] * fl["a"] + est[:, 1] * fl["b"] + fl["c"] + fm
                kept.append(est[k].astype(np.float32))
                n_keep += int(k.sum())
            per_station.append({"station": s.tolist(), "rays_in_cone": n, "rays_full_dome": int(full_dome),
                                "returns_on_787": n_hit, "kept_after_crop": n_keep, "wall_s": round(time.time() - t1, 1),
                                "laser_s_at_2Mpts_per_s_full_dome": round(full_dome / 2e6, 1)})
            print(sp, per_station[-1], "rss", rss_mb(), flush=True)
        dmin, npts = chunk_score.chunk_min_dist(p, (k.astype(float) for k in kept), 0.1)
        allk = np.vstack(kept)
        sm = allk[np.random.default_rng(5).choice(len(allk), min(4000, len(allk)), replace=False)].astype(float)
        dm = np.concatenate([trimesh.proximity.closest_point(mesh, sm[i:i + 250])[1] for i in range(0, len(sm), 250)])
        p2m = {"n_sampled": len(sm), "rms_mm": float(np.sqrt(np.mean(dm ** 2)) * 1000),
               "frac_over_20mm": float((dm > 0.02).mean()), "frac_over_100mm": float((dm > 0.1).mean()),
               "rms_mm_within_100mm": float(np.sqrt(np.mean(dm[dm <= 0.1] ** 2)) * 1000)}
        del allk
        t3, t100 = dmin <= 0.003, dmin <= 0.1
        u3, u100 = c3_8 | t3, c100_8 | t100
        r = {"spacing_mm_at_10m": sp, "n_kept_total": int(npts), "per_station": per_station,
             "tls_only_c3": float(t3.mean()), "tls_only_c100": float(t100.mean()),
             "union_c3": float(u3.mean()), "union_c100": float(u100.mean()),
             "gain_c3_pts": float((u3.mean() - c3_8.mean()) * 100), "gain_c100_pts": float((u100.mean() - c100_8.mean()) * 100),
             "up": {"run8_c100": float(c100_8[up].mean()), "union_c100": float(u100[up].mean()),
                    "tls_only_c100": float(t100[up].mean()), "union_c3": float(u3[up].mean())},
             "down": {"run8_c100": float(c100_8[~up].mean()), "union_c100": float(u100[~up].mean()),
                      "tls_only_c100": float(t100[~up].mean()), "union_c3": float(u3[~up].mean())},
             "by_region_c100": {names[i]: {"run8": float(c100_8[reg == i].mean()), "union": float(u100[reg == i].mean()),
                                           "tls": float(t100[reg == i].mean())} for i in range(len(names))},
             "tls_point_to_mesh": p2m, "peak_rss_mb": rss_mb()}
        res["settings"].append(r)
        print(json.dumps({k: v for k, v in r.items() if k not in ("per_station", "by_region_c100")}), flush=True)
        del kept
        Path(a.out).write_text(json.dumps(res, indent=1))
    res["wall_s"] = round(time.time() - t0, 1)
    Path(a.out).write_text(json.dumps(res, indent=1))


def _dirs_chunk(n, axis, half_angle, c0, m):
    """Same Fibonacci cone as integration._dirs, rays c0..c0+m only (keeps memory bounded)."""
    i = np.arange(c0, c0 + m) + 0.5
    phi = np.arccos(1 - (1 - math.cos(half_angle)) * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
    z = np.asarray(axis, float) / np.linalg.norm(axis)
    x = np.cross(z, [0, 0, 1.0] if abs(z[2]) < 0.99 else [1.0, 0, 0])
    x /= np.linalg.norm(x)
    return d @ np.stack([x, np.cross(z, x), z])


if __name__ == "__main__":
    main()
