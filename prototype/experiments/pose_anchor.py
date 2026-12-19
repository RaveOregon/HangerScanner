"""Pose-anchoring design simulation: TLS-like patch anchoring vs 3-SMR tracker pose.

DESIGN SIMULATION, NOT HARDWARE VALIDATION. See README_pose.md for assumptions.

Scene: a featureless flat panel (plane z = 0, normal +z). A fine sensor scans a
square patch of it from stand-off L (the lever arm) at incidence angle alpha.
The sensor's ESTIMATED pose is what the Stitcher uses, so any pose error moves
the patch rigidly. On a featureless plane only the normal component of that
motion (and tilt) is observable, so we report the rigid NORMAL offset.

  TLS-like patch anchoring: the patch is tied to TLS points on the panel itself,
      so the anchor error acts at the patch and does not grow with lever arm.
      pose = inject_pose_noise(true, sigma_t = f*(0.35 + 0.04 d) mm, sigma_r = theta)
  3-SMR tracker: three SMRs on the sensor head are measured by a tracker at
      distance d with isotropic sigma = f*(0.35 + 0.01 d) mm; the pose is the
      Kabsch fit of the head to the noisy SMRs, so a small triangle amplifies
      the error over the lever arm. Then the same theta term is added.

theta is the extra orientation error (sensor boresight/mount/encoder), deg.
Run:  python prototype/experiments/pose_anchor.py [--quick]
"""
import argparse
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from estimation import Stitcher, inject_pose_noise, score_cloud  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
DISTANCES = (5.0, 10.0, 20.0, 30.0)
FACTORS = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0)
LEVERS = (0.5, 1.0, 2.0, 4.0)
THETAS = (0.01, 0.03)
ALPHAS = (0.0, 45.0, 60.0)
BASE_ALPHA, BASE_LEVER = 45.0, 2.0
SENSOR_SIGMA = 0.8e-3  # m, along the ray (design/sensor_error budget)
PATCH = 0.20  # m, square patch footprint
SMR_BASELINE = 0.5  # m, triangle side (assumption)
SMR_BEHIND = 0.15  # m, SMR centroid behind the sensor origin (assumption)
BAR_P95_MM = 1.5  # Small pose bar
COV_TARGET = 0.80
TOL_M = 3e-3


def tls_sigma_m(d):
    return (0.35 + 0.04 * d) * 1e-3


def tracker_sigma_m(d):
    return (0.35 + 0.01 * d) * 1e-3


def look_pose(lever, alpha_deg):
    """Sensor pose (4x4) at stand-off `lever` from the origin, looking at it."""
    a = np.radians(alpha_deg)
    pos = lever * np.array([np.sin(a), 0.0, np.cos(a)])
    zax = -pos / np.linalg.norm(pos)
    xax = np.cross([0.0, 1.0, 0.0], zax)
    xax /= np.linalg.norm(xax)
    yax = np.cross(zax, xax)
    p = np.eye(4)
    p[:3, :3] = np.stack([xax, yax, zax], axis=1)
    p[:3, 3] = pos
    return p


def smr_local(baseline=SMR_BASELINE, behind=SMR_BEHIND):
    h = baseline * np.sqrt(3) / 6
    tri = np.array([[-baseline / 2, -h, 0], [baseline / 2, -h, 0], [0, 2 * h, 0]])
    return tri + np.array([0, 0, -behind])


def kabsch(local, world):
    """Rigid 4x4 mapping local -> world (least squares)."""
    lc, wc = local.mean(0), world.mean(0)
    u, _, vt = np.linalg.svd((local - lc).T @ (world - wc))
    r = vt.T @ np.diag([1, 1, np.linalg.det(vt.T @ u.T)]) @ u.T
    p = np.eye(4)
    p[:3, :3], p[:3, 3] = r, wc - r @ lc
    return p


def tracker_pose(true, sigma, rng, baseline=SMR_BASELINE):
    loc = smr_local(baseline)
    world = loc @ true[:3, :3].T + true[:3, 3]
    return kabsch(loc, world + rng.normal(0, sigma, world.shape))


def estimate_pose(method, true, d, factor, theta_deg, rng, baseline=SMR_BASELINE):
    th = np.radians(theta_deg)
    if method == "tls":
        return inject_pose_noise(true, factor * tls_sigma_m(d), th, rng)
    if method == "tracker":
        est = tracker_pose(true, factor * tracker_sigma_m(d), rng, baseline)
        return inject_pose_noise(est, 0.0, th, rng)
    raise ValueError(method)


def patch_points(true, step, rng):
    """World points on the panel patch -> sensor-frame points with ray noise."""
    g = np.arange(-PATCH / 2, PATCH / 2 + 1e-9, step)
    xx, yy = np.meshgrid(g, g)
    pw = np.stack([xx.ravel(), yy.ravel(), np.zeros(xx.size)], axis=1)
    ps = (pw - true[:3, 3]) @ true[:3, :3]
    rng_m = np.linalg.norm(ps, axis=1, keepdims=True)
    return ps * (1 + rng.normal(0, SENSOR_SIGMA, (len(ps), 1)) / rng_m)


def capture_cloud(true, est, step, rng):
    cap = {"sensor_id": 1, "points_sensor": patch_points(true, step, rng), "pose_est": est}
    return Stitcher().stitch([cap])[0]


class PanelMesh:
    """Patch footprint as two triangles; same attributes score_cloud needs from trimesh."""

    h = PATCH / 2
    triangles = np.array([[[-h, -h, 0], [h, -h, 0], [h, h, 0]], [[-h, -h, 0], [h, h, 0], [-h, h, 0]]], float)
    area_faces = np.array([PATCH**2 / 2] * 2)


def offsets_mm(method, d, factor, lever, theta, alpha, n, rng, baseline=SMR_BASELINE):
    """Rigid normal offset (mm, signed) of the patch centroid for n trials. Truth plane is z = 0."""
    true = look_pose(lever, alpha)
    out = np.empty(n)
    for i in range(n):
        est = estimate_pose(method, true, d, factor, theta, rng, baseline)
        out[i] = capture_cloud(true, est, 0.02, rng)[:, 2].mean() * 1e3
    return out


def coverage(method, d, factor, lever, theta, alpha, n, rng, baseline=SMR_BASELINE):
    """Mean 3 mm coverage of the patch over n trials, via estimation.score_cloud."""
    true = look_pose(lever, alpha)
    vals = []
    for _ in range(n):
        est = estimate_pose(method, true, d, factor, theta, rng, baseline)
        cloud = capture_cloud(true, est, 0.002, rng)
        vals.append(score_cloud(cloud, PanelMesh, n_samples=3000, rng=rng)["coverage_3mm"])
    return float(np.mean(vals))


def cell(method, d, factor, lever, theta, alpha, n_off, n_cov, seed, baseline=SMR_BASELINE):
    rng = np.random.default_rng(seed)
    o = np.abs(offsets_mm(method, d, factor, lever, theta, alpha, n_off, rng, baseline))
    return {
        "method": method, "dist_m": d, "anchor_factor": factor, "lever_m": lever,
        "theta_deg": theta, "alpha_deg": alpha, "smr_baseline_m": baseline if method == "tracker" else None,
        "p50_mm": float(np.percentile(o, 50)), "p95_mm": float(np.percentile(o, 95)),
        "frac_le_3mm": float(np.mean(o <= 3.0)),
        "coverage_3mm": coverage(method, d, factor, lever, theta, alpha, n_cov, rng, baseline) if n_cov else None,
    }


def max_distance(rows, key):
    """Largest tested distance such that all distances up to it pass `key(row)`; 0 if none."""
    best = 0.0
    for r in sorted(rows, key=lambda r: r["dist_m"]):
        if not key(r):
            break
        best = r["dist_m"]
    return best


def passes(r):
    return r["p95_mm"] <= BAR_P95_MM and (r["coverage_3mm"] is None or r["coverage_3mm"] >= COV_TARGET)


def summarize(main_rows, base_rows=None):
    """Thresholds per (method, theta, lever) at anchor factor 1, and break-even factor at each distance."""
    out = {"max_dist_p95_le_1p5mm": [], "max_dist_pass_p95_and_cov80": [], "break_even_factor": []}
    for m, th, lv in itertools.product(("tls", "tracker"), THETAS, LEVERS):
        rows = [r for r in main_rows if (r["method"], r["theta_deg"], r["lever_m"], r["anchor_factor"]) == (m, th, lv, 1.0)]
        k = {"method": m, "theta_deg": th, "lever_m": lv}
        out["max_dist_p95_le_1p5mm"].append({**k, "max_dist_m": max_distance(rows, lambda r: r["p95_mm"] <= BAR_P95_MM)})
        out["max_dist_pass_p95_and_cov80"].append({**k, "max_dist_m": max_distance(rows, passes)})
        for d in DISTANCES:
            ok = [r["anchor_factor"] for r in main_rows
                  if (r["method"], r["theta_deg"], r["lever_m"], r["dist_m"]) == (m, th, lv, d) and passes(r)]
            f = 0.0
            for fac in FACTORS:
                if fac in ok:
                    f = fac
                else:
                    break
            out["break_even_factor"].append({**k, "dist_m": d, "max_factor_passing": f})
    return out


def write_csv(path, rows):
    keys = list(rows[0])
    with open(path, "w", newline="") as f:
        f.write(",".join(keys) + "\n")
        for r in rows:
            f.write(",".join("" if r[k] is None else (f"{r[k]:.4f}" if isinstance(r[k], float) else str(r[k])) for k in keys) + "\n")


def run(quick=False, seed=20260101):
    n_off, n_cov = (40, 2) if quick else (400, 20)
    t0 = time.time()
    rows = []
    for i, (m, d, fac, lv, th) in enumerate(itertools.product(("tls", "tracker"), DISTANCES, FACTORS, LEVERS, THETAS)):
        rows.append(cell(m, d, fac, lv, th, BASE_ALPHA, n_off, n_cov, seed + i))
    # Orientation sensitivity: incidence angle and SMR baseline, anchor factor 1, lever 2 m, no coverage scoring.
    sens = []
    for i, (m, d, th, al) in enumerate(itertools.product(("tls", "tracker"), DISTANCES, THETAS, ALPHAS)):
        sens.append(cell(m, d, 1.0, BASE_LEVER, th, al, n_off, 0, seed + 10_000 + i))
    base = []
    for i, (b, d, th) in enumerate(itertools.product((0.25, 0.5, 1.0, 2.0), DISTANCES, THETAS)):
        base.append(cell("tracker", d, 1.0, BASE_LEVER, th, BASE_ALPHA, n_off, 0, seed + 20_000 + i, baseline=b))
    summary = summarize(rows)
    summary["assumptions"] = {
        "tls_sigma_mm": "0.35+0.04d", "tracker_sigma_mm": "0.35+0.01d", "sensor_sigma_mm": SENSOR_SIGMA * 1e3,
        "smr_baseline_m": SMR_BASELINE, "smr_behind_m": SMR_BEHIND, "alpha_deg": BASE_ALPHA, "patch_m": PATCH,
        "bar_p95_mm": BAR_P95_MM, "coverage_target": COV_TARGET, "n_offset_trials": n_off, "n_coverage_trials": n_cov,
        "seed": seed, "runtime_s": round(time.time() - t0, 1),
    }
    RESULTS.mkdir(exist_ok=True)
    tag = "_quick" if quick else ""
    write_csv(RESULTS / f"pose_anchor_grid{tag}.csv", rows)
    write_csv(RESULTS / f"pose_anchor_incidence{tag}.csv", sens)
    write_csv(RESULTS / f"pose_anchor_smr_baseline{tag}.csv", base)
    (RESULTS / f"pose_anchor_summary{tag}.json").write_text(json.dumps(summary, indent=1))
    return rows, sens, base, summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    _, _, _, s = run(a.quick)
    print(json.dumps(s["assumptions"]))
    for k in ("max_dist_p95_le_1p5mm", "max_dist_pass_p95_and_cov80"):
        print(k)
        for r in s[k]:
            print(f"  {r['method']:7s} theta={r['theta_deg']:.2f} lever={r['lever_m']:.1f} -> {r['max_dist_m']:.0f} m")
