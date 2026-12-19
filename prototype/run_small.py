"""Run the Small prototype pipeline.

    .venv/Scripts/python prototype/run_small.py --object b787_10 --mode stop_and_go
        --sensor-mode motioncam --seed 11 --max-views 40
    .venv/Scripts/python prototype/run_small.py --stl my_object.stl --output-dir out --seed 11

--stl <path>: use this STL as the object (read only by the simulator and scorer, as with --object).
It works by writing config_used.json into the output dir with paths.object_stl set to the file and an
`uploaded_stl` object entry (copy of the b787_10 entry), then running integration.main on that config.
integration.py is not changed. Exit codes: 0 ok, 2 target not found, 10 unsafe route, 4 other error.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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


def run(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        return main(prepare(argv))
    except UnsafeRouteError as e:
        print(f"UNSAFE_ROUTE: {e}", file=sys.stderr)
        return EXIT_UNSAFE_ROUTE
    except Exception as e:  # run_log.json is already written by integration.run
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(run())
