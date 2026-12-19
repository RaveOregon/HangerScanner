import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import config_report as cr  # noqa: E402


def test_21_sensors_flagged():
    assert cr.count_check("x", {"a": 21})["over_limit"] is True
    assert cr.count_check("x", {"a": 13, "b": 7})["over_limit"] is False


def test_compare_finds_missing_and_qty():
    bom = [{"name": "Photoneo MotionCam-3D Color S+", "qty": 4}, {"name": "Leica T-Mac 6DoF target", "qty": 1}]
    cfg = [{"name": "Photoneo MotionCam-3D Color M", "qty": 4}, {"name": "Photoneo MotionCam-3D Color S+", "qty": 2}]
    r = cr.compare(bom, cfg)
    assert [b["name"] for b in r["bom_rows_without_config"]] == ["Leica T-Mac 6DoF target"]
    assert [c["name"] for c in r["config_entries_without_bom"]] == ["Photoneo MotionCam-3D Color M"]
    assert r["qty_mismatch"][0]["config_qty"] == 2


def test_passive_targets_count_zero_and_match_bom():
    items = [{"id": "a", "bom_row": "Tags", "count_toward_20": 0}]
    assert cr.passive_check(items, [{"name": "Tags"}]) == {"items": ["a"], "counted": 0, "bom_row_missing": []}
    assert cr.passive_check(items, [])["bom_row_missing"] == ["Tags"]


def test_real_configs_agree_and_passive_ok():
    r = cr.build_report()
    assert all(v["json_vs_draft_agree"] for v in r["counts"].values())
    assert r["counts"]["small"]["layout_total_sensors_field"] == 7
    assert not r["flags"]
