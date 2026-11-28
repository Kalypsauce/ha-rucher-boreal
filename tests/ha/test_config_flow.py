"""Config flow tests (need pytest-homeassistant-custom-component on a POSIX host)."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import sample_data as sd

from custom_components.rucher_boreal.config_flow import unique_id_from_apiaries
from custom_components.rucher_boreal.const import CONF_API_KEY, CONF_APIARY_IDS, DOMAIN
from custom_components.rucher_boreal.exceptions import (
    RucherBorealAccessDeniedError,
    RucherBorealAuthError,
    RucherBorealConnectionError,
    RucherBorealPlanRequiredError,
)

OLD_KEY = "rb_live_" + "B" * 43


def test_unique_id_is_order_independent() -> None:
    assert unique_id_from_apiaries(["b", "a"]) == unique_id_from_apiaries(["a", "b"])
    assert unique_id_from_apiaries(["a"]) != unique_id_from_apiaries(["a", "b"])


async def test_user_flow_creates_entry(hass: HomeAssistant, mock_client) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.rucher_boreal.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: sd.API_KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_API_KEY] == sd.API_KEY
    assert result["data"][CONF_APIARY_IDS] == [sd.APIARY_ID]


async def test_user_flow_rejects_bad_format(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "nope"})
    assert result["errors"] == {"base": "invalid_key_format"}


@pytest.mark.parametrize(
    ("exc", "error"),
    [
        (RucherBorealAuthError(), "invalid_auth"),
        (RucherBorealAccessDeniedError("MCP_NOT_ENABLED"), "access_disabled"),
        (RucherBorealPlanRequiredError("PLAN_REQUIRED"), "plan_required"),
        (RucherBorealConnectionError("timeout"), "cannot_connect"),
    ],
)
async def test_user_flow_errors(hass: HomeAssistant, mock_client, exc: Exception, error: str) -> None:
    mock_client["apiaries"].side_effect = exc
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: sd.API_KEY})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_duplicate_account_is_aborted(hass: HomeAssistant, mock_client) -> None:
    MockConfigEntry(
        domain=DOMAIN,
        unique_id=unique_id_from_apiaries([sd.APIARY_ID]),
        data={CONF_API_KEY: OLD_KEY, CONF_APIARY_IDS: [sd.APIARY_ID]},
    ).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: sd.API_KEY})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_updates_key(hass: HomeAssistant, mock_client) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=unique_id_from_apiaries([sd.APIARY_ID]),
        data={CONF_API_KEY: OLD_KEY, CONF_APIARY_IDS: [sd.APIARY_ID]},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.rucher_boreal.async_setup_entry", return_value=True):
        result = await entry.start_reauth_flow(hass)
        assert result["step_id"] == "reauth_confirm"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: sd.API_KEY})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == sd.API_KEY


async def test_reauth_wrong_account(hass: HomeAssistant, mock_client) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="x",
        data={CONF_API_KEY: OLD_KEY, CONF_APIARY_IDS: ["other"]},
    )
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: sd.API_KEY})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"


@pytest.mark.parametrize("key", ["nope", "", "rb_live_short", "rb_test_" + "A" * 43, "rb_live_" + "A" * 44, " " * 3])
async def test_malformed_key_makes_no_request(hass: HomeAssistant, mock_client, key: str) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: key})
    assert result["errors"] == {"base": "invalid_key_format"}
    mock_client["init"].assert_not_called()
    mock_client["apiaries"].assert_not_called()


async def test_user_form_has_no_base_url_field(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER, "show_advanced_options": True}
    )
    assert [str(k) for k in result["data_schema"].schema] == [CONF_API_KEY]


async def test_unexpected_error_is_logged_without_details(hass: HomeAssistant, mock_client, caplog) -> None:
    mock_client["apiaries"].side_effect = RuntimeError(f"secret body {sd.API_KEY}")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: sd.API_KEY})
    assert result["errors"] == {"base": "unknown"}
    assert sd.API_KEY not in caplog.text
    assert "secret body" not in caplog.text
    assert "RuntimeError" in caplog.text
