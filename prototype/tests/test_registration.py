"""Registration tests on small synthetic scenes. Truth poses exist ONLY here, to score the result."""
import ast
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from prototype.estimation import inject_pose_noise, registration as reg  # noqa: E402

REPORT = ROOT / "prototype" / "experiments" / "results" / "registration_report.json"
SIGMA_T, SIGMA_R = 0.003, 0.0035          # 3 mm, 0.2 deg per axis


def _scene(rng):
    """floor z=0 (6x6 m), a box, a sphere and a wall: enough 3D structure to lock all six axes."""
    f = np.c_[rng.uniform(-3, 3, (40000, 2)), np.zeros(40000)]
    s = rng.normal(size=(15000, 3))
    s = 0.6 * s / np.linalg.norm(s, axis=1, keepdims=True) + [1.5, 0.5, 0.6]
    face = rng.integers(0, 3, 15000)
    b = rng.uniform(0, 1, (15000, 3)) * [1, 1, 1.2]
    b[np.arange(15000), face] = rng.integers(0, 2, 15000) * [1, 1, 1.2][0]
    b += [-2.0, -1.0, 0.0]
    w = np.c_[rng.uniform(-3, 3, 15000), np.full(15000, 3.0), rng.uniform(0, 2.5, 15000)]
    return np.vstack([f, s, b, w])


def _blocks(rng, scene, n=12, floor_known=True):
    """Each block sees points within 1.6 m of a centre, from a random sensor pose; sensor noise 0.5 mm."""
    centres = scene[rng.choice(len(scene), n, replace=False)]
    truth, blocks = [], []
    for c in centres:
        pose = np.eye(4)
        pose[:3, :3] = inject_pose_noise(np.eye(4), 0, 0.8, rng)[:3, :3]
        pose[:3, 3] = c + [0, 0, 1.5] + rng.normal(0, 0.3, 3)
        m = np.linalg.norm(scene - c, axis=1) < 1.6
        pw = scene[m] + rng.normal(0, 0.0005, (m.sum(), 3))
        sensor = (pw - pose[:3, 3]) @ pose[:3, :3]           # R^T (p - t)
        truth.append(pose)
        blocks.append({"points_sensor": sensor, "pose": inject_pose_noise(pose, SIGMA_T, SIGMA_R, rng),
                       "sigma_t": SIGMA_T, "sigma_r": SIGMA_R})
    return truth, blocks


def _point_rms(blocks, poses, truth):
    d = []
    for b, p, t in zip(blocks, poses, truth):
        pts = b["points_sensor"][::20]
        d.append(np.linalg.norm(pts @ p[:3, :3].T + p[:3, 3] - (pts @ t[:3, :3].T + t[:3, 3]), axis=1))
    return float(np.sqrt((np.concatenate(d) ** 2).mean()))


def _run(seed, floor):
    rng = np.random.default_rng(seed)
    truth, blocks = _blocks(rng, _scene(rng))
    prior = [b["pose"] for b in blocks]
    poses, rep = reg.register_blocks(blocks, floor={"a": 0, "b": 0, "c": 0} if floor else None)
    seq = rep["sequential_poses"]
    return {
        "seed": seed, "floor_plane_used": floor, "n_blocks": rep["n_blocks"],
        "blocks_refined_sequential": rep["n_refined_sequential"],
        "blocks_kept_prior_sequential": rep["n_kept_prior_sequential"],
        "graph_pairs": rep["graph_pairs"], "graph_reverted_blocks": rep["graph_reverted_blocks"],
        "pose_rms_before_t_mm_r_deg": [round(reg.pose_error(prior, truth)[0] * 1e3, 3),
                                       round(np.degrees(reg.pose_error(prior, truth)[1]), 4)],
        "pose_rms_after_icp_t_mm_r_deg": [round(reg.pose_error(seq, truth)[0] * 1e3, 3),
                                          round(np.degrees(reg.pose_error(seq, truth)[1]), 4)],
        "pose_rms_after_graph_t_mm_r_deg": [round(reg.pose_error(poses, truth)[0] * 1e3, 3),
                                            round(np.degrees(reg.pose_error(poses, truth)[1]), 4)],
        "point_rms_before_mm": round(_point_rms(blocks, prior, truth) * 1e3, 3),
        "point_rms_after_icp_mm": round(_point_rms(blocks, seq, truth) * 1e3, 3),
        "point_rms_after_graph_mm": round(_point_rms(blocks, poses, truth) * 1e3, 3),
        "per_block": rep["blocks"],
    }, blocks, truth, poses


def test_registration_reduces_pose_error_and_writes_report():
    runs = [_run(s, floor)[0] for s, floor in [(1, True), (2, True), (3, False)]]
    for r in runs:
        assert r["point_rms_after_graph_mm"] < r["point_rms_before_mm"], r
        assert r["blocks_refined_sequential"] >= 1
        assert r["blocks_refined_sequential"] + r["blocks_kept_prior_sequential"] == r["n_blocks"]
    mean = lambda k: float(np.mean([r[k] for r in runs]))  # noqa: E731
    out = {
        "what": "pose-regularised point-to-plane ICP (sequential, vs merged cloud + floor plane) then a joint pose "
                "graph over overlapping pairs; numpy/scipy (Open3D not installed in .venv)",
        "scene": "synthetic: floor + box + sphere + wall, 12 blocks per run, 0.5 mm sensor noise, prior pose noise "
                 f"sigma_t={SIGMA_T * 1e3} mm, sigma_r={np.degrees(SIGMA_R):.3f} deg per axis",
        "truth_use": "truth poses exist only in the test, to score; registration never receives them",
        "gate": "refinement rejected past 3 sigma on any axis, or overlap < 0.15, or < 50 correspondences",
        "mean_point_rms_before_mm": round(mean("point_rms_before_mm"), 3),
        "mean_point_rms_after_icp_mm": round(mean("point_rms_after_icp_mm"), 3),
        "mean_point_rms_after_graph_mm": round(mean("point_rms_after_graph_mm"), 3),
        "runs": runs,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    assert out["mean_point_rms_after_graph_mm"] < out["mean_point_rms_before_mm"]


def test_gate_keeps_prior_when_no_overlap():
    rng = np.random.default_rng(5)
    pts = rng.uniform(0, 1, (500, 3))
    far = pts + [50, 0, 0]
    mk = lambda p: {"points_sensor": p, "pose": np.eye(4), "sigma_t": SIGMA_T, "sigma_r": SIGMA_R}  # noqa: E731
    poses, rep = reg.register_blocks([mk(pts), mk(far)])
    assert rep["blocks"][1]["reason"] == "low_overlap"
    assert np.allclose(poses[1], np.eye(4))


def test_gate_rejects_move_past_3_sigma():
    rng = np.random.default_rng(6)
    scene = _scene(rng)
    truth, blocks = _blocks(rng, scene, n=6)
    for b, t in zip(blocks, truth):          # prior 20 sigma off: ICP wants to move, the gate must refuse
        b["pose"] = t.copy()
        b["pose"][:3, 3] += [10 * SIGMA_T, 0, 0]
    poses, rep = reg.register_blocks(blocks)
    for b, p in zip(blocks, poses):
        assert np.abs(p[:3, 3] - b["pose"][:3, 3]).max() <= 3 * SIGMA_T + 1e-12


def test_registration_module_never_touches_truth():
    src = (ROOT / "prototype" / "estimation" / "registration.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m.split(".")[-1] in ("simcore", "sensors", "trimesh", "integration") or "simcore" in m for m in mods)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
            {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not {"actual_pose", "pose_true", "truth"} & names
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not any(s.lower().endswith(".stl") for s in strings)


# ---- failure handling (hardening) ----
def _mk(p, pose=None, st=SIGMA_T, sr=SIGMA_R):
    return {"points_sensor": p, "pose": np.eye(4) if pose is None else pose, "sigma_t": st, "sigma_r": sr}


def _patch(rng, n=800):
    return rng.uniform(0, 1, (n, 3))


def test_nonfinite_points_are_dropped_not_raised():
    rng = np.random.default_rng(7)
    p = _patch(rng)
    bad = p.copy()
    bad[:5] = np.nan
    poses, rep = reg.register_blocks([_mk(p), _mk(bad)])
    assert all(np.isfinite(q).all() for q in poses)
    assert rep["n_failed"] == 0


def test_all_nonfinite_or_too_few_points_keep_prior_and_count_failed():
    rng = np.random.default_rng(8)
    prior = np.eye(4)
    prior[:3, 3] = [0.1, 0, 0]
    allnan = np.full((100, 3), np.nan)
    poses, rep = reg.register_blocks([_mk(_patch(rng)), _mk(allnan, prior), _mk(_patch(rng)[:2], prior)])
    assert rep["n_failed"] == 2
    for i in (1, 2):
        assert np.array_equal(poses[i], prior)
        assert rep["blocks"][i]["pose_source"] == "prior" and rep["blocks"][i]["reason"].startswith("failed:")


def test_nonfinite_pose_and_bad_sigma_never_raise():
    rng = np.random.default_rng(9)
    badpose = np.eye(4)
    badpose[0, 3] = np.inf
    poses, rep = reg.register_blocks([_mk(_patch(rng)), _mk(_patch(rng), badpose), _mk(_patch(rng), st=0.0),
                                      _mk(_patch(rng), sr=float("nan")), {"pose": np.eye(4)}])
    assert len(poses) == 5 and rep["n_failed"] == 4
    assert all(rep["blocks"][i]["pose_source"] == "prior" for i in range(1, 5))


def test_numerical_exception_keeps_prior_and_counts_failed(monkeypatch):
    rng = np.random.default_rng(10)
    pts = _patch(rng)

    def boom(*a, **k):
        raise np.linalg.LinAlgError("singular")
    monkeypatch.setattr(reg, "_icp_block", boom)
    poses, rep = reg.register_blocks([_mk(pts), _mk(pts)])
    assert rep["n_failed"] == 2 and all(np.array_equal(p, np.eye(4)) for p in poses)
    assert rep["blocks"][0]["reason"] == "failed:LinAlgError"


def test_graph_exception_falls_back_to_sequential(monkeypatch):
    rng = np.random.default_rng(11)
    pts = _patch(rng)

    def boom(*a, **k):
        raise np.linalg.LinAlgError("singular")
    monkeypatch.setattr(reg, "_graph", boom)
    poses, rep = reg.register_blocks([_mk(pts), _mk(pts)])
    assert rep["graph_failed"] is True and len(poses) == 2
    assert all(np.isfinite(p).all() for p in poses)


def test_low_overlap_without_pairs_gets_no_graph_correction_unless_enabled():
    rng = np.random.default_rng(12)
    # flat floor-like patches at z ~ 0.009: the floor plane z=0 would pull them down by ~9 mm (past nothing: gate is
    # widened so only the pair rule decides)
    flat = np.c_[rng.uniform(0, 1, (800, 2)), np.full(800, 0.009)]
    far = flat + [50, 0, 0]
    wide = reg.RegistrationConfig()
    floor = {"a": 0.0, "b": 0.0, "c": 0.0}
    blocks = [_mk(flat, st=0.05, sr=0.05), _mk(far, st=0.05, sr=0.05)]
    poses, rep = reg.register_blocks(blocks, floor=floor, cfg=wide)
    assert rep["blocks"][1]["reason"] == "low_overlap" and rep["blocks"][1]["graph_pairs"] == 0
    assert np.array_equal(poses[1], np.eye(4)) and rep["blocks"][1]["pose_source"] == "prior"
    cfg = reg.RegistrationConfig(graph_floor_only=True)
    poses2, rep2 = reg.register_blocks(blocks, floor=floor, cfg=cfg)
    assert rep2["blocks"][1]["pose_source"] == "graph_floor_only"
    assert poses2[1][2, 3] < -0.005


def test_pose_source_reports_final_origin():
    rng = np.random.default_rng(13)
    truth, blocks = _blocks(rng, _scene(rng), n=6)
    poses, rep = reg.register_blocks(blocks, floor={"a": 0, "b": 0, "c": 0})
    srcs = {s["pose_source"] for s in rep["blocks"]}
    assert srcs <= {"prior", "sequential", "graph", "graph_floor_only"}
    assert rep["n_final_refined"] + rep["n_final_prior"] == rep["n_blocks"]
    for s, p, b in zip(rep["blocks"], poses, blocks):
        assert (s["pose_source"] == "prior") == bool(np.array_equal(p, b["pose"]))