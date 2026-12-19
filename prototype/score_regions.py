"""Per-region coverage and heatmap export (judge/simulator side only: reads the truth mesh; planner/cloud code must not import it).

Region labels for each surface sample:
  * b787 (auto-detected by bounds, or force with kind="b787"): geometric rules in the mesh frame
    (x along fuselage, nose at +x, tail at -x; y wing span; z up; floor z=0). First matching rule wins:
      1. nose_gear    x>22, |y|<2, z<2.05
      2. main_gear    -3<x<3.5, 1.5<|y|<9, z<2.05 (and not nacelle)
      3. nacelle      within 2.3 m of an engine axis (|y|=9.75, z=2.8), 1.5<x<10.6
      4. pylon        |  |y|-9.75 |<1.3, 3.4<z<5.4, -3<x<10.6 (strut between nacelle and wing)
      5. fin          z>8.2 and |y|<2.0 and x<-20
      6. htail_*      x<-20 and |y| > fuselage half-width(x)+0.3 and z<8.5; upper/lower by face normal z
      7. fuselage_*   |y| <= fuselage half-width(x): upper if z>=5.0 (above axis) else lower
      8. wing_*       everything else; upper/lower by face normal z
    fuselage half-width: 2.9 for x>=-22, linear to 1.2 at x=-34.
  * any other object: normal-direction regions: up (nz>0.5), down (nz<-0.5), side_+x/-x/+y/-y (dominant horizontal axis).
Rules are approximate (fitted by eye to the official b787_10.stl); they label areas for presentation, not scoring.
"""
import json
from pathlib import Path

import numpy as np

B787_BOUNDS = np.array([[-34.15, -30.06, -0.01], [34.15, 30.06, 17.02]])
B787_REGIONS = ["fuselage_upper", "fuselage_lower", "wing_upper", "wing_lower", "htail_upper", "htail_lower",
                "fin", "nacelle", "pylon", "nose_gear", "main_gear"]
GENERIC_REGIONS = ["up", "down", "side_+x", "side_-x", "side_+y", "side_-y"]


def is_b787(mesh, tol=1.0):
    return bool(np.allclose(np.asarray(mesh.bounds), B787_BOUNDS, atol=tol))


def generic_labels(normals):
    n = np.asarray(normals, float)
    lab = np.full(len(n), "", object)
    h = np.abs(n[:, :2]).argmax(1)
    sx, sy = n[:, 0] >= 0, n[:, 1] >= 0
    side = np.where(h == 0, np.where(sx, "side_+x", "side_-x"), np.where(sy, "side_+y", "side_-y"))
    lab[:] = side
    lab[n[:, 2] < -0.5] = "down"
    lab[n[:, 2] > 0.5] = "up"
    return lab


def b787_labels(pts, normals):
    p, n = np.asarray(pts, float), np.asarray(normals, float)
    x, ay, z = p[:, 0], np.abs(p[:, 1]), p[:, 2]
    lab = np.full(len(p), "", object)
    done = np.zeros(len(p), bool)

    def put(mask, name):
        m = mask & ~done
        lab[m] = name
        done[:] |= m
    put((x > 22) & (ay < 2) & (z < 2.05), "nose_gear")
    nac = (np.hypot(ay - 9.75, z - 2.8) < 2.3) & (x > 1.5) & (x < 10.6)
    put((x > -3) & (x < 3.5) & (ay > 1.5) & (ay < 9) & (z < 2.05) & ~nac, "main_gear")
    put(nac, "nacelle")
    put((np.abs(ay - 9.75) < 1.3) & (z > 3.4) & (z < 5.4) & (x > -3) & (x < 10.6), "pylon")
    put((z > 8.2) & (ay < 2.0) & (x < -20), "fin")
    hw = np.interp(x, [-34, -22], [1.2, 2.9])
    ht = (x < -20) & (ay > hw + 0.3) & (z < 8.5)
    up = n[:, 2] >= 0
    put(ht & up, "htail_upper")
    put(ht & ~up, "htail_lower")
    fus = ay <= hw
    put(fus & (z >= 5.0), "fuselage_upper")
    put(fus & (z < 5.0), "fuselage_lower")
    put(up, "wing_upper")
    put(~up, "wing_lower")
    return lab


def label_samples(mesh, pts, face_ids, kind="auto"):
    """Region label (str) per sample. face_ids index mesh.faces (gives the face normal)."""
    normals = np.asarray(mesh.face_normals)[np.asarray(face_ids)]
    if kind == "auto":
        kind = "b787" if is_b787(mesh) else "generic"
    return (b787_labels(pts, normals) if kind == "b787" else generic_labels(normals)), kind


def region_coverage(labels, face_ids, mesh, cov3, cov100, region_order=None):
    """Per-region area (m^2, from sample share of total mesh area) and covered % at 3 mm / 100 mm.

    Each sample stands for total_area/N of surface. Percent = covered samples / region samples.
    Also returns total_pct_* over all samples and share_of_total_* (region covered area / total area).
    """
    labels = np.asarray(labels)
    c3, c100 = np.asarray(cov3, bool), np.asarray(cov100, bool)
    n = len(labels)
    total_area = float(np.sum(mesh.area_faces))
    names = list(region_order or []) + [r for r in dict.fromkeys(labels.tolist()) if r not in (region_order or [])]
    out = {}
    for r in names:
        m = labels == r
        k = int(m.sum())
        out[r] = {"n_samples": k, "area_m2": total_area * k / n if n else 0.0,
                  "area_frac": k / n if n else 0.0,
                  "covered_3mm_pct": 100.0 * float(c3[m].mean()) if k else 0.0,
                  "covered_100mm_pct": 100.0 * float(c100[m].mean()) if k else 0.0,
                  "share_of_total_3mm_pct": 100.0 * float(c3[m].sum()) / n if n else 0.0,
                  "share_of_total_100mm_pct": 100.0 * float(c100[m].sum()) / n if n else 0.0}
    return {"regions": out, "total_area_m2": total_area, "n_samples": n,
            "total_3mm_pct": 100.0 * float(c3.mean()) if n else 0.0,
            "total_100mm_pct": 100.0 * float(c100.mean()) if n else 0.0}


def write_heatmap(path, pts, cov3, cov100, labels, region_names, max_samples=200_000, seed=0):
    """heatmap.json: {regions:[names], n_total, n, p:[[x,y,z]...], c3:[0/1], c100:[0/1], r:[region id]}; <=max_samples (seeded uniform)."""
    pts = np.asarray(pts, float)
    n_total = len(pts)
    idx = np.arange(n_total)
    if n_total > max_samples:
        idx = np.sort(np.random.default_rng(seed).choice(n_total, size=max_samples, replace=False))
    lut = {r: i for i, r in enumerate(region_names)}
    rid = np.array([lut[l] for l in np.asarray(labels)[idx]], int)
    doc = {"regions": list(region_names), "n_total": int(n_total), "n": int(len(idx)),
           "p": np.round(pts[idx], 3).tolist(), "c3": np.asarray(cov3)[idx].astype(int).tolist(),
           "c100": np.asarray(cov100)[idx].astype(int).tolist(), "r": rid.tolist()}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    return doc["n"]


def _cloud_chunks(cloud, chunk):
    """Stream our own PLY layout (header + n*itemsize == file size); other PLYs (e.g. the official sample,
    uchar sensor) are loaded whole via trimesh. shortcut: fallback reads the full file, fine for small foreign clouds."""
    from prototype.chunk_score import ply_chunks
    from prototype.estimation import _PLY_DTYPE
    path = Path(cloud)
    with open(path, "rb") as fh:
        head = fh.read(4096)
    end = head.index(b"end_header\n") + len(b"end_header\n")
    n = int([l for l in head[:end].decode("ascii").splitlines() if l.startswith("element vertex")][0].split()[2])
    if end + n * np.dtype(_PLY_DTYPE).itemsize == path.stat().st_size:
        return ply_chunks(path, chunk)
    import trimesh
    return [np.asarray(trimesh.load(str(path)).vertices, float)]

def score_regions(cloud, object_stl, samples=200_000, seed=0, chunk=1_000_000, heatmap_path=None,
                  heatmap_max=200_000, kind="auto"):
    """Score a saved cloud and return per-region coverage (same samples/seed as score_run). One pass over the PLY."""
    import trimesh
    from prototype.chunk_score import chunk_min_dist
    from prototype.score_run import sample_surface_faces
    mesh = trimesh.load(str(object_stl), force="mesh")
    s, fid = sample_surface_faces(mesh, samples, np.random.default_rng(seed))
    d = chunk_min_dist(s, _cloud_chunks(cloud, chunk))[0]
    c3, c100 = d <= 0.003, d <= 0.1
    labels, kind = label_samples(mesh, s, fid, kind)
    order = B787_REGIONS if kind == "b787" else GENERIC_REGIONS
    res = region_coverage(labels, fid, mesh, c3, c100, order)
    res["kind"] = kind
    if heatmap_path:
        res["heatmap_samples"] = write_heatmap(heatmap_path, s, c3, c100, labels, list(res["regions"]), heatmap_max, seed)
    return res
