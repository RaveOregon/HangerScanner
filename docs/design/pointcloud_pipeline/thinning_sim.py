"""3 mm coverage after export thinning, on synthetic tilted plane patches.

Design analysis for docs/design/pointcloud_pipeline/README.md. Not pipeline code.
Units: mm. Reproduce: ..\\..\\..\\.venv\\Scripts\\python -I thinning_sim.py > thinning_sim.log

Model per trial:
  * a 200 x 200 mm plane patch with a random orientation;
  * n_cap captures, each a square grid at `spacing`, randomly rotated and shifted;
  * each capture gets one rigid normal offset ~ N(0, patch_sigma) (pose error of that
    capture) plus per-point normal noise ~ N(0, point_sigma) (sensor noise);
  * 40,000 uniform samples on the true plane; covered if the nearest kept point is <= 3 mm.
All methods in one trial see the same points and samples, so compare rows within a block.
Differences between blocks mostly reflect the random rigid offsets (few trials).
"""
import numpy as np
from scipy.spatial import cKDTree

L = 200.0
TOL = 3.0


def frame(rng):
    n = rng.normal(size=3)
    n /= np.linalg.norm(n)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(n, a)
    u /= np.linalg.norm(u)
    return u, np.cross(n, u), n


def captures(rng, spacing, n_cap, point_sigma, patch_sigma, u, v, n):
    out = []
    g = np.arange(-L * 0.6, L * 0.6, spacing)
    X, Y = np.meshgrid(g, g)
    base = np.stack([X.ravel(), Y.ravel()], 1)
    for _ in range(n_cap):
        th = rng.uniform(0, np.pi)
        c, s = np.cos(th), np.sin(th)
        P = base @ np.array([[c, -s], [s, c]]) + rng.uniform(0, spacing, 2)
        P = P[(np.abs(P) <= L / 2).all(1)]
        h = rng.normal(0, point_sigma, len(P)) + rng.normal(0, patch_sigma)
        out.append(P[:, :1] * u + P[:, 1:] * v + h[:, None] * n)
    return np.concatenate(out)


def poisson(rng, P, r, nrm=None, tau=None):
    """Greedy covering thinning: keep a point unless a kept point lies within r.

    With nrm/tau, a nearby kept point suppresses only if it is also within tau along the
    normal, so two disagreeing layers both survive ("layer-gated").
    """
    cell = r / np.sqrt(3)
    keys = np.floor(P / cell).astype(np.int64)
    R = int(np.ceil(r / cell))
    offs = [(i, j, k) for i in range(-R, R + 1) for j in range(-R, R + 1) for k in range(-R, R + 1)]
    grid, keep = {}, []
    for idx in rng.permutation(len(P)):
        kx, ky, kz = keys[idx]
        p = P[idx]
        ok = True
        for (i, j, k) in offs:
            for q in grid.get((kx + i, ky + j, kz + k), ()):
                d = P[q] - p
                if d @ d < r * r and (nrm is None or abs(d @ nrm) < tau):
                    ok = False
                    break
            if not ok:
                break
        if ok:
            grid.setdefault((kx, ky, kz), []).append(idx)
            keep.append(idx)
    return P[keep]


def voxel(rng, P, c, mode):
    k = np.floor(P / c).astype(np.int64)
    _, inv, cnt = np.unique(k, axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    if mode == "any":
        pick = np.full(len(cnt), -1)
        idx = rng.permutation(len(P))
        pick[inv[idx]] = idx
        return P[pick]
    s = np.zeros((len(cnt), 3))
    np.add.at(s, inv, P)
    return s / cnt[:, None]


def coverage(rng, K, u, v, ns=40_000):
    S = rng.uniform(-L / 2 + 10, L / 2 - 10, (ns, 2))
    S = S[:, :1] * u + S[:, 1:] * v
    d, _ = cKDTree(K).query(S)
    return float(np.mean(d <= TOL))


METHODS = {
    "raw (no thinning)": lambda rng, P, n: P,
    "poisson r=2.5": lambda rng, P, n: poisson(rng, P, 2.5),
    "layer-gated r=2.5 tau=1.0": lambda rng, P, n: poisson(rng, P, 2.5, n, 1.0),
    "voxel 3 mm, any point": lambda rng, P, n: voxel(rng, P, 3.0, "any"),
    "voxel 3 mm, centroid": lambda rng, P, n: voxel(rng, P, 3.0, "mean"),
    "voxel 5 mm, centroid": lambda rng, P, n: voxel(rng, P, 5.0, "mean"),
}

CASES = [  # (label, spacing, n_cap, point_sigma, patch_sigma)
    ("A two views, pose in budget", 1.5, 2, 0.5, 1.0),
    ("B two views, pose in budget", 3.0, 2, 0.5, 1.0),
    ("C two views, pose over budget", 1.5, 2, 0.5, 2.0),
    ("D two views, pose well over", 1.5, 2, 0.5, 2.5),
    ("E single view (underside-like)", 2.0, 1, 0.5, 1.0),
    ("F single view (underside-like)", 3.0, 1, 0.5, 1.0),
]
TRIALS = 6


def main():
    print(f"trials per case: {TRIALS}; patch {L:.0f} mm; tol {TOL} mm")
    print("case | capture spacing mm | views | point sigma | patch sigma | method | kept k/m2 | coverage 3 mm %")
    for ci, (label, sp, ncap, ps, pp) in enumerate(CASES):
        rng = np.random.default_rng(20261218 + ci)
        acc = {m: [0.0, 0.0] for m in METHODS}
        for _ in range(TRIALS):
            u, v, n = frame(rng)
            P = captures(rng, sp, ncap, ps, pp, u, v, n)
            area_m2 = L * L / 1e6
            sample_seed = int(rng.integers(1 << 31))
            for m, fn in METHODS.items():
                K = fn(rng, P, n)
                acc[m][0] += coverage(np.random.default_rng(sample_seed), K, u, v) / TRIALS
                acc[m][1] += len(K) / area_m2 / 1e3 / TRIALS
        for m, (c, dens) in acc.items():
            print(f"{label} | {sp} | {ncap} | {ps} | {pp} | {m} | {dens:.0f} | {100 * c:.1f}", flush=True)


if __name__ == "__main__":
    main()
