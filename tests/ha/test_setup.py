"""Setup / entities / failure handling tests (need pytest-homeassistant-custom-component on a POSIX host)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
import sample_data as sd

from custom_components.rucher_boreal.const import CONF_API_KEY, DOMAIN
from custom_components.rucher_boreal.exceptions import (
    RucherBorealAreaNotAllowedError,
    RucherBorealAuthError,
    RucherBorealRateLimitedError,
    RucherBorealServerError,
)


def _entry() -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, unique_id="u", data={CONF_API_KEY: sd.API_KEY})


async def test_setup_creates_entities(hass: HomeAssistant, mock_client) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    mock_client["init"].assert_awaited_once()
    mock_client["tools"].assert_awaited_once()
    unique_ids = {e.unique_id for e in er.async_get(hass).entities.values()}
    assert f"{sd.APIARY_ID}_avg_temperature" in unique_ids
    assert f"{sd.APIARY_ID}_missions_calendar" in unique_ids
    assert f"{sd.GATEWAY_ID}_connectivity" in unique_ids
    assert f"{sd.NODE_A}_temperature" in unique_ids
    assert f"{sd.TP_NODE}_battery_level" in unique_ids
    assert f"{sd.NODE_A}_battery_level" not in unique_ids
    assert f"{sd.NODE_UNUSED}_temperature" not in unique_ids


async def test_auth_failure_starts_reauth(hass: HomeAssistant, mock_client) -> None:
    mock_client["apiaries"].side_effect = RucherBorealAuthError()
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(flow["context"]["source"] == "reauth" for flow in hass.config_entries.flow.async_progress())


async def test_rate_limit_at_setup_retries(hass: HomeAssistant, mock_client) -> None:
    mock_client["apiaries"].side_effect = RucherBorealRateLimitedError(60)
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_sensors_area_not_allowed_skips_sensor_entities(hass: HomeAssistant, mock_client) -> None:
    mock_client["devices"].side_effect = RucherBorealAreaNotAllowedError("AREA_NOT_ALLOWED")
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    unique_ids = {e.unique_id for e in er.async_get(hass).entities.values()}
    assert f"{sd.APIARY_ID}_hive_count" in unique_ids
    assert f"{sd.APIARY_ID}_avg_temperature" not in unique_ids
    assert f"{sd.NODE_A}_temperature" not in unique_ids


async def test_legacy_base_url_in_entry_data_is_ignored(hass: HomeAssistant, mock_client) -> None:
    """An old entry carrying a `base_url` must still talk to the constant https endpoint only."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="u", data={CONF_API_KEY: sd.API_KEY, "base_url": "http://evil.example.org"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.client.endpoint == "https://rucherboreal.com/api/mcp"
    assert sd.API_KEY not in repr(entry.runtime_data.client)


async def test_unknown_error_does_not_leak_message(hass: HomeAssistant, mock_client, caplog) -> None:
    mock_client["apiaries"].side_effect = RucherBorealServerError("Ruche secrète " + sd.API_KEY)
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert "secrète" not in caplog.text
    assert sd.API_KEY not in caplog.text
    assert "RucherBorealServerError" in caplog.text
