"""Product-model loading for the viewer: Zivid, Photoneo PhoXi, MiR250.

Reads the URDF/xacro files copied under assets/models/ and the meshes they name.
No ROS, no real xacro: a small subset expander (property, arg, if/unless, macro,
${expr} with + - * / and float()) is enough for these files. Unknown xacro tags
(include, insert_block, inertia macros, gazebo) are skipped.

All output lengths are metres, transforms are 4x4 row-major lists, frames follow
URDF (parent_from_child = joint/visual origin). Meshes are not embedded; the
manifest holds paths relative to the assets/models root.

shortcut: xacro subset only; upgrade to the real xacro package if an asset
needs python blocks, yaml or includes.
"""
from __future__ import annotations

import ast
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import trimesh
from trimesh import transformations as tf

ROOT = Path(__file__).resolve().parents[1] / "assets" / "models"
XACRO = "{http://ros.org/wiki/xacro}"
PACKAGES = {"zivid_description": "zivid-ros", "phoxi_camera": "phoxi_camera", "mir_description": "mir_robot"}
REPOS = {
    "zivid-ros": dict(repo="https://github.com/zivid/zivid-ros", license="BSD-3-Clause", holder="Zivid AS", maker_official=True),
    "phoxi_camera": dict(repo="https://github.com/photoneo/phoxi_camera", license="MIT", holder="Photoneo s.r.o.", maker_official=True),
    "mir_robot": dict(repo="https://github.com/DFKI-NI/mir_robot", license="BSD-3-Clause", holder="DFKI GmbH and contributors", maker_official=False),
}


class ModelAssetError(Exception):
    """A required asset file is missing or unreadable."""


# ---------------------------------------------------------------- expressions
_FUNCS = {"float": float, "abs": abs, "int": int}


def _eval(expr: str, scope: dict):
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in scope:
                raise ModelAssetError(f"unknown name {n.id!r} in ${{{expr}}}")
            return scope[n.id]
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            if isinstance(n.op, ast.USub):
                return -v
            if isinstance(n.op, ast.Not):
                return not v
            return v
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                return a / b
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            a, b = ev(n.left), ev(n.comparators[0])
            if isinstance(n.ops[0], ast.Eq):
                return a == b
            if isinstance(n.ops[0], ast.NotEq):
                return a != b
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and len(n.args) == 1:
            return _FUNCS[n.func.id](ev(n.args[0]))
        raise ModelAssetError(f"unsupported expression ${{{expr}}}")

    return ev(ast.parse(expr.strip(), mode="eval"))


_SUB = re.compile(r"\$\{([^}]*)\}")


def _fmt(v) -> str:
    return repr(float(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def _subst(text, scope: dict):
    """Replace ${expr}; a string that is exactly one ${expr} keeps its python type."""
    if not isinstance(text, str):
        return text
    text = re.sub(r"\$\(arg (\w+)\)", lambda m: str(scope["__args__"].get(m.group(1), "")), text)
    m = _SUB.fullmatch(text.strip())
    if m:
        return _eval(m.group(1), scope)
    return _SUB.sub(lambda m: _fmt(_eval(m.group(1), scope)), text)


def _coerce(v):
    if isinstance(v, str):
        if v in ("true", "True"):
            return True
        if v in ("false", "False"):
            return False
        try:
            return float(v)
        except ValueError:
            pass
    return v


# ------------------------------------------------------------- xacro expander
def expand(elem: ET.Element, scope: dict, macros: dict) -> list[ET.Element]:
    """Expand one element to plain URDF elements."""
    tag = elem.tag
    if not tag.startswith(XACRO):
        if tag == "gazebo":
            return []
        out = ET.Element(tag, {k: str(_subst(v, scope)) for k, v in elem.attrib.items()})
        out.text = (elem.text or "").strip() or None
        for c in elem:
            out.extend(expand(c, scope, macros))
        return [out]
    name = tag[len(XACRO):]
    if name == "property":
        scope[elem.get("name")] = _coerce(_subst(elem.get("value"), scope))
        return []
    if name == "arg":
        scope["__args__"].setdefault(elem.get("name"), elem.get("default"))
        return []
    if name in ("if", "unless"):
        val = _coerce(_subst(elem.get("value"), scope))
        if bool(val) == (name == "if"):
            return [x for c in elem for x in expand(c, scope, macros)]
        return []
    if name == "macro":
        return []
    if name in macros:
        m = macros[name]
        inner = dict(scope)
        for k, v in elem.attrib.items():
            inner[k] = _coerce(_subst(v, scope))
        return [x for c in m for x in expand(c, inner, macros)]
    return []  # include, insert_block, inertia macros, ...


def expand_xacro(path: Path, macro: str | None = None, args: dict | None = None, params: dict | None = None):
    """Expand a file (or one macro in it) into a list of URDF elements."""
    path = Path(path)
    if not path.is_file():
        raise ModelAssetError(f"missing URDF/xacro file: {path}")
    root = ET.parse(path).getroot()
    macros = {e.get("name"): e for e in root.iter(XACRO + "macro")}
    scope = {"pi": math.pi, "__args__": dict(args or {})}
    if macro is None:
        return [x for c in root for x in expand(c, scope, macros)]
    if macro not in macros:
        raise ModelAssetError(f"macro {macro!r} not in {path.name}")
    for c in root:  # top-level properties sit outside the macro
        if c.tag in (XACRO + "property", XACRO + "arg", XACRO + "if", XACRO + "unless"):
            expand(c, scope, macros)
    call = ET.Element(XACRO + macro, {k: str(v) for k, v in (params or {}).items()})
    return expand(call, scope, macros)


# ------------------------------------------------------------------ URDF bits
def _floats(s: str | None, n: int = 3) -> list[float]:
    v = [float(x) for x in (s or "").split()]
    return v if len(v) == n else [0.0] * n


def _origin(e: ET.Element | None) -> dict:
    return {"xyz": _floats(e.get("xyz") if e is not None else None),
            "rpy": _floats(e.get("rpy") if e is not None else None)}


def origin_matrix(o: dict) -> np.ndarray:
    T = tf.euler_matrix(*o["rpy"], axes="sxyz")  # URDF: Rz(yaw) Ry(pitch) Rx(roll)
    T[:3, 3] = o["xyz"]
    return T


def _resolve(filename: str) -> Path:
    m = re.match(r"package://([^/]+)/(.+)", filename)
    if not m or m.group(1) not in PACKAGES:
        raise ModelAssetError(f"unsupported mesh uri {filename!r}")
    return ROOT / PACKAGES[m.group(1)] / m.group(2)


def _geometry(geom: ET.Element) -> dict:
    mesh = geom.find("mesh")
    if mesh is not None:
        return {"type": "mesh", "uri": mesh.get("filename"), "scale": _floats(mesh.get("scale", "1 1 1"))}
    cyl = geom.find("cylinder")
    if cyl is not None:
        return {"type": "cylinder", "radius": float(cyl.get("radius")), "length": float(cyl.get("length"))}
    raise ModelAssetError("unsupported geometry")


def parse_urdf(elements: list[ET.Element]) -> dict:
    links, joints = {}, []
    for e in elements:
        if e.tag == "link":
            link = {"name": e.get("name"), "visual": [], "collision": []}
            for kind in ("visual", "collision"):
                for v in e.findall(kind):
                    g = v.find("geometry")
                    if g is not None:
                        link[kind].append({"origin": _origin(v.find("origin")), "geometry": _geometry(g)})
            links[link["name"]] = link
        elif e.tag == "joint":
            ax = e.find("axis")
            joints.append({
                "name": e.get("name"), "type": e.get("type"),
                "parent": e.find("parent").get("link"), "child": e.find("child").get("link"),
                "origin": _origin(e.find("origin")),
                "axis": _floats(ax.get("xyz")) if ax is not None else None,
            })
    return {"links": links, "joints": joints}


def parse_urdf_file(path: Path) -> dict:
    """Plain URDF (or the xacro subset), whole file."""
    elems = expand_xacro(path)
    return parse_urdf([x for e in elems for x in (list(e) if e.tag == "robot" else [e])])


def _link_frames(joints: list[dict], links) -> dict[str, np.ndarray]:
    """root_from_link at zero joint positions."""
    children = {j["child"] for j in joints}
    frames = {name: np.eye(4) for name in links if name not in children}
    for _ in range(len(joints) + 1):
        for j in joints:
            if j["parent"] in frames and j["child"] not in frames:
                frames[j["child"]] = frames[j["parent"]] @ origin_matrix(j["origin"])
    return frames


_mesh_cache: dict[Path, trimesh.Trimesh] = {}


def _load_mesh(path: Path) -> trimesh.Trimesh:
    if not path.is_file():
        raise ModelAssetError(f"missing mesh file: {path}")
    if path not in _mesh_cache:
        try:
            _mesh_cache[path] = trimesh.load(path, force="mesh")
        except Exception as exc:  # trimesh raises many types
            raise ModelAssetError(f"unreadable mesh {path}: {exc}") from exc
    return _mesh_cache[path]


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _bounds(v: np.ndarray) -> dict:
    lo, hi = np.min(v, axis=0), np.max(v, axis=0)
    return {"min": lo.round(6).tolist(), "max": hi.round(6).tolist(), "extent": (hi - lo).round(6).tolist()}


def _shape_entry(shape: dict, root_from_link: np.ndarray) -> dict:
    g = shape["geometry"]
    local = origin_matrix(shape["origin"])
    out = {"origin": shape["origin"], "origin_matrix": local.round(9).tolist()}
    if g["type"] == "cylinder":
        out.update(type="cylinder", radius_m=g["radius"], length_m=g["length"], axis_local="z")
        return out
    path = _resolve(g["uri"])
    mesh = _load_mesh(path)
    unit = g["scale"][0]
    v_raw = np.asarray(mesh.vertices)
    v_link = (v_raw * g["scale"]) @ local[:3, :3].T + local[:3, 3]
    v_root = v_link @ root_from_link[:3, :3].T + root_from_link[:3, 3]
    out.update(
        type="mesh", mesh=_rel(path), uri=g["uri"], scale=g["scale"], unit_scale_to_m=unit,
        native_units="mm" if abs(unit - 0.001) < 1e-12 else "m" if unit == 1 else f"x{unit}",
        triangles=int(len(mesh.faces)), watertight=bool(mesh.is_watertight),
        bounds_native=_bounds(v_raw), bounds_link_m=_bounds(v_link), bounds_root_m=_bounds(v_root),
    )
    return out


def _commits() -> dict:
    f = ROOT / "_sources.txt"
    if not f.is_file():
        return {}
    raw = f.read_bytes()  # written by PowerShell: may be UTF-16 with BOM
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    return dict(l.split()[:2] for l in text.splitlines() if len(l.split()) >= 2)


def _product(name: str, repo: str, urdf: dict, extra: dict | None = None) -> dict:
    frames = _link_frames(urdf["joints"], urdf["links"])
    links = []
    for ln, link in urdf["links"].items():
        T = frames.get(ln, np.eye(4))
        links.append({
            "name": ln, "root_from_link": T.round(9).tolist(),
            "visual": [_shape_entry(s, T) for s in link["visual"]],
            "collision": [_shape_entry(s, T) for s in link["collision"]],
        })
    info = REPOS[repo]
    lic = ROOT / repo / "LICENSE"
    p = {
        "product": name, "frame_convention": "URDF, metres, z up, x forward (REP-103)",
        "license": {"spdx": info["license"], "holder": info["holder"], "file": _rel(lic) if lic.is_file() else None,
                    "source_repo": info["repo"], "commit": _commits().get(repo), "maker_official": info["maker_official"]},
        "links": links, "joints": urdf["joints"], "_frames": frames,
    }
    p.update(extra or {})
    return p


# -------------------------------------------------------------------- loaders
ZIVID_MODELS = ["ZIVID_2_PLUS_M130", "ZIVID_2_PLUS_M60", "ZIVID_2_PLUS_L110", "ZIVID_3_XL250"]


def load_zivid(model: str = "ZIVID_2_PLUS_M130", with_fov: bool = True) -> dict:
    elems = expand_xacro(ROOT / "zivid-ros/urdf/macros/zivid_camera.xacro", "zivid_camera",
                         params={"prefix": "", "model": model, "field_of_view": "true" if with_fov else "false"})
    urdf = parse_urdf(elems)
    frames = _link_frames(urdf["joints"], urdf["links"])
    opt = next(j for j in urdf["joints"] if j["child"] == "optical_frame")
    extra = {
        "optical_frame": {"name": "optical_frame", "parent": "base_link", "origin": opt["origin"],
                          "base_from_optical": frames["optical_frame"].round(9).tolist(),
                          "note": "uncalibrated spec values; hand-eye calibration needed for real use"},
        "fov_link": "fov_mesh_frame" if with_fov else None,
    }
    return _product(model, "zivid-ros", urdf, extra)


PHOXI_MODELS = ["S", "M"]


def load_phoxi(size: str = "S") -> dict:
    """PhoXi 3D Scanner S/M (NOT MotionCam). Meshes are mm; the URDF scale 0.001 converts."""
    vals = ROOT / "phoxi_camera/urdf/PhoXi3Dscanner_values.xacro"
    macro_file = ROOT / "phoxi_camera/urdf/PhoXi3Dscanner_macro.xacro"
    meshes = expand_xacro(vals, f"PhoXi3Dscanner{size}_meshes")
    sensor = expand_xacro(vals, f"PhoXi3Dscanner{size}_default_sensor_origin")
    if len(meshes) < 2 or not sensor:
        raise ModelAssetError(f"PhoXi size {size!r} not defined in {vals.name}")
    if not macro_file.is_file():
        raise ModelAssetError(f"missing {macro_file}")
    # visual/collision origin (rpy "0 1.5707 0") comes from the link in the macro file
    link = next(l for l in ET.parse(macro_file).getroot().iter("link") if l.get("name") == "${scanner_name}")
    scanner = ET.Element("link", {"name": "scanner"})
    for kind, m in (("visual", meshes[0]), ("collision", meshes[1])):
        s = ET.SubElement(scanner, kind)
        o = link.find(f"{kind}/origin")
        ET.SubElement(s, "origin", dict(o.attrib) if o is not None else {})
        ET.SubElement(ET.SubElement(s, "geometry"), "mesh", dict(m.attrib))
    j = ET.Element("joint", {"name": "scanner_to_sensor_joint", "type": "fixed"})
    ET.SubElement(j, "parent", {"link": "scanner"})
    ET.SubElement(j, "child", {"link": "sensor"})
    j.append(sensor[0])
    urdf = parse_urdf([scanner, ET.Element("link", {"name": "sensor"}), j])
    frames = _link_frames(urdf["joints"], urdf["links"])
    extra = {"optical_frame": {"name": "sensor", "parent": "scanner", "origin": urdf["joints"][0]["origin"],
                               "base_from_optical": frames["sensor"].round(9).tolist()},
             "fov_link": None, "caveats": ["PhoXi S/M look-alike, not MotionCam-3D", "no FOV mesh upstream"]}
    return _product(f"PhoXi_{size}", "phoxi_camera", urdf, extra)


def load_mir250() -> dict:
    elems = expand_xacro(ROOT / "mir_robot/urdf/include/mir_v1.urdf.xacro", "mir",
                         args={"mir_type": "mir_250"}, params={"prefix": ""})
    wheel = ROOT / "mir_robot/meshes/visual/wheel.stl"
    m = _load_mesh(wheel)
    extra = {"extra_meshes": [{"mesh": _rel(wheel), "triangles": int(len(m.faces)), "bounds_native": _bounds(m.vertices),
                               "note": "not referenced by the URDF (wheels are cylinders there)"}],
             "caveats": ["community mesh, not MiR CAD", "no top module or sensor mast"]}
    return _product("MiR250", "mir_robot", parse_urdf(elems), extra)


def build_manifest() -> dict:
    products, skipped = [], []
    loaders = [(m, lambda m=m: load_zivid(m)) for m in ZIVID_MODELS]
    loaders += [(f"PhoXi_{s}", lambda s=s: load_phoxi(s)) for s in PHOXI_MODELS]
    loaders += [("MiR250", load_mir250)]
    for name, fn in loaders:
        try:
            products.append(fn())
        except ModelAssetError as exc:
            skipped.append({"product": name, "reason": str(exc)})
    for p in products:
        p.pop("_frames", None)
        p["label"] = p["product"].replace("_", " ")
    return {"schema": "hangerscanner.model_manifest/1", "root": "assets/models", "units": "m",
            "products": products, "skipped": skipped, "scene": model_test_scene([p["product"] for p in products])}


def _place(x: float, y: float, z: float = 0.0, yaw: float = 0.0) -> list[float]:
    T = tf.euler_matrix(0, 0, yaw, axes="sxyz")
    T[:3, 3] = (x, y, z)
    return T.round(9).ravel().tolist()


# Model-only test scene: world is Z up, metres. Cameras look along +x of their base frame, so
# each FOV volume extends in +x from its camera. The MiR gets visibly non-zero wheel/caster poses.
MIR_TEST_POSE = {
    "left_wheel_joint": 0.6, "right_wheel_joint": -0.6,
    "fl_caster_rotation_joint": 0.7, "fr_caster_rotation_joint": -0.7,
    "bl_caster_rotation_joint": 1.9, "br_caster_rotation_joint": -1.9,
    "fl_caster_wheel_joint": 0.4, "fr_caster_wheel_joint": 0.8,
    "bl_caster_wheel_joint": 1.2, "br_caster_wheel_joint": 1.6,
}


def model_test_scene(names: list[str]) -> dict:
    layout = {  # product -> (x, y, z, yaw)
        "ZIVID_2_PLUS_M130": (0, 0, 1.0, 0), "ZIVID_2_PLUS_M60": (0, 2.0, 1.0, 0),
        "ZIVID_2_PLUS_L110": (0, 4.0, 1.0, 0), "ZIVID_3_XL250": (0, 7.0, 1.0, 0),
        "PhoXi_S": (0, -2.0, 1.0, 0), "PhoXi_M": (0, -3.0, 1.0, 0), "MiR250": (-3.0, 0, 0.0, 0),
    }
    return {"name": "models_test", "up": "z", "units": "m",
            "placements": [{"product": n, "label": n.replace("_", " "), "world_from_root": _place(*layout[n]),
                            "pose": MIR_TEST_POSE if n == "MiR250" else {}} for n in names if n in layout]}


def write_manifest(path: Path) -> dict:
    man = build_manifest()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(man, indent=1))
    return man


if __name__ == "__main__":
    import sys
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("model_manifest.json")
    man = write_manifest(out)
    print(f"wrote {out}: {len(man['products'])} products, {len(man['skipped'])} skipped")
