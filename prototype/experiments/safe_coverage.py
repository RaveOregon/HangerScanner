"""Clearance-aware, route-aware Small plan from SENSED data only, audited by the truth side afterwards.

  .venv/Scripts/python -m prototype.experiments.safe_coverage --seed 11 --ground-z 0.40 --inflate 0.55 --out X.json

Planner (truth oracle OFF): TLS search + second search (crane sweep -> occupancy grid, merged cloud, frontier), coverage
views at a longer stand-off on the merged cloud, sensed eye rule (eye->aim through FREE voxels; no OCCUPIED voxel
within head + inflate), routing through FREE voxels with the same inflated head, unroutable views retried once later.
Audit (truth side, never fed back): safety_eval.TruthSafety (subdivided mesh, 0.1 m), plus an independent check with
exact point-to-triangle distance (trimesh.proximity) on head-cylinder probe points and a different-seed surface sample
for swept segments. Fallback (labelled): the same views with the truth oracle filtering views/legs.
"""
from __future__ import annotations

import argparse
import copy
import functools
import json
import math
import time
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from prototype import integration as I, safety_eval
from prototype.planner import SmallPlanner

RES = Path(__file__).resolve().parent / "results"


def footprint(views, spec, cfg, pts, nrm, tree):
    if not views:
        return 0.0
    hit = np.zeros(len(pts), bool)
    ft = (math.tan(math.radians(spec.fov_deg[0] / 2)), math.tan(math.radians(spec.fov_deg[1] / 2)))
    ci = math.cos(math.radians(cfg["sensor_modes"][spec.name]["incidence"]["max_deg"]))
    for v in views:
        e, R = v.pose[:3, 3], v.pose[:3, :3]
        ids = np.asarray(tree.query_ball_point(e, spec.range_m[1]), int)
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


def exact_eye_clearance(mesh, eyes, head, step=0.1):
    """Exact point-to-triangle distance from head-cylinder probe points (surface + interior, `step` spacing) to the mesh;
    min over probes minus the probe spacing bound (step*sqrt(3)/2) = conservative cylinder clearance."""
    if not len(eyes):
        return np.zeros(0)
    off = I._head_offsets(head[0], head[1], head[2], step)
    out = np.empty(len(eyes))
    pq = trimesh.proximity.ProximityQuery(mesh)
    for k in range(0, len(eyes), 50):
        e = eyes[k:k + 50]
        P = (e[:, None, :] + off[None]).reshape(-1, 3)
        _, d, _ = pq.on_surface(P) if hasattr(pq, "on_surface") else trimesh.proximity.closest_point(mesh, P)
        out[k:k + 50] = d.reshape(len(e), -1).min(1)
    return np.maximum(out - step * math.sqrt(3) / 2, 0.0)


def seeded_segments(mesh, polylines, head_for, seed, n=600_000, step=0.1):
    """Swept head vs a DIFFERENT-seed area-weighted surface sample (spacing ~sqrt(area/n)); clearance minus half spacing."""
    pts, _ = trimesh.sample.sample_surface(mesh, n, seed=seed)
    sp = math.sqrt(float(mesh.area) / n)
    tree = cKDTree(pts)
    n_seg = n_col = 0
    mins = []
    for sid, poly in polylines.items():
        R, up, dn = head_for(sid)
        reach = math.hypot(R, max(up, dn)) + 2.0
        for a, b in zip(poly, poly[1:]):
            a, b = np.asarray(a, float), np.asarray(b, float)
            L = float(np.linalg.norm(b - a))
            if L < 1e-9:
                continue
            n_seg += 1
            C = a + np.linspace(0, 1, max(int(L / step), 1) + 1)[:, None] * (b - a)
            best = 2.0
            for c, ids in zip(C, tree.query_ball_point(C, reach)):
                if ids:
                    P = pts[ids]
                    best = min(best, float(safety_eval._cyl_dist(P, c, R, up, dn).min()))
            best = max(best - sp / 2, 0.0)
            mins.append(best)
            n_col += best <= 0.0
    return {"n_segments": n_seg, "n_colliding": int(n_col), "min_clearance_lb_m": float(min(mins)) if mins else None,
            "sample_seed": seed, "sample_spacing_m": sp}


def audit(sim, cfg, views, polylines, seed):
    head, gh = I.head_kwargs(cfg), I.ground_head_kwargs(cfg)
    hc, hg = (head["head_radius_m"], head["head_up_m"], head["head_down_m"]), (gh["head_radius_m"], gh["head_up_m"], gh["head_down_m"])
    mc = cfg["crane"]["min_clearance_m"]
    ts_c = safety_eval.TruthSafety(sim.object_mesh, *hc, sample_m=0.1)
    ts_g = safety_eval.TruthSafety(sim.object_mesh, *hg, sample_m=0.1)
    cr = [v for v in views if v.unit == "crane"]
    gv = [v for v in views if v.unit == "ground"]
    ec = np.array([v.pose[:3, 3] for v in cr]).reshape(-1, 3)
    eg = np.array([v.pose[:3, 3] for v in gv]).reshape(-1, 3)
    out = {}
    for name, ts, E in (("crane", ts_c, ec), ("ground", ts_g, eg)):
        r = ts.eye_report(E, mc) if len(E) else {"n_eyes": 0, "n_below_min": 0, "min_clearance_lb_m": None, "n_touching": 0}
        out[f"{name}_eyes_safety_eval"] = {k: r.get(k) for k in ("n_eyes", "n_below_min", "n_touching", "min_clearance_lb_m")}
    ex_c, ex_g = exact_eye_clearance(sim.object_mesh, ec, hc), exact_eye_clearance(sim.object_mesh, eg, hg)
    ex = np.r_[ex_c, ex_g]
    out["eyes_exact_point_to_triangle"] = {"n_eyes": int(len(ex)), "min_clearance_m": float(ex.min()) if len(ex) else None,
                                           "n_below_0p30": int((ex < 0.30).sum()), "n_below_0p35": int((ex < 0.35).sum()),
                                           "crane_min_m": float(ex_c.min()) if len(ex_c) else None,
                                           "ground_min_m": float(ex_g.min()) if len(ex_g) else None,
                                           "note": "probe spacing 0.1 m, bound subtracted (0.087 m)"}
    n_seg = n_col = 0
    mins = []
    for sid, poly in polylines.items():
        if len(poly) > 1:
            r = (ts_g if sid.startswith("ground") else ts_c).check_path(np.array(poly))
            n_seg += r["n_segments"]
            n_col += r["n_colliding"]
            mins.append(r["min_clearance_lb_m"])
    out["segments_safety_eval"] = {"n_segments": n_seg, "n_colliding": n_col, "min_clearance_lb_m": min(mins) if mins else None}
    out["segments_seeded_sample"] = seeded_segments(sim.object_mesh, polylines,
                                                    lambda sid: hg if sid.startswith("ground") else hc, seed=1000 + seed)
    bad = out["eyes_exact_point_to_triangle"]["n_below_0p30"] + out["crane_eyes_safety_eval"]["n_below_min"] \
        + out["ground_eyes_safety_eval"]["n_below_min"]
    out["pass_hard_floor_0p30"] = bool(bad == 0 and n_col == 0 and out["segments_seeded_sample"]["n_colliding"] == 0)
    out["meets_0p35_target"] = bool(out["pass_hard_floor_0p30"] and out["eyes_exact_point_to_triangle"]["n_below_0p35"] == 0)
    # per-view rejection list (audit only; not fed back)
    lb_c = np.maximum(ts_c.head_clearance(ec) - ts_c.err_m, 0) if len(ec) else np.zeros(0)
    lb_g = np.maximum(ts_g.head_clearance(eg) - ts_g.err_m, 0) if len(eg) else np.zeros(0)
    rej = [{"unit": v.sensor_id, "eye": np.round(v.pose[:3, 3], 2).tolist(), "safety_eval_lb_m": round(float(c), 3),
            "exact_m": round(float(x), 3)} for v, c, x in list(zip(cr, lb_c, ex_c)) + list(zip(gv, lb_g, ex_g))
           if c < mc or x < 0.30]
    out["audit_rejections"] = {"n": len(rej), "items": rej[:200]}
    return out


def run(seed, ground_z, inflate, standoff, tag):
    t0 = time.time()
    cfg = I.load_config()
    cfg["layout"]["ground_min_pose_height_m"] = ground_z
    cfg["ground"]["pose_heights_m"] = [ground_z] + [x for x in cfg["ground"]["pose_heights_m"] if x > 0.45]
    cfg["routing"] = {**cfg["routing"], "grid_m": 0.5}
    I.STANDOFF_M = standoff
    sim = I.Simulator(cfg, "b787_10")
    log: list = []
    found = I.search(sim, cfg, I.derive_rng(cfg, seed, "b787_10:safe", "search"), 150000, log)
    st0 = next(e["stations"] for e in log if e["event"] == "search_coarse")
    f2, ss = I.second_search_fn(sim, cfg, found, st0, seed, None, log, 150000)
    grid = ss["grid"]
    S = I.sensed_state(grid)
    spec = I.build_spec(cfg, "motioncam", 20000)
    # ---- plan (sensed only)
    plog: list = []
    path0, _ = I.plan(sim.known_hangar, f2, spec, "stop_and_go", cfg, plog, stations=ss["viewpoints"],
                      frontier=ss["frontier"], routing=False)
    views0 = [ v for v in _views_of(path0) ]
    hc = I.head_kwargs(cfg)
    gh = I.ground_head_kwargs(cfg)
    eyes = np.array([v.pose[:3, 3] for v in views0])
    aims = eyes + np.array([v.pose[:3, 2] for v in views0]) * standoff
    sensed = np.vstack([found.points, f2.points])     # raw TLS hits + merged second-search hits (thin-part rule)
    pc = cfg["crane"]["min_clearance_m"] + 0.1
    okc = I.occupancy_eye_ok(grid, eyes, aims, (hc["head_radius_m"], hc["head_up_m"], hc["head_down_m"]), inflate, S,
                             points=sensed, point_clearance_m=pc)
    okg = I.occupancy_eye_ok(grid, eyes, aims, (gh["head_radius_m"], gh["head_up_m"], gh["head_down_m"]), inflate, S,
                             points=sensed, point_clearance_m=pc)
    isg = np.array([v.unit == "ground" for v in views0])
    ok = np.where(isg, okg, okc)
    views1 = [v for v, k in zip(views0, ok) if k]
    p = SmallPlanner(sim.known_hangar)
    p.travel_speed = cfg["crane"]["speed_mps"]["base"]
    p.dwell_s = cfg["crane"]["settle_s"]["rigid"]["base"] + spec.settle_s
    p.ground_dwell_s = cfg["ground"]["settle_s"]["base"] + spec.settle_s
    p.ground_sensor_z = ground_z
    views1 = I._balance(p, views1, "stop_and_go", cfg)          # time-balanced split across units (after the eye rule)
    router = functools.partial(I.OccupancyRouter, grid=grid, inflate_m=inflate, S=S)
    kept, path, polylines, rst = I.route_and_gate(p, views1, f2, sim.known_hangar, "stop_and_go", cfg, hc, None,
                                                  router_cls=router)
    unit_t = I._unit_times(path)
    plan_s = time.time() - t0
    # ---- truth side: footprint + audit
    pts, fid = trimesh.sample.sample_surface(sim.object_mesh, 50000, seed=seed)
    nrm = sim.object_mesh.face_normals[fid]
    tree = cKDTree(pts)
    low = [v for v in kept if v.unit == "ground" and v.pose[2, 3] < 0.5]
    low0 = [v for v in views0 if v.unit == "ground" and v.pose[2, 3] < 0.5]
    res = {"tag": tag, "seed": seed, "ground_sensor_z_m": ground_z, "inflate_m": inflate, "standoff_m": standoff,
           "planner": "sensed only, truth oracle OFF",
           "second_search": {"rays_cast": ss["stats"]["sweep"]["rays_cast"], "partial": ss["partial"],
                             "n_merged": ss["stats"]["n_merged"], "occupancy_after": ss["stats"]["occupancy_after"]},
           "counts": {"views_planned": len(views0), "views_rejected_sensed_eye_rule": int((~ok).sum()),
                      "views_after_eye_rule": len(views1), "views_rejected_unroutable_sensed": rst["views_rejected_unroutable"],
                      "views_retried_later": rst["final"].get("n_retried_later"), "views_accepted": len(kept),
                      "crane_accepted": sum(v.unit == "crane" for v in kept), "ground_accepted": sum(v.unit == "ground" for v in kept),
                      "low_ground_planned": len(low0), "low_ground_accepted": len(low),
                      "legs_direct": rst["final"]["n_legs_direct"], "legs_detour": rst["final"]["n_legs_detour"]},
           "footprint_no_occlusion": {"planned_views": footprint(views0, spec, cfg, pts, nrm, tree),
                                      "accepted_views": footprint(kept, spec, cfg, pts, nrm, tree),
                                      "accepted_low_ground": footprint(low, spec, cfg, pts, nrm, tree),
                                      "note": "upper bound (range/fov/incidence, no occlusion); NOT a coverage score"},
           "unit_time_s": unit_t, "makespan_s": max(unit_t.values()) if unit_t else 0.0,
           "plan_wall_s": round(plan_s, 1)}
    t1 = time.time()
    res["audit_oracle_off_plan"] = audit(sim, cfg, kept, polylines, seed)
    res["audit_wall_s"] = round(time.time() - t1, 1)
    # ---- labelled fallback: same sensed views, truth oracle filters views/legs
    t2 = time.time()
    try:
        oracle = I._TruthOracle(sim.object_mesh, hc, cfg["crane"]["min_clearance_m"], ground_head=gh,
                                ground_min_clearance=cfg["ground"]["head_clearance"].get("min_clearance_m", 0.3))
        kept_f, path_f, poly_f, rst_f = I.route_and_gate(p, views1, f2, sim.known_hangar, "stop_and_go", cfg, hc, oracle,
                                                         router_cls=router)
        low_f = [v for v in kept_f if v.unit == "ground" and v.pose[2, 3] < 0.5]
        ut = I._unit_times(path_f)
        res["truth_filtered_fallback"] = {
            "label": "TRUTH-FILTERED FALLBACK (oracle on): not a sensed-only plan",
            "views_accepted": len(kept_f), "rejected_head": rst_f["views_rejected_head_clearance"],
            "rejected_leg_truth": rst_f["views_rejected_truth_collision"], "rejected_unroutable": rst_f["views_rejected_unroutable"],
            "low_ground_accepted": len(low_f),
            "footprint_accepted": footprint(kept_f, spec, cfg, pts, nrm, tree),
            "footprint_low_ground": footprint(low_f, spec, cfg, pts, nrm, tree),
            "segments_colliding": rst_f["final"]["truth_n_colliding"], "makespan_s": max(ut.values()) if ut else 0.0}
    except I.UnsafeRouteError as e:
        res["truth_filtered_fallback"] = {"label": "TRUTH-FILTERED FALLBACK", "rejected_plan": str(e)}
    res["fallback_wall_s"] = round(time.time() - t2, 1)
    res["total_wall_s"] = round(time.time() - t0, 1)
    return res


def _views_of(path):
    from prototype.planner import ViewPose
    out = []
    for i in path.view_idx:
        q = path[i]
        out.append(ViewPose("ground" if q.sensor_id.startswith("ground") else "crane", q.standoff, q.pose, q.sensor_id))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--ground-z", type=float, default=0.40)
    ap.add_argument("--inflate", type=float, default=0.55)
    ap.add_argument("--standoff", type=float, default=1.4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    tag = f"s{a.seed}_g{a.ground_z:.2f}_i{a.inflate:.2f}_so{a.standoff:.1f}"
    try:
        r = run(a.seed, a.ground_z, a.inflate, a.standoff, tag)
    except Exception as e:
        import traceback
        r = {"tag": tag, "error": repr(e), "trace": traceback.format_exc()[-2000:]}
    Path(a.out).write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
    print(tag, "done", r.get("total_wall_s"), flush=True)


if __name__ == "__main__":
    main()
