"""Tiny fake runner: writes a 3-point PLY + score/run_log into out dir. Test use only."""
import json
import sys
from pathlib import Path

stl, out, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
if mode == "fail":
    print("boom")
    sys.exit(3)
if mode == "unsafe":  # run_small.py exit code for UnsafeRouteError
    sys.exit(10)
if mode == "noply":
    sys.exit(0)
if mode == "sleep":  # spawn a grandchild, record its pid, then hang
    import subprocess, time
    out.mkdir(parents=True, exist_ok=True)
    c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    (out / "child.pid").write_text(f"{c.pid}")
    time.sleep(120)
    sys.exit(0)
out.mkdir(parents=True, exist_ok=True)
if mode in ("notqual", "diag"):  # run_small.py acceptance gate: exit 11, or exit 0 for --allow-non-qualifying
    (out / "acceptance.json").write_text(json.dumps({"qualifying": False, "reasons": ["collision audit: 2 unplanned contact(s)"]}))
(out / "cloud.ply").write_text("ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n")
(out / "score.json").write_text(json.dumps({"stl_bytes": stl.stat().st_size}))
(out / "run_log.json").write_text("{}")
if mode == "notqual":
    sys.exit(11)
