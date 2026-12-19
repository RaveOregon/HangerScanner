import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import model_assets as M  # noqa: E402


def _ext(shape):
    return np.array(shape["bounds_native"]["extent"])


def _link(p, name):
    return next(l for l in p["links"] if l["name"] == name)


def test_zivid_meters_and_frames():
    p = M.load_zivid("ZIVID_2_PLUS_M130")
    vis = _link(p, "base_link")["visual"][0]
    assert vis["native_units"] == "m" and vis["unit_scale_to_m"] == 1.0
    assert np.allclose(sorted(_ext(vis)), [0.057, 0.120, 0.169], atol=2e-3)  # datasheet 169x120x57 mm
    # xacro rpy 0 0 pi/2 swaps x/y in the link frame
    assert np.allclose(vis["bounds_link_m"]["extent"][:2], [0.120, 0.169], atol=2e-3)
    assert np.allclose(p["optical_frame"]["origin"]["xyz"], [0.040, 0.031, 0.0295])
    assert p["license"]["spdx"] == "BSD-3-Clause" and p["license"]["commit"].startswith("1c67a65")
    assert _link(p, "base_link")["collision"][0]["triangles"] < vis["triangles"]


def test_zivid_fov_assets_and_tilt():
    ext = {}
    for m in ("ZIVID_2_PLUS_M130", "ZIVID_2_PLUS_M60", "ZIVID_2_PLUS_L110", "ZIVID_3_XL250"):
        p = M.load_zivid(m)
        fov = _link(p, p["fov_link"])["visual"][0]
        ext[m] = max(fov["bounds_link_m"]["extent"])
        assert fov["mesh"].startswith("zivid-ros/meshes/field_of_view/")
    assert ext["ZIVID_2_PLUS_M130"] < ext["ZIVID_2_PLUS_L110"] < ext["ZIVID_3_XL250"]
    # M60 optical joint carries the 2.5 deg tilt in yaw: -pi/2 - 2.5 deg
    rpy = M.load_zivid("ZIVID_2_PLUS_M60")["optical_frame"]["origin"]["rpy"]
    assert rpy[2] == pytest.approx(-(np.pi / 2 + np.radians(2.5)))
    assert M.load_zivid("ZIVID_2_PLUS_M60", with_fov=False)["fov_link"] is None


def test_photoneo_mm_converted_to_m():
    p = M.load_phoxi("S")
    vis = _link(p, "scanner")["visual"][0]
    assert vis["native_units"] == "mm" and vis["unit_scale_to_m"] == pytest.approx(0.001)
    assert max(_ext(vis)) > 100  # raw numbers are millimetres
    assert max(vis["bounds_link_m"]["extent"]) == pytest.approx(0.2956, abs=2e-3)
    assert max(_link(p, "scanner")["visual"][0]["bounds_root_m"]["extent"]) < 1.0
    assert M.load_phoxi("M")["links"][0]["visual"][0]["bounds_link_m"]["extent"][0] == pytest.approx(0.4156, abs=2e-3)
    assert p["license"]["spdx"] == "MIT"
    assert any("MotionCam" in c for c in p["caveats"])


def test_mir_wheel_and_caster_joints():
    p = M.load_mir250()
    j = {x["name"]: x for x in p["joints"]}
    for n in ("left_wheel_joint", "right_wheel_joint"):
        assert j[n]["type"] == "continuous" and j[n]["axis"] == [0, 1, 0]
    assert j["left_wheel_joint"]["origin"]["xyz"][1] == pytest.approx(0.2015)  # mir_250 track
    assert j["right_wheel_joint"]["origin"]["xyz"][1] == pytest.approx(-0.2015)
    rot = [n for n in j if n.endswith("caster_rotation_joint")]
    assert len(rot) == 4 and all(j[n]["axis"] == [0, 0, 1] for n in rot)
    assert j["fl_caster_wheel_joint"]["parent"] == "fl_caster_rotation_link"
    base = _link(p, "base_link")["visual"][0]
    assert np.allclose(sorted(base["bounds_native"]["extent"])[1:], [0.58, 0.80], atol=0.01)
    assert _link(p, "left_wheel_link")["collision"][0]["radius_m"] == pytest.approx(0.100)
    assert M.load_mir250()["license"]["maker_official"] is False


def test_manifest_json_roundtrip(tmp_path):
    man = M.write_manifest(tmp_path / "m.json")
    back = json.loads((tmp_path / "m.json").read_text())
    names = [p["product"] for p in back["products"]]
    assert {"ZIVID_3_XL250", "PhoXi_M", "MiR250"} <= set(names) and back["skipped"] == []
    assert back["products"] == json.loads(json.dumps(man["products"]))
    for p in back["products"]:
        assert p["license"]["file"] and p["license"]["commit"]
        for l in p["links"]:
            for s in l["visual"] + l["collision"]:
                if s["type"] == "mesh":
                    assert (M.ROOT / s["mesh"]).is_file() and not Path(s["mesh"]).is_absolute()


def test_missing_files_raise(tmp_path, monkeypatch):
    with pytest.raises(M.ModelAssetError, match="mesh"):
        M.load_zivid("ZIVID_2_M70")  # xacro names a FOV mesh not in the repo copy
    with pytest.raises(M.ModelAssetError, match="missing mesh"):
        M.load_phoxi("XS")  # defined in xacro, mesh not downloaded
    with pytest.raises(M.ModelAssetError, match="not in"):
        M.load_phoxi("Q")  # macro absent
    with pytest.raises(M.ModelAssetError, match="missing URDF"):
        M.parse_urdf_file(tmp_path / "nope.urdf")
    monkeypatch.setattr(M, "ROOT", tmp_path)
    with pytest.raises(M.ModelAssetError, match="missing"):
        M.load_mir250()


def test_plain_urdf_parse(tmp_path):
    f = tmp_path / "a.urdf"
    f.write_text('<robot name="r"><link name="a"/><link name="b"/>'
                 '<joint name="j" type="revolute"><parent link="a"/><child link="b"/>'
                 '<origin xyz="1 2 3" rpy="0 0 1.5707963"/><axis xyz="0 0 1"/></joint></robot>')
    u = M.parse_urdf_file(f)
    assert u["joints"][0]["axis"] == [0, 0, 1] and set(u["links"]) == {"a", "b"}
    T = M._link_frames(u["joints"], u["links"])["b"]
    assert np.allclose(T[:3, 3], [1, 2, 3]) and np.allclose(T[:3, 0], [0, 1, 0], atol=1e-6)


def test_layout_h_dimension_proxies():
    import json
    man = json.loads((Path(__file__).resolve().parents[1] / "viewer" / "models_manifest.json").read_text(encoding="utf-8"))
    prods = {p["product"]: p for p in man["products"]}
    want = {"MOTIONCAM_3D_M_PLUS_PROXY": [0.428, 0.068, 0.086], "MOTIONCAM_3D_S_PROXY": [0.308, 0.068, 0.086],
            "LEICA_RTC360_PROXY": [0.230, 0.120, 0.240], "LEICA_AT960_PROXY": [0.238, 0.258, 0.477]}
    for name, ext in want.items():
        p = prods[name]
        assert p["proxy"] and "not vendor CAD" in p["label"] and p["dimension_sources"]["sources"]
        got = p["links"][0]["visual"][0]["bounds_link_m"]["extent"]
        assert np.allclose(got, ext, atol=6e-3), (name, got)  # MotionCam lens bosses add 4 mm in z
    t = prods["LEICA_TMAC_PROXY"]
    assert t["proxy"] and t["estimates"] and t["dimension_sources"]["published_outer_dims_mm"] == {"published": "none found"}
    for k in ("motioncam", "tls", "tracker", "tmac"):
        assert man["layout_h"][k] in prods