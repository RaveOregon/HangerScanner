"""Standalone saved-cloud scorer (judge/simulator side only: samples the truth mesh; planner/registration must not import it).

  python -m prototype.score_run --cloud C.ply --object-stl M.stl --samples 200000 --seed 3 --chunk 1000000 --out r.json
Streams the PLY through a memmap in chunks via chunk_score; never loads the full cloud or builds a full-cloud tree.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prototype.chunk_score import ply_chunks, score_chunked  # noqa: E402
from prototype.estimation import sample_surface  # noqa: E402


def peak_working_set_mb():
    """Peak working set of this process in MB (Windows; falls back to ru_maxrss on POSIX)."""
    try:
        import ctypes
        import ctypes.wintypes as w

        class PMC(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("pf", w.DWORD)] + [
                (n, ctypes.c_size_t) for n in ("peak", "ws", "a", "b", "c", "d", "pf2", "peakpf")]
        k, ps = ctypes.windll.kernel32, ctypes.windll.psapi
        k.GetCurrentProcess.restype = w.HANDLE
        ps.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(PMC), w.DWORD]
        p = PMC()
        p.cb = ctypes.sizeof(p)
        if ps.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(p), p.cb):
            return round(p.peak / 2**20, 1)
    except (AttributeError, OSError):
        pass
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def ply_vertex_count(path):
    with open(path, "rb") as f:
        head = f.read(4096)
    return int([l for l in head.decode("ascii", "ignore").splitlines() if l.startswith("element vertex")][0].split()[2])


def sample_cloud_points(cloud, k, seed, chunk=1_000_000):
    """Deterministic sample of <=k cloud points (uniform, without replacement); holds only one chunk + k points."""
    n = ply_vertex_count(cloud)
    idx = np.sort(np.random.default_rng(seed).choice(n, size=min(k, n), replace=False)) if n else np.zeros(0, int)
    out, base = [], 0
    for c in ply_chunks(cloud, chunk):
        sel = idx[(idx >= base) & (idx < base + len(c))] - base
        out.append(c[sel])
        base += len(c)
    return np.concatenate(out) if out else np.zeros((0, 3))


def point_to_mesh_rms_mm(mesh, pts, batch=5000):
    """RMS (mm) of exact distance from each point to the nearest point on the mesh surface (judge side)."""
    import trimesh
    if not len(pts):
        return None
    d = np.concatenate([trimesh.proximity.closest_point(mesh, pts[i:i + batch])[1]
                        for i in range(0, len(pts), batch)])
    return float(np.sqrt(np.mean(d ** 2)) * 1000)


def floor_contact_faces(mesh, floor_z=None, tol_m=0.005, down_nz=-0.5):
    """Faces that rest on the floor: every vertex within tol_m of the floor plane AND a downward normal (nz < down_nz).
    floor_z=None uses the mesh's lowest elevation. Vertical or curved faces that merely reach the floor are NOT contact:
    they stay in both coverage figures."""
    mesh_tri = np.asarray(mesh.triangles)
    fz = float(mesh.bounds[0, 2]) if floor_z is None else float(floor_z)
    flat = (np.abs(mesh_tri[:, :, 2] - fz) <= tol_m).all(axis=1)
    return flat & (np.asarray(mesh.face_normals)[:, 2] < down_nz)

def sample_surface_faces(mesh, n, rng):
    """Same draw as estimation.sample_surface (identical rng stream) plus the face index of every sample."""
    tri = np.asarray(mesh.triangles, dtype=float)
    area = np.asarray(mesh.area_faces, dtype=float)
    f = rng.choice(len(tri), size=n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    a, b, c = tri[f, 0], tri[f, 1], tri[f, 2]
    return a + u[:, None] * (b - a) + v[:, None] * (c - a), f


def floor_split_coverage(d, contact, tol=0.003, reach=0.1):
    """Coverage with and without floor-contact samples, from per-sample min distances `d` (inf beyond reach)."""
    keep = ~contact

    def cov(m, t):
        return float(np.mean(d[m] <= t)) if m.any() else None
    return {"coverage_3mm": cov(np.ones(len(d), bool), tol), "coverage_100mm": cov(np.ones(len(d), bool), reach),
            "coverage_3mm_excl_floor_contact": cov(keep, tol), "coverage_100mm_excl_floor_contact": cov(keep, reach),
            "n_samples": int(len(d)), "n_floor_contact_samples": int(contact.sum()),
            "floor_contact_area_frac": float(contact.mean()) if len(d) else None}


def score_population(mesh, fid, d, tol=0.003, reach=0.1):
    """Both coverage figures from ONE sample population (no pre-filtering of samples): `fid` = face index of every
    sample, `d` = its min distance to the cloud. The floor-contact-excluded figure drops only samples on identified
    floor-contact faces. integration.py calls this instead of dropping samples near the lowest elevation."""
    return floor_split_coverage(np.asarray(d), floor_contact_faces(mesh)[np.asarray(fid)], tol, reach)

def score_saved(cloud, object_stl, samples=200_000, seed=0, chunk=1_000_000, mesh_points=20_000):
    import trimesh
    t0 = time.perf_counter()
    mesh = trimesh.load(str(object_stl), force="mesh")
    s, fid = sample_surface_faces(mesh, samples, np.random.default_rng(seed))   # same samples as before
    r = score_chunked(s, ply_chunks(cloud, chunk))
    from prototype.chunk_score import chunk_min_dist
    contact = floor_contact_faces(mesh)[fid]
    split = floor_split_coverage(chunk_min_dist(s, ply_chunks(cloud, chunk))[0], contact) if len(s) else {}
    t1 = time.perf_counter()
    pts = sample_cloud_points(cloud, mesh_points, seed, chunk)
    p2m = point_to_mesh_rms_mm(mesh, pts)
    p2m_seconds = round(time.perf_counter() - t1, 2)
    return {"cloud": str(cloud), "object_stl": str(object_stl), "seed": seed, "chunk": chunk,
            "n_points": r["n_points"], "n_samples": r["n_samples"],
            "coverage_3mm": r["coverage_3mm"], "coverage_100mm": r["coverage_100mm"],
            "coverage_3mm_excl_floor_contact": split.get("coverage_3mm_excl_floor_contact"),
            "coverage_100mm_excl_floor_contact": split.get("coverage_100mm_excl_floor_contact"),
            "n_floor_contact_samples": split.get("n_floor_contact_samples", 0),
            "floor_contact_note": "faces with all vertices within 5 mm of z=0 (lying on the floor) are unscannable; both coverages reported",
            "rms_sample_to_cloud_mm": r["rms_sample_to_cloud_mm"],
            "rms_note": "sample->cloud RMS over samples within 100 mm (the published ~20 mm definition)",
            "rms_point_to_mesh_mm": p2m, "n_point_to_mesh_samples": int(len(pts)),
            "rms_point_to_mesh_note": "cloud point -> nearest mesh surface RMS over a seeded random sample of cloud points (point accuracy; differs from sample->cloud RMS)",
            "point_to_mesh_seconds": p2m_seconds,
            "score_seconds": r["seconds"], "total_seconds": round(time.perf_counter() - t0, 2),
            "peak_working_set_mb": peak_working_set_mb()}


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--cloud", required=True)
    a.add_argument("--object-stl", required=True)
    a.add_argument("--samples", type=int, default=200_000)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--chunk", type=int, default=1_000_000)
    a.add_argument("--mesh-points", type=int, default=20_000, help="cap on cloud points sampled for point-to-mesh RMS")
    a.add_argument("--out", required=True)
    a.add_argument("--warning", default=None, help="free-text caveat recorded in the JSON")
    a = a.parse_args(argv)
    res = score_saved(a.cloud, a.object_stl, a.samples, a.seed, a.chunk, a.mesh_points)
    if a.warning:
        res["warning"] = a.warning
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
