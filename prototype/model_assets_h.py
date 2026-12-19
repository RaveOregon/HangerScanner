"""Layout H viewer models: converts/decimates sourced meshes, builds our own parts, merges into a manifest.

    .venv/Scripts/python -m prototype.model_assets_h [prototype/viewer/models_manifest.json]

Writes small binary STLs (metres, link frame) to assets/models/h/ and replaces the products (plus dimension proxies for MotionCam, RTC360, AT960, T-Mac) RANGER_MINI_V2,
HESAI_XT32, CRANE_HEAD_H and FIDUCIAL_APRILTAG_PLATE in the manifest (other products are kept). Sources and licences:
docs/design/model_sourcing_h.md. Needs fast-simplification (uv pip install fast-simplification) for the decimation.
"""
from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[1] / "assets" / "models"
OUT = ROOT / "h"
RANGER = ROOT / "ranger_mini_v2_description"
HESAI = ROOT / "hesai_description"
I4 = np.eye(4)


def _T(x=0.0, y=0.0, z=0.0, rx=0.0, rz=0.0):
    T = trimesh.transformations.rotation_matrix(rx, [1, 0, 0]) if rx else np.eye(4)
    if rz:
        T = trimesh.transformations.rotation_matrix(rz, [0, 0, 1]) @ T
    T[:3, 3] = (x, y, z)
    return T


def _shrink(mesh: trimesh.Trimesh, faces: int) -> trimesh.Trimesh:
    if len(mesh.faces) <= faces:
        return mesh
    import fast_simplification as fs
    v, f = fs.simplify(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.int32),
                       target_reduction=1.0 - faces / len(mesh.faces))
    return trimesh.Trimesh(v, f, process=False)


def _save(mesh: trimesh.Trimesh, name: str) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    mesh.export(path)
    b = mesh.bounds
    return {"origin": {"xyz": [0, 0, 0], "rpy": [0, 0, 0]}, "origin_matrix": I4.tolist(), "type": "mesh",
            "mesh": path.relative_to(ROOT).as_posix(), "scale": [1.0, 1.0, 1.0], "unit_scale_to_m": 1.0,
            "native_units": "m", "triangles": int(len(mesh.faces)), "watertight": bool(mesh.is_watertight),
            "bytes": path.stat().st_size, "bounds_link_m": {"min": b[0].round(4).tolist(), "max": b[1].round(4).tolist(),
                                                           "extent": (b[1] - b[0]).round(4).tolist()}}


def _lic(spdx, holder, repo, note, official=False, commit=None, file=None):
    return {"spdx": spdx, "holder": holder, "file": file, "source_repo": repo, "commit": commit, "maker_official": official,
            "note": note}


def _link(name, T=I4, visual=()):
    return {"name": name, "root_from_link": np.asarray(T).round(9).tolist(), "visual": list(visual), "collision": []}


# ---------------------------------------------------------------- AgileX Ranger Mini V2 (community port, MIT)
def _xyz(e):
    o = e.find("origin")
    assert o is None or all(float(v) == 0 for v in o.get("rpy", "0 0 0").split()), "rpy not zero"
    return np.array([float(v) for v in (o.get("xyz", "0 0 0") if o is not None else "0 0 0").split()])


def ranger_mini() -> dict:
    root = ET.parse(RANGER / "urdf/ranger_mini_v2.xacro").getroot()
    links = {l.get("name"): l for l in root.findall("link")}
    joints = {j.get("name"): j for j in root.findall("joint")}
    parent_of = {j.find("child").get("link"): (j.find("parent").get("link"), _xyz(j)) for j in joints.values()}

    def pos(link):  # translation of link in base_link (all joint rpy are zero here)
        p = np.zeros(3)
        while link in parent_of:
            link, o = parent_of[link]
            p = p + o
        return p

    def visual(link):
        v = links[link].find("visual")
        return pos(link) + _xyz(v)

    def mesh(link, faces):
        v = links[link].find("visual/geometry/mesh")
        f = RANGER / "meshes" / Path(v.get("filename")).name
        m = trimesh.load(f, force="mesh")
        m.apply_scale(0.001)
        m.apply_translation(visual(link))
        return _shrink(m, faces)

    body = trimesh.util.concatenate(
        [_shrink_reduced(0.33)] + [mesh(f"Wheel_Mount_{k}_1", 1200) for k in ("FL", "FR", "RL", "RR")])
    out_links = [_link("base_footprint"), _link("base_link", visual=[_save(body, "ranger_mini_v2_body.stl")])]
    out_joints = [{"name": "base_footprint_joint", "type": "fixed", "parent": "base_footprint", "child": "base_link",
                   "origin": {"xyz": [0, 0, 0], "rpy": [0, 0, 0]}, "axis": None}]
    for k in ("FL", "FR", "RL", "RR"):
        m = mesh(f"Wheel_{k}_1", 1000)
        c = m.bounds.mean(axis=0)  # wheel centre in base_link: the spin joint sits here
        m.apply_translation(-c)
        nm = k.lower()
        T = _T(*c)
        out_links.append(_link(f"{nm}_wheel_link", T, [_save(m, f"ranger_mini_v2_wheel_{nm}.stl")]))
        # URDF axis is tilted 1-4 deg per wheel; the model uses +y so all four spin the same way when driving forward
        out_joints.append({"name": f"{nm}_wheel_joint", "type": "continuous", "parent": "base_link", "child": f"{nm}_wheel_link",
                           "origin": {"xyz": c.round(6).tolist(), "rpy": [0, 0, 0]}, "axis": [0, 1, 0]})
    return {"product": "RANGER_MINI_V2", "label": "AgileX Ranger Mini V2", "frame_convention": "URDF, metres, z up, x forward",
            "license": _lic("MIT", "Toshinori Kitamura (BruceChanJianLe/ranger_mini_v2_description)",
                            "https://github.com/BruceChanJianLe/ranger_mini_v2_description",
                            "community port of AgileX meshes, not published by AgileX; layout H names Ranger Mini, this is the V2 body",
                            file="ranger_mini_v2_description/LICENSE"),
            "links": out_links, "joints": out_joints,
            "caveats": ["community mesh of the Ranger Mini V2, not an AgileX release", "wheel steering joints are not modelled",
                        "decimated; no sensor deck or mast"]}


def _shrink_reduced(z0) -> trimesh.Trimesh:
    m = trimesh.load(RANGER / "meshes/base_link_reduced_bin.stl", force="mesh")
    m.apply_scale(0.001)
    m.apply_translation([0, 0, z0])  # base_link -> chassis joint
    return _shrink(m, 8000)


# ---------------------------------------------------------------- Hesai XT32 (third party, from Hesai CAD, Apache-2.0)
def hesai_xt32() -> dict:
    m = trimesh.load(HESAI / "meshes/visual/xt32.dae", force="mesh")
    vis = _save(_shrink(m, 5000), "hesai_xt32.stl")
    lidar_T = _T(0, 0, 0.0464, rz=np.pi / 2)  # URDF: lidar_frame 46.4 mm up, rotated 90 deg (XT32 manual)
    return {"product": "HESAI_XT32", "label": "Hesai XT32", "frame_convention": "URDF, metres, z up",
            "license": _lic("Apache-2.0", "Oxford DRS / ori-drs", "https://github.com/ori-drs/hesai_description",
                            "meshes taken from Hesai CAD by the repo author (README); repo not maintained by Hesai",
                            file="hesai_description/LICENSE"),
            "links": [_link("hesai_base", I4, [vis]), _link("hesai_lidar", lidar_T)],
            "joints": [{"name": "hesai_base_to_hesai_lidar", "type": "fixed", "parent": "hesai_base", "child": "hesai_lidar",
                        "origin": {"xyz": [0, 0, 0.0464], "rpy": [0, 0, round(float(np.pi / 2), 7)]}, "axis": None}],
            "caveats": ["collision cylinder r 51.5 mm x 76 mm in the source URDF"]}


# ---------------------------------------------------------------- our own parts
def _box(x, y, z, dx, dy, dz):
    b = trimesh.creation.box(extents=(dx, dy, dz))
    b.apply_translation((x, y, z))
    return b


def crane_head_h(cfg_path: Path) -> dict:
    """Rigid sensor-head frame, head frame +z = sensor boresight. Mount pads at the config head_offsets."""
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    offs = [o["xyz"] for o in cfg["crane"]["head_offsets"]]
    hx, hy = max(abs(o[0]) for o in offs) + 0.10, max(abs(o[1]) for o in offs) + 0.10  # half frame size
    t = 0.04  # extrusion section
    parts = []
    for s in (-1, 1):
        parts.append(_box(0, s * hy, -t / 2, 2 * hx, t, t))   # rails along x
        parts.append(_box(s * hx, 0, -t / 2, t, 2 * hy, t))   # rails along y
    parts.append(_box(0, 0, -t / 2, 2 * hx, t, t))
    parts.append(_box(0, 0, -t / 2, t, 2 * hy, t))
    for o in offs:
        parts.append(_box(o[0], o[1], 0.01, 0.12, 0.12, 0.02))   # sensor mount pads (sensor bodies not modelled)
    parts.append(_box(0, 0, -0.04 - 0.15, 0.12, 0.12, 0.30))     # hoist post (toward -z, away from the targets)
    parts.append(_box(0, 0, -0.34 - 0.005, 0.30, 0.30, 0.01))    # top plate: hoist eye and lidar bracket
    parts.append(_box(0, 0, -0.34 - 0.04, 0.03, 0.03, 0.06))     # hoist eye stub
    body = trimesh.util.concatenate(parts)
    vis = _save(body, "crane_head_h.stl")
    return {"product": "CRANE_HEAD_H", "label": "Crane sensor head (own design)", "frame_convention": "head frame, +z = sensor boresight, metres",
            "license": _lic("own design", "Hanger Scanner team", None, "simple frame from config head_offsets; dimensions are placeholders, not a manufacturer part"),
            "links": [_link("head_frame", I4, [vis])], "joints": [],
            "mount_points": {"lidar_top_plate_z": -0.345, "sensor_pads": offs},
            "caveats": ["own structure: aluminium-extrusion frame sized from medium_h head_offsets", "sensor bodies, cabling and hoist hardware not modelled"]}


def fiducial_plate(tag=0.16, plate=0.20, n=8, seed=36) -> dict:
    """AprilTag-style plate, +z normal: border ring of black cells and a fixed pseudo-random 6x6 inner pattern.
    The pattern is NOT a decodable tag36h11 id (it is a geometry stand-in of the real size)."""
    rng = np.random.default_rng(seed)
    cell = tag / n
    parts = [_box(0, 0, -0.004, plate, plate, 0.008)]
    for i in range(n):
        for j in range(n):
            on = i in (0, n - 1) or j in (0, n - 1) or rng.random() < 0.5
            if on:
                parts.append(_box((i - (n - 1) / 2) * cell, (j - (n - 1) / 2) * cell, 0.001, cell, cell, 0.002))
    vis = _save(trimesh.util.concatenate(parts), "fiducial_apriltag_plate.stl")
    return {"product": "FIDUCIAL_APRILTAG_PLATE", "label": "AprilTag-style plate (own, 0.20 m)", "frame_convention": "plate centre, +z = tag face normal",
            "license": _lic("own design", "Hanger Scanner team", None, "0.16 m tag on a 0.20 m plate; pattern not a decodable id"),
            "links": [_link("plate", I4, [vis])], "joints": [], "caveats": ["tag size and plate size are placeholders"]}


# ---------------------------------------------------------------- dimension proxies (NOT vendor CAD)
PROXY_TAG = "DIMENSION PROXY, not vendor CAD"
SRC_PHOTONEO = "https://docs.photoneo.com/docs/3d_sensors/1.17/hardware/devices/Datasheets/datasheets.html"
SRC_PHOTONEO_SP = "https://www.photoneo.com/products/motioncam-3d-s-plus/"
SRC_PHOTONEO_MP = "https://www.photoneo.com/products/motioncam-3d-m-plus/"
SRC_RTC360 = "https://pdf.directindustry.com/pdf/leica-geosystems/leica-rtc360-3d-reality-capture-solution-data-sheet/14324-761555.html"
SRC_AT960 = "https://www.messe-intec.de/files/intec/products/92381a6b-a775-4533-9500-1a01563e381b.pdf"


def _cyl(x, y, z, r, h, axis="z"):
    c = trimesh.creation.cylinder(radius=r, height=h, sections=32)
    if axis == "y":
        c.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    c.apply_translation((x, y, z))
    return c


def _proxy(product, label, mesh_name, mesh, dims, sources, estimates, note, optical=False):
    """dims = vendor outer dimensions as published (mm); estimates = every value NOT from a source."""
    vis = _save(mesh, mesh_name)
    p = {"product": product, "label": f"{label} ({PROXY_TAG})", "proxy": True, "proxy_tag": PROXY_TAG,
         "frame_convention": note, "license": _lic("own design", "Hanger Scanner team", None,
                                                   f"{PROXY_TAG}: box/cylinder sized from published outer dimensions"),
         "links": [_link("base_link", I4, [vis])], "joints": [],
         "dimension_sources": {"published_outer_dims_mm": dims, "sources": sources},
         "estimates": estimates,
         "caveats": [PROXY_TAG, "shape is a bounding-volume stand-in; no vendor geometry was used"] + (
             ["every dimension marked estimate is a guess"] if estimates else [])}
    if optical:  # sensor model: the sim sensor pose = camera optical frame = link origin, +z boresight
        p["optical_frame"] = {"name": "optical_frame", "parent": "base_link", "origin": {"xyz": [0, 0, 0], "rpy": [0, 0, 0]},
                              "base_from_optical": I4.tolist(), "note": "proxy: optical frame = camera lens centre, +z boresight"}
    return p


def motioncam_proxy(product, label, length_mm, baseline_mm, sources) -> dict:
    """Housing length x 68 x 86 mm (Photoneo datasheet, version A). Origin = camera lens centre on the front face,
    +z boresight, +x toward the projector at the baseline. Body overhang past the lenses is assumed symmetric."""
    L, H, D, B = length_mm / 1000, 0.068, 0.086, baseline_mm / 1000
    over = (L - B) / 2
    body = _box(B / 2, 0, -D / 2, L, H, D)
    lens = [_cyl(x, 0, 0.002, 0.022, 0.004) for x in (0.0, B)]   # lens bosses: radius and height are estimates
    return _proxy(product, label, f"{product.lower()}.stl", trimesh.util.concatenate([body] + lens),
                  {"length": length_mm, "height": 68, "depth": 86, "baseline": baseline_mm}, sources,
                  ["lens boss radius 22 mm and height 4 mm", f"body overhang past the lenses {over * 1000:.0f} mm each side (symmetric)",
                   "which end carries the camera vs the projector"],
                  "metres, +z boresight (out of the front face), +x toward projector, origin = camera lens centre", optical=True)


def rtc360_proxy() -> dict:
    """One box of the published outer size 120 x 240 x 230 mm. Axis assignment (width y, height z, depth x) is an assumption."""
    mesh = _box(0, 0, 0.240 / 2, 0.230, 0.120, 0.240)
    return _proxy("LEICA_RTC360_PROXY", "Leica RTC360", "leica_rtc360_proxy.stl", mesh,
                  {"w_h_d_as_listed": [120, 240, 230], "weight_kg": 5.35}, [SRC_RTC360],
                  ["which listed dimension is width, height and depth (taken as 120 wide, 240 high, 230 deep)",
                   "no scanning-head or mirror shape; plain box"],
                  "metres, z up, origin = centre of the underside (tripod mount plane)")


def at960_proxy() -> dict:
    """Published tracker size 477 x 258 x 238 mm: lower box + horizontal head cylinder that fills the rest of the bounding box."""
    Hh, W, Dp = 0.477, 0.258, 0.238
    r = Dp / 2
    body = _box(0, 0, 0.25 / 2, Dp, W, 0.25)                 # base height 250 mm is an estimate
    head = _cyl(0, 0, Hh - r, r, W, axis="y")                # head: round, axis across the width
    return _proxy("LEICA_AT960_PROXY", "Leica AT960 tracker", "leica_at960_proxy.stl", trimesh.util.concatenate([body, head]),
                  {"w_h_d_as_listed": [477, 258, 238], "weight_kg": 14.2}, [SRC_AT960],
                  ["477 mm is height, 258 mm width, 238 mm depth", "base box height 250 mm", "head modelled as a cylinder of diameter 238 mm"],
                  "metres, z up, origin = centre of the underside")


def tmac_proxy() -> dict:
    """No published outer dimensions were found (Hexagon page, Fraunhofer IGP sheet, 2019 Hexagon catalog: none). All sizes are estimates."""
    body = _box(0, 0, 0, 0.12, 0.09, 0.09)
    refl = _cyl(0, 0, 0.045 + 0.019, 0.019, 0.038)           # reflector ~38 mm
    return _proxy("LEICA_TMAC_PROXY", "Leica T-Mac target", "leica_tmac_proxy.stl", trimesh.util.concatenate([body, refl]),
                  {"published": "none found"}, ["no vendor dimension found: https://hexagon.com/products/leica-t-mac"],
                  ["ALL dimensions: body 120 x 90 x 90 mm, reflector diameter 38 mm"],
                  "metres, origin = body centre, +z = face toward the tracker (reflector side)")


PHOXI_SRC = Path(os.environ.get("PHOXI_ROS_API_DIR", ""))   # clone of github.com/photoneo-3d/PhoXi-ROS-API (scratch, outside repo)
PHOXI_COMMIT = "614aba7d66461ebc13c8e8a66b6cec19a0a54459"
PHOXI_URL = "https://github.com/photoneo-3d/PhoXi-ROS-API"


def motioncam_color_m() -> dict | None:
    """Photoneo's own MIT visual mesh MotionCam-3D-Color-M.stl (mm, URDF scale 0.001). Native 428 x 68 x 85 mm, NOT scaled
    to the 439 mm M+ figure. Re-framed to the proxy convention: rotate 180 deg about z (+x toward projector), front face at z=0,
    origin x = URDF origin (8 mm from the camera cover centre), +z boresight (front = the face carrying the lens covers)."""
    src = PHOXI_SRC / "phoxi_camera_description" / "meshes" / "visual" / "MotionCam-3D-Color-M.stl"
    if not src.is_file():
        return None
    m = trimesh.load(src, process=False)
    m.apply_scale(0.001)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [0, 0, 1]))
    m.apply_translation((0, 0, -m.bounds[1][2]))
    vis = _save(_shrink(m, 6000), "motioncam_3d_color_m.stl")
    return {"product": "MOTIONCAM_3D_COLOR_M", "label": "Photoneo MotionCam-3D Color M (vendor mesh, MIT; M+ is 439 mm, mesh 428 mm)",
            "frame_convention": "metres, +z boresight (out of the front face), +x toward projector, origin = URDF origin near the camera cover",
            "license": _lic("MIT", "Photoneo s. r. o.", PHOXI_URL, "visual mesh phoxi_camera_description/meshes/visual/MotionCam-3D-Color-M.stl, decimated, re-framed",
                            official=True, commit=PHOXI_COMMIT, file="assets/models/h/PHOXI_ROS_API_LICENSE.txt"),
            "links": [_link("base_link", I4, [vis])], "joints": [],
            "optical_frame": {"name": "optical_frame", "parent": "base_link", "origin": {"xyz": [0, 0, 0], "rpy": [0, 0, 0]},
                              "base_from_optical": I4.tolist(), "note": "assumed = link origin, +z boresight; real optical centre not published in this repo"},
            "caveats": ["mesh is the M/Color M housing (428 mm), the layout H part is the Color M+ (439 mm): 11 mm (2.5 %) shorter, not scaled",
                        "front face and +x = projector side inferred from lens-cover geometry"]}


def proxies() -> list[dict]:
    return [motioncam_proxy("MOTIONCAM_3D_M_PLUS_PROXY", "Photoneo MotionCam-3D M+ / M", 428, 350, [SRC_PHOTONEO, SRC_PHOTONEO_MP]),
            motioncam_proxy("MOTIONCAM_3D_S_PROXY", "Photoneo MotionCam-3D S / S+", 308, 230, [SRC_PHOTONEO, SRC_PHOTONEO_SP]),
            rtc360_proxy(), at960_proxy(), tmac_proxy()]

def build(config=Path(__file__).resolve().parent / "config" / "medium_h.json") -> list[dict]:
    return [ranger_mini(), hesai_xt32(), crane_head_h(config), fiducial_plate()] + [p for p in [motioncam_color_m()] if p] + proxies()


LAYOUT_H = {"ground_base": "RANGER_MINI_V2", "crane_head": "CRANE_HEAD_H", "lidar": "HESAI_XT32",
            "fiducial": "FIDUCIAL_APRILTAG_PLATE", "motioncam": "MOTIONCAM_3D_COLOR_M", "motioncam_proxy": "MOTIONCAM_3D_M_PLUS_PROXY",
            "motioncam_s": "MOTIONCAM_3D_S_PROXY", "tls": "LEICA_RTC360_PROXY", "tracker": "LEICA_AT960_PROXY", "tmac": "LEICA_TMAC_PROXY"}


def merge(manifest_path: Path) -> dict:
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    new = build()
    names = {p["product"] for p in new}
    man["products"] = [p for p in man["products"] if p["product"] not in names] + new
    man["layout_h"] = LAYOUT_H
    manifest_path.write_text(json.dumps(man, indent=1), encoding="utf-8")
    return man


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "viewer" / "models_manifest.json")
    m = merge(path)
    for p in m["products"][-9:]:
        for l in p["links"]:
            for v in l["visual"]:
                print(p["product"], l["name"], v["triangles"], v["bytes"], v["bounds_link_m"]["extent"])
