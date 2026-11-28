"""Tests of the tolerant output parsers (no Home Assistant needed)."""

from __future__ import annotations

from datetime import UTC, datetime

from pure_loader import load
import sample_data as sd

models = load("models")

NOW = "2026-06-15T14:00:00.000Z"


def test_parse_dt() -> None:
    assert models.parse_dt("2026-06-15T14:00:00.000Z") == datetime(2026, 6, 15, 14, tzinfo=UTC)
    assert models.parse_dt("2026-06-15T10:00:00-04:00") == datetime(2026, 6, 15, 14, tzinfo=UTC)
    assert models.parse_dt("2026-06-15T14:00:00") == datetime(2026, 6, 15, 14, tzinfo=UTC)
    assert models.parse_dt("garbage") is None
    assert models.parse_dt(None) is None
    assert models.parse_dt(12) is None


def test_parse_apiaries() -> None:
    apiaries = models.parse_apiaries(sd.APIARIES)
    assert len(apiaries) == 1
    a = apiaries[0]
    assert (a.id, a.name, a.timezone, a.hive_count, a.role) == (
        sd.APIARY_ID,
        "Rucher du lac",
        "America/Toronto",
        2,
        "owner",
    )


def test_parse_apiaries_drops_bad_rows() -> None:
    assert models.parse_apiaries({"apiaries": [{"hiveCount": 1}, "x", None]}) == []
    assert models.parse_apiaries({}) == []


def test_parse_devices() -> None:
    devices = models.parse_devices(sd.devices(NOW))
    assert len(devices.gateways) == 1 and len(devices.nodes) == 5
    gw = devices.gateways[0]
    assert gw.status == "online" and gw.signal_kind == "wifi_rssi_dbm" and gw.signal_value == -61
    assert gw.firmware == "1.4.2" and gw.nodes_heard == 3 and gw.battery_voltage == 4.05
    by_id = {n.id: n for n in devices.nodes}
    a = by_id[sd.NODE_A]
    assert a.kind == "ble" and a.hive_name == "Ruche 1" and a.latest.temperature_c == 34.5
    assert by_id[sd.NODE_OUT].hive_id is None and by_id[sd.NODE_OUT].usage == "outdoor"
    assert by_id[sd.NODE_UNUSED].latest is None
    tp = by_id[sd.TP_NODE]
    assert tp.kind == "thirdparty" and tp.battery_percent == 88 and tp.battery_voltage is None


def test_parse_devices_ignores_notice_and_garbage() -> None:
    assert models.parse_devices({"gateways": [1, {"status": "online"}], "nodes": [None]}) == models.Devices()


def test_parse_devices_bad_numbers() -> None:
    data = sd.devices(NOW)
    data["gateways"][0]["batteryVoltage"] = "4.0"
    data["gateways"][0]["signal"] = None
    gw = models.parse_devices(data).gateways[0]
    assert gw.battery_voltage is None and gw.signal_kind is None and gw.signal_value is None


def test_parse_missions_page() -> None:
    page = models.parse_missions_page(sd.missions_page("2026-06-15T13:00:00.000Z", "abc"))
    assert page.next_cursor == "abc"
    m = page.missions[0]
    assert m.title == "Visite de printemps" and m.status == "todo" and m.priority == "high"
    assert m.estimate_minutes == 90 and m.hive_count == 2 and m.assigned_to_you is True
    assert m.starts_at == datetime(2026, 6, 15, 13, tzinfo=UTC) and m.due_at is None


def test_parse_missions_page_empty() -> None:
    page = models.parse_missions_page({"missions": [], "nextCursor": None})
    assert page.missions == [] and page.next_cursor is None


def test_clean_text_strips_control_zero_width_and_bidi() -> None:
    dirty = "Ru​che‮ 1⁦⁩﻿\x00\x1b[31m\x85 "
    assert models.clean_text(dirty) == "Ruche 1[31m"
    assert models.clean_text("a\tb\nc\rd") == "a b c d"
    assert models.clean_text("  Rucher  ") == "Rucher"
    assert models.clean_text("Été — 蜂") == "Été — 蜂"


def test_clean_text_caps_length() -> None:
    assert len(models.clean_text("x" * 500)) == 100
    assert models.clean_text("y" * 99 + " " + "z" * 50) == "y" * 99


def test_clean_text_empty_after_cleaning_is_none() -> None:
    assert models.clean_text("​‮\x00") is None
    assert models.clean_text("   ") is None
    assert models.clean_text(12) is None


def test_names_fall_back_to_defaults_when_empty_after_cleaning() -> None:
    apiaries = {"apiaries": [{"id": sd.APIARY_ID, "untrusted": {"name": "​‮"}}]}
    assert models.parse_apiaries(apiaries)[0].name == "Rucher"
    data = sd.devices(NOW)
    data["gateways"][0]["untrusted"]["name"] = "\x00"
    data["nodes"][0]["untrusted"]["name"] = "‮"
    data["nodes"][0]["hive"]["untrusted"]["name"] = "​"
    devices = models.parse_devices(data)
    assert devices.gateways[0].name == "Passerelle"
    assert devices.nodes[0].name == "Capteur"
    assert devices.nodes[0].hive_name is None
    page = models.parse_missions_page({"missions": [{"id": sd.MISSION_1, "untrusted": {"title": "‮\x1b"}}]})
    assert page.missions[0].title == "Mission"


def test_parsed_text_is_sanitised_and_capped() -> None:
    data = sd.devices(NOW)
    data["nodes"][0]["untrusted"]["name"] = "S‮onde" + "A" * 300
    data["gateways"][0]["firmwareVersion"] = "1.​4" + "9" * 300
    devices = models.parse_devices(data)
    assert devices.nodes[0].name.startswith("Sonde") and len(devices.nodes[0].name) == 100
    assert devices.gateways[0].firmware.startswith("1.4") and len(devices.gateways[0].firmware) == 100
    page = models.parse_missions_page(
        {"missions": [{"id": sd.MISSION_1, "untrusted": {"title": "T​itre " + "x" * 300}}]}
    )
    assert page.missions[0].title.startswith("Titre ") and len(page.missions[0].title) == 100
