"""Arithmetic check: what share of an aircraft-shaped scene's surface lies within the RTC360 3 mm reach of an upper-corner
mount (2 corners, eave height), by facing (up / side / down) and for the low part (z < 4 m, the ground bots' work).
Uses the repo's 54 KB aircraft proxy (experiments/aircraft_scene.stl), NOT the 787 mesh. Reach: 8.67 m at the 6 mm@10 m
setting and 17.3 m at the 3 mm@10 m setting (docs/design/crane_tls.md). Incidence <= 70 deg. Line of sight is raycast
against the proxy only (the hangar structure is ignored, so the share is an upper bound).
    .venv/Scripts/python prototype/experiments/corner_search_laser_reach.py --out prototype/experiments/results/corner_search_laser_reach.json
"""
import argparse, json
from pathlib import Path
import numpy as np, trimesh

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True)
    ap.add_argument("--z", type=float, default=22.0); ap.add_argument("--n", type=int, default=200000)
    a = ap.parse_args()
    m = trimesh.load(Path(__file__).with_name("aircraft_scene.stl"), force="mesh")
    P, f = trimesh.sample.sample_surface(m, a.n, seed=1)
    N = m.face_normals[f]
    corners = np.array([[-38.5, -34.5, a.z], [38.5, 34.5, a.z]])
    cls = np.where(N[:, 2] > 0.5, "up", np.where(N[:, 2] < -0.5, "down", "side"))
    low = P[:, 2] < 4.0
    out = {"aircraft_bbox": m.bounds.round(1).tolist(), "n_samples": a.n, "rows": []}
    rng_min = np.min([np.linalg.norm(P - c, axis=1) for c in corners], axis=0)
    out["min_range_to_any_surface_m"] = round(float(rng_min.min()), 1)
    out["median_range_m"] = round(float(np.median(rng_min)), 1)
    for reach in (8.67, 17.3):
        vis = np.zeros(len(P), bool)
        for c in corners:
            d = P - c; r = np.linalg.norm(d, axis=1); u = d / r[:, None]
            ok = (r <= reach) & (np.abs((N * u).sum(1)) >= np.cos(np.radians(70)))
            idx = np.flatnonzero(ok)
            if len(idx):
                o = np.tile(c, (len(idx), 1))
                hit = m.ray.intersects_first(o, u[idx])
                clear = hit == f[idx]
                vis[idx[clear]] = True
        row = {"reach_m": reach, "share_of_all_area_pct": round(100 * float(vis.mean()), 2)}
        for k in ("up", "side", "down"):
            s = cls == k
            row[k + "_pct"] = round(100 * float(vis[s].mean()), 2)
        row["low_z_lt_4m_pct"] = round(100 * float(vis[low].mean()), 2)
        row["down_and_low_pct"] = round(100 * float(vis[(cls == "down") | low].mean()), 2)
        out["rows"].append(row)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
