"""Rescore saved clouds after dropping floor returns (z <= floor_z + margin), floor_z = 0 (known hangar floor).
usage: floor_filter_rescore.py <run_dir> <object_id> [margin_m=0.02]
"""
import sys
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import integration as I  # noqa: E402
from prototype import score_run  # noqa: E402

def main():
    run, obj = Path(sys.argv[1]), sys.argv[2]
    margin = float(sys.argv[3]) if len(sys.argv) > 3 else 0.02
    cfg = I.load_config()
    _, m = I.object_mesh(cfg, obj)
    if isinstance(m, Path):
        m = trimesh.load(str(m), force="mesh")
    raw = (run / "cloud.ply").read_bytes()
    hdr = raw.index(b"end_header\n") + len(b"end_header\n")
    n = int(raw.split(b"element vertex ")[1].split()[0])
    pts = np.frombuffer(raw[hdr:hdr + n * 14], dtype=np.dtype([("p", "<f4", 3), ("s", "<u2")]))["p"].astype(float)
    keep = pts[:, 2] > margin
    rng = np.random.default_rng(0)
    sub = lambda p: p[rng.choice(len(p), min(20000, len(p)), replace=False)]
    print("before: n=%d rms=%.2f mm" % (len(pts), score_run.point_to_mesh_rms_mm(m, sub(pts))))
    print("after : n=%d rms=%.2f mm (dropped %.1f%%)" % (keep.sum(), score_run.point_to_mesh_rms_mm(m, sub(pts[keep])),
                                                        100 * (1 - keep.mean())))

    sid = np.frombuffer(raw[hdr:hdr + n * 14], dtype=np.dtype([("p", "<f4", 3), ("s", "<u2")]))["s"]
    for s_ in np.unique(sid[keep]):
        k = keep & (sid == s_)
        p = pts[k][rng.choice(k.sum(), min(8000, k.sum()), replace=False)]
        print("  sid %d n=%d rms=%.2f mm" % (s_, k.sum(), score_run.point_to_mesh_rms_mm(m, p)))


if __name__ == "__main__":
    main()
