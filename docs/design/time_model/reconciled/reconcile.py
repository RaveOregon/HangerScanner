"""Reconciled Small/Medium/Large time + point/RAM model (design research, stdlib only).

Run:  python reconcile.py            -> writes reconciled.csv next to this file, prints tables
      python reconcile.py --legacy   -> also replays time_model/model.py's baseline to show the
                                        unified stop-and-go formula reproduces it

Every constant lives in PARAMS (best, base, worst). 'best' = fastest/smallest, 'worst' = slowest/largest.
ASSUMED values are planning numbers, not measurements. Nothing here is submission code.
"""
import csv, math, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))

# name: (best, base, worst, unit, source / status)
PARAMS = {
    "view_m2":        (1.25, 0.70, 0.40, "m2",  "usable 3 mm view. MotionCam M+ 1.317x0.951 m at 1.6 m x0.75 edge loss ~0.94; Zivid LR110 1.09x0.85 at 1.1 m x0.75 ~0.69; small.json gate needs >=1.0 to continue. ASSUMED"),
    "spacing_mm":     (4.0, 3.0, 2.0,  "mm",  "output point spacing; 3 mm target; T1 wants p95<=2 mm so 2 mm is the RAM-worst case"),
    "capture_s":      (0.05, 0.5, 1.0, "s",   "stop-and-go capture. MotionCam 10 ms/50 ms frame; small.json base 0.5; Zivid up to 1.0. Continuous mode ignores it"),
    "crane_settle_s": (2.0, 5.0, 15.0, "s",   "small.json rigid 2/5/8, hung 5/10/15; continuous report 5 s; time_model used 1.5 s for everything"),
    "ground_settle_s":(0.3, 0.6, 1.0, "s",    "small.json 0.3/0.6/1.0; AMR settle has no vendor source"),
    "crane_v":        (0.67, 0.5, 0.2, "m/s", "bridge up to 0.67 (Demag); small.json 0.2-0.67 base 0.5; continuous report 0.2-0.3 until frame skew is resolved"),
    "ground_v":       (0.8, 0.5, 0.3,  "m/s", "small.json 0.3/0.5/0.8; MiR250 2.0 m/s max"),
    "crane_acc":      (0.35, 0.2, 0.15, "m/s2", "small.json 0.15/0.2/0.35; time_model used 0.5"),
    "ground_acc":     (0.3, 0.3, 0.3,  "m/s2", "MiR250 with payload; fixed"),
    "crane_turn_s":   (15.0, 25.0, 40.0, "s", "row turn/corner: decel + shift + shaped accel. small.json 15/25/40"),
    "ground_turn_s":  (5.0, 10.0, 20.0, "s",  "ground reversal/lap change (height step). ASSUMED; no earlier doc priced it"),
    "overlap":        (0.25, 0.30, 0.40, "frac", "small.json 0.25/0.30/0.40; time_model used 0.40 base"),
    "array_eff":      (0.9, 0.8, 0.6,  "frac", "value of each extra sensor on one carrier (shadowing, redundancy). time_model 0.8 ASSUMED"),
    "crane_eta":      (0.95, 0.85, 0.7, "frac", "single-carrier hoist/reposition loss. time_model 0.85 ASSUMED"),
    "ground_loss":    (0.02, 0.04, 0.08, "per extra bot", "deconfliction loss; efficiency = max(0.5, 1 - loss*(bots-1)). time_model 0.04 ASSUMED"),
    "rework":         (1.0, 1.15, 1.3, "x",   "gap-fill/rescan multiplier. time_model 1.15; continuous report 1.3"),
    "crane_share":    (0.4, 0.5, 0.6,  "frac", "787 workload only: share of surface the crane must do. time_model 0.5; T3 grid 0.5-0.6"),
    "lrun_787_m":     (60.0, 30.0, 15.0, "m", "787 workload only: mean crane row length (continuous). ASSUMED; wings/fuselage give short rows"),
    "frame_redundancy":(1.0, 1.5, 3.0, "x",   "continuous only: extra frames kept for pose refinement/skew beyond the overlap rule"),
    "tls_stations":   (1, 2, 3, "count", "TLS dome setups needed (small.json 2-3)"),
    "plan_s":         (30.0, 60.0, 120.0, "s", "time_model 60 s ASSUMED"),
    "reg_base_s":     (60.0, 120.0, 300.0, "s", "serial registration/merge; time_model 120 s ASSUMED"),
    "reg_per_100M_s": (5.0, 10.0, 20.0, "s/100M pts", "time_model 10 ASSUMED"),
}
FIXED = dict(transit=1.10, coverable=0.85, tls_dome_s=120.0, b_req=21, b_sample=13, mem_factor=2.5, aspect=1.0)

# fleet: (TLS units, crane fine sensors, ground bots, ground fine sensors) from canonical_layouts.csv
LAYOUTS = {"S": (1, 2, 4, 4), "M": (1, 4, 5, 6), "L": (2, 6, 6, 9)}
# workloads. 787: 2,128 m2 mesh (time_model, small.json). Class boxes: continuous report (L x W x H, m).
BOX = {"S": (20, 15, 6), "M": (40, 30, 10), "L": (60, 50, 20)}
AREA_787, PERIM_787 = 2128.0, 256.0
CASES = [("S", "S"), ("M", "M"), ("L", "L"), ("S", "787"), ("M", "787"), ("L", "787")]  # (fleet, workload)

def at(which):
    i = {"best": 0, "base": 1, "worst": 2}[which]
    return {k: v[i] for k, v in PARAMS.items()}

def trap(d, v, a):
    if d <= 0: return 0.0
    return 2 * math.sqrt(d / a) if d < v * v / a else d / v + v / a

def workload(wl, p, nbots):
    """-> crane_area, ground_area, total_surface, crane_run_m, ground_run_m  (m2, m)"""
    if wl == "787":
        a = AREA_787
        return a * p["crane_share"], a * (1 - p["crane_share"]), a, p["lrun_787_m"], PERIM_787 / nbots
    l, w, h = BOX[wl]
    top, sides, per = l * w, 2 * (l + w) * h, 2 * (l + w)
    band = min(3.0, h) / h
    return top + sides * (1 - band), sides * band, top + sides, max(l, w), per / nbots

def model(fleet, wl, mode, p, rule2d=True, legacy_total=False):
    ntls, kc, gb, gf = LAYOUTS[fleet] if isinstance(fleet, str) else fleet
    ca, ga, tot, lrc, lrg = workload(wl, p, gb)
    cov, rw = p.get("coverable", FIXED["coverable"]), p["rework"]
    ov = p["overlap"]; side = math.sqrt(p["view_m2"])
    keff_c = 1 + (kc - 1) * p["array_eff"]
    spg = gf / gb
    eta_g = max(0.5, 1 - p["ground_loss"] * (gb - 1))
    keff_g = (1 + (spg - 1) * p["array_eff"]) * gb * eta_g
    if mode == "stop":
        new = (1 - ov) ** 2 if rule2d else (1 - ov)
        step = side * (1 - ov)
        cyc_c = trap(step, p["crane_v"], p["crane_acc"]) * FIXED["transit"] + p["crane_settle_s"] + p["capture_s"]
        cyc_g = trap(step, p["ground_v"], p["ground_acc"]) * FIXED["transit"] + p["ground_settle_s"] + p["capture_s"]
        vc = ca * cov * rw / (p["view_m2"] * new); vg = ga * cov * rw / (p["view_m2"] * new)
        tc = vc / (keff_c * p["crane_eta"] / cyc_c); tg = vg / (keff_g / cyc_g)
        stops = vc + vg
    else:
        sw = side * (1 - ov)
        vec = lrc / (lrc / p["crane_v"] + p["crane_turn_s"])      # effective speed incl. turn per row
        veg = lrg / (lrg / p["ground_v"] + p["ground_turn_s"])
        tc = ca * cov * rw / (sw * keff_c * vec * p["crane_eta"])
        tg = ga * cov * rw / (sw * keff_g * veg)
        stops = 0
    scan = max(tc, tg)
    sp = p["spacing_mm"] * 1e-3
    red = 1.0 if mode == "stop" else p["frame_redundancy"]
    newa = (1 - ov) ** 2 if rule2d else (1 - ov)
    raw = tot * cov * rw / newa / sp ** 2 * red
    uniq = tot * cov / sp ** 2
    search = FIXED["tls_dome_s"] * math.ceil(p["tls_stations"] / ntls)
    reg = p["reg_base_s"] + p["reg_per_100M_s"] * raw / 1e8
    total = search + p["plan_s"] + scan + reg
    b, m = FIXED["b_req"], FIXED["mem_factor"]
    return dict(crane_min=tc / 60, ground_min=tg / 60, scan_min=scan / 60, total_min=total / 60,
                bottleneck="crane" if tc >= tg else "ground", stops=stops,
                raw_Mpts=raw / 1e6, unique_Mpts=uniq / 1e6, raw_GB=raw * b / 1e9,
                ram_whole_GB=raw * b * m / 1e9, ram_stream_GB=uniq * b * m / 1e9,
                serial_min=(search + p["plan_s"] + reg) / 60)

def tornado(fleet, wl, mode):
    base = model(fleet, wl, mode, at("base"))["total_min"]; rows = []
    for k in PARAMS:
        lo = dict(at("base")); lo[k] = PARAMS[k][0]; hi = dict(at("base")); hi[k] = PARAMS[k][2]
        a, b = model(fleet, wl, mode, lo)["total_min"], model(fleet, wl, mode, hi)["total_min"]
        rows.append((abs(b - a), k, a, b))
    rows.sort(reverse=True); return base, rows

def first_break(fleet, wl, mode, limit):
    """Base passes: degrade one parameter at a time base->worst; report the smallest fraction t that breaks the limit.
    Base fails: improve one parameter base->best; report the smallest t that rescues it."""
    base = at("base"); t0 = model(fleet, wl, mode, base)["total_min"]
    passing = t0 <= limit; out = []
    for k, (be, ba, wo, *_r) in PARAMS.items():
        end = wo if passing else be
        def f(t):
            p = dict(base); p[k] = ba + (end - ba) * t
            return model(fleet, wl, mode, p)["total_min"]
        if (f(1) > limit) if passing else (f(1) <= limit):
            lo, hi = 0.0, 1.0
            for _ in range(40):
                mid = (lo + hi) / 2
                if (f(mid) > limit) if passing else (f(mid) <= limit): hi = mid
                else: lo = mid
            out.append((hi, k, ba + (end - ba) * hi))
    out.sort()
    if not out: return "none alone" if passing else "no single parameter rescues it"
    t, k, v = out[0]
    fmt = f"{v:.3g}"
    return (f"breaks: {k}->{fmt} (t={t:.2f} of base->worst)" if passing else f"rescue: {k}->{fmt} (t={t:.2f} of base->best)")

def montecarlo(fleet, wl, mode, n=3000, seed=20261218):
    rnd = random.Random(seed); xs = []
    for _ in range(n):
        p = {}
        for k, (be, ba, wo, *_r) in PARAMS.items():
            lo, hi = min(be, wo), max(be, wo)
            p[k] = ba if lo == hi else rnd.triangular(lo, hi, ba)
        p["tls_stations"] = max(1, round(p["tls_stations"]))
        xs.append(model(fleet, wl, mode, p)["total_min"])
    xs.sort(); q = lambda f: xs[int(f * (len(xs) - 1))]
    return q(0.1), q(0.5), q(0.9), sum(x <= 48 for x in xs) / n, sum(x <= 30 for x in xs) / n

def main():
    rows = []; report = []
    for fleet, wl in CASES:
        for mode in ("stop", "cont"):
            sc = {s: model(fleet, wl, mode, at(s)) for s in ("best", "base", "worst")}
            base_t, tor = tornado(fleet, wl, mode)
            p10, p50, p90, f48, f30 = montecarlo(fleet, wl, mode)
            b48, b30 = first_break(fleet, wl, mode, 48), first_break(fleet, wl, mode, 30)
            for s, r in sc.items():
                rows.append(dict(fleet=fleet, workload=wl, mode=mode, scenario=s,
                    crane_scan_min=round(r["crane_min"], 1), ground_scan_min=round(r["ground_min"], 1), bottleneck=r["bottleneck"],
                    scan_min=round(r["scan_min"], 1), serial_min=round(r["serial_min"], 1), total_min=round(r["total_min"], 1),
                    meets_48=r["total_min"] <= 48, meets_30=r["total_min"] <= 30,
                    sensor_stops=round(r["stops"]), raw_Mpts=round(r["raw_Mpts"]), unique_Mpts=round(r["unique_Mpts"]),
                    raw_GB_21B=round(r["raw_GB"], 1), ram_whole_cloud_GB=round(r["ram_whole_GB"], 1), ram_streamed_GB=round(r["ram_stream_GB"], 1),
                    mc_p10_total=round(p10, 1), mc_p50_total=round(p50, 1), mc_p90_total=round(p90, 1),
                    mc_frac_le48=round(f48, 2), mc_frac_le30=round(f30, 2),
                    main_driver=tor[0][1], driver_best_total=round(tor[0][2], 1), driver_worst_total=round(tor[0][3], 1),
                    second_driver=tor[1][1], first_break_48=b48, first_break_30=b30))
            report.append((fleet, wl, mode, sc, p10, p50, p90, f48, tor[:4], b48, b30))
    with open(os.path.join(HERE, "reconciled.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("fleet wl   mode  best/base/worst total min | MC p10/p50/p90 | P(<=48) P(<=30) | bottleneck(base) | driver")
    for fl, wl, mode, sc, p10, p50, p90, f48, tor, b48, b30 in report:
        print(f"{fl:5s} {wl:4s} {mode:5s} {sc['best']['total_min']:7.1f} {sc['base']['total_min']:7.1f} {sc['worst']['total_min']:7.1f} | "
              f"{p10:6.1f} {p50:6.1f} {p90:6.1f} | {f48:.2f} | {sc['base']['bottleneck']} | " +
              ", ".join(f"{k}({a:.0f}-{b:.0f})" for _, k, a, b in tor[:3]))
        print(f"        48: {b48}\n        30: {b30}")
    print("\nPoints/RAM (base):")
    for fl, wl, mode, sc, *_ in report:
        r = sc["base"]
        if mode == "stop" or True:
            print(f"{fl} {wl} {mode}: raw {r['raw_Mpts']:.0f} M pts, unique {r['unique_Mpts']:.0f} M, raw {r['raw_GB']:.1f} GB, RAM whole {r['ram_whole_GB']:.1f} GB, streamed {r['ram_stream_GB']:.1f} GB")
    if "--legacy" in sys.argv: legacy()
    if "--walk" in sys.argv: walks()
    if "--thresholds" in sys.argv: thresholds()

def legacy():
    """Replay time_model/model.py baseline (1-D overlap, 0.5 m2, capture 1, settle 1.5, ov .4, accel .5, same legacy fleets)."""
    p = at("base"); p.update(view_m2=0.5, capture_s=1.0, crane_settle_s=1.5, ground_settle_s=1.5, overlap=0.4,
                             crane_v=0.5, ground_v=0.8, crane_acc=0.5, ground_acc=0.5, tls_stations=1, reg_base_s=120, array_eff=0.8)
    print("\nLegacy replay (time_model baseline), published: S 142, M 79, L8 59 min")
    for name, fl in (("S", (1, 3, 2, 2)), ("M", (1, 5, 6, 6)), ("L8", (1, 7, 6, 8))):
        r = model(fl, "787", "stop", p, rule2d=False)
        print(name, round(r["total_min"], 1), "crane", round(r["crane_min"], 1), "ground", round(r["ground_min"], 1))



def _walk(title, fleet, wl, mode, start, steps, rule2d=True, key="crane_min"):
    print("\n" + title)
    p = dict(start); fl = fleet
    for label, ch in [("start", {})] + steps:
        if "fleet" in ch: fl = ch.pop("fleet")
        if "rule2d" in ch: rule2d = ch.pop("rule2d")
        p.update(ch)
        r = model(fl, wl, mode, p, rule2d=rule2d)
        print(f"  {label:58s} {key.split('_')[0]} {r[key]:7.1f} min   total {r['total_min']:7.1f}")

def walks():
    b = at("base")
    # A. continuous report, class-S crane workload (published ~11 min continuous, ~44 min stop-and-go, incl. x1.3)
    rep = dict(b, coverable=1.0, rework=1.3, array_eff=1.0, crane_eta=1.0, view_m2=1.306, overlap=0.30, crane_v=0.5,
               crane_turn_s=25, crane_settle_s=5, crane_acc=0.2, capture_s=0.5, tls_stations=1)
    rep_fleet = (1, 5, 5, 15)   # 5 crane sensors; 5 bots x3 sensors
    for mode, ttl in (("cont", "A1. Continuous report -> canonical Small, crane scan, CONTINUOUS (report published ~11 min)"),
                      ("stop", "A2. Continuous report -> canonical Small, crane scan, STOP-AND-GO (report published ~44 min)")):
        steps = [("coverable 1.0 -> 0.85 and rework 1.3 -> 1.15 (time_model pair)", dict(coverable=0.85, rework=1.15)),
                 ("crane sensors 5 -> 2 (canonical Small)", dict(fleet=LAYOUTS["S"])),
                 ("array_eff 1.0 -> 0.8", dict(array_eff=0.8)),
                 ("crane_eta 1.0 -> 0.85", dict(crane_eta=0.85)),
                 ("view 1.31 m2 (nominal FOV) -> 0.70 m2 (usable 3 mm)", dict(view_m2=0.70))]
        _walk(ttl, rep_fleet, "S", mode, rep, steps)
    # B. time_model baseline -> canonical Small on the 787, stop-and-go, total minutes
    tm = dict(b, view_m2=0.5, capture_s=1.0, crane_settle_s=1.5, ground_settle_s=1.5, overlap=0.4, crane_v=0.5, ground_v=0.8,
              crane_acc=0.5, ground_acc=0.5, tls_stations=1, crane_share=0.5)
    steps = [("fleet: 3 crane/2 bots/2 ground -> 2 crane/4 bots/4 ground", dict(fleet=LAYOUTS["S"])),
             ("overlap rule 1-D (1-ov) -> 2-D (1-ov)^2, same 0.40", dict(rule2d=True)),
             ("overlap 0.40 -> 0.30", dict(overlap=0.30)),
             ("view 0.5 -> 0.7 m2", dict(view_m2=0.70)),
             ("capture 1.0 -> 0.5 s", dict(capture_s=0.5)),
             ("crane settle 1.5 -> 5 s", dict(crane_settle_s=5.0)),
             ("ground settle 1.5 -> 0.6 s", dict(ground_settle_s=0.6)),
             ("crane accel 0.5 -> 0.2", dict(crane_acc=0.2)),
             ("ground accel 0.5 -> 0.3, speed 0.8 -> 0.5", dict(ground_acc=0.3, ground_v=0.5)),
             ("TLS stations 1 -> 2 (one TLS, 240 s search)", dict(tls_stations=2))]
    _walk("B. time_model baseline S -> canonical Small on the 787, STOP-AND-GO (published 142 min total)", (1, 3, 2, 2), "787", "stop", tm, steps, rule2d=False, key="scan_min")
    # C. sensor_error formula replay
    print("\nC. sensor_error formula N = 2128*1.5/(A*0.75*0.7), t = N*4 s / fine sensors")
    for a, nm in ((0.775, "LR110 @1.0 m (A=0.775 m2 implied by N=7850)"), (0.7, "A=0.70 m2")):
        n = 2128 * 1.5 / (a * 0.75 * 0.7)
        print(f"  {nm}: N={n:.0f}; 4 fine {n*4/4/60:.0f} min; canonical Small 6 fine {n*4/6/60:.0f} min; Medium 10 fine {n*4/10/60:.0f} min")
    # D. which lever combinations pull Small/787/continuous under 48
    print("\nD. Small on 787, continuous: combos from base (others base)")
    for nm, ch in (("view 1.25", dict(view_m2=1.25)), ("view 1.25 + crane_v 0.67", dict(view_m2=1.25, crane_v=0.67)),
                   ("view 1.25 + crane_v 0.67 + lrun 60", dict(view_m2=1.25, crane_v=0.67, lrun_787_m=60.0)),
                   ("+ rework 1.0 + crane_eta 0.95", dict(view_m2=1.25, crane_v=0.67, lrun_787_m=60.0, rework=1.0, crane_eta=0.95)),
                   ("+ crane_share 0.6->0.4 as well", dict(view_m2=1.25, crane_v=0.67, lrun_787_m=60.0, rework=1.0, crane_eta=0.95, crane_share=0.4))):
        r = model("S", "787", "cont", dict(b, **ch)); print(f"  {nm:50s} total {r['total_min']:6.1f}  crane {r['crane_min']:6.1f}  ground {r['ground_min']:6.1f}")

def thresholds():
    """Single-parameter value at which total hits 48 / 30 min, others at base (searched beyond the best..worst range x4)."""
    base = at("base")
    for fl, wl, mode in (("S", "S", "cont"), ("S", "787", "cont"), ("S", "S", "stop"), ("M", "787", "cont"), ("M", "M", "cont")):
        print(f"\n{fl} fleet on {wl} workload, {mode}: base total {model(fl, wl, mode, base)['total_min']:.1f} min")
        for lim in (48, 30):
            out = []
            for k, (be, ba, wo, *_r) in PARAMS.items():
                if k in ("spacing_mm", "tls_stations") or (mode == "stop" and k in ("crane_turn_s", "ground_turn_s", "frame_redundancy")) \
                   or (mode == "cont" and k in ("capture_s", "crane_settle_s", "ground_settle_s", "crane_acc", "ground_acc")) or (wl != "787" and k in ("crane_share", "lrun_787_m")):
                    continue
                def f(x):
                    p = dict(base); p[k] = x; return model(fl, wl, mode, p)["total_min"] - lim
                lo_end, hi_end = (be, wo)
                # scan from base toward whichever direction moves f across zero within 0..1 of best-base-worst span (and 2x beyond best)
                found = None
                for end in (be, wo):
                    ext = ba + (end - ba) * (2.0 if end == be else 1.0)
                    if k in ("overlap", "crane_eta", "array_eff"): ext = min(max(ext, 0.0), 0.95 if k == "overlap" else 1.0)
                    if f(ba) * f(ext) < 0:
                        a, b = ba, ext
                        for _ in range(50):
                            m = (a + b) / 2
                            if f(a) * f(m) <= 0: b = m
                            else: a = m
                        found = (a + b) / 2; inrange = min(be, wo) <= found <= max(be, wo)
                        out.append(f"{k}={found:.3g}{'' if inrange else ' (outside range)'}")
                        break
            print(f"  {lim} min crossing: " + ("; ".join(out) if out else "none"))


if __name__ == "__main__":
    main()
