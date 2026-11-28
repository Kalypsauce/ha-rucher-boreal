"""The Rucher Boréal integration: read-only hive monitoring (sensors, gateways, missions) over the MCP API."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RucherBorealClient
from .const import CONF_API_KEY, INTEGRATION_VERSION
from .coordinator import RucherBorealConfigEntry, RucherBorealCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: RucherBorealConfigEntry) -> bool:
    """Set up Rucher Boréal from a config entry."""
    client = RucherBorealClient(
        async_get_clientsession(hass),
        entry.data[CONF_API_KEY],
        INTEGRATION_VERSION,  # a legacy `base_url` in entry.data is deliberately never read
    )
    coordinator = RucherBorealCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RucherBorealConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_on_update(hass: HomeAssistant, entry: RucherBorealConfigEntry) -> None:
    """Reload when options (scan interval) change."""
    await hass.config_entries.async_reload(entry.entry_id)
