"""Diagnose why sensed cells get no feasible view and where the search is blind (truth side).

Truth boundary: this file is an experiment harness. It reads object meshes (via integration.Simulator)
only to judge the planner; the planner call gets search points, hangar bounds and TLS stations only.

Run: .venv/Scripts/python -m prototype.experiments.search_diagnosis [--objects a,b] [--seed 11]
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from prototype import coverage_planner, estimation, integration as I, sensors

OUT = Path(__file__).resolve().parent / "results" / "search_diagnosis.json"
SYNTH = ["small_cube_x1", "flat_plate_x1", "tall_pole_x2", "L_shape_x2", "table_overhang_x2",
         "hollow_side_cave_x2"]
SEEN_RADIUS_M = 0.4          # a surface sample counts as sensed if a search point is this near (cell 0.25 m)
N_VIEWS_CHECK = 12           # P0/native check uses the first N greedy views (no tuning of view count)


def _normal_class(nz, thr=0.7):
    return np.where(nz > thr, "up", np.where(nz < -thr, "down", "side"))


def _frac(mask, sel):
    n = int(sel.sum())
    return {"n": n, "frac": (float(mask[sel].mean()) if n else None)}


def truth_samples(sim, n, rng_seed):
    mesh = sim.object_mesh
    pts, fid = trimesh.sample.sample_surface(mesh, n, seed=rng_seed)
    nrm = mesh.face_normals[fid]
    if sim.entry.get("exclude_floor_contact", False):
        keep = pts[:, 2] > mesh.bounds[0, 2] + 0.1
        pts, nrm = pts[keep], nrm[keep]
    return pts, nrm


def los_visible(sim, origin, pts, nrm):
    """Unobstructed straight line from `origin` to each sample, sample facing the origin."""
    d = pts - origin
    dist = np.linalg.norm(d, axis=1)
    u = d / dist[:, None]
    faces = np.einsum("ij,ij->i", nrm, -u) > 0.05
    o = pts - u * 0.02  # start 2 cm in front of the sample, shoot back at the origin
    h = sim.world.raycast(np.broadcast_to(origin, pts.shape).copy(), u, np.inf)
    vis = np.zeros(len(pts), bool)
    vis[h.ray_ids] = h.distances >= dist[h.ray_ids] - 0.03
    return vis & faces


def station_ceiling(sim, stations, pts, nrm):
    vis = np.zeros(len(pts), bool)
    for s in stations:
        vis |= los_visible(sim, np.asarray(s, float), pts, nrm)
    return vis


def diagnose_search(sim, cfg, seed, tls_rays, n_samples, log):
    cell = f"{sim.entry['id']}:diag"
    found = I.search(sim, cfg, I.derive_rng(cfg, seed, cell, "search"), tls_rays, log)
    stations = next(e["stations"] for e in log if e["event"] == "search_coarse")
    spec = I.build_spec(cfg, "motioncam", 20000)
    p_gz = cfg["layout"]["ground_min_pose_height_m"]
    kw = dict(fov_deg=spec.fov_deg, range_m=spec.range_m, overlap=cfg["crane"]["overlap"]["base"],
              standoff=I.STANDOFF_M, incidence_max_deg=cfg["sensor_modes"][spec.name]["incidence"]["max_deg"],
              viewpoints=stations, ground_z=(p_gz, max(cfg["ground"]["pose_heights_m"])),
              pose_heights=tuple(cfg["ground"]["pose_heights_m"]), n_crane=cfg["layout"]["crane_fine"],
              n_ground=cfg["layout"]["ground_fine"], min_clearance=cfg["crane"]["min_clearance_m"], wall_margin=0.15)
    t0 = time.time()
    cov = coverage_planner.plan_coverage_views(found.points, sim.known_hangar, diagnose=True, **kw)
    plan_s = time.time() - t0
    if not cov.diag:  # nothing sensed: the search itself failed, there is nothing to plan or attribute
        return found, cov, spec, stations, {"object": sim.entry["id"], "seed": seed, "found": bool(found.found), "n_search_points": int(len(found.points)), "note": "search found no object; no cells to attribute"}, kw
    d = cov.diag
    cells, nrm_c, reason, names = d["cells"], d["normals"], d["reason"], d["reason_names"]
    ncls = np.where(np.isnan(nrm_c[:, 0]), "none", _normal_class(np.nan_to_num(nrm_c[:, 2])))
    zb = np.digitize(cells[:, 2], [1, 2, 3, 5, 8])
    zb_names = ["<1m", "1-2m", "2-3m", "3-5m", "5-8m", ">8m"]
    by_reason = {names[k]: int((reason == k).sum()) for k in names}
    by_class = {c: {names[k]: int(((ncls == c) & (reason == k)).sum()) for k in names} for c in np.unique(ncls)}
    by_z = {zb_names[b]: {names[k]: int(((zb == b) & (reason == k)).sum()) for k in names} for b in np.unique(zb)}
    # ---- truth side: what the search could ever have seen
    pts, nrm = truth_samples(sim, n_samples, 1000 + seed)
    cls = _normal_class(nrm[:, 2])
    raised = pts[:, 2] > 0.05
    vis = station_ceiling(sim, stations, pts, nrm)
    tree = cKDTree(found.points)
    dn, _ = tree.query(pts)
    sensed = dn <= SEEN_RADIUS_M
    _, ci = cKDTree(cells).query(pts)
    near_cell = np.linalg.norm(cells[ci] - pts, axis=1) <= SEEN_RADIUS_M
    coverable = near_cell & (reason[ci] == 0)
    truth = {"n_samples": int(len(pts)), "seen_radius_m": SEEN_RADIUS_M, "stations": stations}
    for name, sel in [("all", np.ones(len(pts), bool)), ("up", cls == "up"), ("down", cls == "down"),
                      ("side", cls == "side"), ("down_raised_z>0.05", (cls == "down") & raised)]:
        truth[name] = {"n": int(sel.sum()),
                       "tls_line_of_sight": _frac(vis, sel)["frac"], "sensed_by_search": _frac(sensed, sel)["frac"],
                       "in_coverable_cell": _frac(coverable, sel)["frac"],
                       "los_but_not_sensed": (float((vis & ~sensed)[sel].mean()) if sel.any() else None),
                       "sensed_but_not_los": (float((sensed & ~vis)[sel].mean()) if sel.any() else None)}
    zs = np.digitize(pts[:, 2], [1, 2, 3, 5, 8])
    truth["by_height"] = {zb_names[b]: {"n": int((zs == b).sum()), "tls_line_of_sight": float(vis[zs == b].mean()),
                                        "sensed_by_search": float(sensed[zs == b].mean()),
                                        "in_coverable_cell": float(coverable[zs == b].mean()),
                                        "up_share": float((cls[zs == b] == "up").mean())} for b in np.unique(zs)}
    diagnosis = {
        "object": sim.entry["id"], "seed": seed, "tls_rays": tls_rays, "found": bool(found.found),
        "n_search_points": int(len(found.points)), "n_cells": int(len(cells)),
        "cell_m": cov.stats["cell_m"], "n_cells_no_normal": cov.stats["n_cells_no_normal"],
        "coverable": d["coverable"], "cells_without_feasible_view": int(len(cells) - d["coverable"]["baseline"]),
        "cells_without_feasible_view_frac": float(1 - d["coverable"]["baseline"] / len(cells)),
        "cell_reason_counts": by_reason, "cell_reason_by_normal_class": by_class, "cell_reason_by_height": by_z,
        "candidates": {k: d[k] for k in ("n_inbounds_candidates", "n_pass_clearance", "n_crane_candidates",
                                         "n_crane_fail_column", "n_crane_fail_clearance")},
        "planner_covered_frac_greedy": cov.stats["covered_frac"], "n_views_greedy": cov.stats["n_views"],
        "n_crane_views": cov.stats["n_crane"], "n_ground_views": cov.stats["n_ground"],
        "plan_wall_s": round(plan_s, 1), "truth_blind_spots": truth}
    return found, cov, spec, stations, diagnosis, kw


def footprint_mask(pose, spec, pts, nrm, sim, inc_deg=60.0):
    """Truth samples a view should see: in range, inside the full FOV, incidence ok, unoccluded."""
    eye, R = pose[:3, 3], pose[:3, :3]
    rel = pts - eye
    r = np.linalg.norm(rel, axis=1)
    ps = rel @ R
    z = np.maximum(ps[:, 2], 1e-9)
    ft = (math.tan(math.radians(spec.fov_deg[0] / 2)), math.tan(math.radians(spec.fov_deg[1] / 2)))
    m = (r >= spec.range_m[0]) & (r <= spec.range_m[1]) & (ps[:, 2] > 0) & (np.abs(ps[:, 0]) / z <= ft[0]) \
        & (np.abs(ps[:, 1]) / z <= ft[1])
    m &= np.einsum("ij,ij->i", nrm, -rel) / np.maximum(r, 1e-9) >= math.cos(math.radians(inc_deg))
    idx = np.flatnonzero(m)
    if len(idx):
        u = rel[idx] / r[idx, None]
        h = sim.world.raycast(np.broadcast_to(eye, (len(idx), 3)).copy(), u, np.inf)
        ok = np.zeros(len(idx), bool)
        ok[h.ray_ids] = h.distances >= r[idx][h.ray_ids] - 0.003
        m[idx] = ok
    return m


def view_check(sim, cfg, views, seed, label, max_rays, pose_scenario, pts, nrm):
    """Capture `views` at `max_rays`/`pose_scenario`; 3 mm / 100 mm coverage of the truth samples in their footprints."""
    spec = I.build_spec(cfg, "motioncam", max_rays)
    sig_t, sig_r = I.pose_sigmas(cfg, pose_scenario)
    cell = f"{sim.entry['id']}:check:{label}"
    rng_pose, rng_cap = I.derive_rng(cfg, seed, cell, "pose"), I.derive_rng(cfg, seed, cell, "capture")
    dropout = cfg["sensor_modes"][spec.name]["dropout_rate_frac"]
    inc = cfg["sensor_modes"][spec.name]["incidence"]["dropout_above_deg"]
    in_fp = np.zeros(len(pts), bool)
    c3 = np.zeros(len(pts), bool)
    c100 = np.zeros(len(pts), bool)
    n_pts, skipped, errs = 0, 0, []
    sens = {}
    for k, v in enumerate(views):
        s = sens.setdefault(v.sensor_id, sensors.Sensor(spec, v.sensor_id, seed=seed))
        c = sim.capture(s, v.pose, np.zeros(3), 0.0, I.CAPTURE_MODE["stop_and_go"], rng_cap, inc, dropout)
        fp = footprint_mask(v.pose, spec, pts, nrm, sim)
        in_fp |= fp
        if c is None:
            skipped += 1
            continue
        pose = estimation.inject_pose_noise(c.pose, sig_t, sig_r, rng_pose)
        errs.append(float(np.linalg.norm(pose[:3, 3] - c.pose[:3, 3])))
        if not len(c.points_sensor):
            continue
        w = c.points_sensor @ pose[:3, :3].T + pose[:3, 3]
        n_pts += len(w)
        idx = np.flatnonzero(fp)
        if len(idx):
            dd, _ = cKDTree(w).query(pts[idx])
            c3[idx] |= dd <= 0.003
            c100[idx] |= dd <= 0.1
    return {"label": label, "max_rays": max_rays, "resolution": list(spec.resolution), "pose_scenario": pose_scenario,
            "n_views": len(views), "n_skipped_collision": skipped, "n_cloud_points": int(n_pts),
            "n_footprint_samples": int(in_fp.sum()),
            "coverage_3mm_in_footprint": float(c3[in_fp].mean()) if in_fp.any() else None,
            "coverage_100mm_in_footprint": float(c100[in_fp].mean()) if in_fp.any() else None,
            "pose_err_mm_mean": float(np.mean(errs) * 1000) if errs else None}


def run_object(object_id, cfg, seed, tls_rays, n_samples, n_check_samples, native_rays):
    t0 = time.time()
    sim = I.Simulator(cfg, object_id)
    log: list = []
    found, cov, spec, stations, diag, kw = diagnose_search(sim, cfg, seed, tls_rays, n_samples, log)
    out = {"diagnosis": diag}
    if found.found and cov.views and cov.diag:
        # first N greedy views: coverage_planner returns them routed, so re-plan with max_views for the greedy head
        head = coverage_planner.plan_coverage_views(found.points, sim.known_hangar, max_views=N_VIEWS_CHECK, **kw).views
        pts, nrm = truth_samples(sim, n_check_samples, 2000 + seed)
        checks = [view_check(sim, cfg, head, seed, "P1_default_rays", 20000, "P1_tls_targets", pts, nrm),
                  view_check(sim, cfg, head, seed, "P0_default_rays", 20000, "P0_perfect", pts, nrm),
                  view_check(sim, cfg, head, seed, "P0_native", native_rays, "P0_perfect", pts, nrm),
                  view_check(sim, cfg, head, seed, "P1_native", native_rays, "P1_tls_targets", pts, nrm)]
        out["p0_native_checks"] = {"views_used": len(head), "unit_mix": {u: sum(v.unit == u for v in head)
                                                                         for u in ("crane", "ground")},
                                   "n_truth_samples": int(len(pts)), "checks": checks}
    out["wall_s"] = round(time.time() - t0, 1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--objects", default=",".join(SYNTH + ["b787_10"]))
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--tls-rays", type=int, default=150000)
    ap.add_argument("--samples", type=int, default=50000)
    ap.add_argument("--check-samples", type=int, default=200000)
    ap.add_argument("--native-rays", type=int, default=10 ** 9)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--merge", action="store_true", help="keep objects already in --out")
    a = ap.parse_args(argv)
    cfg = I.load_config()
    res = {"seed": a.seed, "settings": {"tls_rays": a.tls_rays, "truth_samples": a.samples,
                                         "check_samples": a.check_samples, "sensor_mode": "motioncam",
                                         "standoff_m": I.STANDOFF_M, "n_views_check": N_VIEWS_CHECK,
                                         "seen_radius_m": SEEN_RADIUS_M}, "objects": {}}
    outp = Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    if a.merge and outp.exists():
        res["objects"] = json.loads(outp.read_text(encoding="utf-8"))["objects"]
    for oid in a.objects.split(","):
        try:
            res["objects"][oid] = run_object(oid, cfg, a.seed, a.tls_rays, a.samples, a.check_samples, a.native_rays)
        except Exception as e:  # keep the other objects
            res["objects"][oid] = {"error": repr(e)}
        outp.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(oid, "done", res["objects"][oid].get("wall_s"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
