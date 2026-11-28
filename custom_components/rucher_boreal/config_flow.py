"""Config, reauth and options flows of the Rucher Boréal integration.

Unique id: the Rucher Boréal API outputs carry no user id, so the unique id is the SHA-256 (first 32 hex chars) of the
sorted apiary ids visible to the key at setup. Two keys of the same account that see the same apiaries are therefore
refused as duplicates, a key restricted to other apiaries is a separate entry, and a rotated key keeps working
through reauth (which only requires the new key to see at least one apiary of the original set; the unique id is
never rewritten).
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import RucherBorealClient
from .const import (
    API_KEY_REGEX,
    CONF_API_KEY,
    CONF_APIARY_IDS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    INTEGRATION_VERSION,
    MAX_SCAN_INTERVAL_MIN,
    MIN_SCAN_INTERVAL_MIN,
)
from .coordinator import RucherBorealConfigEntry
from .exceptions import (
    RucherBorealAccessDeniedError,
    RucherBorealAuthError,
    RucherBorealConnectionError,
    RucherBorealPlanRequiredError,
    RucherBorealRateLimitedError,
    RucherBorealServiceDisabledError,
)

_LOGGER = logging.getLogger(__name__)

_KEY_RE = re.compile(API_KEY_REGEX)


def unique_id_from_apiaries(apiary_ids: list[str]) -> str:
    """Stable account fingerprint: hash of the sorted apiary ids."""
    digest = hashlib.sha256("|".join(sorted(apiary_ids)).encode()).hexdigest()
    return digest[:32]


def _key_selector() -> TextSelector:
    return TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off"))


class RucherBorealConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the user / reauth flows."""

    VERSION = 1

    async def _async_validate(self, api_key: str) -> tuple[list[str], str | None]:
        """Return (apiary ids, error key) after `initialize` + `list_apiaries`."""
        if not _KEY_RE.match(api_key):
            return [], "invalid_key_format"
        client = RucherBorealClient(async_get_clientsession(self.hass), api_key, INTEGRATION_VERSION)
        try:
            await client.async_initialize()
            apiaries = await client.async_list_apiaries()
        except RucherBorealAuthError:
            return [], "invalid_auth"
        except RucherBorealAccessDeniedError:
            return [], "access_disabled"
        except RucherBorealPlanRequiredError:
            return [], "plan_required"
        except RucherBorealRateLimitedError:
            return [], "rate_limited"
        except RucherBorealServiceDisabledError:
            return [], "service_disabled"
        except RucherBorealConnectionError:
            return [], "cannot_connect"
        except Exception as err:
            # Class name only: no traceback / message that could carry response content.
            _LOGGER.warning("Unexpected Rucher Boréal error during validation: %s", type(err).__name__)
            return [], "unknown"
        if not apiaries:
            return [], "no_apiaries"
        return [a.id for a in apiaries], None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """First step: the API key (the endpoint is a constant)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            apiary_ids, error = await self._async_validate(api_key)
            if error is None:
                await self.async_set_unique_id(unique_id_from_apiaries(apiary_ids))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Rucher Boréal",
                    data={CONF_API_KEY: api_key, CONF_APIARY_IDS: sorted(apiary_ids)},
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _key_selector()}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start the reauth flow after a 401 / 403."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a new key and check it belongs to the same account."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            apiary_ids, error = await self._async_validate(api_key)
            if error is None:
                known = set(entry.data.get(CONF_APIARY_IDS, []))
                if known and not known & set(apiary_ids):
                    return self.async_abort(reason="wrong_account")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_API_KEY: api_key})
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _key_selector()}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: RucherBorealConfigEntry) -> OptionsFlow:
        """Create the options flow."""
        return RucherBorealOptionsFlow()


class RucherBorealOptionsFlow(OptionsFlow):
    """Scan interval option (minutes, minimum 5; the integration may raise it to respect the daily call limit)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])})
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN)
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL_MIN,
                        max=MAX_SCAN_INTERVAL_MIN,
                        step=1,
                        unit_of_measurement="min",
                        mode=NumberSelectorMode.BOX,
                    )
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
