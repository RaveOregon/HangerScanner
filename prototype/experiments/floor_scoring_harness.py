"""Before/after floor crop + floor-contact split on small synthetic objects (one process, no b787).

Run: .venv/Scripts/python -m prototype.experiments.floor_scoring_harness
before = current integration.py; after = the patched copy built by make_floor_patch (floor crop at export + split
scorer). Both clouds are re-scored with the same samples (score_run.sample_surface_faces), with and without
floor-contact faces.
"""
from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import numpy as np

from prototype import chunk_score, integration as I, score_run

ROOT = Path(__file__).resolve().parents[2]
COPY = ROOT / "prototype" / "outputs" / "_patched" / "integration_floor.py"
OUT = ROOT / "prototype" / "outputs" / "floor_fix"
KW = dict(mode="stop_and_go", seed=11, max_rays=3000, tls_rays=150000, score_samples=20000)


def load_patched():
    spec = importlib.util.spec_from_file_location("prototype._integration_floor_patched", COPY)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    # the copy lives under outputs/_patched, so re-point its repo paths to the real tree
    m.ROOT, m.DEFAULT_CONFIG, m.OUTPUT_ROOT = I.ROOT, I.DEFAULT_CONFIG, I.OUTPUT_ROOT
    return m


def rescore(ply, mesh, seed=7, n=40000):
    s, fid = score_run.sample_surface_faces(mesh, n, np.random.default_rng(seed))
    contact = score_run.floor_contact_faces(mesh)[fid]
    d, npts = chunk_score.chunk_min_dist(s, chunk_score.ply_chunks(ply, 1_000_000), 0.1)
    out = score_run.floor_split_coverage(d, contact)
    pts = score_run.sample_cloud_points(ply, 20000, seed)
    out.update(n_points=int(npts), rms_point_to_mesh_mm=score_run.point_to_mesh_rms_mm(mesh, pts),
               cloud_points_below_2cm_frac=float((pts[:, 2] < 0.02).mean()) if len(pts) else None)
    return out


def main():
    P = load_patched()
    cfg = I.load_config()
    res = {"settings": {**KW, "rescore_samples": 40000, "rescore_seed": 7, "floor_crop": {"enabled": True, "margin_m": 0.02}},
           "objects": {}}
    for obj in ("L_shape_x2", "table_overhang_x2"):
        mesh = I.Simulator(cfg, obj).object_mesh
        row = {}
        for tag, mod in (("before", I), ("after", P)):
            t0 = time.time()
            r = mod.run(object_id=obj, output_dir=OUT / f"{obj}_{tag}", config_path=I.DEFAULT_CONFIG, **KW)
            row[tag] = {"runner_score_json": {k: r["score"].get(k) for k in (
                "coverage_3mm", "coverage_100mm", "coverage_3mm_excl_floor_contact", "coverage_100mm_excl_floor_contact",
                "n_floor_contact_samples", "rms_point_to_mesh_mm", "rms_sample_to_cloud_mm", "n_points")},
                "rescore_same_samples": rescore(OUT / f"{obj}_{tag}" / "cloud.ply", mesh),
                "floor_crop_report": (r.get("crop") or {}).get("floor_crop"),
                "n_captures": r.get("n_captures"), "partial": r.get("partial"), "wall_s": round(time.time() - t0, 1)}
        res["objects"][obj] = row
        print(obj, json.dumps({t: row[t]["rescore_same_samples"] for t in row}, default=str)[:600], flush=True)
    (ROOT / "prototype" / "experiments" / "results" / "_floor_harness.json").write_text(json.dumps(res, indent=1, default=str),
                                                                                        encoding="utf-8")


if __name__ == "__main__":
    main()
