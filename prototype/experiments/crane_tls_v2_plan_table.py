"""Markdown table of the crane TLS v2 plan-only runs plus the 787 projection. Reads results/crane_tls_v2_plan_*.json."""
import glob
import json
import sys
from pathlib import Path

def main():
    ROOT = Path(__file__).resolve().parents[2]
    D787 = {"crane_views": 3374, "moving_model_s": 9560.0, "serial_s": 843.0, "target_s": 48 * 60}
    order = ["base", "tls6", "tls3", "re6", "re3", "only6", "only3"]
    rows = {}
    for f in sorted(glob.glob(str(ROOT / "prototype/experiments/results/crane_tls_v2_plan_*.json"))):
        for r in json.load(open(f)):
            if "error" not in r and not r.get("memory_stop"):
                rows[r["variant"]] = r
    base = rows["base"]
    k = D787["crane_views"] / base["crane_mplus_views"]


    def derived(r):
        m = r["crane_mplus_views"]
        mdl, hx = r["crane_time_model_s"] or 0.0, r["crane_hoist_extra_s"] or 0.0
        return {"sg": mdl, "moving": mdl - 5.0 * m, "p2": mdl + 20.0 * m, "hx": hx}


    b = derived(base)
    print("| variant | TLS stops | crane M+ views | cells | skipped by TLS | planner cov | crane s stop-and-go (5 s) | moving | + hoist at 0.15 | stop-and-go P2 (25 s) + hoist | 787 moving, model speed | 787 moving, hoist charged |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for v in order:
        if v not in rows:
            continue
        r = rows[v]
        d = derived(r)
        mv_model = 9560.0 * d["moving"] / b["moving"]
        mv_hoist = 9560.0 * (d["moving"] + d["hx"]) / (b["moving"] + b["hx"])
        print(f"| {v} | {r['tls_stops']} | {r['crane_mplus_views']} | {r['cells']} | {r['cells_skipped_by_tls']} | {r['planner_cov']:.3f} | "
              f"{d['sg']:.0f} | {d['moving']:.0f} | {d['moving'] + d['hx']:.0f} | {d['p2'] + d['hx']:.0f} | "
              f"{mv_model / 60:.0f} min | {mv_hoist / 60:.0f} min |")
    print(f"\n787 scale factor {k:.2f} (3,374 / {base['crane_mplus_views']} crane views); 787 TLS stops = tls_stops x {k:.2f}")
    for v in order[1:]:
        if v in rows:
            print(v, "787 TLS stops", round(rows[v]["tls_stops"] * k))


if __name__ == "__main__":
    main()
