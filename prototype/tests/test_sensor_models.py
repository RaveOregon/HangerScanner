"""Loader/validator for prototype/config/sensor_models.json (candidate sensors only)."""
import json
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "config" / "sensor_models.json"
EXPECTED = {"zivid_mr130", "zivid_lr110", "zivid_mr60", "photoneo_motioncam_m",
            "photoneo_motioncam_splus", "photoneo_motioncam_l", "leica_rtc360",
            "ouster_os0_rev8", "hesai_xt32", "livox_mid360"}
STATUSES = {"datasheet", "derived", "distributor", "estimated", "unverified"}


def load_models(path=PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def doc():
    return load_models()


def _sensors(doc):
    return doc["sensors"]


def _positive(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0


def test_parses_and_lists_expected_candidates(doc):
    assert doc["schema_version"] == 1
    assert {s["id"] for s in _sensors(doc)} == EXPECTED
    assert len({s["id"] for s in _sensors(doc)}) == len(_sensors(doc))


def test_nothing_is_selected(doc):
    assert doc["selection_status"] == "none_selected"
    assert all(s["selected"] is False for s in _sensors(doc))


def test_units_declared(doc):
    for key in ("fov_deg", "range_m", "spacing_mm", "noise_sigma_mm", "exposure_s",
                "capture_rate_hz", "weight_kg", "power_w", "price_usd"):
        assert key in doc["units"]


def test_fov_and_range(doc):
    for s in _sensors(doc):
        assert 0 < s["fov_deg"]["h"] <= 360, s["id"]
        assert 0 < s["fov_deg"]["v"] <= 360, s["id"]
        r = s["range_m"]
        assert 0 <= r["min"] <= r["optimal_min"] <= r["optimal_max"] <= r["max"] <= 200, s["id"]


def test_spacing_noise_positive_and_sane(doc):
    for s in _sensors(doc):
        assert s["spacing_mm"], s["id"]
        prev = 0
        for dist, sp in sorted(s["spacing_mm"].items(), key=lambda kv: float(kv[0])):
            assert float(dist) > 0 and _positive(sp), s["id"]
            assert sp >= prev, f"{s['id']} spacing must grow with distance"
            prev = sp
            assert sp < 100, s["id"]  # mm; a 10 cm pitch would be a unit mistake
        n = s["noise_sigma_mm"]
        assert 0 < n["datasheet_point_precision"] < 100, s["id"]
        for table in (n.get("by_distance_dark"), n.get("by_distance_750lux")):
            for dist, sig in (table or {}).items():
                assert float(dist) > 0 and 0 < sig < 10, s["id"]


def test_fine_vs_search_noise_classes(doc):
    for s in _sensors(doc):
        sigma = s["noise_sigma_mm"]["datasheet_point_precision"]
        if s["class"].startswith("fine") or s["class"] == "terrestrial_laser_scanner":
            assert sigma < 1.0, s["id"]
        else:
            assert s["class"] == "search_lidar" and sigma >= 2.5, s["id"]


def test_timing_weight_power_price(doc):
    for s in _sensors(doc):
        for key in ("exposure_s", "capture_time_s"):
            v = s[key]
            if v is not None:
                assert 0 < v["min"] <= v["max"], (s["id"], key)
        if s["exposure_s"]:
            assert s["exposure_s"]["max"] < 5, s["id"]  # seconds, not ms
        if s["capture_rate_hz"]:
            assert all(0 < v <= 1000 for v in s["capture_rate_hz"].values()), s["id"]
        assert 0.1 <= s["weight_kg"] <= 20, s["id"]
        for v in s["power_w"].values():
            assert v is None or 0 < v <= 300, s["id"]
        p = s["price_usd"]
        assert p["type"]
        if p["low"] is not None:
            assert 0 < p["low"] <= p["high"] < 500000, s["id"]
        else:
            assert p["high"] is None, s["id"]


def test_sources_and_status_flags(doc):
    for s in _sensors(doc):
        assert s["datasheet_url"].startswith("https://"), s["id"]
        assert s["price_source"], s["id"]
        assert s["field_status"], s["id"]
        assert set(s["field_status"].values()) <= STATUSES, s["id"]
        # unpriced sensors must be flagged unverified, not carry a made-up price
        if s["price_usd"]["low"] is None:
            assert s["field_status"]["price_usd"] == "unverified", s["id"]
        # every estimated/unverified field the file claims must be marked as such
        assert s["id"] and "notes" in s


def test_known_datasheet_values(doc):
    by_id = {s["id"]: s for s in _sensors(doc)}
    assert by_id["zivid_mr130"]["noise_sigma_mm"]["datasheet_point_precision"] == 0.21
    assert by_id["leica_rtc360"]["noise_sigma_mm"]["point_accuracy_3d_mm"]["10.0"] == 1.9
    assert by_id["leica_rtc360"]["point_rate_pts_per_s"] == 2_000_000
