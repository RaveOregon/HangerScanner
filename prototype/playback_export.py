"""Rule 16 playback export (simulator / truth side). Writes playback.json next to cloud.ply after a run.

playback.json holds, per sensor track: timestamped poses sampled at `hz` (default 2 Hz) along the same timed trajectory the
collision audit walks (collision_log.build_trajectories), the capture times, the planned path (routed waypoints), and the
fiducial / anchor positions the run exposes. Anything the run does not define is listed in "gaps", never invented.

Call: write_playback(out_dir, path, polylines=None, cfg=None, speed_mps=None, hz=2.0)
  path      = the integration path (items with .t, .pose 4x4 camera->world +z boresight, .sensor_id)
  polylines = path.polylines (per sensor id: routed waypoints), or None
  cfg       = integration.load_config(...) dict (optional: dwell, speed, tls/target counts)
Without a trajectory (path None) use write_playback_stub(out_dir): it records the run's fleet and the gaps only.
Hook: see prototype/experiments/results/playback_hook.patch (run_small.py, not applied here).

shortcuts (limits, upgrade when the sim stores richer data):
  * the 2 Hz poses come from collision_log.build_trajectories: orientation is held at the leg start pose, ground yaw follows travel.
  * the capture window is [t, t + dwell_s]: dwell comes from cfg (crane settle_s.rigid.base / ground settle_s.base) or the args.
  * sensor -> product mapping is a fixed table (PRODUCT_MAP); the sim sensors zivid_like / motioncam_like are generic specs.
  * the sim has no coordinates for passive targets, SMRs, trackers or safety lidar: they are listed as gaps.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from prototype import collision_log as CL

FILE_NAME = "playback.json"
SCHEMA = "playback/1"

# Stand-ins only. None = no product model in the pack (the viewer must say so, not draw a silent box).
PRODUCT_MAP = {
    "ground_base": {"product": "MiR250", "note": "stand-in for the ground bot; real bot not chosen (footprint 0.8 x 0.6 m in config)"},
    "zivid_like": {"product": "ZIVID_2_PLUS_L110", "note": "sensor_modes.zivid_like.base_model = Zivid 2+ LR110; the pack has the L110 URDF"},
    "motioncam_like": {"product": None, "note": "Photoneo MotionCam-3D: no URDF/mesh in the model pack"},
    "search_lidar": {"product": None, "note": "no model"},
    "crane_head": {"product": None, "note": "no model for the crane head or bridge (docs/design/model_assets.md gaps)"},
    "tls": {"product": None, "note": "no TLS model (RTC360 class)"},
    "tracker": {"product": None, "note": "no laser tracker model"},
}


def _r(a, n=4):
    return [round(float(x), n) for x in np.asarray(a, float).ravel()]


def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def _run_events(out_dir):
    log = _read_json(Path(out_dir) / "run_log.json")
    return log if isinstance(log, list) else []


def _first(events, name):
    return next((e for e in events if isinstance(e, dict) and e.get("event") == name), None)


def _fiducials(events, cfg):
    fid, gaps = [], []
    sc = _first(events, "search_coarse")
    for i, s in enumerate((sc or {}).get("stations") or []):
        fid.append({"id": f"tls{i}", "kind": "tls_station", "xyz": _r(s), "source": "run_log search_coarse stations",
                    "product": None})
    if not fid:
        gaps.append("no TLS station positions in run_log (no search_coarse event)")
    gaps.append("passive targets / SMR positions: not defined in config or run_log (P1/P2 only draw pose-error sigma)")
    tr = (_first(events, "fleet") or {}).get("placeholders", {}).get("tracker", {})
    if tr.get("count"):
        gaps.append(f"laser tracker count {tr['count']}: station placement is unmodeled, no coordinates")
    else:
        gaps.append("laser tracker: not used in this run")
    return fid, gaps


def _sensor_spec(events):
    s = _first(events, "sensor")
    spec = (s or {}).get("spec") or {}
    return {"name": spec.get("name"), "fov_deg": spec.get("fov_deg"), "range_m": spec.get("range_m")}


def _dwells(cfg, dwell_crane_s, dwell_ground_s):
    if cfg:
        try:
            dwell_crane_s = dwell_crane_s if dwell_crane_s is not None else float(cfg["crane"]["settle_s"]["rigid"]["base"])
            dwell_ground_s = dwell_ground_s if dwell_ground_s is not None else float(cfg["ground"]["settle_s"]["base"])
        except (KeyError, TypeError):
            pass
    return (5.0 if dwell_crane_s is None else dwell_crane_s), (0.6 if dwell_ground_s is None else dwell_ground_s)


def build_playback(out_dir, path, polylines=None, cfg=None, speed_mps=None, hz=2.0, dwell_crane_s=None,
                   dwell_ground_s=None, synthetic=False) -> dict:
    events = _run_events(out_dir)
    if speed_mps is None and cfg:
        try:
            speed_mps = cfg["crane"]["speed_mps"]["base"]
        except (KeyError, TypeError):
            pass
    dc, dg = _dwells(cfg, dwell_crane_s, dwell_ground_s)
    path = sorted(path, key=lambda q: q.t)
    sids = sorted({q.sensor_id for q in path})
    spec = _sensor_spec(events)
    fid, gaps = _fiducials(events, cfg)
    polys = {k: np.asarray(v, float) for k, v in (polylines or {}).items()}
    tracks, t_end = {}, 0.0
    for sid in sids:
        qs = [q for q in path if q.sensor_id == sid]
        tr = CL.build_trajectories(qs, polylines, speed_mps)[CL.unit_of(sid)]
        kind = tr.kind
        dwell = dc if kind == "crane" else dg
        t_last = float(tr.t[-1]) + dwell
        t_end = max(t_end, t_last)
        ts = list(np.arange(0.0, t_last, 1.0 / hz)) + [t_last]
        poses = []
        for t in ts:
            p, R, yaw = tr.at(t)
            poses.append({"t": round(float(t), 3), "p": _r(p), "R": _r(R, 5), "yaw": round(float(yaw), 4)})
        poly = polys.get(sid)
        if poly is None:
            poly = next((v for k, v in polys.items() if CL.unit_of(k) == CL.unit_of(sid)), None)
        planned = {"waypoints": [_r(w) for w in poly], "source": "routed polyline"} if poly is not None else \
                  {"waypoints": [_r(q.pose[:3, 3]) for q in qs], "source": "straight chords between capture poses (no routed polyline in this run)"}
        sm = "zivid_like" if spec["name"] in (None, "zivid_like") else spec["name"]
        mapped = PRODUCT_MAP.get(sm, {"product": None, "note": "unmapped sensor " + str(sm)})
        tracks[sid] = {"unit": CL.unit_of(sid), "kind": kind, "poses": poses, "planned_path": planned,
                       "captures": [{"t": round(float(q.t), 3), "dwell_s": dwell, "pose": _r(q.pose)} for q in qs
                                    if getattr(q, "capturing", True)],   # staging/parking points are transit only
                       "parked": not any(getattr(q, "capturing", True) for q in qs),
                       "sensor_product": mapped["product"], "sensor_product_note": mapped["note"],
                       "base_product": PRODUCT_MAP["ground_base"]["product"] if kind == "ground" else PRODUCT_MAP["crane_head"]["product"],
                       "base_product_note": PRODUCT_MAP["ground_base"]["note"] if kind == "ground" else PRODUCT_MAP["crane_head"]["note"]}
    gaps += ["safety lidar: unmodeled (no rays, no pose)", "crane bridge/hoist/cable: no model, not drawn",
             "wheel joints are derived from travel distance, not simulated"]
    return {"schema": SCHEMA, "synthetic": bool(synthetic), "hz": hz, "t_end_s": round(t_end, 3),
            "frame": {"up": "z", "units": "m", "pose": "camera->world, +z boresight; R row-major 3x3"},
            "sensor": spec, "tracks": tracks, "fiducials": fid, "product_map": PRODUCT_MAP, "gaps": gaps,
            "object": (_first(events, "start") or {}).get("args", {}).get("object")}


def write_playback(out_dir, path, polylines=None, cfg=None, speed_mps=None, hz=2.0, **kw) -> Path:
    d = build_playback(out_dir, path, polylines, cfg, speed_mps, hz, **kw)
    f = Path(out_dir) / FILE_NAME
    f.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    return f


def write_playback_stub(out_dir, note="no trajectory stored for this run") -> Path:
    """Run without a stored trajectory: fleet, fiducials and gaps only. Poses cannot be rebuilt from run_log/collision_log."""
    ev = _run_events(out_dir)
    fid, gaps = _fiducials(ev, None)
    fleet = (_first(ev, "fleet") or {}).get("carriers") or []
    d = {"schema": SCHEMA, "synthetic": False, "hz": None, "t_end_s": 0.0, "sensor": _sensor_spec(ev), "tracks": {},
         "fleet": fleet, "fiducials": fid, "product_map": PRODUCT_MAP, "gaps": [note] + gaps}
    f = Path(out_dir) / FILE_NAME
    f.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    return f


def demo_path():
    """Synthetic path for viewer testing (NOT a mission): 1 crane + 2 ground bots on a plus-shaped route around a 3 m pole."""
    from types import SimpleNamespace

    def pose(xyz, look):
        z = np.asarray(look, float) - np.asarray(xyz, float)
        z /= np.linalg.norm(z)
        x = np.cross([0, 0, 1.0], z)
        x = x / np.linalg.norm(x) if np.linalg.norm(x) > 1e-6 else np.array([1.0, 0, 0])
        T = np.eye(4)
        T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, np.cross(z, x), z, xyz
        return T

    tgt = (0.0, 0.0, 1.5)
    out, polylines = [], {}
    for sid, kind, pts, t0, dt in (
        ("crane0", "crane", [(-1.5, 0, 4.0), (0, -1.5, 4.0), (1.5, 0, 3.0), (0, 1.5, 3.0)], 5.0, 14.0),
        ("ground0", "ground", [(-1.5, -1.5, 0.4), (1.5, -1.5, 0.4), (1.5, 1.5, 0.4)], 3.0, 9.0),
        ("ground1", "ground", [(1.5, 1.5, 0.4), (-1.5, 1.5, 0.4), (-1.5, -0.5, 0.4)], 3.0, 9.0),
    ):
        for i, p in enumerate(pts):
            out.append(SimpleNamespace(t=t0 + i * dt, pose=pose(p, (tgt[0], tgt[1], tgt[2] if kind == "crane" else 0.6)), sensor_id=sid))
        polylines[sid] = [np.array(p, float) for p in pts]
    return out, polylines


def main(argv=None):
    ap = argparse.ArgumentParser(description="write playback.json for a run folder")
    ap.add_argument("run_dir")
    ap.add_argument("--demo", action="store_true", help="synthetic path (viewer test, no mission)")
    ap.add_argument("--hz", type=float, default=2.0)
    a = ap.parse_args(argv)
    if a.demo:
        p, polys = demo_path()
        f = write_playback(a.run_dir, p, polys, speed_mps=0.5, hz=a.hz, synthetic=True)
    else:
        f = write_playback_stub(a.run_dir)
    print(f)


if __name__ == "__main__":
    main()
