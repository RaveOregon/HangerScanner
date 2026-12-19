"""Body-clearance audit step 1: re-plan b787 seed 11 (ground 0.40) exactly as safe_paths_b787 and cache accepted views + polylines.
Audit/evaluation side only. Run: .venv/Scripts/python -m prototype.experiments.body_clearance_plan <cache.pkl>"""
import copy, pickle, sys
import numpy as np, trimesh
from prototype import integration as I
from prototype.experiments.safe_paths_b787 import SAMPLE_M

def main(out):
    base = I.load_config(); base["routing"] = {**base["routing"], "grid_m": 0.5}
    sim = I.Simulator(base, "b787_10"); log = []
    found = I.search(sim, base, I.derive_rng(base, 11, "b787_10:diag", "search"), 150000, log)
    stations = next(e["stations"] for e in log if e["event"] == "search_coarse")
    spec = I.build_spec(base, "motioncam", 20000)
    cfg = copy.deepcopy(base); cfg["layout"]["ground_min_pose_height_m"] = 0.4
    cfg["ground"]["pose_heights_m"] = [0.4] + [x for x in cfg["ground"]["pose_heights_m"] if x > 0.45]
    head, gh = I.head_kwargs(cfg), I.ground_head_kwargs(cfg)
    gmin = cfg["ground"]["head_clearance"].get("min_clearance_m", cfg["crane"]["min_clearance_m"])
    oracle = I._TruthOracle(sim.object_mesh, head, cfg["crane"]["min_clearance_m"], sample_m=SAMPLE_M, ground_head=gh, ground_min_clearance=gmin)
    log2 = []
    path, total = I.plan(sim.known_hangar, found, spec, "stop_and_go", cfg, log2, stations=stations, oracle=oracle, routing=True)
    acc = [path[i] for i in path.view_idx]
    d = {"views": [(v.sensor_id, np.asarray(v.pose)) for v in acc], "polylines": {k: np.asarray(p) for k, p in path.polylines.items()},
         "head": head, "ghead": gh, "gmin": gmin, "cmin": cfg["crane"]["min_clearance_m"], "n_accepted": len(acc),
         "fov_deg": list(spec.fov_deg), "range_m": list(spec.range_m)}
    pickle.dump(d, open(out, "wb")); print("saved", len(acc), {k: len(p) for k, p in d["polylines"].items()})

if __name__ == "__main__":
    main(sys.argv[1])
