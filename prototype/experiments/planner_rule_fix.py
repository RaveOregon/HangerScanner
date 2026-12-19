"""Before/after of the crane eye rule: legacy column rule vs head-clearance rule (truth side harness).

Run: .venv/Scripts/python -m prototype.experiments.planner_rule_fix
Planner calls get search points, hangar bounds and TLS stations only.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from prototype import coverage_planner as C, integration as I
from prototype.experiments import search_diagnosis as SD

OUT = Path(__file__).resolve().parent / "results" / "planner_rule_fix.json"
SETTINGS = {
    "legacy": dict(crane_rule="legacy"),
    "head_default": dict(crane_rule="head_clearance"),
    "head_conservative": dict(crane_rule="head_clearance", head_radius_m=0.8, head_up_m=0.8, head_down_m=0.5,
                              head_raise_max_m=1.0),
}
ORACLES = ["small_cube_x1", "tall_pole_x2", "L_shape_x2", "table_overhang_x2", "hollow_side_cave_x2"]


def setup(cfg, object_id, seed, tls_rays=150000):
    sim = I.Simulator(cfg, object_id)
    log: list = []
    found = I.search(sim, cfg, I.derive_rng(cfg, seed, f"{object_id}:diag", "search"), tls_rays, log)
    stations = next(e["stations"] for e in log if e["event"] == "search_coarse")
    spec = I.build_spec(cfg, "motioncam", 20000)
    kw = dict(fov_deg=spec.fov_deg, range_m=spec.range_m, overlap=cfg["crane"]["overlap"]["base"],
              standoff=I.STANDOFF_M, incidence_max_deg=cfg["sensor_modes"][spec.name]["incidence"]["max_deg"],
              viewpoints=stations, ground_z=(cfg["layout"]["ground_min_pose_height_m"], max(cfg["ground"]["pose_heights_m"])),
              pose_heights=tuple(cfg["ground"]["pose_heights_m"]), n_crane=cfg["layout"]["crane_fine"],
              n_ground=cfg["layout"]["ground_fine"], min_clearance=cfg["crane"]["min_clearance_m"], wall_margin=0.15)
    return sim, found, stations, spec, kw


def measure(found, sim, kw, rule_kw, head):
    t0 = time.time()
    p = C.plan_coverage_views(found.points, sim.known_hangar, diagnose=True, **rule_kw, **kw)
    st, d = p.stats, p.diag
    cells = d["cells"]
    crane = np.array([v.pose[:3, 3] for v in p.views if v.unit == "crane"]).reshape(-1, 3)
    viol = C.head_violations(crane, cells, *head) if len(crane) else np.zeros(0, int)
    near = cKDTree(cells).query(crane)[0] if len(crane) else np.zeros(0)
    return p, {"n_cells": st["n_cells"], "coverable_cells": d["coverable"]["baseline"],
               "coverable_frac": d["coverable"]["baseline"] / st["n_cells"],
               "coverable_with_rule_off": d["coverable"]["no_column_rule"],
               "greedy_covered_cells": st["covered_cells"], "greedy_covered_frac": st["covered_frac"],
               "n_views": st["n_views"], "n_crane_views": st["n_crane"], "n_ground_views": st["n_ground"],
               "n_candidates_feasible": st["n_candidates"], "n_crane_eyes_raised": st["n_crane_eyes_raised"],
               "crane_candidates": d["n_crane_candidates"], "crane_fail_rule": d["n_crane_fail_column"],
               "reason_counts": {d["reason_names"][k]: int((d["reason"] == k).sum()) for k in d["reason_names"]},
               "safety": {"head_cylinder_m": {"radius": head[0], "up": head[1], "down": head[2]},
                          "planned_crane_eyes": int(len(crane)),
                          "planned_crane_eyes_with_sensed_cell_in_head_cylinder": int((viol > 0).sum()),
                          "min_dist_planned_crane_eye_to_sensed_cell_m": float(near.min()) if len(near) else None,
                          "min_clearance_m": kw["min_clearance"],
                          "planned_crane_eyes_below_min_clearance": int((near < kw["min_clearance"] - 1e-9).sum())},
               "plan_wall_s": round(time.time() - t0, 1)}


def main(only=None):
    cfg = I.load_config()
    seed = 11
    res = {"seed": seed, "sensor_mode": "motioncam", "cell_m": 0.25, "tls_rays": 150000,
           "settings": {k: {"crane_rule": v["crane_rule"], "head_radius_m": v.get("head_radius_m", 0.5),
                            "head_up_m": v.get("head_up_m", 0.6), "head_down_m": v.get("head_down_m", 0.3),
                            "head_raise_max_m": v.get("head_raise_max_m", 0.6)} for k, v in SETTINGS.items()},
           "b787_10": {}, "oracles": {}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if only:  # re-measure the named b787 settings, keep the rest of the file
        old = json.loads(OUT.read_text(encoding="utf-8"))
        old["settings"].update({k: v for k, v in res["settings"].items() if k in only})
        res = old
    sim, found, stations, spec, kw = setup(cfg, "b787_10", seed)
    for name, rk in SETTINGS.items():
        if only and name not in only:
            continue
        s = res["settings"][name]
        head = (s["head_radius_m"], s["head_up_m"], s["head_down_m"])
        p, m = measure(found, sim, kw, rk, head)
        if name == "legacy":  # legacy eyes judged against the head cylinder show what the old rule allowed
            m["note"] = "legacy rule; violations are measured against the default head cylinder"
        # truth side: share of surface samples in a coverable cell, by facing
        pts, nrm = SD.truth_samples(sim, 50000, 1000 + seed)
        cls = SD._normal_class(nrm[:, 2])
        _, ci = cKDTree(p.diag["cells"]).query(pts)
        near = np.linalg.norm(p.diag["cells"][ci] - pts, axis=1) <= SD.SEEN_RADIUS_M
        cov = near & (p.diag["reason"][ci] == 0)
        m["truth_samples_in_coverable_cell"] = {c: float(cov[cls == c].mean()) for c in ("up", "down", "side")} | {"all": float(cov.mean())}
        res["b787_10"][name] = m
        OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print("b787", name, m["coverable_cells"], m["n_views"], flush=True)
    for oid in ([] if only else ORACLES):
        sim, found, stations, spec, kw = setup(cfg, oid, seed)
        pts, nrm = SD.truth_samples(sim, 200000, 2000 + seed)
        row = {}
        for name in ("legacy", "head_default"):
            rk = SETTINGS[name]
            p = C.plan_coverage_views(found.points, sim.known_hangar, diagnose=True, **rk, **kw)
            head = C.plan_coverage_views(found.points, sim.known_hangar, max_views=SD.N_VIEWS_CHECK, **rk, **kw).views
            row[name] = {"coverable_cells": p.stats["diagnosis"]["coverable"]["baseline"], "n_cells": p.stats["n_cells"],
                         "greedy_covered_frac": p.stats["covered_frac"], "n_views": p.stats["n_views"],
                         "n_crane_views": p.stats["n_crane"], "n_crane_eyes_raised": p.stats["n_crane_eyes_raised"],
                         "p0_native_check": SD.view_check(sim, cfg, head, seed, f"{name}_P0_native", 10 ** 9,
                                                          "P0_perfect", pts, nrm),
                         "p0_default_rays_check": SD.view_check(sim, cfg, head, seed, f"{name}_P0", 20000,
                                                                "P0_perfect", pts, nrm)}
        res["oracles"][oid] = row
        OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(oid, "done", flush=True)


if __name__ == "__main__":
    import sys
    main(sys.argv[1:] or None)
