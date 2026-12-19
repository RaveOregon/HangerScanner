"""Config consistency check (R4, F10, D3): sensor count (limit 20) and BOM vs config.

Reads small.json, medium_h.json, sensor_config_draft.json and the sensor table of
docs/submission/bom_h_draft.md. Writes results/config_report.json. Read-only on inputs.
Run: python prototype/experiments/config_report.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 20
VARIANTS = {"s+", "m", "m+", "mac"}
LAYOUT_PARTS = ("tls_search", "safety_lidar", "tracker", "crane_fine", "ground_fine")


def count_check(name: str, counts: dict, limit: int = LIMIT) -> dict:
    """counts: {sensor id: quantity}. Flags a total above the limit."""
    total = sum(counts.values())
    return {"layout": name, "total": total, "limit": limit, "over_limit": total > limit,
            "by_id": dict(counts)}


def key(name: str) -> frozenset:
    """Distinct model tokens: tokens with a digit (not '3d'), plus known variant letters."""
    name = re.sub(r"\(.*?\)", "", name.lower())
    toks = re.findall(r"[a-z0-9+]+", name)
    return frozenset(t for t in toks if (re.search(r"\d", t) and t != "3d") or t in VARIANTS)


def compare(bom_rows: list, cfg_rows: list) -> dict:
    """bom_rows/cfg_rows: [{'name','qty'}]. Match by distinct model tokens."""
    cfg_left = list(cfg_rows)
    bom_no_cfg, qty_diff, matched = [], [], []
    for b in bom_rows:
        hit = next((c for c in cfg_left if key(c["name"]) and key(c["name"]) == key(b["name"])), None)
        if hit is None:
            bom_no_cfg.append(b)
            continue
        cfg_left.remove(hit)
        matched.append({"bom": b["name"], "config": hit["name"]})
        if b["qty"] != hit["qty"]:
            qty_diff.append({"bom": b["name"], "bom_qty": b["qty"], "config_qty": hit["qty"]})
    return {"matched": matched, "bom_rows_without_config": bom_no_cfg,
            "config_entries_without_bom": cfg_left, "qty_mismatch": qty_diff}


def parse_bom(text: str) -> dict:
    """Return sensor rows (first 'Group | Qty | Make' table) and other rows with a Qty column."""
    sensors, others, header, tidx = [], [], None, 0
    for line in text.splitlines():
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[:2] == ["Group", "Qty"]:
            header, tidx = cells, tidx + 1
            continue
        if header is None or set(cells[0]) <= set("-: "):
            continue
        qty = re.match(r"\d+", cells[1]) if len(cells) > 1 else None
        if not qty:
            continue
        # Make / model column is index 2 in the sensor table; later tables use an item column.
        row = {"group": cells[0], "qty": int(qty.group()), "name": cells[2] if len(cells) > 2 else ""}
        (sensors if tidx == 1 else others).append(row)
    return {"sensors": sensors, "others": others}


def passive_check(items: list, bom_others: list) -> dict:
    """Passive targets must count 0 toward the limit and name an existing BOM row."""
    names = {r["name"] for r in bom_others}
    return {"items": [i["id"] for i in items],
            "counted": sum(i.get("count_toward_20", 1) for i in items),
            "bom_row_missing": [i["bom_row"] for i in items if i["bom_row"] not in names]}


def build_report(root: Path = ROOT) -> dict:
    load = lambda p: json.loads((root / p).read_text(encoding="utf-8-sig"))
    small, med = load("prototype/config/small.json"), load("prototype/config/medium_h.json")
    draft = load("docs/submission/sensor_config_draft.json")
    bom = parse_bom((root / "docs/submission/bom_h_draft.md").read_text(encoding="utf-8"))

    counts = {}
    for name, cfg, dkey in (("small", small, "small"), ("medium_h", med, "medium")):
        lay = cfg["layout"]
        counts[name] = {
            "config_layout": count_check(name + " (json layout)", {k: lay[k] for k in LAYOUT_PARTS if k in lay}),
            "layout_total_sensors_field": lay.get("total_sensors"),
            "draft_models": [{"id": s["id"], "model": s["make_model"], "qty": s["quantity"],
                              "counts_toward_20": s["count_toward_20"]} for s in draft[dkey]["sensors"]],
            "draft_count": draft[dkey]["count_total"],
            "draft_count_with_active_target": draft[dkey]["count_with_active_target"],
        }
        counts[name]["json_vs_draft_agree"] = (
            counts[name]["config_layout"]["total"] == draft[dkey]["count_total"] == lay.get("total_sensors"))

    cfg_rows = [{"name": s["make_model"], "qty": s["quantity"]} for s in draft["medium"]["sensors"]]
    cmp_ = compare(bom["sensors"], cfg_rows)
    bom_total = sum(r["qty"] for r in bom["sensors"])
    # BOM section 1 lists the T-Mac target as a row; it is counted 0 or 1 by the organizer question.
    markers = [r for r in bom["others"] if re.search(r"fiducial|target|sphere|nest", r["name"], re.I)]
    cfg_text = json.dumps([small, med, draft]).lower()
    marker_rows = [{**r, "config_mentions_it": "fiducial" in cfg_text if "fiducial" in r["name"].lower() else None}
                   for r in markers]
    passive = {"medium_h": passive_check(med.get("passive_targets", {}).get("items", []), bom["others"]),
               "draft": passive_check(draft.get("passive_targets", {}).get("items", []), bom["others"])}
    sim_cam = med["sensor_modes"]["motioncam_like"]["base_model"]
    report = {
        "limit": LIMIT, "counts": counts,
        "bom_layout_h": {"sensor_rows": bom["sensors"], "sensor_qty_total": bom_total,
                         "under_limit": bom_total <= LIMIT, "compare_to_sensor_config_draft_medium": cmp_},
        "marker_rows_not_in_sensor_table": marker_rows,
        "passive_targets": passive,
        "ground_carriers": {"bom_qty": next((r["qty"] for r in bom["others"] if "ranger" in r["name"].lower()), None),
                            "medium_h_ground_bots": med["ground"]["bots"]},
        "camera_model_mismatch": {
            "sim_base_model": sim_cam,
            "bom_crane": "MotionCam-3D Color S+", "bom_ground": "MotionCam-3D Color M",
            "note": "Sim uses M+ class; BOM names S+ (crane) and M (ground). Owner has not chosen. Reported only, nothing changed."},
    }
    report["flags"] = [f"{k}: passive targets {v}" for k, v in passive.items()
                       if not v["items"] or v["counted"] or v["bom_row_missing"]]
    report["flags"] += [f"{n}: sensor count {v['config_layout']['total']} over {LIMIT}"
                       for n, v in counts.items() if v["config_layout"]["over_limit"]]
    return report


def main() -> None:
    rep = build_report()
    out = ROOT / "prototype/experiments/results/config_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
