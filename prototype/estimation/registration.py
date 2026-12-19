"""Scan registration from ESTIMATED data only: pose-regularised point-to-plane ICP + a pose-graph pass.

Inputs are blocks (sensor-frame points, a prior pose, the prior's sigma) and optionally the known floor plane.
Nothing here reads simulator truth, a capture's true pose or any object mesh; the floor plane is passed in by the
caller (from the hangar survey or a sensed fit).

Stage 1 (`register_blocks`, sequential): each block starts at its prior pose and is refined by point-to-plane ICP
against the merged cloud of earlier blocks (plus the floor plane). The Gauss-Newton system carries a Gaussian prior
on the pose, 1/sigma^2 per axis, so directions the geometry cannot see (a flat patch slides) stay at the prior.
A refinement is rejected (prior pose kept) if it moves any axis past `gate_sigma` x sigma or the overlap is too low.

Stage 2 (pose graph): over all overlapping block pairs, point-to-plane pair residuals plus one prior edge per block
(the ORIGINAL estimate, sigma) are solved jointly by Gauss-Newton. Blocks that end past the gate are reverted.

Open3D is not installed in .venv, so this uses numpy/scipy only (same maths as Open3D's point-to-plane ICP and
pose-graph optimisation).
shortcut: correspondences use nearest neighbour with a distance and normal-angle gate (no robust kernel), and the
pose graph relinearises 3 times; swap in Open3D / a robust loss if real scans have heavy outliers.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

__all__ = ["RegistrationConfig", "register_blocks", "pose_error"]


class RegistrationConfig:
    def __init__(self, max_corr_m=0.03, sigma_pt_m=0.002, icp_iters=15, max_points=1500, normal_k=12,
                 normal_cos=0.8, min_overlap=0.15, min_corr=50, gate_sigma=3.0, floor_band_m=0.02,
                 graph_iters=3, graph_pair_min=50, target_voxel_m=0.01):
        self.__dict__.update(locals())
        del self.__dict__["self"]


def _thin(pts, voxel, max_points):
    """First point per voxel, then a deterministic stride down to max_points."""
    if voxel:
        _, idx = np.unique(np.floor(pts / voxel).astype(np.int64), axis=0, return_index=True)
        pts = pts[np.sort(idx)]
    if len(pts) > max_points:
        pts = pts[np.linspace(0, len(pts) - 1, max_points).astype(int)]
    return pts


def _normals(pts, k):
    """PCA normal of the k nearest neighbours (sign arbitrary)."""
    k = min(k, len(pts))
    _, idx = cKDTree(pts).query(pts, k)
    nb = pts[idx]
    c = nb - nb.mean(axis=1, keepdims=True)
    _, v = np.linalg.eigh(np.einsum("nki,nkj->nij", c, c))
    return v[:, :, 0]


def _world(pts, pose):
    return pts @ pose[:3, :3].T + pose[:3, 3]


def _apply(pose, w, v):
    """Left-rotate about the pose's own origin, then translate: R' = Exp(w) R, t' = t + v."""
    out = np.array(pose, dtype=float)
    out[:3, :3] = Rotation.from_rotvec(w).as_matrix() @ out[:3, :3]
    out[:3, 3] += v
    return out


def _delta(pose, prior):
    """(rotvec, translation) of pose relative to prior."""
    dr = Rotation.from_matrix(pose[:3, :3] @ prior[:3, :3].T).as_rotvec()
    return dr, pose[:3, 3] - prior[:3, 3]


def _prior_info(sig_t, sig_r):
    return np.diag([1 / sig_r**2] * 3 + [1 / sig_t**2] * 3)


def _rows(a, n):
    """Jacobian rows [ (a x n), n ] for residual n.(p) with p = o + a, a rotated by w about o."""
    n = np.broadcast_to(n, a.shape)
    return np.hstack([np.cross(a, n), n])


def _floor_plane(floor):
    """plane z = a x + b y + c  ->  unit normal n and offset d with n.x = d."""
    nrm = np.array([-floor["a"], -floor["b"], 1.0])
    s = np.linalg.norm(nrm)
    return nrm / s, floor["c"] / s


def _floor_rows(pw, pose, floor, cfg):
    """Rows (J, r) for points within the floor band: residual n.p - d."""
    n, d = _floor_plane(floor)
    r = pw @ n - d
    m = np.abs(r) < cfg.floor_band_m
    return _rows(pw[m] - pose[:3, 3], n), r[m]


def _icp_block(blk, prior, target, floor, cfg):
    """Pose-regularised point-to-plane ICP of one block. target = (tree, pts, nrm) or None."""
    pts, nrm = blk["_pts"], blk["_nrm"]
    P = _prior_info(blk["sigma_t"], blk["sigma_r"])
    pose = prior.copy()
    info = {"n_corr": 0, "overlap": 0.0, "iters": 0}
    w_pt = 1.0 / cfg.sigma_pt_m**2
    for it in range(cfg.icp_iters):
        pw = _world(pts, pose)
        Js, rs = [], []
        if target is not None:
            tree, tp, tn = target
            d, j = tree.query(pw)
            nw = nrm @ pose[:3, :3].T
            ok = (d < cfg.max_corr_m) & (np.abs(np.einsum("ij,ij->i", nw, tn[j])) > cfg.normal_cos)
            info["overlap"] = float(ok.mean())
            if ok.any():
                n = tn[j[ok]]
                Js.append(_rows(pw[ok] - pose[:3, 3], n))
                rs.append(np.einsum("ij,ij->i", n, pw[ok] - tp[j[ok]]))
            info["n_corr"] = int(ok.sum())
        if floor is not None:
            Jf, rf = _floor_rows(pw, pose, floor, cfg)
            if len(rf):
                Js.append(Jf)
                rs.append(rf)
        if not Js:
            break
        J, r = np.vstack(Js), np.concatenate(rs)
        dr, dt = _delta(pose, prior)
        acc = np.concatenate([dr, dt])
        x = np.linalg.solve(w_pt * J.T @ J + P + 1e-9 * np.eye(6), -(w_pt * J.T @ r + P @ acc))
        pose = _apply(pose, x[:3], x[3:])
        info["iters"] = it + 1
        if np.linalg.norm(x[3:]) < 1e-6 and np.linalg.norm(x[:3]) < 1e-7:
            break
    return pose, info


def _outside_gate(pose, prior, blk, cfg):
    dr, dt = _delta(pose, prior)
    return bool((np.abs(dt) > cfg.gate_sigma * blk["sigma_t"]).any()
                or (np.abs(dr) > cfg.gate_sigma * blk["sigma_r"]).any())


def _prep(blocks, cfg):
    out = []
    for b in blocks:
        pts = _thin(np.asarray(b["points_sensor"], float).reshape(-1, 3), cfg.target_voxel_m, cfg.max_points)
        out.append({"_pts": pts, "_nrm": _normals(pts, cfg.normal_k) if len(pts) >= 3 else np.zeros_like(pts),
                    "sigma_t": float(b["sigma_t"]), "sigma_r": float(b["sigma_r"])})
    return out


def _graph(blks, poses, priors, floor, cfg):
    """Joint Gauss-Newton over all block poses: pair point-to-plane residuals + one prior edge per block."""
    B = len(blks)
    n_pairs = 0
    for _ in range(cfg.graph_iters):
        world = [_world(b["_pts"], p) for b, p in zip(blks, poses)]
        wn = [b["_nrm"] @ p[:3, :3].T for b, p in zip(blks, poses)]
        lo = [w.min(0) for w in world]
        hi = [w.max(0) for w in world]
        trees = [cKDTree(w) for w in world]
        H = np.zeros((6 * B, 6 * B))
        g = np.zeros(6 * B)
        w_pt = 1.0 / cfg.sigma_pt_m**2
        n_pairs = 0
        for i in range(B):
            for j in range(i + 1, B):
                if (np.minimum(hi[i], hi[j]) - np.maximum(lo[i], lo[j]) < -cfg.max_corr_m).any():
                    continue
                d, k = trees[j].query(world[i])
                ok = (d < cfg.max_corr_m) & (np.abs(np.einsum("ij,ij->i", wn[i], wn[j][k])) > cfg.normal_cos)
                if ok.sum() < cfg.graph_pair_min:
                    continue
                n = wn[j][k[ok]]
                p, q = world[i][ok], world[j][k[ok]]
                r = np.einsum("ij,ij->i", n, p - q)
                Ji, Jj = _rows(p - poses[i][:3, 3], n), -_rows(q - poses[j][:3, 3], n)
                si, sj = slice(6 * i, 6 * i + 6), slice(6 * j, 6 * j + 6)
                H[si, si] += w_pt * Ji.T @ Ji
                H[sj, sj] += w_pt * Jj.T @ Jj
                H[si, sj] += w_pt * Ji.T @ Jj
                H[sj, si] += w_pt * Jj.T @ Ji
                g[si] += w_pt * Ji.T @ r
                g[sj] += w_pt * Jj.T @ r
                n_pairs += 1
        for i in range(B):
            si = slice(6 * i, 6 * i + 6)
            P = _prior_info(blks[i]["sigma_t"], blks[i]["sigma_r"])
            dr, dt = _delta(poses[i], priors[i])
            H[si, si] += P
            g[si] += P @ np.concatenate([dr, dt])
            if floor is not None:
                Jf, rf = _floor_rows(world[i], poses[i], floor, cfg)
                if len(rf):
                    H[si, si] += w_pt * Jf.T @ Jf
                    g[si] += w_pt * Jf.T @ rf
        x = np.linalg.solve(H + 1e-9 * np.eye(6 * B), -g)
        poses = [_apply(p, x[6 * i:6 * i + 3], x[6 * i + 3:6 * i + 6]) for i, p in enumerate(poses)]
    return poses, n_pairs


def register_blocks(blocks, floor=None, cfg=None):
    """Refine block poses. blocks: dicts with points_sensor (Nx3), pose (4x4 prior), sigma_t (m), sigma_r (rad).

    floor: optional {"a","b","c"} plane z = a x + b y + c. Returns (poses list of 4x4, report dict). The report holds
    per-stage status only (no truth): blocks refined vs kept, pairs used in the graph, correction sizes.
    """
    cfg = cfg or RegistrationConfig()
    priors = [np.array(b["pose"], dtype=float) for b in blocks]
    blks = _prep(blocks, cfg)
    poses, status = [], []
    tp, tnrm = [], []
    for i, (b, prior) in enumerate(zip(blks, priors)):
        target = None
        if tp:
            allp, alln = np.vstack(tp), np.vstack(tnrm)
            target = (cKDTree(allp), allp, alln)
        cand, info = _icp_block(b, prior, target, floor, cfg)
        reason = None
        if target is not None and (info["overlap"] < cfg.min_overlap or info["n_corr"] < cfg.min_corr):
            reason = "low_overlap"
        elif _outside_gate(cand, prior, b, cfg):
            reason = "past_gate"
        if reason:
            cand = prior
        poses.append(cand)
        status.append({"block": i, "refined": reason is None and (target is not None or floor is not None),
                       "reason": reason or ("anchor_only" if target is None and floor is None else "ok"),
                       "overlap": round(info["overlap"], 3), "n_corr": info["n_corr"], "iters": info["iters"]})
        tp.append(_world(b["_pts"], cand))
        tnrm.append(b["_nrm"] @ cand[:3, :3].T)
    seq = [p.copy() for p in poses]
    poses, n_pairs = _graph(blks, poses, priors, floor, cfg) if len(blks) > 1 else (poses, 0)
    reverted = []
    for i, (b, prior) in enumerate(zip(blks, priors)):
        if _outside_gate(poses[i], prior, b, cfg):
            poses[i] = seq[i] if not _outside_gate(seq[i], prior, b, cfg) else prior
            reverted.append(i)
    report = {"blocks": status,
              "n_blocks": len(blks),
              "n_refined_sequential": int(sum(s["refined"] for s in status)),
              "n_kept_prior_sequential": int(sum(not s["refined"] for s in status)),
              "graph_pairs": n_pairs, "graph_reverted_blocks": reverted,
              "sequential_poses": seq}
    return poses, report


def pose_error(poses, ref):
    """RMS translation (m) and rotation (rad) error of poses against ref poses. Evaluation helper: the caller supplies
    the reference, so tests can score against truth without this module ever seeing it."""
    dt = np.array([np.linalg.norm(p[:3, 3] - r[:3, 3]) for p, r in zip(poses, ref)])
    dr = np.array([np.linalg.norm(_delta(p, r)[0]) for p, r in zip(poses, ref)])
    return float(np.sqrt((dt**2).mean())), float(np.sqrt((dr**2).mean()))
