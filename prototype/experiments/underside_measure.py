"""Down-facing 3 mm coverage and the slowest ground route under planner variants (one run_small process at a time).
Usage: python prototype/experiments/underside_measure.py <variant> <shape> [<shape> ...]
variants: off | gs (gain/s) | gs_rs (gain/s + rate stop 0.1) | gs_rs_prot (+ protect_down, down_weight 2) |
          gs_rs_prot_legs (+ routing.unseen_space_legs) | zones (ground route_zones on top of gs_rs_prot_legs) |
          zones_only (ground route_zones, nothing else)
shapes: table, cave, pole, wing (prototype/experiments/wing_slab.stl), lshape, table_x3, lshape_x3, cave_x3, wing_x3.
Outputs under prototype/outputs/crane_speed/u_<variant>_<shape>/ (never under tests/)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import crane_speed_measure as M  # noqa: E402

M.SHAPES["wing"] = ("prototype/experiments/wing_slab.stl", 1)
M.SHAPES["wing_x3"] = ("prototype/experiments/wing_slab.stl", 3)

VARIANTS = {
    "off": {},
    "gs": {"gps": {"enabled": True}},
    "gs_rs": {"gps": {"enabled": True, "rate_stop_frac": {"crane": 0.1, "ground": 0.1}}},
    "gs_rs_prot": {"gps": {"enabled": True, "rate_stop_frac": {"crane": 0.1, "ground": 0.1},
                           "protect_down": True, "down_weight": 2.0}},
    "gs_rs_prot_legs": {"gps": {"enabled": True, "rate_stop_frac": {"crane": 0.1, "ground": 0.1},
                                "protect_down": True, "down_weight": 2.0}, "legs": True},
    "zones": {"gps": {"enabled": True, "rate_stop_frac": {"crane": 0.1, "ground": 0.1},
                      "protect_down": True, "down_weight": 2.0}, "legs": True, "zones": True},
    "zones_only": {"zones": True},
    "nofix": {"nofix": True},
    "fallback": {"fallback": True},
}


def cfg_for(variant):
    v = VARIANTS[variant]
    c = json.load(open(ROOT / "prototype/config/medium_h.json"))
    if "gps" in v:
        c.setdefault("coverage_planner", {})["gain_per_second"] = v["gps"]
    if v.get("legs"):
        c["routing"]["unseen_space_legs"] = True
    if v.get("nofix"):     # step 5c safety fixes off (crane map reach, hit voxels occupied)
        c["routing"]["crane_map_reach"] = False
        c["coverage_planner"]["hit_voxels_occupied"] = False
    if v.get("fallback"):  # ground-only fine scan
        c["coverage_planner"]["crane_fine_views"] = False
    if v.get("zones"):
        c["ground"]["route_zones"] = {"enabled": True, "strip_m": 1.0}
    p = M.OUT / f"medium_h_u_{variant}.json"
    p.write_text(json.dumps(c, indent=1))
    return str(p.relative_to(ROOT))


def row(shape, variant):
    src, k = M.SHAPES[shape]
    stl = M.scaled(shape, src, k)
    tag = f"u_{variant}"
    r = M.one(shape, stl, cfg_for(variant), tag)
    d = M.OUT / f"{tag}_{shape}"
    try:
        sc = json.load(open(d / "score.json"))
        plan = next(e for e in json.load(open(d / "run_log.json")) if e["event"] == "plan")
        g = {kk: vv for kk, vv in plan["units"].items() if kk.startswith("ground")}
        r.update(c3_down=round(sc["coverage_3mm_down"], 4), c100_down=round(sc["coverage_100mm_down"], 4),
                 c3_up=round(sc["coverage_3mm_up"], 4),
                 ground_time_s=max((u["time_s"] for u in g.values()), default=0.0),
                 ground_time_sum_s=round(sum(u["time_s"] for u in g.values()), 1),
                 ground_routed_max_m=max((u["routed_length_m"] for u in g.values()), default=0.0),
                 n_ground_underside=None)
        cov = plan.get("coverage") or {}
        r["n_targets_covered_down"] = cov.get("n_targets_covered_down")
        gt = cov.get("gain_time")
        if gt:
            r["dropped_tail"] = {kk: gt[kk]["dropped_tail"]["n_views"] for kk in ("crane", "ground")}
    except Exception as e:
        r["log_error"] = repr(e)
    return r


if __name__ == "__main__":
    variant = sys.argv[1]
    res = {}
    for shape in sys.argv[2:]:
        res[shape] = row(shape, variant)
        print("ROW", variant, shape, json.dumps(res[shape]), flush=True)
    out = M.OUT / f"underside_{variant}.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    old.update(res)
    out.write_text(json.dumps(old, indent=1))
