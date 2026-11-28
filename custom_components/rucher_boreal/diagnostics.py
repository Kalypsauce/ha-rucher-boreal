"""Diagnostics for Rucher Boréal (API key and every user-written name are redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_APIARY_IDS
from .coordinator import RucherBorealConfigEntry

# `base_url` is a legacy key some old entries may still carry (never read, redacted anyway).
TO_REDACT = {
    CONF_API_KEY,
    CONF_APIARY_IDS,
    "base_url",
    "unique_id",
    "entry_id",
    "id",
    "name",
    "title",
    "hive_name",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: RucherBorealConfigEntry) -> dict[str, Any]:
    """Return diagnostics: counts, flags, intervals and call counter (no secrets, no names)."""
    coordinator = entry.runtime_data
    apiaries: list[dict[str, Any]] = []
    for index, state in enumerate((coordinator.data.apiaries if coordinator.data else {}).values()):
        apiaries.append(
            {
                "index": index,
                "timezone": state.info.timezone,
                "role": state.info.role,
                "hive_count": state.info.hive_count,
                "sensors_enabled": state.sensors_enabled,
                "missions_enabled": state.missions_enabled,
                "gateways": len(state.devices.gateways),
                "nodes": len(state.devices.nodes),
                "nodes_by_usage": {
                    usage: sum(1 for n in state.devices.nodes if n.usage == usage)
                    for usage in ("inhive", "outdoor", "unused")
                },
                "missions_cached": len(state.missions),
                "devices_at": state.devices_at.isoformat() if state.devices_at else None,
                "missions_at": state.missions_at.isoformat() if state.missions_at else None,
            }
        )
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "endpoint": coordinator.client.endpoint,
        "requested_interval_min": coordinator.requested_interval_min,
        "effective_interval_min": coordinator.effective_interval_min,
        "calls_today_this_session": coordinator.client.calls_today,
        "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
        "last_update_success": coordinator.last_update_success,
        "apiaries": async_redact_data(apiaries, TO_REDACT),
    }
