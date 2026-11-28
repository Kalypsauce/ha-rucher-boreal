"""Pure computations of the integration: averages, mission windows / calendar times, device names, call budget.

No Home Assistant import so everything here is unit-tested with plain pytest.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import math
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .const import (
    APIARIES_REFRESH,
    DAILY_CALL_BUDGET,
    DEFAULT_EVENT_MINUTES,
    MAX_SCAN_INTERVAL_MIN,
    MISSIONS_FUTURE_DAYS,
    MISSIONS_PAST_DAYS,
    OPEN_MISSION_STATUSES,
    OUTDOOR_NAME,
    READING_MAX_AGE_MIN,
)
from .models import Gateway, Mission, Node, Reading


def apiary_tz(name: str | None) -> tzinfo:
    """Return the apiary time zone, UTC when unknown."""
    if name:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            pass
    return UTC


# --- readings -------------------------------------------------------------------------------------------------------


def reading_age_minutes(reading: Reading | None, now: datetime) -> float | None:
    """Age of a reading in minutes, from `recorded_at` when known, else the age reported by the server."""
    if reading is None:
        return None
    if reading.recorded_at is not None:
        return max(0.0, (now - reading.recorded_at).total_seconds() / 60)
    return float(reading.age_minutes) if reading.age_minutes is not None else None


def is_reading_fresh(reading: Reading | None, now: datetime) -> bool:
    """True when the reading is at most `READING_MAX_AGE_MIN` old."""
    age = reading_age_minutes(reading, now)
    return age is not None and age <= READING_MAX_AGE_MIN


def average_conditions(nodes: tuple[Node, ...] | list[Node], now: datetime) -> tuple[float | None, float | None]:
    """Mean temperature / humidity of the fresh readings of in-hive nodes (outdoor and unused nodes excluded)."""
    temps: list[float] = []
    hums: list[float] = []
    for node in nodes:
        if node.usage != "inhive" or node.latest is None or not is_reading_fresh(node.latest, now):
            continue
        if node.latest.temperature_c is not None:
            temps.append(node.latest.temperature_c)
        if node.latest.humidity_pct is not None:
            hums.append(node.latest.humidity_pct)
    avg_t = round(sum(temps) / len(temps), 1) if temps else None
    avg_h = round(sum(hums) / len(hums), 1) if hums else None
    return avg_t, avg_h


def gateways_online(gateways: tuple[Gateway, ...] | list[Gateway]) -> int:
    """Number of gateways whose status is `online`."""
    return sum(1 for g in gateways if g.status == "online")


def node_display_name(node: Node, nodes: tuple[Node, ...] | list[Node]) -> str:
    """Device name of a node: hive name (+ node name when the hive has several nodes), `Extérieur` for outdoor ones."""
    if node.usage == "outdoor":
        outdoor = [n for n in nodes if n.usage == "outdoor"]
        return f"{OUTDOOR_NAME} – {node.name}" if len(outdoor) > 1 else OUTDOOR_NAME
    if node.hive_id and node.hive_name:
        siblings = [n for n in nodes if n.usage == "inhive" and n.hive_id == node.hive_id]
        return f"{node.hive_name} – {node.name}" if len(siblings) > 1 else node.hive_name
    return node.name


# --- missions -------------------------------------------------------------------------------------------------------


def local_today(now: datetime, tz: tzinfo) -> date:
    """Calendar day of `now` in the apiary time zone."""
    return now.astimezone(tz).date()


def mission_window(now: datetime, tz: tzinfo) -> tuple[str, str]:
    """ISO dates (from, to) of the mission fetch window: today - 7 days .. today + 60 days (67 days <= 92 max)."""
    today = local_today(now, tz)
    return (
        (today - timedelta(days=MISSIONS_PAST_DAYS)).isoformat(),
        (today + timedelta(days=MISSIONS_FUTURE_DAYS)).isoformat(),
    )


def end_of_today(now: datetime, tz: tzinfo) -> datetime:
    """Exclusive end of the current local day (next local midnight), as an aware datetime."""
    tomorrow = local_today(now, tz) + timedelta(days=1)
    return datetime.combine(tomorrow, time.min, tzinfo=tz)


def is_open_today(mission: Mission, now: datetime, tz: tzinfo) -> bool:
    """Open mission (todo / in_progress / blocked / review, not completed) that has started by the end of today."""
    if mission.status not in OPEN_MISSION_STATUSES or mission.completed_at is not None:
        return False
    return mission.starts_at is not None and mission.starts_at < end_of_today(now, tz)


def open_missions_today(missions: list[Mission] | tuple[Mission, ...], now: datetime, tz: tzinfo) -> int:
    """Count of `is_open_today` missions."""
    return sum(1 for m in missions if is_open_today(m, now, tz))


@dataclass(frozen=True, slots=True)
class EventTimes:
    """Calendar placement of a mission; `start` / `end` are dates for all-day events, datetimes otherwise."""

    start: date | datetime
    end: date | datetime
    all_day: bool


def mission_event_times(mission: Mission, tz: tzinfo) -> EventTimes | None:
    """Calendar placement of a mission (None without `starts_at`).

    End = `due_at` when after the start, else start + estimate, else one hour. A mission that only has a date-like
    midnight start (UTC or local) and neither `due_at` nor estimate is an all-day event.
    """
    start = mission.starts_at
    if start is None:
        return None
    local = start.astimezone(tz)
    if mission.due_at is None and mission.estimate_minutes is None:
        if start.time() == time.min:  # stored as a bare date in UTC
            day = start.date()
            return EventTimes(day, day + timedelta(days=1), True)
        if local.time() == time.min:
            day = local.date()
            return EventTimes(day, day + timedelta(days=1), True)
    if mission.due_at is not None and mission.due_at > start:
        end = mission.due_at
    elif mission.estimate_minutes:
        end = start + timedelta(minutes=mission.estimate_minutes)
    else:
        end = start + timedelta(minutes=DEFAULT_EVENT_MINUTES)
    return EventTimes(start, end.astimezone(UTC), False)


_STATUS_LABELS = {
    "fr": {
        "todo": "À faire",
        "in_progress": "En cours",
        "blocked": "Bloquée",
        "review": "À réviser",
        "done": "Terminée",
        "cancelled": "Annulée",
    },
    "en": {
        "todo": "To do",
        "in_progress": "In progress",
        "blocked": "Blocked",
        "review": "In review",
        "done": "Done",
        "cancelled": "Cancelled",
    },
}
_PRIORITY_LABELS = {
    "fr": {"low": "Basse", "normal": "Normale", "medium": "Moyenne", "high": "Haute", "urgent": "Urgente"},
    "en": {"low": "Low", "normal": "Normal", "medium": "Medium", "high": "High", "urgent": "Urgent"},
}


def format_mission_description(mission: Mission, language: str = "fr") -> str:
    """Multi-line calendar description: status, priority, hive count, « assignée à vous ».

    Privacy: never mention who else is assigned or any other person; « assignée à vous » is the only person-related
    text allowed (the server only exposes a boolean `assignedToYou`).
    """
    lang = "fr" if language.lower().startswith("fr") else "en"
    status = _STATUS_LABELS[lang].get(mission.status, mission.status)
    lines = [f"{'Statut' if lang == 'fr' else 'Status'}: {status}"]
    if mission.priority:
        label = _PRIORITY_LABELS[lang].get(mission.priority, mission.priority)
        lines.append(f"{'Priorité' if lang == 'fr' else 'Priority'}: {label}")
    if mission.hive_count:
        if lang == "fr":
            lines.append(f"Ruches: {mission.hive_count}")
        else:
            lines.append(f"Hives: {mission.hive_count}")
    if mission.assigned_to_you:
        lines.append("Assignée à vous" if lang == "fr" else "Assigned to you")
    return "\n".join(lines)


# --- call budget ----------------------------------------------------------------------------------------------------


def estimate_daily_calls(
    *,
    interval_min: int,
    sensor_apiaries: int,
    mission_apiaries: int,
    apiaries_refresh_hours: float = APIARIES_REFRESH.total_seconds() / 3600,
    missions_refresh_min: int = 30,
    mission_pages: int = 1,
) -> int:
    """Estimated `tools/call` requests per day (initialize / tools/list are not rate limited)."""
    polls = math.ceil(1440 / interval_min) * sensor_apiaries
    missions = math.ceil(1440 / missions_refresh_min) * mission_apiaries * mission_pages
    apiaries = math.ceil(24 / apiaries_refresh_hours)
    return polls + missions + apiaries


def effective_scan_interval(
    requested_min: int,
    *,
    sensor_apiaries: int,
    mission_apiaries: int,
    budget: int = DAILY_CALL_BUDGET,
    mission_pages: int = 1,
) -> int:
    """Smallest interval >= `requested_min` for which the estimated daily calls stay strictly below `budget`."""
    interval = max(1, requested_min)
    while interval < MAX_SCAN_INTERVAL_MIN * 12:  # hard cap: 24 h
        calls = estimate_daily_calls(
            interval_min=interval,
            sensor_apiaries=sensor_apiaries,
            mission_apiaries=mission_apiaries,
            mission_pages=mission_pages,
        )
        if calls < budget:
            return interval
        interval += 1
    return interval
