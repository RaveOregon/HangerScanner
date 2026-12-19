"""Route the full b787 seed-11 head_default eye set and gate it with the accepted truth checker (safety_eval).
No capture, no scoring: planning + routing + truth safety only. One variant per ground sensor height.
Writes results/_safe_paths_b787.json.

Run: .venv/Scripts/python -m prototype.experiments.safe_paths_b787
"""
from __future__ import annotations

import copy
import json
import math
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from prototype import coverage_planner as CP, integration as I, safety_eval

OUT = Path(__file__).resolve().parent / "results" / "_safe_paths_b787.json"
SAMPLE_M = 0.1


def truth_cover(sim, views, spec, cfg, pts, nrm):
    """Truth surface samples inside the footprint of any view (range, fov, incidence; no occlusion): coverage proxy."""
    if not views:
        return 0.0
    hit = np.zeros(len(pts), bool)
    tree = cKDTree(pts)
    ft = (math.tan(math.radians(spec.fov_deg[0] / 2)), math.tan(math.radians(spec.fov_deg[1] / 2)))
    ci = math.cos(math.radians(cfg["sensor_modes"][spec.name]["incidence"]["max_deg"]))
    for v in views:
        e, R = v.pose[:3, 3], v.pose[:3, :3]
        ids = np.asarray(tree.query_ball_point(e, spec.range_m[1]))
        if not len(ids):
            continue
        rel = pts[ids] - e
        r = np.linalg.norm(rel, axis=1)
        ps = rel @ R
        z = np.maximum(ps[:, 2], 1e-9)
        ok = (r >= spec.range_m[0]) & (ps[:, 2] > 0) & (np.abs(ps[:, 0]) / z <= ft[0]) & (np.abs(ps[:, 1]) / z <= ft[1])
        ok &= np.einsum("ij,ij->i", nrm[ids], -rel) / np.maximum(r, 1e-9) >= ci
        hit[ids[ok]] = True
    return float(hit.mean())


def variant(sim, cfg, found, stations, spec, pts, nrm, label):
    res = {"label": label, "ground_sensor_height_m": cfg["layout"]["ground_min_pose_height_m"],
           "ground_pose_heights_m": cfg["ground"]["pose_heights_m"]}
    t0 = time.time()
    log: list = []
    path0, _ = I.plan(sim.known_hangar, found, spec, "stop_and_go", cfg, log, stations=stations, routing=False)
    ev = log[-1]
    views0 = [path0[i] for i in path0.view_idx]
    res["unrouted_plan"] = {"views": ev["views"], "crane": ev["n_crane_views"], "ground": ev["n_ground_views"],
                            "coverage": {k: ev["coverage"][k] for k in ("n_cells", "n_candidates", "n_crane_eyes_raised",
                                                                        "crane_rule", "covered_frac", "head")}}
    head, gh = I.head_kwargs(cfg), I.ground_head_kwargs(cfg)
    gmin = cfg["ground"]["head_clearance"].get("min_clearance_m", cfg["crane"]["min_clearance_m"])
    oracle = I._TruthOracle(sim.object_mesh, head, cfg["crane"]["min_clearance_m"], sample_m=SAMPLE_M,
                            ground_head=gh, ground_min_clearance=gmin)
    # straight-line baseline with the accepted checker
    lines = {}
    for q in path0:
        lines.setdefault(q.sensor_id, []).append(q.pose[:3, 3])
    b = oracle.check(lines)
    res["straight_line_baseline"] = {k: v for k, v in b.items() if k != "colliding"}
    eyes0 = np.array([q.pose[:3, 3] for q in views0])
    cr = np.array([q.sensor_id.startswith("crane") for q in views0])
    res["unrouted_eyes_baseline"] = {
        "crane": {k: v for k, v in oracle.ts.eye_report(eyes0[cr], cfg["crane"]["min_clearance_m"]).items() if k != "worst_eye"},
        "ground": {k: v for k, v in oracle.tsg.eye_report(eyes0[~cr], gmin).items() if k != "worst_eye"}}
    try:
        log2: list = []
        path, total = I.plan(sim.known_hangar, found, spec, "stop_and_go", cfg, log2, stations=stations,
                             oracle=oracle, routing=True)
        ev2 = log2[-1]
        rt = ev2["routing"]
        acc = [path[i] for i in path.view_idx]
        # independent re-check of every ACCEPTED eye and every travelled segment with a fresh checker
        fc = safety_eval.TruthSafety(sim.object_mesh, radius=head["head_radius_m"], up=head["head_up_m"],
                                     down=head["head_down_m"], sample_m=SAMPLE_M)
        fg = safety_eval.TruthSafety(sim.object_mesh, radius=gh["head_radius_m"], up=gh["head_up_m"],
                                     down=gh["head_down_m"], sample_m=SAMPLE_M)
        ac = np.array([q.pose[:3, 3] for q in acc if q.sensor_id.startswith("crane")]).reshape(-1, 3)
        ag = np.array([q.pose[:3, 3] for q in acc if q.sensor_id.startswith("ground")]).reshape(-1, 3)
        erc = fc.eye_report(ac, cfg["crane"]["min_clearance_m"]) if len(ac) else None
        erg = fg.eye_report(ag, gmin) if len(ag) else None
        n_col = n_seg = 0
        min_seg = None
        for sid, poly in path.polylines.items():
            if len(poly) > 1:
                r = (fg if sid.startswith("ground") else fc).check_path(np.array(poly))
                n_col += r["n_colliding"]
                n_seg += r["n_segments"]
                min_seg = r["min_clearance_m"] if min_seg is None else min(min_seg, r["min_clearance_m"])
        res["accepted_recheck"] = {
            "checker": f"safety_eval.TruthSafety sample_m={SAMPLE_M} (fresh instance)",
            "crane_eyes": len(ac), "crane_eyes_below_min_clearance": erc["n_below_min"] if erc else 0,
            "crane_eyes_touching": erc["n_touching"] if erc else 0,
            "crane_min_eye_clearance_lb_m": erc["min_clearance_lb_m"] if erc else None,
            "ground_eyes": len(ag), "ground_eyes_below_min_clearance": erg["n_below_min"] if erg else 0,
            "ground_min_eye_clearance_lb_m": erg["min_clearance_lb_m"] if erg else None,
            "n_segments": n_seg, "n_colliding_segments": n_col, "min_segment_clearance_m": min_seg,
            "pass": bool(n_col == 0 and (not erc or erc["n_below_min"] == 0) and (not erg or erg["n_below_min"] == 0))}
        low0 = [v for v in views0 if v.sensor_id.startswith("ground") and v.pose[2, 3] < 0.5]
        low1 = [v for v in acc if v.sensor_id.startswith("ground") and v.pose[2, 3] < 0.5]
        res["low_ground_views"] = {"planned": len(low0), "accepted": len(low1), "rejected": len(low0) - len(low1)}
        res["coverage_effect_truth_footprint"] = {
            "planned_views": round(truth_cover(sim, views0, spec, cfg, pts, nrm), 4),
            "accepted_views": round(truth_cover(sim, acc, spec, cfg, pts, nrm), 4),
            "planned_low_ground_only": round(truth_cover(sim, low0, spec, cfg, pts, nrm), 4),
            "accepted_low_ground_only": round(truth_cover(sim, low1, spec, cfg, pts, nrm), 4),
            "note": "share of 50k truth samples inside some view footprint (range/fov/incidence, no occlusion); an upper bound, not a score"}
        res["routed"] = {k: rt[k] for k in ("views_in", "views_rejected_head_clearance", "head_rejection_detail",
                                             "views_rejected_unroutable", "views_rejected_truth_collision", "views_routed")}
        res["routed"].update(legs={k: rt["final"][k] for k in ("n_legs_direct", "n_legs_detour", "n_legs_escalated_margin",
                                                               "straight_len_m", "routed_len_m", "truth_n_segments",
                                                               "truth_n_colliding", "truth_min_segment_clearance_m")},
                             mission_path_time_s=total, unit_time_s=ev2["unit_time_s"],
                             n_crane_views=ev2["n_crane_views"], n_ground_views=ev2["n_ground_views"])
    except I.UnsafeRouteError as e:
        res["routed"] = {"rejected_plan": True, "error": str(e)}
    res["seconds"] = round(time.time() - t0, 1)
    return res


def main():
    base = I.load_config()
    base["routing"] = {**base["routing"], "grid_m": 0.5}          # coarser ground grid for the 787 footprint
    seed = 11
    sim = I.Simulator(base, "b787_10")
    log: list = []
    found = I.search(sim, base, I.derive_rng(base, seed, "b787_10:diag", "search"), 150000, log)
    stations = next(e["stations"] for e in log if e["event"] == "search_coarse")
    spec = I.build_spec(base, "motioncam", 20000)
    pts, fid = (lambda r: (r[0], r[1]))(__import__("trimesh").sample.sample_surface(sim.object_mesh, 50000, seed=seed))
    nrm = sim.object_mesh.face_normals[fid]
    res = {"seed": seed, "object": "b787_10", "settings": {"rule": "head_default (crane.head_clearance)",
                                                           "planner_head_inflated_by_min_clearance": True,
                                                           "ground_grid_m": 0.5, "checker_sample_m": SAMPLE_M,
                                                           "unknown_top_margins_m": base["routing"]["unknown_top_margins_m"]},
           "variants": {}}
    for label, h in (("ground_0p40", 0.4), ("ground_0p36", 0.36)):
        cfg = copy.deepcopy(base)
        cfg["layout"]["ground_min_pose_height_m"] = h
        cfg["ground"]["pose_heights_m"] = [h] + [x for x in cfg["ground"]["pose_heights_m"] if x > 0.45]
        res["variants"][label] = variant(sim, cfg, found, stations, spec, pts, nrm, label)
        OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(label, "done", res["variants"][label]["seconds"], flush=True)


if __name__ == "__main__":
    main()
