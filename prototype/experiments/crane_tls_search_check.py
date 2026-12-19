"""Does the search still find the object when the TLS is the crane-mounted RTC360 (inverted, at crane height)?

Uses integration.search unchanged; only `tls_stations` (heights) and `_dirs` (blind cone of the inverted head, 30 deg
about +z) are replaced for the call. Stations: the same four hangar corners the ground search uses, at height `h`.
Truth is read here only to REPORT (found bbox vs true bbox); the search itself gets no truth.

    .venv/Scripts/python prototype/experiments/crane_tls_search_check.py --out prototype/experiments/results/crane_tls_search.json
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import integration as I  # noqa: E402

SHAPES = ["small_cube_x1", "flat_plate_x1", "table_overhang_x2", "L_shape_x2", "tall_pole_x2", "hollow_side_cave_x2"]


def run(cfg, obj, h, inverted, n_rays, seed=11):
    sim = I.Simulator(cfg, obj)
    orig_st, orig_d = I.tls_stations, I._dirs
    I.tls_stations = lambda hangar, fn, count, inset=2.5, height=1.5: orig_st(hangar, fn, count, inset, h)
    if inverted:
        cb = math.cos(math.radians(30.0))

        def dirs(n, axis=None, half_angle=math.pi):
            d = orig_d(n, axis, half_angle)
            return d[d[:, 2] <= cb]
        I._dirs = dirs
    try:
        log = []
        t = time.time()
        f = I.search(sim, cfg, I.derive_rng(cfg, seed, f"{obj}:search_check:{h}:{inverted}", "search"), n_rays, log)
    finally:
        I.tls_stations, I._dirs = orig_st, orig_d
    tb = sim.object_mesh.bounds
    out = {"object": obj, "height_m": h, "inverted_blind_cone": inverted, "found": bool(f.found), "wall_s": round(time.time() - t, 1),
           "n_stations": len(next(e["stations"] for e in log if e["event"] == "search_coarse")),
           "true_bbox_size": (tb[1] - tb[0]).round(2).tolist()}
    if f.found:
        lo, hi = np.asarray(f.bbox_min), np.asarray(f.bbox_max)
        ov = np.clip(np.minimum(hi, tb[1]) - np.maximum(lo, tb[0]), 0, None)
        out.update(n_points=int(len(f.points)), found_bbox_size=(hi - lo).round(2).tolist(),
                   bbox_overlap_frac=round(float(np.prod(ov) / max(np.prod(tb[1] - tb[0]), 1e-9)), 3),
                   top_z_found=round(float(hi[2]), 2), top_z_true=round(float(tb[1][2]), 2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default="prototype/config/medium_h.json")
    ap.add_argument("--heights", type=float, nargs="+", default=[1.5, 4.0, 8.0, 12.0])
    ap.add_argument("--rays", type=int, default=150000)
    ap.add_argument("--shapes", nargs="+", default=SHAPES)
    a = ap.parse_args()
    cfg = I.load_config(a.config)
    rows = []
    for obj in a.shapes:
        for h, inv in [(1.5, False)] + [(h, True) for h in a.heights]:   # first row = today's ground tripod search
            try:
                r = run(cfg, obj, h, inverted=inv, n_rays=a.rays)
            except RuntimeError as e:   # no corner station keeps 1 m clearance at this height (hangar structure)
                r = {"object": obj, "height_m": h, "inverted_blind_cone": inv, "found": False, "error": str(e)}
            rows.append(r)
            print(json.dumps(r), flush=True)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
