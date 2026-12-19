"""Build prototype/experiments/results/floor_crop_integration.patch (integration.py is owned by another agent).

Run: .venv/Scripts/python -m prototype.experiments.make_floor_patch
Writes the patch and a patched COPY at prototype/outputs/_patched/integration_floor.py (used only by the floor
scoring harness; never imported by prototype code).
"""
from __future__ import annotations

import difflib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "prototype" / "integration.py"
PATCH = ROOT / "prototype" / "experiments" / "results" / "floor_crop_integration.patch"
COPY = ROOT / "prototype" / "outputs" / "_patched" / "integration_floor.py"

EDITS = [
    ("from prototype import chunk_score, coverage_planner, estimation, safety_eval, score_run, search_pipeline, sensors\n",
     "from prototype import chunk_score, coverage_planner, estimation, floor_crop, safety_eval, score_run, search_pipeline, sensors\n"),
    # ---- scorer: floor-contact split (faces lying on z=0)
    ("""    samples, nz = _sample_with_normals(obj_mesh, n_samples, rng)
    nz = nz[:, 2]
    if exclude_floor_contact:
        keep = samples[:, 2] > obj_mesh.bounds[0, 2] + 0.1
        samples, nz = samples[keep], nz[keep]
""", """    samples, fid = score_run.sample_surface_faces(obj_mesh, n_samples, rng)   # same rng stream as before
    nz = np.asarray(obj_mesh.face_normals)[fid][:, 2]
    contact = score_run.floor_contact_faces(obj_mesh)[fid]                   # faces lying on z=0: unscannable
    if exclude_floor_contact:
        keep = samples[:, 2] > obj_mesh.bounds[0, 2] + 0.1
        samples, nz, contact = samples[keep], nz[keep], contact[keep]
"""),
    ("""        return {**out, "coverage_3mm": 0.0, "coverage_100mm": 0.0, "coverage_3mm_up": 0.0, "coverage_100mm_up": 0.0,
                "coverage_3mm_down": 0.0, "rms_sample_to_cloud_mm": None, "rms_point_to_mesh_mm": None,
                "rms_mm": None, "n_point_to_mesh_samples": 0}""",
     """        return {**out, "coverage_3mm": 0.0, "coverage_100mm": 0.0, "coverage_3mm_up": 0.0, "coverage_100mm_up": 0.0,
                "coverage_3mm_down": 0.0, "rms_sample_to_cloud_mm": None, "rms_point_to_mesh_mm": None,
                "rms_mm": None, "n_point_to_mesh_samples": 0, "coverage_3mm_excl_floor_contact": 0.0,
                "coverage_100mm_excl_floor_contact": 0.0, "n_floor_contact_samples": int(contact.sum())}"""),
    ("""            "rms_point_to_mesh_mm": p2m, "rms_mm": p2m, "n_point_to_mesh_samples": int(len(pts)),""",
     """            "rms_point_to_mesh_mm": p2m, "rms_mm": p2m, "n_point_to_mesh_samples": int(len(pts)),
            "coverage_3mm_excl_floor_contact": cov(~contact, tol), "coverage_100mm_excl_floor_contact": cov(~contact, 0.1),
            "n_floor_contact_samples": int(contact.sum()),"""),
    # ---- sink: floor crop from the cloud itself (sensed data only)
    ("""    def __init__(self, out, voxel, crop, old_crop):
        self.dir = Path(out) / "_parts\"""",
     """    def __init__(self, out, voxel, crop, old_crop, floor=None):
        self.floor = floor        # floor_crop.FloorCrop or None: drop floor returns at finish (sensed plane fit)
        self.dir = Path(out) / "_parts\""""),
    ("""        pts, sid = pts[keep], sid[keep]
        self.n_kept += len(pts)
        rec = np.empty(len(pts), dtype=estimation._PLY_DTYPE)""",
     """        pts, sid = pts[keep], sid[keep]
        if self.floor is not None:
            self.floor.observe(pts)
        self.n_kept += len(pts)
        rec = np.empty(len(pts), dtype=estimation._PLY_DTYPE)"""),
    ("""    def finish(self, ply):
        self.flush()
        header = ("ply\\nformat binary_little_endian 1.0\\n" f"element vertex {self.n_kept}\\n"
                  "property float x\\nproperty float y\\nproperty float z\\nproperty ushort sensor_id\\nend_header\\n")
        with open(ply, "wb") as f:
            f.write(header.encode("ascii"))
            for p_ in self.parts:
                f.write(np.load(p_, mmap_mode="r").tobytes())
                p_.unlink()""",
     """    def finish(self, ply):
        self.flush()
        masks = None
        if self.floor is not None:   # pass 1: fit the floor plane on the low-point sample, mask every part
            self.floor.fit()
            masks = []
            for p_ in self.parts:
                r = np.load(p_, mmap_mode="r")
                masks.append(self.floor.apply(np.stack([r["x"], r["y"], r["z"]], 1)))
            self.n_kept = int(sum(m.sum() for m in masks))
        header = ("ply\\nformat binary_little_endian 1.0\\n" f"element vertex {self.n_kept}\\n"
                  "property float x\\nproperty float y\\nproperty float z\\nproperty ushort sensor_id\\nend_header\\n")
        with open(ply, "wb") as f:
            f.write(header.encode("ascii"))
            for k, p_ in enumerate(self.parts):
                r = np.load(p_, mmap_mode="r")
                f.write((r if masks is None else r[masks[k]]).tobytes())
                del r
                p_.unlink()"""),
    ("""                "n_above_old_top_kept": self.n_above_old_top_kept, "n_batches": self.n_batches}""",
     """                "n_above_old_top_kept": self.n_above_old_top_kept, "n_batches": self.n_batches,
                "floor_crop": self.floor.report() if self.floor is not None else None}"""),
    ("""        sink = _CloudSink(out, voxel, crop_box(found, sim.known_hangar, 0.15),
                          (tls_bbox[0] - 0.5, tls_bbox[1] + 0.5))""",
     """        fc = cfg.get("floor_crop", {"enabled": True, "margin_m": 0.02})
        sink = _CloudSink(out, voxel, crop_box(found, sim.known_hangar, 0.15),
                          (tls_bbox[0] - 0.5, tls_bbox[1] + 0.5),
                          floor=floor_crop.FloorCrop(margin_m=fc.get("margin_m", 0.02), fallback_z=fc.get("fallback_z"))
                          if fc.get("enabled", True) else None)"""),
]


def main():
    src = SRC.read_text(encoding="utf-8")
    crlf = "\r\n" in src
    s = src.replace("\r\n", "\n")
    for a, b in EDITS:
        assert s.count(a) == 1, ("edit context not found once", a[:80], s.count(a))
        s = s.replace(a, b)
    new = s.replace("\n", "\r\n") if crlf else s
    COPY.parent.mkdir(parents=True, exist_ok=True)
    COPY.write_text(new, encoding="utf-8", newline="")
    diff = difflib.unified_diff(src.replace("\r\n", "\n").splitlines(True), s.splitlines(True),
                                "a/prototype/integration.py", "b/prototype/integration.py", n=3)
    PATCH.write_text("".join(diff), encoding="utf-8", newline="\n")
    print("patch", PATCH, PATCH.stat().st_size)


if __name__ == "__main__":
    main()
