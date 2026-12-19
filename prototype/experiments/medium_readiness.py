"""Medium readiness (memory-light, stdlib only, no STL load, no mission run).

Builds prototype/config/medium.json from small.json, validates it, runs a sensor-class sensitivity
on the reconciled time model, and writes results/medium_readiness.json.

    python prototype/experiments/medium_readiness.py
"""
import copy, importlib.util, json, math, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SMALL = ROOT / "prototype" / "config" / "small.json"
MEDIUM = ROOT / "prototype" / "config" / "medium.json"
OUT = ROOT / "prototype" / "experiments" / "results" / "medium_readiness.json"
RECON = ROOT / "docs" / "design" / "time_model" / "reconciled" / "reconcile.py"


def build_medium(small):
    m = copy.deepcopy(small)
    m["name"] = "medium"
    m["status"] = ("CANDIDATE, NOT SELECTED. Canonical 13-unit Medium (docs/design/canonical_layouts.md). No hardware selected; "
                   "every sensor number is a class placeholder. Only keys also present in small.json are read by integration.py today; "
                   "layout.safety_lidar, layout.tracker, ground.sensors_per_bot_list and bot_count 5 are NOT read by any code yet.")
    m["paths"]["results_root"] = "prototype/results/medium"
    m["layout"] = {
        "tls_search": 1, "safety_lidar": 1, "tracker": 1, "crane_fine": 4, "ground_fine": 6, "ground_bots": 5,
        "total_sensors": 13, "total_if_active_target_counts": 14,
        "ground_min_pose_height_m": small["layout"]["ground_min_pose_height_m"],
        "counting_assumption": "13 counts TLS + safety lidar + tracker + 10 fine. If the organizer does not count lidar/tracker/TLS, only 10 imaging sensors exist (open question in canonical_layouts.md).",
        "assumed": True, "placeholder": True,
        "note": "Canonical Medium. Differs from small.json escalation_to_medium.medium_layout (14 sensors, 3 search, 5 crane, 6 bots), which is superseded.",
    }
    m["crane"]["sensors"] = 4
    m["crane"]["safety_lidar"] = {"carrier": "crane_head", "class": "spinning lidar (XT32 class)", "selected": False,
                                  "assumed": True, "placeholder": True, "use": "safety only, not in the scored cloud; not read by any code yet"}
    m["ground"]["bots"] = 5
    m["ground"]["sensors_per_bot"] = 1
    m["ground"]["sensors_per_bot_list"] = [1, 1, 1, 1, 2]
    m["ground"]["sensors_per_bot_note"] = ("ASSUMED allocation: one bot carries 2 heads to reach 6 ground fine on 5 bots (canonical_layouts.md deviation 6). "
                                           "Crosstalk/payload unchecked. integration.py reads layout.ground_fine only, so bot count is not yet honored.")
    m["pose_assignment"] = {
        "ground": "P1_tls_targets", "crane_head": "P2_tracker_stop_and_go",
        "tracker_count": 1, "assumed": True, "placeholder": True,
        "note": "Canonical Medium has ONE tracker (small.json P2 text says Medium baseline 2 trackers; superseded). Active 6DoF target extra, not counted."}
    m["pose_scenarios"]["P2_tracker_stop_and_go"]["tracker_count"] = 1
    m["selected_products"] = {k: None for k in ("tls", "safety_lidar", "tracker", "crane_fine", "ground_fine", "ground_bot", "crane_head")}
    m["selected_products_note"] = "None selected. Class examples only: RTC360, XT32, AT960-XR, MotionCam/Zivid, Ranger Mini/Husky/MiR250."
    m["selected_sensor_class"] = {"id": "motioncam_like", "alternative": "zivid_like", "switched": False,
                                  "note": "Unchanged from Small. See results/medium_readiness.json sensor_class_sensitivity before any switch."}
    m["cost_usd_rough"] = {
        "sensor_only": [218500, 303300], "bots_5": [54000, 147000], "crane_head_unverified": 38000,
        "total_excl_compute_integration_target": [310500, 488300],
        "source": "docs/design/canonical_layouts.md (distributor/used prices; Zivid, tracker target quote only). $450k is a working target, not a rule."}
    m["seeds"]["active"] = "medium_set"
    m["outputs"]["dir"] = "prototype/results/medium/{run_id}"
    m["outputs"]["run_id"] = "medium_{git_short_sha}_{YYYYMMDDTHHMMSS}"
    m.pop("escalation_to_medium", None)
    m["from_small"] = {
        "medium_deltas": small["escalation_to_medium"]["medium_deltas"],
        "note": "anchor budget p95_total 3.0 / normal 1.2 mm, anchor dist <= 15 m, crane standoff 1.5-3 m (3 m exceeds both fine-sensor families; keep <= 1.7 m)."}
    m["assumption_markers"] = [
        "all products unselected", "total 13 depends on counting lidar+tracker+TLS", "bot 5 carries 2 heads (assumed)",
        "tracker count 1 (not 2)", "sensor numbers inherit small.json sensor_modes placeholders",
        "safety lidar and tracker have no simulation code", "bot count and tracker not read by integration.py"]
    return m


def read_keys(src):
    """cfg["a"]["b"] reads in integration.py -> set of tuples."""
    return {tuple(re.findall(r'\["([^"]+)"\]', mt)) for mt in re.findall(r'cfg(?:\["[^"]+"\])+', src)}


def has(d, path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return False
        d = d[k]
    return True


def validate(m, small):
    lay, errs = m["layout"], []
    if lay["tls_search"] + lay["safety_lidar"] + lay["tracker"] + lay["crane_fine"] + lay["ground_fine"] != lay["total_sensors"]:
        errs.append("layout parts do not sum to total_sensors")
    if lay["total_sensors"] != 13:
        errs.append("total != 13")
    if sum(m["ground"]["sensors_per_bot_list"]) != lay["ground_fine"] or len(m["ground"]["sensors_per_bot_list"]) != lay["ground_bots"]:
        errs.append("sensors_per_bot_list inconsistent")
    if m["crane"]["sensors"] != lay["crane_fine"]:
        errs.append("crane.sensors != layout.crane_fine")
    if lay["total_sensors"] > 20:
        errs.append("over 20 sensor cap")
    src = (ROOT / "prototype" / "integration.py").read_text(encoding="utf-8")
    keys = read_keys(src)
    missing = sorted("/".join(k) for k in keys if has(small, k) and not has(m, k))
    if missing:
        errs.append(f"keys read by integration.py present in small but missing in medium: {missing}")
    dropped = sorted(k for k in small if k not in m)
    return {"errors": errs, "integration_keys_checked": len(keys), "top_level_keys_dropped_vs_small": dropped, "ok": not errs}


def load_recon():
    spec = importlib.util.spec_from_file_location("reconcile", RECON)
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    return rc


# ---- sensor class sensitivity -------------------------------------------------------------
EDGE = 0.75           # edge-loss factor used by reconcile.py PARAMS view_m2
SIGMA_BUDGET = 0.8    # mm, small.json noise.tolerances_mm.budget_sensor_sigma


def zivid_sigma(d, amb):
    t = {"dark": {0.7: 0.10, 1.0: 0.21, 1.5: 0.50}, "lux750": {0.7: 0.16, 1.0: 0.43, 1.5: 1.75}}[amb]
    if d > 1.5:
        return t[1.5] * 1.25                      # config: 1.7 uses 1.5 x 1.25 (assumed)
    ks = sorted(t)
    for a, b in zip(ks, ks[1:]):
        if a <= d <= b:
            return math.exp(math.log(t[a]) + (math.log(t[b]) - math.log(t[a])) * (math.log(d) - math.log(a)) / (math.log(b) - math.log(a)))
    return t[0.7]


def motioncam_sigma(d, amb):
    return 0.45 * d / 1.0 * (1.0 if amb == "dark" else 1.5)   # config base 0.45 mm per 1 m, lux750 x1.5 (assumed)


CLASSES = {
    "zivid_like": dict(sigma=zivid_sigma, rng=(0.7, 1.7), foot=(1.09 * 0.85, 1.1), capture_s=0.5, motion=False,
                       src="small.json sensor_modes.zivid_like (Zivid 2+ LR110)"),
    "motioncam_like": dict(sigma=motioncam_sigma, rng=(0.5, 1.6), foot=(1.317 * 0.951, 1.6), capture_s=0.05, motion=True,
                           src="small.json sensor_modes.motioncam_like (assumed range/footprint, vendor accuracy used as sigma)"),
}


def usable(cls, amb):
    c = CLASSES[cls]
    best = None
    d = c["rng"][0]
    while d <= c["rng"][1] + 1e-9:
        if c["sigma"](d, amb) <= SIGMA_BUDGET:
            best = d
        d += 0.01
    if best is None:
        return None
    a, dref = c["foot"]
    return {"standoff_m": round(best, 2), "sigma_mm": round(c["sigma"](best, amb), 3),
            "footprint_m2": round(a * (best / dref) ** 2, 3), "usable_view_m2": round(a * (best / dref) ** 2 * EDGE, 3)}


def run_model(rc, fleet, wl, mode, view, capture, **over):
    p = dict(rc.at("base"))
    p["view_m2"], p["capture_s"] = view, capture
    p.update(over)
    r = rc.model(fleet, wl, mode, p)
    return round(r["total_min"], 1), r["bottleneck"]


def sensitivity(rc):
    rows, use = [], {}
    for cls in CLASSES:
        for amb in ("dark", "lux750"):
            use[f"{cls}/{amb}"] = usable(cls, amb)
    for cls, c in CLASSES.items():
        for amb in ("dark", "lux750"):
            u = use[f"{cls}/{amb}"]
            if not u:
                continue
            for mode, mname in (("stop", "stop_and_go"), ("cont", "continuous")):
                if mode == "cont" and not c["motion"]:
                    continue    # config T3 kill: zivid continuous always invalid
                row = {"class": cls, "ambient": amb, "mode": mname, **u, "capture_s": c["capture_s"]}
                for fleet in ("M", "S"):
                    t, b = run_model(rc, fleet, "787", mode, u["usable_view_m2"], c["capture_s"])
                    row[f"{fleet}_787_total_min"], row[f"{fleet}_bottleneck"] = t, b
                rows.append(row)
    # which assumption moves Medium (787) time most, per class/mode: one-at-a-time around the class base
    tor = {}
    for cls, amb, mode in (("motioncam_like", "lux750", "cont"), ("motioncam_like", "lux750", "stop"), ("zivid_like", "lux750", "stop")):
        u = use[f"{cls}/{amb}"]
        cap = CLASSES[cls]["capture_s"]
        base, _ = run_model(rc, "M", "787", mode, u["usable_view_m2"], cap)
        sw = {"usable_view_m2 (dark standoff vs lux750)": ("view", use[f"{cls}/dark"]["usable_view_m2"], u["usable_view_m2"] * 0.7),
              "crane_settle_s (2 / 15)": ("crane_settle_s", 2.0, 15.0), "capture_s (0.05 / 1.0)": ("capture_s", 0.05, 1.0),
              "crane_v (0.67 / 0.2)": ("crane_v", 0.67, 0.2), "crane_turn_s (15 / 40)": ("crane_turn_s", 15.0, 40.0),
              "overlap (0.25 / 0.40)": ("overlap", 0.25, 0.40), "array_eff (0.9 / 0.6)": ("array_eff", 0.9, 0.6),
              "rework (1.0 / 1.3)": ("rework", 1.0, 1.3)}
        res = {}
        for label, (k, lo, hi) in sw.items():
            def f(v):
                if k == "view":
                    return run_model(rc, "M", "787", mode, v, cap)[0]
                if k == "capture_s":
                    return run_model(rc, "M", "787", mode, u["usable_view_m2"], v)[0]
                return run_model(rc, "M", "787", mode, u["usable_view_m2"], cap, **{k: v})[0]
            res[label] = [f(lo), f(hi)]
        tor[f"{cls}/{amb}/{mode}"] = {"base_total_min": base, "one_at_a_time_[better,worse]": dict(sorted(res.items(), key=lambda kv: -abs(kv[1][1] - kv[1][0])))}
    return use, rows, tor


def smoke():
    """Tiny non-787 check: the medium config reaches the unit counts the planner would use, no heavy import."""
    return {"ran": "config-level only (json parse, key-coverage vs integration.py, count arithmetic)",
            "mission_run": False,
            "why": "integration.py reads layout.crane_fine/ground_fine only; a real small_cube run would still be a 4-bot Small run, so it would prove nothing about Medium."}


def main():
    small = json.loads(SMALL.read_text(encoding="utf-8"))
    med = build_medium(small)
    MEDIUM.write_text(json.dumps(med, indent=1), encoding="utf-8")
    json.loads(MEDIUM.read_text(encoding="utf-8"))
    val = validate(med, small)
    rc = load_recon()
    use, rows, tor = sensitivity(rc)
    # reconciled base for reference (view 0.70, capture 0.5)
    ref = {}
    for fleet in ("S", "M"):
        for mode in ("stop", "cont"):
            ref[f"{fleet}_787_{mode}_reconciled_base"] = round(rc.model(fleet, "787", mode, rc.at("base"))["total_min"], 1)
    mc = {f"{f}_787_{m}": dict(zip(("p10", "p50", "p90", "frac_le_48", "frac_le_30"), [round(x, 2) for x in rc.montecarlo(f, "787", m)]))
          for f in ("S", "M") for m in ("stop", "cont")}
    mrow = rc.model("M", "787", "cont", rc.at("base"))
    res = {
        "item": "Medium readiness (13-unit canonical Medium)",
        "date": "2026-12-18",
        "config": {"path": "prototype/config/medium.json", "validation": val, "smoke": smoke()},
        "sensor_count": {"total": 13, "tls": 1, "safety_lidar": 1, "tracker": 1, "crane_fine": 4, "ground_fine": 6, "bots": 5, "crane_head_carrier": 1,
                         "if_6dof_target_counts": 14, "imaging_fine": 10, "cap": 20,
                         "markers": med["assumption_markers"]},
        "rough_cost_usd": med["cost_usd_rough"] | {"small_same_basis": [134400 + 43000 + 38000, 151300 + 117000 + 38000],
                                                    "small_sensor_only": [134400, 151300], "medium_sensor_only": [218500, 303300],
                                                    "excluded": "compute, cabling, mounts, integration labour ($60-150k in sample BOM), crane/facility, 6DoF target, Zivid/tracker quotes"},
        "predicted_time_min_787": {
            "model": "docs/design/time_model/reconciled/reconcile.py, canonical fleets, Medium = 1 TLS, 4 crane, 5 bots/6 fine",
            "reconciled_base_total": ref, "monte_carlo_p10_p50_p90_and_pass_fractions": mc,
            "medium_continuous_base_breakdown": {k: round(v, 2) if isinstance(v, float) else v for k, v in mrow.items()},
            "doc_values": {"medium_787_continuous": "37 base, P10-P90 33-57, 73% <= 48", "medium_787_stop_and_go": "170 base, P10-P90 132-322, 0% <= 48",
                           "small_787_continuous": "63 base, P10-P90 53-97, 4% <= 48", "small_787_stop_and_go": "base >> 48, best corner 55"},
            "assumptions": ["787 surface 2,128 m2, coverable 0.85, rework 1.15", "crane share 0.5; crane is the bottleneck", "crane settle 5 s, speed 0.5 m/s, turn 25 s",
                            "overlap 0.30 (2-D rule for stop-and-go)", "array_eff 0.8, crane eta 0.85, ground loss 0.04/bot", "no battery, no occlusion/reachability, no safe-route detours, no tracker stop overhead (10-30 s per stop under P2)",
                            "measured Small mission gave no usable coverage: its time is not evidence"]},
        "sensor_class_sensitivity": {
            "sigma_budget_mm": SIGMA_BUDGET, "edge_loss": EDGE, "incidence": "normal only (real runs lose more)",
            "usable_standoff_and_view": use, "medium_and_small_787_total_min": rows, "medium_787_one_at_a_time": tor},
        "sensor_class_findings": [
            "Selected class unchanged (motioncam_like continuous). Numbers do not force a switch; they force a decision on ambient light.",
            "Usable view at sigma <= 0.8 mm: Zivid-like 1.66 m2 dark (1.7 m) / 0.81 m2 lux750 (1.19 m); MotionCam-like 0.94 m2 dark (1.6 m) / 0.51 m2 lux750 (1.18 m). The 0.94 m2 base in the reconciled model holds only in the dark.",
            "Medium 787 total: MotionCam continuous 33 min dark / 42 min lux750 (still <= 48). Stop-and-go never reaches 48: Zivid 83 dark / 149 lux750, MotionCam 126 / 212.",
            "Feasibility driver for stop-and-go is crane settle (2 s -> 140 min, 15 s -> 452 min for MotionCam lux750), then usable view. Capture time barely matters.",
            "Feasibility driver for continuous is crane speed/turn (0.2 m/s -> 78 min), then lit-room view loss, then overlap/rework. Frame skew (uncorrected) is not in this model and can invalidate continuous (config kill: skew > 1.0 mm).",
            "Zivid-like wins only on view area in the dark and is never valid for continuous; it cannot beat 48 min on Medium. Keep it as the stop-and-go fallback, mainly for ground bots."],
        "memory": {
            "host_free_gb_at_check": "about 3 (Windows Memory Compression listed; memory_constraint rule: one b787 process at a time)",
            "this_prep_script_mb": "< 50 (stdlib json + arithmetic)",
            "expected_peak_one_b787_medium_process_gb": "2 to 3.5 (ESTIMATE, not measured)",
            "basis": "Small cube run measured 206-233 MB (runner_integration.json); streaming scorer adds ~20 MB chunk; no b787 peak was recorded (4 parallel runs MemoryError'd, Small b787 not logged). Medium adds 2 crane + 2 ground heads at max-rays 20000 per capture, so the capture buffers grow by ~1.5x, mesh/oracle cost (300k-sample TruthSafety, 2.1k m2 mesh, planner voxels) does not.",
            "streaming_cloud": "raw 3 mm cloud is 330-390 M points (7-8 GB at 21 B) and must stay streamed/voxel-downsampled; Small b787 runs captured 58-107 views only."},
        "missing_code_for_real_run": [
            "integration.py reads cfg.layout.crane_fine/ground_fine only: bot count (5), sensors_per_bot_list [1,1,1,1,2] and two-head bot are not honored",
            "no simulation of the safety lidar or the tracker (tracker LOS, 10-30 s stop overhead, P2 pose applied to the crane head only); P2 is selected by --pose-scenario for the whole run, not per carrier",
            "no per-carrier pose scenario assignment (ground P1, crane P2)",
            "integration.py has no --config use for medium results dir (outputs by --output-dir only; fine)",
            "crane planner works with 2 crane sensors in small; a 4-sensor rigid head layout (relative offsets, shared pose) is not modeled",
            "bot deconfliction (separation 1.0 m) between 5 bots not modeled; coverage_planner/safe path planner are not allowed to be edited in this item",
            "a full safe b787 Small score does not exist yet (587 of 3,600 views kept; 6.65% footprint bound)"],
        "full_run_command_NOT_EXECUTED": ".venv/Scripts/python prototype/run_small.py --config prototype/config/medium.json --object b787_10 --mode continuous --sensor-mode motioncam --seed 11 --pose-scenario P1_tls_targets --output-dir prototype/outputs/medium_full_cont_s11 --time-budget-s 3600",
        "full_run_command_note": "Run ONE process, nothing else heavy open, after the missing code above is in; it would currently run as a Small-shaped mission with Medium sensor counts only (layout.crane_fine 4, ground_fine 6).",
        "go_no_go": {
            "go_to_measure_now_with_current_code": ["host free RAM >= 6 GB and conductor lifts the memory freeze",
                                                    "one Small-safe baseline b787 score exists to compare against", "config validation ok"],
            "go_for_real_Medium_decision": ["usable view >= 1.0 m2 at <= 0.8 mm sigma under lux750 for the chosen class (continue gate); >= 1.9 m2 for stop-and-go to reach 48 min",
                                            "measured b787 3 mm coverage >= 0.80 median, 100 mm figure reported; zero collisions",
                                            "scan_min <= 48 (stretch 30) including P2 stop overhead", "peak RAM <= 8 GB", "rms <= 1.3 mm, p95 <= 2.6 mm"],
            "no_go": ["any collision", "coverage_3mm median < 0.60", "scan_min > 60", "continuous skew > 1.0 mm for the chosen class",
                      "organizer does not count lidar/tracker/TLS as sensors (Medium becomes 10 imaging sensors; redefine)", "sensor class cannot hold sigma <= 0.8 mm at >= 0.7 m2 view in room light"]},
        "comparison": {
            "small_canonical": {"sensors": 7, "units_in_config": 8, "cost_usd_rough": "about 215k-306k incl. bots/crane head", "time_787_continuous_min": "63 base (P10-P90 53-97)", "measured": "old full run 0.28% @3 mm; safe plan keeps 587/3600 views"},
            "medium_canonical": {"sensors": 13, "cost_usd_rough": "310k-488k", "time_787_continuous_min": "37 base (P10-P90 33-57)", "measured": "nothing"},
            "official_sample": {"scan_ply_points": 297459, "scan_ply_bytes": 3867171, "note": "sample file is a tiny cloud, 13 B/pt (xyz float32 + uchar sensor); sample BOM crane head about $38k, integration $60-150k. No time or coverage reference exists in the files."}},
        "can_medium_be_tested_now": {
            "answer": "Config and arithmetic: yes (done). A real Medium b787 mission: no.",
            "reasons": ["host about 3 GB free and a conductor memory freeze is active (no full b787 load)", "code cannot represent 5 bots, a lidar or a tracker yet", "no Small safe full score to compare"]},
    }
    OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({"ok": val["ok"], "errors": val["errors"], "bytes": OUT.stat().st_size}))
    return 0 if val["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
