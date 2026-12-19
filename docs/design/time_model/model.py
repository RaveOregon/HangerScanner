"""Analytic time / data-volume model (design research, not submission code).
Run: python model.py   (stdlib only). Writes time_model.csv, sensitivity.csv, thresholds.csv.
All constants marked ASSUMED are planning numbers, not measurements."""
import csv, itertools, math, os
HERE = os.path.dirname(os.path.abspath(__file__))

# --- object: Boeing 787-10 sample mesh, triangle area summed from data/official/b787_10.stl (measured)
AREA_787 = 2128.0          # m2, mesh surface area (measured). Test objects unknown.
COVERABLE = 0.85           # ASSUMED: fraction of surface any sensor can see (gear bays, wheel wells, gaps)
RESCAN = 1.15              # ASSUMED: gap-fill / failed-view extra views
CRANE_SHARE = 0.50         # ASSUMED: fraction of surface area assigned to crane (top-facing); rest to ground
# --- motion
CRANE_ACC, GROUND_ACC = 0.5, 0.5   # m/s2 ASSUMED
TRANSIT = 1.10             # ASSUMED: +10% for strip turnarounds / repositioning
CRANE_ETA = 0.85           # ASSUMED: single carrier, hoist/reposition losses
def ground_eta(n):         # ASSUMED: 4% loss per extra bot (deconfliction, waiting)
    return max(0.5, 1 - 0.04 * (n - 1))
MULTI_SENSOR_EFF = 0.8     # ASSUMED: per extra sensor on one carrier, views partly redundant/shadowed
# --- fixed phases
T_SEARCH, T_PLAN = 120.0, 60.0     # s ASSUMED (wide search by 2-3 fixed units, plan)
T_REG_BASE, T_REG_PER_100M = 120.0, 10.0  # s ASSUMED serial registration/merge (pose graph + ICP + write)
# --- bytes
B_SAMPLE, B_REQ = 13, 21   # sample scan.ply: xyz f32 + uchar sensor = 13 B (measured 3,867,171 B / 297,459 pts)
                           # B_REQ adds f64 timestamp (rules say id+timestamp per point)
MEM_FACTOR = 2.5           # ASSUMED: working-set multiple of raw (float copies, KD-tree/voxel hash, normals)

# name: (search, crane_fine, ground_bots, ground_fine, label)
LAYOUTS = {
    "S":    (2, 3, 2, 2),
    "M":    (2, 5, 6, 6),
    "L8":   (3, 7, 6, 8),
    "L10":  (3, 7, 6, 10),
}

def trap(d, v, a):
    """time to travel d with trapezoid velocity profile, start/stop at rest."""
    if d <= 0: return 0.0
    if d < v * v / a: return 2 * math.sqrt(d / a)
    return d / v + v / a

def run(layout, view, cap, settle, gv, ov, cv, area=AREA_787, crane_share=CRANE_SHARE, rescan=RESCAN):
    sr, cf, gb, gf = LAYOUTS[layout]
    side = math.sqrt(view)
    pitch = side * (1 - ov)
    new_frac = 1 - ov                      # fraction of a view that is new surface (1-D overlap rule, ASSUMED)
    cov_area = area * COVERABLE
    views = cov_area / (view * new_frac) * rescan   # total fine views (sensor-stops)
    # carrier cycle time per stop
    cyc_c = trap(pitch, cv, CRANE_ACC) * TRANSIT + settle + cap
    cyc_g = trap(pitch, gv, GROUND_ACC) * TRANSIT + settle + cap
    # sensor-stops per second
    eff_c = 1 + (cf - 1) * MULTI_SENSOR_EFF               # views per stop, one crane head
    spg = gf / gb
    eff_g = (1 + (spg - 1) * MULTI_SENSOR_EFF) * gb * ground_eta(gb)
    rate_c = eff_c * CRANE_ETA / cyc_c
    rate_g = eff_g / cyc_g
    vc, vg = views * crane_share, views * (1 - crane_share)
    Tc, Tg = vc / rate_c, vg / rate_g
    Tfix = max(Tc, Tg)
    Tbal = views / (rate_c + rate_g)
    raw_pts = lambda s_mm: views * view / (s_mm * 1e-3) ** 2
    uniq = lambda s_mm: cov_area / (s_mm * 1e-3) ** 2
    reg = lambda s: T_REG_BASE + T_REG_PER_100M * raw_pts(s) / 1e8
    row = dict(layout=layout, search=sr, crane_fine=cf, ground_bots=gb, ground_fine=gf,
               view_m2=view, capture_s=cap, settle_s=settle, ground_mps=gv, overlap=ov, crane_mps=cv,
               fine_views=round(views), crane_views=round(vc), ground_views=round(vg),
               crane_min=round(Tc / 60, 1), ground_min=round(Tg / 60, 1),
               scan_min_fixed_split=round(Tfix / 60, 1), scan_min_balanced=round(Tbal / 60, 1),
               crane_share_balanced=round(rate_c / (rate_c + rate_g), 2),
               bottleneck="crane" if Tc > Tg else "ground")
    for s in (2, 3, 5):
        row[f"raw_Mpts_{s}mm"] = round(raw_pts(s) / 1e6)
    row["unique_Mpts_3mm"] = round(uniq(3) / 1e6)
    r3 = raw_pts(3)
    row["raw_GB_3mm_13B"] = round(r3 * B_SAMPLE / 1e9, 2)
    row["raw_GB_3mm_21B"] = round(r3 * B_REQ / 1e9, 2)
    row["ram_GB_3mm_21B"] = round(r3 * B_REQ * MEM_FACTOR / 1e9, 1)
    row["raw_GB_2mm_21B"] = round(raw_pts(2) * B_REQ / 1e9, 2)
    row["ram_GB_2mm_21B"] = round(raw_pts(2) * B_REQ * MEM_FACTOR / 1e9, 1)
    row["disk_GB_3mm"] = round(r3 * B_REQ * 2.0 / 1e9 + uniq(3) * B_REQ / 1e9, 1)  # raw + one intermediate + merged
    total_f = T_SEARCH + T_PLAN + Tfix + reg(3)
    total_b = T_SEARCH + T_PLAN + Tbal + reg(3)
    row["total_min_fixed"] = round(total_f / 60, 1)
    row["total_min_balanced"] = round(total_b / 60, 1)
    def flag(t):
        return "pass30" if t <= 1800 else ("pass48" if t <= 2880 else "fail48")
    row["feas_fixed"] = flag(total_f)
    row["feas_balanced"] = flag(total_b)
    return row

VIEW = (0.2, 0.5, 1.0, 2.0); CAP = (0.5, 1, 2); SET = (0.5, 1.5, 3); GV = (0.4, 0.8, 1.0)
OV = (0.3, 0.4, 0.5, 0.6); CV = (0.25, 0.5, 1.0)
BASE = dict(view=0.5, cap=1, settle=1.5, gv=0.8, ov=0.4, cv=0.5)

if __name__ == "__main__":
    rows = [run(l, v, c, s, g, o, k) for l in LAYOUTS for v, c, s, g, o, k in
            itertools.product(VIEW, CAP, SET, GV, OV, CV)]
    with open(os.path.join(HERE, "time_model.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    # one-at-a-time sensitivity around BASE (fixed split total minutes)
    sens = []
    for l in LAYOUTS:
        b = run(l, **BASE)["total_min_fixed"]
        for k, vals in (("view", VIEW), ("cap", CAP), ("settle", SET), ("gv", GV), ("ov", OV), ("cv", CV)):
            for x in vals:
                p = dict(BASE); p[k] = x
                r = run(l, **p)
                sens.append(dict(layout=l, param=k, value=x, base_total_min=b,
                                 total_min_fixed=r["total_min_fixed"], total_min_balanced=r["total_min_balanced"],
                                 fine_views=r["fine_views"]))
        for k, vals in (("area_x", (0.5, 0.75, 1.0, 1.5)), ("crane_share", (0.3, 0.4, 0.5, 0.6, 0.7)), ("rescan", (1.0, 1.15, 1.4))):
            for x in vals:
                kw = dict(BASE)
                if k == "area_x": kw["area"] = AREA_787 * x
                if k == "crane_share": kw["crane_share"] = x
                if k == "rescan": kw["rescan"] = x
                r = run(l, **kw)
                sens.append(dict(layout=l, param=k, value=x, base_total_min=b,
                                 total_min_fixed=r["total_min_fixed"], total_min_balanced=r["total_min_balanced"],
                                 fine_views=r["fine_views"]))
    with open(os.path.join(HERE, "sensitivity.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(sens[0])); w.writeheader(); w.writerows(sens)
    # kill thresholds: bisect on a single parameter at BASE, fixed split, total <= limit
    def bisect(l, key, lo, hi, limit_min, increasing=True):
        for _ in range(60):
            mid = (lo + hi) / 2
            p = dict(BASE); p[key] = mid
            t = run(l, **p)["total_min_fixed"]
            ok = t <= limit_min
            if increasing: lo, hi = (mid, hi) if ok else (lo, mid)
            else:          lo, hi = (lo, mid) if ok else (mid, hi)
        return round(lo if increasing else hi, 2)
    th = []
    for l in LAYOUTS:
        for lim in (30, 48):
            th.append(dict(layout=l, limit_min=lim,
                max_settle_s=bisect(l, "settle", 0.0, 30, lim),
                min_view_m2=bisect(l, "view", 0.05, 50, lim, increasing=False),
                max_overlap=bisect(l, "ov", 0.0, 0.9, lim),
                max_capture_s_at_settle1p5=bisect(l, "cap", 0.0, 30, lim)))
    with open(os.path.join(HERE, "thresholds.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(th[0])); w.writeheader(); w.writerows(th)
    print(len(rows), "rows")
    for l in LAYOUTS:
        print(l, {k: v for k, v in run(l, **BASE).items() if k in ("fine_views","crane_min","ground_min","scan_min_fixed_split","scan_min_balanced","total_min_fixed","total_min_balanced","raw_Mpts_3mm","raw_GB_3mm_21B","ram_GB_3mm_21B","disk_GB_3mm","bottleneck")})


