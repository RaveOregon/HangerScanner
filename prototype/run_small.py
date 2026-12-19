"""Run the Small prototype pipeline.

    .venv/Scripts/python prototype/run_small.py --object b787_10 --mode stop_and_go
        --sensor-mode motioncam --seed 11 --max-views 40
    .venv/Scripts/python prototype/run_small.py --stl my_object.stl --output-dir out --seed 11

--stl <path>: use this STL as the object (read only by the simulator and scorer, as with --object).
It works by writing config_used.json into the output dir with paths.object_stl set to the file and an
`uploaded_stl` object entry (copy of the b787_10 entry), then running integration.main on that config.
integration.py is not changed. After the mission a truth-side audit (collision_log.py, rule 17) writes\ncollision_log.json next to cloud.ply: one event per contact (time, unit, part, other body, clearance, position) and a\ncollision_summary event is appended to run_log.json. A failure of the audit never fails the run.\nExit codes: 0 ok, 2 target not found, 10 unsafe route, 4 other error.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prototype import battery_report, collision_log, integration, playback_export  # noqa: E402
from prototype.integration import DEFAULT_CONFIG, UnsafeRouteError, main  # noqa: E402

EXIT_UNSAFE_ROUTE = 10
EXIT_ERROR = 4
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
    seen = {}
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
        except Exception as e:  # the audit must never fail a finished run
            print(f"collision_log: {type(e).__name__}: {e}", file=sys.stderr)
        try:
            _write_regions(res, k)
        except Exception as e:  # truth-side extra; never fails a finished run
            print(f"score_regions: {type(e).__name__}: {e}", file=sys.stderr)
        return res

    integration.Simulator, integration.plan, integration.run = _Sim, _plan, _run

    def undo():
        integration.Simulator, integration.plan, integration.run = orig_sim, orig_plan, orig_run
    return undo


def _write_collision_log(res, seen, kw):
    out = Path(res["output_dir"])
    sim, path = seen.get("sim"), seen.get("path")
    if sim is None or path is None:  # object not found, or no plan: still leave a log, so every run has one
        collision_log.write_collision_log(out, {"events": [], "summary": {"n_events": 0, "n_unplanned": 0, "note": "no trajectory (object not found or no plan)"}})
        return
    cfg = integration.load_config(kw.get("config_path", DEFAULT_CONFIG))
    r = collision_log.audit_trajectory(
        list(path), sim.object_mesh, sim.known_hangar, polylines=getattr(path, "polylines", None),
        speed_mps=cfg["crane"]["speed_mps"]["base"], mission_time_cap_s=kw.get("mission_time_cap_s"),
        hangar_mesh=sim.hangar_mesh)  # real hangar STL (truth side), not only its bounding box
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
    undo = _collision_hooks(argv)
    try:
        return main(prepare(argv))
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
    ap.print_help()
    return 0

if __name__ == "__main__":
    sys.exit(run())
