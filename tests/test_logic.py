"""Tests of averages, mission windows, calendar placement and the call budget (no Home Assistant needed)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from pure_loader import load
import pytest
import sample_data as sd

logic = load("logic")
models = load("models")

TORONTO = ZoneInfo("America/Toronto")
NOW = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)


def _devices(now: datetime = NOW):
    return models.parse_devices(sd.devices(now.isoformat().replace("+00:00", "Z")))


def _mission(**kw):
    base = dict(
        id="m",
        title="T",
        status="todo",
        priority=None,
        kind=None,
        starts_at=None,
        due_at=None,
        completed_at=None,
        estimate_minutes=None,
        hive_count=0,
        assigned_to_you=False,
    )
    base.update(kw)
    return models.Mission(**base)


# --- averages -------------------------------------------------------------------------------------------------------


def test_average_uses_inhive_only() -> None:
    avg_t, avg_h = logic.average_conditions(_devices().nodes, NOW)
    assert avg_t == 34.0  # (34.5 + 33.5) / 2, outdoor 12 excluded
    assert avg_h == 65.0


def test_average_ignores_stale_readings() -> None:
    devices = _devices(NOW - timedelta(minutes=361))
    assert logic.average_conditions(devices.nodes, NOW) == (None, None)
    devices = _devices(NOW - timedelta(minutes=360))
    assert logic.average_conditions(devices.nodes, NOW)[0] == 34.0


def test_reading_age_prefers_recorded_at() -> None:
    reading = models.Reading(20.0, 50.0, NOW - timedelta(minutes=30), 5)
    assert logic.reading_age_minutes(reading, NOW) == 30
    assert logic.reading_age_minutes(models.Reading(20.0, 50.0, None, 12), NOW) == 12
    assert logic.reading_age_minutes(None, NOW) is None
    assert not logic.is_reading_fresh(models.Reading(None, None, None, None), NOW)


def test_gateways_online() -> None:
    gws = _devices().gateways
    assert logic.gateways_online(gws) == 1
    late = models.Gateway(**{**{f: getattr(gws[0], f) for f in gws[0].__slots__}, "status": "late"})
    assert logic.gateways_online([gws[0], late]) == 1


# --- names ----------------------------------------------------------------------------------------------------------


def test_node_display_names() -> None:
    nodes = _devices().nodes
    names = {n.id: logic.node_display_name(n, nodes) for n in nodes}
    assert names[sd.NODE_A] == "Ruche 1 – Sonde A"  # two nodes in hive 1
    assert names[sd.NODE_B] == "Ruche 1 – Sonde B"
    assert names[sd.NODE_OUT] == "Extérieur"
    assert names[sd.TP_NODE] == "Ruche 2"  # single node in its hive


def test_several_outdoor_nodes_are_disambiguated() -> None:
    nodes = list(_devices().nodes)
    extra = models.Node(**{**{f: getattr(nodes[2], f) for f in nodes[2].__slots__}, "id": "x", "name": "Ext 2"})
    nodes.append(extra)
    assert logic.node_display_name(nodes[2], nodes) == "Extérieur – Sonde ext"


# --- mission window / open today -------------------------------------------------------------------------------------


def test_mission_window_within_server_max_range() -> None:
    date_from, date_to = logic.mission_window(NOW, TORONTO)
    assert (date_from, date_to) == ("2026-06-08", "2026-08-14")
    span = (date.fromisoformat(date_to) - date.fromisoformat(date_from)).days
    assert span == 67 <= 92


def test_mission_window_uses_apiary_day() -> None:
    late_utc = datetime(2026, 6, 16, 2, 30, tzinfo=UTC)  # still the 15th in Toronto
    assert logic.mission_window(late_utc, TORONTO)[0] == "2026-06-08"
    assert logic.mission_window(late_utc, UTC)[0] == "2026-06-09"


def test_end_of_today_is_local_midnight() -> None:
    end = logic.end_of_today(NOW, TORONTO)
    assert end == datetime(2026, 6, 16, 4, 0, tzinfo=UTC)


def test_end_of_today_across_dst_change() -> None:
    now = datetime(2026, 3, 8, 15, 0, tzinfo=UTC)  # DST starts that day in Toronto (23 h day)
    assert logic.end_of_today(now, TORONTO) == datetime(2026, 3, 9, 4, 0, tzinfo=UTC)


def test_open_missions_today() -> None:
    today = datetime(2026, 6, 15, 18, 0, tzinfo=UTC)
    missions = [
        _mission(id="a", starts_at=today),  # open, today
        _mission(id="b", starts_at=today - timedelta(days=3), status="in_progress"),  # overdue, open
        _mission(id="c", starts_at=datetime(2026, 6, 16, 4, 0, tzinfo=UTC)),  # tomorrow 00:00 local: not today
        _mission(id="d", starts_at=today, status="done"),
        _mission(id="e", starts_at=today, status="cancelled"),
        _mission(id="f", starts_at=today, status="blocked"),
        _mission(id="g", starts_at=today, status="review"),
        _mission(id="h", starts_at=today, completed_at=today),
        _mission(id="i", starts_at=None),
    ]
    assert logic.open_missions_today(missions, NOW, TORONTO) == 4


# --- calendar placement ---------------------------------------------------------------------------------------------


def test_event_all_day_when_bare_utc_midnight() -> None:
    m = _mission(starts_at=datetime(2026, 6, 20, 0, 0, tzinfo=UTC))
    times = logic.mission_event_times(m, TORONTO)
    assert times.all_day and times.start == date(2026, 6, 20) and times.end == date(2026, 6, 21)


def test_event_all_day_when_local_midnight() -> None:
    m = _mission(starts_at=datetime(2026, 6, 20, 4, 0, tzinfo=UTC))  # 00:00 in Toronto
    times = logic.mission_event_times(m, TORONTO)
    assert times.all_day and times.start == date(2026, 6, 20)


def test_event_with_estimate_is_timed() -> None:
    start = datetime(2026, 6, 20, 13, 0, tzinfo=UTC)
    times = logic.mission_event_times(_mission(starts_at=start, estimate_minutes=90), TORONTO)
    assert not times.all_day and times.end == start + timedelta(minutes=90)


def test_event_midnight_with_estimate_is_not_all_day() -> None:
    start = datetime(2026, 6, 20, 0, 0, tzinfo=UTC)
    assert not logic.mission_event_times(_mission(starts_at=start, estimate_minutes=30), TORONTO).all_day


def test_event_due_at_wins_over_estimate() -> None:
    start = datetime(2026, 6, 20, 13, 0, tzinfo=UTC)
    due = start + timedelta(hours=5)
    times = logic.mission_event_times(_mission(starts_at=start, due_at=due, estimate_minutes=30), TORONTO)
    assert times.end == due


def test_event_due_before_start_is_ignored() -> None:
    start = datetime(2026, 6, 20, 13, 0, tzinfo=UTC)
    times = logic.mission_event_times(_mission(starts_at=start, due_at=start - timedelta(hours=1)), TORONTO)
    assert times.end == start + timedelta(minutes=60)


def test_event_default_duration_and_no_start() -> None:
    start = datetime(2026, 6, 20, 13, 0, tzinfo=UTC)
    assert logic.mission_event_times(_mission(starts_at=start), TORONTO).end == start + timedelta(hours=1)
    assert logic.mission_event_times(_mission(starts_at=None), TORONTO) is None


def test_description_french_and_english() -> None:
    m = _mission(status="in_progress", priority="high", hive_count=3, assigned_to_you=True)
    fr = logic.format_mission_description(m, "fr-CA")
    assert fr.splitlines() == ["Statut: En cours", "Priorité: Haute", "Ruches: 3", "Assignée à vous"]
    en = logic.format_mission_description(m, "en")
    assert en.splitlines() == ["Status: In progress", "Priority: High", "Hives: 3", "Assigned to you"]
    assert logic.format_mission_description(_mission(), "fr") == "Statut: À faire"


# --- budget ---------------------------------------------------------------------------------------------------------


def test_estimate_daily_calls_single_apiary() -> None:
    # 144 polls + 48 mission refreshes + 24 apiary refreshes (hourly)
    assert logic.estimate_daily_calls(interval_min=10, sensor_apiaries=1, mission_apiaries=1) == 216


def test_effective_interval_unchanged_when_within_budget() -> None:
    assert logic.effective_scan_interval(10, sensor_apiaries=5, mission_apiaries=5) == 10  # 984 calls / day


def test_effective_interval_raised_for_many_apiaries() -> None:
    # 10 apiaries at 10 min = 1944 calls / day: raised to 15 min (1464 calls / day)
    interval = logic.effective_scan_interval(10, sensor_apiaries=10, mission_apiaries=10)
    assert interval == 15
    assert logic.estimate_daily_calls(interval_min=interval, sensor_apiaries=10, mission_apiaries=10) < 1500
    assert logic.estimate_daily_calls(interval_min=interval - 1, sensor_apiaries=10, mission_apiaries=10) >= 1500


def test_effective_interval_respects_larger_request() -> None:
    assert logic.effective_scan_interval(30, sensor_apiaries=1, mission_apiaries=1) == 30


def test_effective_interval_without_sensor_apiaries() -> None:
    assert logic.effective_scan_interval(10, sensor_apiaries=0, mission_apiaries=2) == 10


@pytest.mark.parametrize("apiaries", [1, 3, 8, 15, 30])
def test_budget_always_respected(apiaries: int) -> None:
    interval = logic.effective_scan_interval(5, sensor_apiaries=apiaries, mission_apiaries=apiaries)
    calls = logic.estimate_daily_calls(interval_min=interval, sensor_apiaries=apiaries, mission_apiaries=apiaries)
    assert calls < 1500 or interval >= 1440
