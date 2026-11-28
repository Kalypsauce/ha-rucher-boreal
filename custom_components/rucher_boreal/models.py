"""Typed views of the Rucher Boréal tool outputs and tolerant parsers (pure Python, unit-tested).

Field names follow `list_apiaries`, `list_devices` and `list_missions` of the server (apps/web/src/lib/mcp/tools).
Every user-written string lives under an `untrusted` object on the server; here it is only ever used as a display name.
Parsers never raise on missing / mistyped fields: they drop the row or fall back to None.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
import unicodedata

from .const import MAX_TEXT_LENGTH


def parse_dt(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp into an aware UTC datetime (None when absent or invalid)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    num = _num(value)
    return None if num is None else int(num)


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def clean_text(value: Any, max_length: int = MAX_TEXT_LENGTH) -> str | None:
    """Sanitise server-provided display text: drop control / format / surrogate / private-use characters.

    Removes C0 / C1 controls, zero-width characters, bidi overrides / isolates, BOM and line / paragraph separators
    (Unicode categories Cc, Cf, Cs, Co, Zl, Zp), turns other whitespace into a plain space, caps the length and
    returns None when nothing is left (callers then fall back to their default label).
    """
    if not isinstance(value, str):
        return None
    chars: list[str] = []
    for ch in value:
        if ch in {"\t", "\n", "\r"}:
            chars.append(" ")
            continue
        if unicodedata.category(ch) in {"Cc", "Cf", "Cs", "Co", "Zl", "Zp"}:
            continue
        chars.append(ch)
    cleaned = "".join(chars).strip()[:max_length].strip()
    return cleaned or None


def _untrusted_text(row: dict[str, Any], key: str) -> str | None:
    """User-written text (`untrusted` object on the server): display-only, always sanitised."""
    untrusted = row.get("untrusted")
    if not isinstance(untrusted, dict):
        return None
    value = untrusted.get(key)
    # The server sends `{"text": "...", "truncated": bool}` (lib/mcp/sanitize.ts SanitizedText); a bare string is accepted too.
    if isinstance(value, dict):
        value = value.get("text")
    return clean_text(value)


@dataclass(frozen=True, slots=True)
class Apiary:
    """One apiary (`list_apiaries`)."""

    id: str
    name: str
    timezone: str | None
    hive_count: int
    role: str | None


@dataclass(frozen=True, slots=True)
class Reading:
    """Latest temperature / humidity of a node with the time it was recorded."""

    temperature_c: float | None
    humidity_pct: float | None
    recorded_at: datetime | None
    age_minutes: int | None


@dataclass(frozen=True, slots=True)
class Gateway:
    """One gateway of `list_devices`."""

    id: str
    name: str
    status: str
    transport: str | None
    last_seen: datetime | None
    battery_voltage: float | None
    signal_kind: str | None
    signal_value: float | None
    nodes_heard: int | None
    firmware: str | None


@dataclass(frozen=True, slots=True)
class Node:
    """One sensor node of `list_devices` (BLE or third-party)."""

    id: str
    kind: str  # "ble" | "thirdparty"
    usage: str  # "inhive" | "outdoor" | "unused"
    name: str
    hive_id: str | None
    hive_name: str | None
    battery_voltage: float | None
    battery_percent: float | None
    last_seen: datetime | None
    link: str | None  # "alive" | "absent"
    rssi_dbm: float | None
    firmware: str | None
    latest: Reading | None


@dataclass(frozen=True, slots=True)
class Devices:
    """Parsed `list_devices` output."""

    gateways: tuple[Gateway, ...] = ()
    nodes: tuple[Node, ...] = ()


@dataclass(frozen=True, slots=True)
class Mission:
    """One mission of `list_missions`."""

    id: str
    title: str
    status: str
    priority: str | None
    kind: str | None
    starts_at: datetime | None
    due_at: datetime | None
    completed_at: datetime | None
    estimate_minutes: int | None
    hive_count: int
    assigned_to_you: bool


@dataclass(slots=True)
class MissionsPage:
    """One page of `list_missions`."""

    missions: list[Mission] = field(default_factory=list)
    next_cursor: str | None = None


def parse_apiaries(data: dict[str, Any]) -> list[Apiary]:
    """Parse the `list_apiaries` structured output."""
    out: list[Apiary] = []
    for row in data.get("apiaries") or []:
        if not isinstance(row, dict) or not _str(row.get("id")):
            continue
        out.append(
            Apiary(
                id=row["id"],
                name=_untrusted_text(row, "name") or "Rucher",
                timezone=_str(row.get("timezone")),
                hive_count=_int(row.get("hiveCount")) or 0,
                role=_str(row.get("role")),
            )
        )
    return out


def _parse_reading(row: Any) -> Reading | None:
    if not isinstance(row, dict):
        return None
    return Reading(
        temperature_c=_num(row.get("temperatureC")),
        humidity_pct=_num(row.get("humidityPct")),
        recorded_at=parse_dt(row.get("recordedAt")),
        age_minutes=_int(row.get("ageMinutes")),
    )


def _parse_gateway(row: dict[str, Any]) -> Gateway | None:
    gateway_id = _str(row.get("id"))
    if not gateway_id:
        return None
    signal = row.get("signal") if isinstance(row.get("signal"), dict) else {}
    return Gateway(
        id=gateway_id,
        name=_untrusted_text(row, "name") or "Passerelle",
        status=_str(row.get("status")) or "late",
        transport=_str(row.get("transport")),
        last_seen=parse_dt(row.get("lastSeenAt")),
        battery_voltage=_num(row.get("batteryVoltage")),
        signal_kind=_str(signal.get("kind")),
        signal_value=_num(signal.get("value")),
        nodes_heard=_int(row.get("nodesHeard")),
        firmware=clean_text(row.get("firmwareVersion")),
    )


def _parse_node(row: dict[str, Any]) -> Node | None:
    node_id = _str(row.get("id"))
    if not node_id:
        return None
    hive = row.get("hive") if isinstance(row.get("hive"), dict) else None
    return Node(
        id=node_id,
        kind="thirdparty" if row.get("kind") == "thirdparty" else "ble",
        usage=_str(row.get("usage")) or "inhive",
        name=_untrusted_text(row, "name") or "Capteur",
        hive_id=_str(hive.get("id")) if hive else None,
        hive_name=_untrusted_text(hive, "name") if hive else None,
        battery_voltage=_num(row.get("batteryVoltage")),
        battery_percent=_num(row.get("batteryPercent")),
        last_seen=parse_dt(row.get("lastSeenAt")),
        link=_str(row.get("link")),
        rssi_dbm=_num(row.get("lastRssiDbm")),
        firmware=clean_text(row.get("firmwareVersion")),
        latest=_parse_reading(row.get("latest")),
    )


def parse_devices(data: dict[str, Any]) -> Devices:
    """Parse the `list_devices` structured output."""
    gateways = [g for row in data.get("gateways") or [] if isinstance(row, dict) and (g := _parse_gateway(row))]
    nodes = [n for row in data.get("nodes") or [] if isinstance(row, dict) and (n := _parse_node(row))]
    return Devices(gateways=tuple(gateways), nodes=tuple(nodes))


def parse_missions_page(data: dict[str, Any]) -> MissionsPage:
    """Parse one `list_missions` page."""
    page = MissionsPage(next_cursor=_str(data.get("nextCursor")))
    for row in data.get("missions") or []:
        if not isinstance(row, dict) or not _str(row.get("id")):
            continue
        page.missions.append(
            Mission(
                id=row["id"],
                title=_untrusted_text(row, "title") or "Mission",
                status=_str(row.get("status")) or "todo",
                priority=_str(row.get("priority")),
                kind=_str(row.get("kind")),
                starts_at=parse_dt(row.get("startsAt")),
                due_at=parse_dt(row.get("dueAt")),
                completed_at=parse_dt(row.get("completedAt")),
                estimate_minutes=_int(row.get("estimateMinutes")),
                hive_count=_int(row.get("hiveCount")) or 0,
                assigned_to_you=row.get("assignedToYou") is True,
            )
        )
    return page
