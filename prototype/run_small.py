"""Run the Small prototype pipeline.

    .venv/Scripts/python prototype/run_small.py --object b787_10 --mode stop_and_go
        --sensor-mode motioncam --seed 11 --max-views 40
    .venv/Scripts/python prototype/run_small.py --stl my_object.stl --output-dir out --seed 11

--stl <path>: use this STL as the object (read only by the simulator and scorer, as with --object).
It works by writing config_used.json into the output dir with paths.object_stl set to the file and an
`uploaded_stl` object entry (copy of the b787_10 entry), then running integration.main on that config.
integration.py is not changed. After the mission a truth-side audit (collision_log.py, rule 17) writes\ncollision_log.json next to cloud.ply: one event per contact (time, unit, part, other body, clearance, position) and a\ncollision_summary event is appended to run_log.json. ACCEPTANCE GATE: the run is QUALIFYING only if the audit ran, reports no unplanned contact, and the ground and unit\nseparation reports are ok. Otherwise it exits 11 and run_log.json / acceptance.json say NOT QUALIFYING.\n--allow-non-qualifying keeps exit 0 for a diagnostic run; its outputs stay labelled NOT QUALIFYING.\nExit codes: 0 ok, 2 target not found, 3 mission failed (rejected before or during flight; NOT QUALIFYING),\n10 unsafe route, 4 other error, 11 not qualifying. Code 3 passes through unchanged; --allow-non-qualifying does not change it.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prototype import battery_report, collision_log, integration, playback_export  # noqa: E402
from prototype.integration import DEFAULT_CONFIG, UnsafeRouteError, main  # noqa: E402

EXIT_MISSION_FAILED = 3
EXIT_UNSAFE_ROUTE = 10
EXIT_ERROR = 4
EXIT_NOT_QUALIFYING = 11
ALLOW_FLAG = "--allow-non-qualifying"
UPLOAD_ID = "uploaded_stl"


def _opt(argv, flag):
    """Value of `--flag v` / `--flag=v` in argv, else None."""
    for i, a in enumerate(argv):
        if a == flag and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return None


def _strip(argv, flag):
    out, skip = [], False
    for a in argv:
        if skip:
            skip = False
        elif a == flag:
            skip = True
        elif not a.startswith(flag + "="):
            out.append(a)
    return out


def prepare(argv):
    """Return argv with --stl resolved into a derived --config/--object. No-op without --stl."""
    stl = _opt(argv, "--stl")
    if stl is None:
        return list(argv)
    stl_path = Path(stl).resolve()
    if not stl_path.is_file():
        raise SystemExit(f"--stl: file not found: {stl}")
    out = _opt(argv, "--output-dir")
    if not out:
        raise SystemExit("--stl needs --output-dir (the derived config is written there)")
    cfg_path = Path(_opt(argv, "--config") or DEFAULT_CONFIG)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base = next(o for o in cfg["objects"] if o["source"] == "official_stl")
    cfg["objects"] = [o for o in cfg["objects"] if o["id"] != UPLOAD_ID] + [{**base, "id": UPLOAD_ID}]
    cfg["paths"]["object_stl"] = str(stl_path)  # absolute: ROOT / abs == abs
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    used = out_dir / "config_used.json"
    used.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    argv = _strip(_strip(_strip(argv, "--stl"), "--config"), "--object")
    return argv + ["--config", str(used), "--object", UPLOAD_ID]


def _collision_hooks(argv):
    """Capture the Simulator and the planned path of this run (no edit to integration.py) and, when integration.run
    returns, write collision_log.json into its output dir. Returns an undo function."""
    seen = {"audit": None, "audit_error": None}
    orig_sim, orig_plan, orig_run = integration.Simulator, integration.plan, integration.run

    class _Sim(orig_sim):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            seen["sim"] = self

    def _plan(*a, **k):
        r = orig_plan(*a, **k)
        seen["path"] = r[0]
        return r

    def _run(*a, **k):
        res = orig_run(*a, **k)
        try:
            _write_collision_log(res, seen, k)
        except Exception as e:  # an audit that cannot run is a failed gate, not a pass
            seen["audit_error"] = f"{type(e).__name__}: {e}"
            print(f"collision_log: {seen['audit_error']}", file=sys.stderr)
        try:
            seen["gate"] = write_gate(res, seen, allow=seen.get("allow", False))
        except Exception as e:
            seen["gate"] = {"qualifying": False, "reasons": [f"gate: {type(e).__name__}: {e}"]}
        try:
            _write_regions(res, k)
        except Exception as e:  # truth-side extra; never fails a finished run
            print(f"score_regions: {type(e).__name__}: {e}", file=sys.stderr)
        return res

    integration.Simulator, integration.plan, integration.run = _Sim, _plan, _run

    def undo():
        integration.Simulator, integration.plan, integration.run = orig_sim, orig_plan, orig_run
    return undo, seen


def _probe_path(pt, path):
    """Probe flights as a timed pre-mission path: the crane0 head follows the probe trajectory, every ground unit waits at
    its first mission position (the audit then also checks crane-ground separation during the probes)."""
    from prototype.planner import PathPoint
    pose = lambda p: np.block([[np.eye(3), np.asarray(p, float).reshape(3, 1)], [np.zeros((1, 3)), np.ones((1, 1))]])  # noqa: E731
    crane = next(q.sensor_id for q in path if q.sensor_id.startswith("crane"))
    out = [PathPoint(float(t), pose(p), crane, False, 0.0) for p, t in zip(pt["points"], pt["t_s"])]
    T = float(pt["t_s"][-1])
    seen_u = set()
    for q in sorted(path, key=lambda q: q.t):
        u = collision_log.unit_of(q.sensor_id)
        if u.startswith("ground") and u not in seen_u:
            seen_u.add(u)
            out += [PathPoint(0.0, q.pose, q.sensor_id, False, 0.0), PathPoint(T, q.pose, q.sensor_id, False, 0.0)]
    return out


def _probe_polylines(pt, path):
    crane = next(q.sensor_id for q in path if q.sensor_id.startswith("crane"))
    return {crane: np.asarray(pt["points"], float)}


def _write_collision_log(res, seen, kw):
    out = Path(res["output_dir"])
    sim, path = seen.get("sim"), seen.get("path")
    if sim is None or path is None:  # object not found, or no plan: still leave a log, so every run has one
        collision_log.write_collision_log(out, {"events": [], "summary": {"n_events": 0, "n_unplanned": 0, "note": "no trajectory (object not found or no plan)"}})
        seen["audit_error"] = "no trajectory to audit" if res.get("found") else None
        return
    cfg = integration.load_config(kw.get("config_path", DEFAULT_CONFIG))
    r = seen["audit"] = collision_log.audit_trajectory(
        list(path), sim.object_mesh, sim.known_hangar, polylines=getattr(path, "polylines", None),
        speed_mps=cfg["crane"]["speed_mps"]["base"], mission_time_cap_s=kw.get("mission_time_cap_s"),
        hangar_mesh=sim.hangar_mesh, cable_top_z=cfg["crane"].get("runway_z_m"))  # real hangar STL (truth side), not only its bounding box
    pt = res.get("probe_trajectory")
    if pt and len(pt.get("points", [])) > 1:
        try:   # the probe flights (transits, descents, returns) are a timed pre-mission crane trajectory: audit them too
            pr = collision_log.audit_trajectory(
                _probe_path(pt, list(path)), sim.object_mesh, sim.known_hangar, polylines=_probe_polylines(pt, list(path)),
                speed_mps=cfg["crane"]["speed_mps"]["base"], hangar_mesh=sim.hangar_mesh, cable_top_z=cfg["crane"].get("runway_z_m"))
            for e in pr["events"]:
                e["phase"] = "probe"
            r["events"] = list(r["events"]) + list(pr["events"])
            for k in ("n_events", "n_unplanned", "n_planned", "n_object", "n_hangar", "n_unit_unit"):
                r["summary"][k] = int(r["summary"].get(k, 0)) + int(pr["summary"].get(k, 0))
            r["summary"]["probe_audit"] = {k: pr["summary"].get(k) for k in ("n_events", "n_unplanned", "n_object", "n_hangar",
                                                                              "n_unit_unit")}
        except Exception as e:   # same rule as the mission audit: a failed audit fails the gate, it is never silent
            seen["audit_error"] = f"probe audit {type(e).__name__}: {e}"
    f = collision_log.write_collision_log(out, r, {"object": res.get("object"), "mode": res.get("mode"), "seed": res.get("seed")})
    try:  # rule 16 playback (2 Hz poses, captures, planned path, fiducials); never fails a finished run
        playback_export.write_playback(out, list(path), getattr(path, "polylines", None), cfg=cfg,
                                       speed_mps=cfg["crane"]["speed_mps"]["base"])
    except Exception as e:
        print(f"playback_export: {type(e).__name__}: {e}", file=sys.stderr)
    try:  # rule 3 battery report; never fails a finished run
        battery_report.write_battery_report(out, list(path), cfg)
    except Exception as e:
        print(f"battery_report: {type(e).__name__}: {e}", file=sys.stderr)
    log_f = out / "run_log.json"
    if log_f.is_file():
        log = json.loads(log_f.read_text(encoding="utf-8"))
        log.append({"event": "collision_summary", "file": f.name,
                    **{k: r["summary"][k] for k in ("n_events", "n_unplanned", "n_planned", "n_object", "n_hangar", "n_unit_unit")}})
        log_f.write_text(json.dumps(log, indent=1), encoding="utf-8")


def gate_reasons(res, seen):
    """Why this run does not qualify (empty list = qualifies). Object not found is exit 2, handled by integration.main."""
    why = []
    if seen.get("audit_error"):
        why.append(f"collision audit failed: {seen['audit_error']}")
    elif seen.get("audit") is None:
        why.append("collision audit did not run")
    else:
        n = seen["audit"]["summary"].get("n_unplanned", 0)
        if n:
            why.append(f"collision audit: {n} unplanned contact(s)")
    for key in ("ground_separation", "unit_separation"):
        rep = res.get(key)
        if rep is not None and not rep.get("ok", False):
            why.append(f"{key} not ok")
    return why


def write_gate(res, seen, allow=False):
    """Record the acceptance gate in run_log.json and acceptance.json (the web job status reads the latter)."""
    out = Path(res["output_dir"])
    why = [] if not res.get("found") else gate_reasons(res, seen)
    g = {"qualifying": not why, "label": "QUALIFYING" if not why else "NOT QUALIFYING", "reasons": why, "diagnostic_run": bool(allow and why)}
    (out / "acceptance.json").write_text(json.dumps(g, indent=1), encoding="utf-8")
    log_f = out / "run_log.json"
    if log_f.is_file():
        log = json.loads(log_f.read_text(encoding="utf-8"))
        log.append({"event": "acceptance_gate", **g})
        log_f.write_text(json.dumps(log, indent=1), encoding="utf-8")
    return g

def _write_regions(res, kw):
    """Truth side: per-region coverage (regions.json) and a sampled heatmap (heatmap.json) next to cloud.ply."""
    from prototype import score_regions
    out = Path(res["output_dir"])
    cloud = out / "cloud.ply"
    if not cloud.is_file():
        return
    cfg = integration.load_config(kw.get("config_path", DEFAULT_CONFIG))
    ent, stl = integration.object_mesh(cfg, res["object"])
    if ent["source"] != "official_stl":
        return  # synthetic box objects have no STL file to sample
    r = score_regions.score_regions(cloud, stl, samples=cfg["scoring"]["samples"], seed=res.get("seed") or 0,
                                    heatmap_path=out / "heatmap.json")
    r.update(object=res["object"], mode=res.get("mode"), seed=res.get("seed"))
    (out / "regions.json").write_text(json.dumps(r, indent=1), encoding="utf-8")


def run(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if any(a in ("-h", "--help") for a in argv):
        return _help()
    allow = ALLOW_FLAG in argv
    argv = [a for a in argv if a != ALLOW_FLAG]
    undo, seen = _collision_hooks(argv)
    seen["allow"] = allow
    try:
        code = main(prepare(argv))
        g = seen.get("gate")
        if code == 0 and g and not g["qualifying"]:
            print("NOT QUALIFYING: " + "; ".join(g["reasons"]), file=sys.stderr)
            return 0 if allow else EXIT_NOT_QUALIFYING
        return code
    except UnsafeRouteError as e:
        print(f"UNSAFE_ROUTE: {e}", file=sys.stderr)
        return EXIT_UNSAFE_ROUTE
    except Exception as e:  # run_log.json is already written by integration.run
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR
    finally:
        undo()


def _help() -> int:
    ap = integration.build_parser()
    ap.prog = "run_small.py"
    ap.add_argument("--stl", default=None, metavar="PATH",
                    help="use this STL as the object instead of --object (needs --output-dir; read only by the simulator and scorer)")
    print("\nrun_small.py: --stl PATH (above); --allow-non-qualifying: exit 0 on audit/separation failure, output stays labelled NOT QUALIFYING")
    ap.print_help()
    return 0

if __name__ == "__main__":
    sys.exit(run())
