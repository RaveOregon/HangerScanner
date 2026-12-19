"""Body-clearance audit step 2 (truth/simulator side ONLY; planner must never import this). Reads the cache from body_clearance_plan.
Run: .venv/Scripts/python -m prototype.experiments.body_clearance_audit <cache.pkl> <out.json>
Exact distances = trimesh.proximity.closest_point (point-to-triangle) on the real b787 mesh from dense point samples of an envelope surface."""
import json, pickle, sys, time
import numpy as np, trimesh
from trimesh.proximity import closest_point
from prototype import integration as I, safety_eval

def cyl_pts(c, r, zlo, zhi, step=0.05):
    """Surface points of a vertical solid cylinder centred (xy) on c, z in [zlo,zhi]."""
    n = max(int(2 * np.pi * r / step), 12); a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    zs = np.linspace(zlo, zhi, max(int((zhi - zlo) / step), 2) + 1)
    side = np.array([[c[0] + r * np.cos(t), c[1] + r * np.sin(t), z] for z in zs for t in a])
    cap = [np.array([[c[0] + rr * np.cos(t), c[1] + rr * np.sin(t), z] for t in a]) for z in (zlo, zhi) for rr in np.arange(step, r, step)]
    return np.vstack([side] + cap + [np.array([[c[0], c[1], zlo], [c[0], c[1], zhi]])])

def box_pts(T, lo, hi, step=0.05):
    """Surface points of an oriented box (local lo..hi) placed by 4x4 T."""
    g = [np.linspace(lo[i], hi[i], max(int((hi[i] - lo[i]) / step), 1) + 1) for i in range(3)]
    X = np.array(np.meshgrid(*g, indexing="ij")).reshape(3, -1).T
    on = np.zeros(len(X), bool)
    for i in range(3): on |= np.isclose(X[:, i], lo[i]) | np.isclose(X[:, i], hi[i])
    X = X[on]
    return X @ T[:3, :3].T + T[:3, 3]

def dist(mesh, P):
    return float(closest_point(mesh, P)[1].min())

def main(cache, out):
    t0 = time.time()
    C = pickle.load(open(cache, "rb")); base = I.load_config()
    sim = I.Simulator(base, "b787_10"); mesh = sim.object_mesh
    head, gh = C["head"], C["ghead"]
    hr = lambda h: (h["head_radius_m"], h["head_up_m"], h["head_down_m"])
    views = C["views"]; ceil = float(sim.known_hangar["bounds_max"][2]); floor = 0.0  # hangar_mesh bounds_min z is -0.5 (slab); object mesh and planner use z=0 as the floor
    crane = [(i, p) for i, (s, p) in enumerate(views) if s.startswith("crane")]
    ground = [(i, p) for i, (s, p) in enumerate(views) if s.startswith("ground")]
    R = {"audit_scope": "b787_10 seed 11, ground sensor 0.40 m, accepted routed plan re-planned by prototype/experiments/body_clearance_plan.py",
         "mesh_z_range_m": [float(mesh.bounds[0][2]), float(mesh.bounds[1][2])], "hangar_z_range_m": [float(sim.known_hangar["bounds_min"][2]), ceil], "floor_z_used_m": floor,
         "n_accepted_views": len(views), "n_crane_views": len(crane), "n_ground_views": len(ground)}
    QUICK = len(sys.argv) > 3 and sys.argv[3] == 'EF'
    fc = safety_eval.TruthSafety(mesh, hr(head)[0], up=hr(head)[1], down=hr(head)[2], sample_m=0.1)
    ce = np.array([p[:3, 3] for _, p in crane]); ge = np.array([p[:3, 3] for _, p in ground]); hc = hr(head); hg = hr(gh)
    if QUICK:
        R.update({k: v for k, v in json.load(open(out)).items() if k[:2] in ('A_','B_','C_','D_')})
    else:
        # --- A. reproduce the sampled gate on this plan
        fc = safety_eval.TruthSafety(mesh, *hr(head)[:1], up=hr(head)[1], down=hr(head)[2], sample_m=0.1)
        fg = safety_eval.TruthSafety(mesh, hr(gh)[0], up=hr(gh)[1], down=hr(gh)[2], sample_m=0.1)
        ce = np.array([p[:3, 3] for _, p in crane]); ge = np.array([p[:3, 3] for _, p in ground])
        dc = fc.head_clearance(ce); dg = fg.head_clearance(ge)
        segs = []
        for sid, poly in C["polylines"].items():
            ts = fg if sid.startswith("ground") else fc
            for k in range(len(poly) - 1):
                segs.append((sid, k, poly[k], poly[k + 1], ts.segment_clearance(poly[k], poly[k + 1])))
        sc = np.array([s[4] for s in segs]); w = int(sc.argmin())
        R["A_sampled_gate_reproduced"] = {
            "checker": "safety_eval.TruthSafety sample_m=0.1 (same sampler as the gate)",
            "crane_eye_min_clearance_m": float(dc.min()), "ground_eye_min_clearance_m": float(dg.min()),
            "n_segments": len(segs), "min_segment_clearance_m": float(sc.min()),
            "min_segment": {"unit": segs[w][0], "index": segs[w][1], "a": segs[w][2].tolist(), "b": segs[w][3].tolist()},
            "n_segments_below_0p3": int((sc < 0.3).sum()), "n_segments_below_0p15": int((sc < 0.15).sum()),
            "note": "gate bar is only 'swept head volume does not touch'; 0.3 m margin is applied to eyes, not to travel legs"}
        # --- B. exact point-to-triangle vs sampled
        ex_eye = closest_point(mesh, ce)[1]; exg = closest_point(mesh, ge)[1]
        R["B_exact_eye_point_to_triangle"] = {
            "method": "trimesh.proximity.closest_point (exact point-to-triangle) from each eye POINT",
            "crane_min_eye_point_dist_m": float(ex_eye.min()), "ground_min_eye_point_dist_m": float(exg.min()),
            "note": "eye point only, not the head cylinder; the cylinder is always closer"}
        def exact_cyl(e, h): return dist(mesh, cyl_pts(e, h[0], e[2] - h[2], e[2] + h[1]))
        order = np.argsort(dc)[:40]; hc = hr(head)
        ex = [(float(dc[i]), exact_cyl(ce[i], hc)) for i in order]
        R["B_exact_head_cylinder_crane_40_smallest_sampled"] = {
            "method": "cylinder surface sampled every 0.05 m (<=0.025 m discretisation) then exact point-to-triangle distance to the mesh",
            "head_cylinder_m": {"radius": hc[0], "up": hc[1], "down": hc[2]},
            "pairs_sampled_vs_exact_m": [[round(a, 4), round(b, 4)] for a, b in ex],
            "min_exact_m": float(min(b for _, b in ex)), "max_sampled_minus_exact_m": float(max(a - b for a, b in ex)),
            "n_exact_below_0p3": int(sum(b < 0.3 for _, b in ex))}
        gorder = np.argsort(dg)[:15]; hg = hr(gh)
        exg2 = [(float(dg[i]), exact_cyl(ge[i], hg)) for i in gorder]
        R["B_exact_head_cylinder_ground_15_smallest_sampled"] = {
            "pairs_sampled_vs_exact_m": [[round(a, 4), round(b, 4)] for a, b in exg2], "min_exact_m": float(min(b for _, b in exg2)),
            "n_exact_below_0p3": int(sum(b < 0.3 for _, b in exg2))}
        # --- C. exact swept leg: the 0.09 m segment and the 12 smallest
        def exact_seg(unit, a, b):
            h = hg if unit.startswith("ground") else hc
            L = np.linalg.norm(b - a); ts = np.linspace(0, 1, max(int(L / 0.1), 1) + 1)
            return min(dist(mesh, cyl_pts(a + t * (b - a), h[0], a[2] + t * (b[2] - a[2]) - h[2], a[2] + t * (b[2] - a[2]) + h[1], step=0.08)) for t in ts)
        worst = np.argsort(sc)[:12]
        R["C_exact_swept_segments"] = {
            "method": "head cylinder placed every 0.1 m along the leg, surface sampled 0.08 m, exact point-to-triangle distance",
            "legs": [{"unit": segs[i][0], "index": segs[i][1], "sampled_m": float(sc[i]), "exact_m": exact_seg(segs[i][0], segs[i][2], segs[i][3]), "len_m": float(np.linalg.norm(segs[i][3] - segs[i][2]))} for i in worst],
            "saved_b787_result_min_swept_segment_m": 0.0901392639440356,
            "note": "0.09 m is the minimum swept-leg clearance in safe_paths.json (ground_0p40). The gate only requires >0 for legs, so 0.09 m passes while the 0.3 m eye margin is not applied to legs"}
        # --- D. sensor body in tilted views (assumed envelope, no MotionCam CAD in repo)
        body_lo, body_hi = np.array([-0.15, -0.05, -0.15]), np.array([0.15, 0.05, 0.0])  # sensor frame: +z boresight; box sits behind the optical centre
        rows = []
        for i, p in crane:
            up = float(np.degrees(np.arcsin(np.clip(p[2, 2], -1, 1))))  # boresight elevation above horizontal
            rows.append((i, up))
        tilt = np.array([r[1] for r in rows])
        R["D_tilt_distribution_crane_deg_elevation_of_boresight"] = {"min": float(tilt.min()), "max": float(tilt.max()),
            "n_looking_down_more_than_45": int((tilt < -45).sum()), "n_looking_up": int((tilt > 0).sum()), "n_within_30_of_horizontal": int((np.abs(tilt) <= 30).sum())}
        sel = list(np.argsort(dc)[:30]) + list(np.random.default_rng(0).choice(len(crane), 30, replace=False))
        sb = []
        for k in sel:
            i, p = crane[int(k)]
            bd = dist(mesh, box_pts(p, body_lo, body_hi)); cd = float(dc[int(k)])
            sb.append({"view": int(i), "elev_deg": round(rows[int(k)][1], 1), "head_cyl_sampled_m": round(cd, 3), "sensor_box_exact_m": round(bd, 3)})
        R["D_sensor_body_box_vs_head_cylinder_crane"] = {
            "envelope": "ASSUMED box 0.30 x 0.10 x 0.15 m behind the optical centre in the sensor frame (PhoXi-L-like; MotionCam CAD absent), oriented by the view pose",
            "samples": sb, "min_box_exact_m": min(s["sensor_box_exact_m"] for s in sb),
            "n_box_closer_than_cylinder": sum(s["sensor_box_exact_m"] < s["head_cyl_sampled_m"] - 0.02 for s in sb),
            "n_box_below_0p3": sum(s["sensor_box_exact_m"] < 0.3 for s in sb)}
    # --- E. cable/column above the crane eye to the ceiling, and ground mast floor->eye
    def line_d(a, b, r=0.05):
        n = max(int(np.linalg.norm(b - a) / 0.05), 1); P = a + np.linspace(0, 1, n + 1)[:, None] * (b - a); return dist(mesh, P) - r
    cab = np.array([line_d(e, np.array([e[0], e[1], ceil])) for e in ce])
    R["E_cable_column_eye_to_ceiling_crane"] = {"assumed_cable_radius_m": 0.05, "n": len(cab), "min_m": float(cab.min()), "n_below_0p3": int((cab < 0.3).sum()), "n_below_0": int((cab < 0).sum())}
    mast = np.array([line_d(np.array([e[0], e[1], floor]), e) for e in ge])
    R["E_mast_floor_to_eye_ground"] = {"assumed_mast_radius_m": 0.05, "n": len(mast), "min_m": float(mast.min()), "n_below_0p3": int((mast < 0.3).sum()), "n_below_0": int((mast < 0).sum()),
        "ground_eye_heights_m": sorted({round(float(e[2] - floor), 2) for e in ge})}
    # --- F. ground body envelope: MiR 0.81 x 0.58 x 0.30, wheels z<0.1; inscribed worst-case disc r=0.5, z 0..0.3
    gp = []
    for sid, poly in C["polylines"].items():
        if sid.startswith("ground"):
            for k in range(len(poly) - 1):
                a, b = poly[k], poly[k + 1]; L = np.linalg.norm(b - a)
                for t in np.linspace(0, 1, max(int(L / 0.25), 1) + 1): gp.append(a + t * (b - a))
    gp = np.array(gp); gz = floor
    sel = gp[:: max(len(gp) // 400, 1)]
    bd = np.array([dist(mesh, cyl_pts(q, 0.5, gz, gz + 0.3, step=0.1)) for q in sel])
    wd = np.array([dist(mesh, cyl_pts(q, 0.5, gz, gz + 0.1, step=0.1)) for q in sel])
    R["F_ground_body_footprint_along_routes"] = {
        "envelope": "MiR250 collision bounds x[-0.404,0.395] y[+-0.29] z[0.034,0.30]; wheels r0.1 / casters r0.0625 reach z=0. Worst-case heading-free disc r=0.5 m, z 0..0.3 m (body centre assumed under the sensor: UNMODELED mount offset)",
        "n_route_points_sampled": int(len(sel)), "of_total": int(len(gp)),
        "min_body_disc_m": float(bd.min()), "n_below_0": int((bd <= 0.0).sum()), "n_below_0p3": int((bd < 0.3).sum()),
        "min_wheel_band_z0_0p1_m": float(wd.min()), "n_wheel_band_below_0p05": int((wd < 0.05).sum()),
        "gate_cylinder_z_band_at_0p40_m": [0.4 - gh["head_down_m"], 0.4 + gh["head_up_m"]], "gate_cylinder_z_band_at_0p36_m": [0.36 - gh["head_down_m"], 0.36 + gh["head_up_m"]]}
    # truth mesh samples below 0.1 m / 0.3 m above floor (what low body parts could hit)
    P = fc.points
    R["F_mesh_low_geometry"] = {"n_sample_points_z_below_floor_plus_0p3": int((P[:, 2] < gz + 0.3).sum()), "n_below_floor_plus_0p1": int((P[:, 2] < gz + 0.1).sum()), "min_z": float(P[:, 2].min())}
    R["seconds"] = round(time.time() - t0, 1)
    json.dump(R, open(out, "w"), indent=1, default=float); print("ok", R["seconds"])

if __name__ == "__main__":
    main(*sys.argv[1:3])
