"""Where is the point-to-mesh error? Loads cloud.ply from a run dir and bins distance by sensor id."""
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import integration as I  # noqa: E402

def main():
    run, obj = Path(sys.argv[1]), sys.argv[2]
    cfg = I.load_config()
    _, m = I.object_mesh(cfg, obj)
    if isinstance(m, Path):
        m = trimesh.load(str(m), force="mesh")
    raw = (run / "cloud.ply").read_bytes()
    hdr = raw.index(b"end_header\n") + len(b"end_header\n")
    n = int(raw.split(b"element vertex ")[1].split()[0])
    rec = np.frombuffer(raw[hdr:hdr + n * 14], dtype=np.dtype([("p", "<f4", 3), ("s", "<u2")]))
    pts, sid = rec["p"].astype(float), rec["s"]
    surf, _ = trimesh.sample.sample_surface(m, 200000, seed=1)
    d, _ = cKDTree(surf).query(pts)
    print("object bounds", m.bounds.round(2).tolist())
    print("all  n=%d rms=%.1f mm  median=%.1f" % (len(d), np.sqrt((d ** 2).mean()) * 1e3, np.median(d) * 1e3))
    for s in np.unique(sid):
        k = sid == s
        print("sid %d n=%6d rms=%8.1f mm  median=%6.1f  frac>50mm=%.2f" % (
            s, k.sum(), np.sqrt((d[k] ** 2).mean()) * 1e3, np.median(d[k]) * 1e3, (d[k] > .05).mean()))
    bad = d > 0.05
    print("bad pts z range", pts[bad][:, 2].min() if bad.any() else None, pts[bad][:, 2].max() if bad.any() else None)
    print("bad pts mean xyz", pts[bad].mean(0).round(2) if bad.any() else None)


if __name__ == "__main__":
    main()
