"""Data coordinator of the Rucher Boréal integration.

One coordinator polls the cloud with a strict call budget (server limit: 60 calls / minute, 2000 / day per key):
- `list_apiaries` at setup and every hour (new apiaries show up within the hour);
- `list_devices` per apiary on every poll (nodes already carry their latest T / H and hive);
- `list_missions` per apiary every 30 min (calendar window today - 7 days .. today + 60 days, paged).
Areas the key was not granted (`AREA_NOT_ALLOWED`) are skipped for the rest of the entry's life. The effective poll
interval is raised automatically so the estimated daily calls stay below `DAILY_CALL_BUDGET`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import RucherBorealClient
from .const import (
    APIARIES_REFRESH,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    ISSUE_PLAN_REQUIRED,
    MIN_SCAN_INTERVAL_MIN,
    MISSIONS_REFRESH,
    STALE_DATA_MAX_AGE,
)
from .exceptions import (
    RucherBorealAccessDeniedError,
    RucherBorealAreaNotAllowedError,
    RucherBorealAuthError,
    RucherBorealConnectionError,
    RucherBorealError,
    RucherBorealNotFoundError,
    RucherBorealPlanRequiredError,
    RucherBorealRateLimitedError,
    RucherBorealServiceDisabledError,
    RucherBorealToolError,
)
from .logic import apiary_tz, effective_scan_interval, mission_window, node_display_name
from .models import Apiary, Devices, Mission

_LOGGER = logging.getLogger(__name__)

type RucherBorealConfigEntry = ConfigEntry[RucherBorealCoordinator]


@dataclass(slots=True)
class ApiaryData:
    """Everything known about one apiary."""

    info: Apiary
    devices: Devices = field(default_factory=Devices)
    missions: list[Mission] = field(default_factory=list)
    devices_at: datetime | None = None
    missions_at: datetime | None = None
    sensors_enabled: bool = True
    missions_enabled: bool = True


@dataclass(slots=True)
class RucherBorealData:
    """Snapshot served to the entities."""

    apiaries: dict[str, ApiaryData] = field(default_factory=dict)


def _issue_id(entry: ConfigEntry) -> str:
    return f"{ISSUE_PLAN_REQUIRED}_{entry.entry_id}"


class RucherBorealCoordinator(DataUpdateCoordinator[RucherBorealData]):
    """Polls Rucher Boréal and keeps the last good data across transient failures."""

    config_entry: RucherBorealConfigEntry

    def __init__(self, hass: HomeAssistant, entry: RucherBorealConfigEntry, client: RucherBorealClient) -> None:
        self.client = client
        self.requested_interval_min = max(
            MIN_SCAN_INTERVAL_MIN, int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN))
        )
        self.effective_interval_min = self.requested_interval_min
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=self.requested_interval_min),
        )
        self._apiaries: dict[str, ApiaryData] = {}
        self._apiaries_at: datetime | None = None
        self._force_apiaries_refresh = False
        self.last_success: datetime | None = None

    # ------------------------------------------------------------------ helpers

    @property
    def is_data_usable(self) -> bool:
        """True while we hold data younger than `STALE_DATA_MAX_AGE` (transient failures keep serving it)."""
        return self.last_success is not None and dt_util.utcnow() - self.last_success <= STALE_DATA_MAX_AGE

    def _translate(self, err: RucherBorealError) -> Exception:
        """Map a client error to the Home Assistant exception the update machinery understands."""
        if isinstance(err, RucherBorealAuthError):
            return ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_expired" if err.expired else "auth_invalid"
            )
        if isinstance(err, RucherBorealAccessDeniedError):
            key = "access_disabled" if err.code == "MCP_NOT_ENABLED" else "no_permission"
            return ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key=key)
        if isinstance(err, RucherBorealPlanRequiredError):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                _issue_id(self.config_entry),
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=ISSUE_PLAN_REQUIRED,
            )
            return UpdateFailed(translation_domain=DOMAIN, translation_key="plan_required")
        if isinstance(err, RucherBorealRateLimitedError):
            return UpdateFailed(translation_domain=DOMAIN, translation_key="rate_limited")
        if isinstance(err, RucherBorealServiceDisabledError):
            return UpdateFailed(translation_domain=DOMAIN, translation_key="service_disabled")
        if isinstance(err, RucherBorealConnectionError):
            return UpdateFailed(translation_domain=DOMAIN, translation_key="cannot_connect")
        # Only the (fixed) class name of our own exception types: never str(err) (could carry server text).
        return UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="unknown",
            translation_placeholders={"error": type(err).__name__},
        )

    # ------------------------------------------------------------------ DataUpdateCoordinator

    async def _async_setup(self) -> None:
        """Register the client (`initialize`) and the tool catalog (`tools/list`) server-side, once."""
        try:
            await self.client.async_initialize()
            await self.client.async_list_tools()
        except RucherBorealError as err:
            raise self._translate(err) from None  # drop the chain: never log the original message

    async def _async_update_data(self) -> RucherBorealData:
        now = dt_util.utcnow()
        try:
            await self._refresh(now)
        except RucherBorealError as err:
            raise self._translate(err) from None  # drop the chain: never log the original message
        self.last_success = now
        ir.async_delete_issue(self.hass, DOMAIN, _issue_id(self.config_entry))
        self._sync_device_registry()
        return RucherBorealData(apiaries=dict(self._apiaries))

    async def _refresh(self, now: datetime) -> None:
        if self._force_apiaries_refresh or self._apiaries_at is None or now - self._apiaries_at >= APIARIES_REFRESH:
            await self._refresh_apiaries(now)

        failures = 0
        for state in list(self._apiaries.values()):
            try:
                await self._refresh_apiary(state, now)
            except RucherBorealNotFoundError:
                _LOGGER.debug("An apiary is no longer accessible; refreshing the apiary list")
                self._force_apiaries_refresh = True
                failures += 1
            except RucherBorealToolError as err:
                _LOGGER.warning("Rucher Boréal tool error for an apiary: %s", err.code)
                failures += 1
        if self._apiaries and failures == len(self._apiaries):
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="cannot_connect")
        self._adjust_interval()

    async def _refresh_apiaries(self, now: datetime) -> None:
        fresh = await self.client.async_list_apiaries()
        ids = {a.id for a in fresh}
        for apiary in fresh:
            existing = self._apiaries.get(apiary.id)
            if existing is None:
                self._apiaries[apiary.id] = ApiaryData(info=apiary)
            else:
                existing.info = apiary
        for gone in set(self._apiaries) - ids:
            del self._apiaries[gone]
        self._apiaries_at = now
        self._force_apiaries_refresh = False

    async def _refresh_apiary(self, state: ApiaryData, now: datetime) -> None:
        apiary_id = state.info.id
        if state.sensors_enabled:
            try:
                state.devices = await self.client.async_list_devices(apiary_id)
                state.devices_at = now
            except RucherBorealAreaNotAllowedError:
                state.sensors_enabled = False
                _LOGGER.info("The API key has no access to the sensors area: no sensor entities for an apiary")
        if state.missions_enabled and (
            state.missions_at is None or now - state.missions_at >= MISSIONS_REFRESH - timedelta(minutes=1)
        ):
            date_from, date_to = mission_window(now, apiary_tz(state.info.timezone))
            try:
                state.missions = await self.client.async_list_missions(apiary_id, date_from, date_to)
                state.missions_at = now
            except RucherBorealAreaNotAllowedError:
                state.missions_enabled = False
                _LOGGER.info("The API key has no access to the missions area: no mission entities for an apiary")

    def _adjust_interval(self) -> None:
        """Raise the poll interval when the estimated daily calls would exceed the budget."""
        sensors = sum(1 for a in self._apiaries.values() if a.sensors_enabled)
        missions = sum(1 for a in self._apiaries.values() if a.missions_enabled)
        effective = effective_scan_interval(
            self.requested_interval_min, sensor_apiaries=sensors, mission_apiaries=missions
        )
        if effective != self.effective_interval_min:
            if effective > self.requested_interval_min:
                _LOGGER.warning(
                    "Polling every %s min instead of %s min to stay under the Rucher Boréal daily call limit "
                    "(%s apiaries)",
                    effective,
                    self.requested_interval_min,
                    len(self._apiaries),
                )
            self.effective_interval_min = effective
        self.update_interval = timedelta(minutes=effective)

    @callback
    def _sync_device_registry(self) -> None:
        """Rename / update firmware of known devices and detach devices that disappeared from the account."""
        expected: dict[str, tuple[str, str | None]] = {}
        for apiary in self._apiaries.values():
            expected[f"apiary_{apiary.info.id}"] = (apiary.info.name, None)
            for gateway in apiary.devices.gateways:
                expected[f"gateway_{gateway.id}"] = (gateway.name, gateway.firmware)
            for node in apiary.devices.nodes:
                if node.usage != "unused":
                    expected[f"node_{node.id}"] = (node_display_name(node, apiary.devices.nodes), node.firmware)
        registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        for device in dr.async_entries_for_config_entry(registry, entry_id):
            key = next((ident for domain, ident in device.identifiers if domain == DOMAIN), None)
            if key is None:
                continue
            if key not in expected:
                registry.async_update_device(device.id, remove_config_entry_id=entry_id)
                continue
            name, firmware = expected[key]
            if device.name != name or (firmware is not None and device.sw_version != firmware):
                registry.async_update_device(
                    device.id, name=name, sw_version=firmware if firmware is not None else device.sw_version
                )
