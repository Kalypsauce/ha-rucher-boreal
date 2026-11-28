"""Sensors: apiary summaries, gateway telemetry and per-node temperature / humidity / battery / RSSI / last seen."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .coordinator import ApiaryData, RucherBorealConfigEntry, RucherBorealCoordinator
from .entity import ApiaryEntity, GatewayEntity, NodeEntity, async_setup_dynamic
from .logic import (
    apiary_tz,
    average_conditions,
    gateways_online,
    is_reading_fresh,
    open_missions_today,
    reading_age_minutes,
)
from .models import Gateway, Node

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ApiarySensorDescription(SensorEntityDescription):
    """Apiary-level summary sensor."""

    value_fn: Callable[[ApiaryData, datetime], StateType]
    requires: str | None = None  # "sensors" | "missions" | None


@dataclass(frozen=True, kw_only=True)
class GatewaySensorDescription(SensorEntityDescription):
    """Gateway sensor."""

    value_fn: Callable[[Gateway], StateType | datetime]


@dataclass(frozen=True, kw_only=True)
class NodeSensorDescription(SensorEntityDescription):
    """Node sensor."""

    value_fn: Callable[[Node], StateType | datetime]
    applies_fn: Callable[[Node], bool] = lambda node: True
    stale_unavailable: bool = False


APIARY_SENSORS: tuple[ApiarySensorDescription, ...] = (
    ApiarySensorDescription(
        key="avg_temperature",
        translation_key="avg_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        requires="sensors",
        value_fn=lambda a, now: average_conditions(a.devices.nodes, now)[0],
    ),
    ApiarySensorDescription(
        key="avg_humidity",
        translation_key="avg_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        requires="sensors",
        value_fn=lambda a, now: average_conditions(a.devices.nodes, now)[1],
    ),
    ApiarySensorDescription(
        key="hive_count",
        translation_key="hive_count",
        icon="mdi:beehive-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda a, now: a.info.hive_count,
    ),
    ApiarySensorDescription(
        key="open_missions_today",
        translation_key="open_missions_today",
        icon="mdi:clipboard-check-outline",
        state_class=SensorStateClass.MEASUREMENT,
        requires="missions",
        value_fn=lambda a, now: open_missions_today(a.missions, now, apiary_tz(a.info.timezone)),
    ),
    ApiarySensorDescription(
        key="gateways_online",
        translation_key="gateways_online",
        icon="mdi:router-wireless",
        state_class=SensorStateClass.MEASUREMENT,
        requires="sensors",
        value_fn=lambda a, now: gateways_online(a.devices.gateways),
    ),
)

GATEWAY_SENSORS: tuple[GatewaySensorDescription, ...] = (
    GatewaySensorDescription(
        key="battery",
        translation_key="battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda g: g.battery_voltage,
    ),
    GatewaySensorDescription(
        key="signal",
        translation_key="signal",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda g: g.signal_value,
    ),
    GatewaySensorDescription(
        key="nodes_heard",
        translation_key="nodes_heard",
        icon="mdi:access-point-network",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda g: g.nodes_heard,
    ),
    GatewaySensorDescription(
        key="last_seen",
        translation_key="last_seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda g: g.last_seen,
    ),
)

NODE_SENSORS: tuple[NodeSensorDescription, ...] = (
    NodeSensorDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        stale_unavailable=True,
        value_fn=lambda n: n.latest.temperature_c if n.latest else None,
    ),
    NodeSensorDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        stale_unavailable=True,
        value_fn=lambda n: n.latest.humidity_pct if n.latest else None,
    ),
    NodeSensorDescription(
        key="battery_voltage",
        translation_key="battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        applies_fn=lambda n: n.kind == "ble",
        value_fn=lambda n: n.battery_voltage,
    ),
    NodeSensorDescription(
        key="battery_level",
        translation_key="battery_level",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        applies_fn=lambda n: n.kind == "thirdparty",
        value_fn=lambda n: n.battery_percent,
    ),
    NodeSensorDescription(
        key="rssi",
        translation_key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda n: n.rssi_dbm,
    ),
    NodeSensorDescription(
        key="last_seen",
        translation_key="last_seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda n: n.last_seen,
    ),
)


class ApiarySensor(ApiaryEntity, SensorEntity):
    """Summary sensor of an apiary."""

    entity_description: ApiarySensorDescription

    def __init__(
        self, coordinator: RucherBorealCoordinator, apiary_id: str, description: ApiarySensorDescription
    ) -> None:
        super().__init__(coordinator, apiary_id)
        self.entity_description = description
        self._attr_unique_id = f"{apiary_id}_{description.key}"

    @property
    def native_value(self) -> StateType:
        """Value computed from the cached data."""
        apiary = self._apiary
        return self.entity_description.value_fn(apiary, dt_util.utcnow()) if apiary else None


class GatewaySensor(GatewayEntity, SensorEntity):
    """Telemetry sensor of a gateway."""

    entity_description: GatewaySensorDescription

    def __init__(
        self,
        coordinator: RucherBorealCoordinator,
        apiary_id: str,
        gateway: Gateway,
        description: GatewaySensorDescription,
    ) -> None:
        super().__init__(coordinator, apiary_id, gateway)
        self.entity_description = description
        self._attr_unique_id = f"{gateway.id}_{description.key}"

    @property
    def native_value(self) -> StateType | datetime:
        """Value of the gateway field."""
        gateway = self._gateway
        return self.entity_description.value_fn(gateway) if gateway else None


class GatewaySignalSensor(GatewaySensor):
    """Gateway signal: dBm for WiFi (RSSI), unitless CSQ (0-31) for cellular gateways."""

    @property
    def native_unit_of_measurement(self) -> str | None:
        """dBm when the gateway reports WiFi RSSI, none for the cellular CSQ index."""
        gateway = self._gateway
        return SIGNAL_STRENGTH_DECIBELS_MILLIWATT if gateway and gateway.signal_kind == "wifi_rssi_dbm" else None

    @property
    def device_class(self) -> SensorDeviceClass | None:
        """Signal strength only makes sense with dBm."""
        return SensorDeviceClass.SIGNAL_STRENGTH if self.native_unit_of_measurement else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose the kind of signal reported."""
        gateway = self._gateway
        return {"signal_kind": gateway.signal_kind} if gateway else None


class NodeSensor(NodeEntity, SensorEntity):
    """Reading / telemetry sensor of a node."""

    entity_description: NodeSensorDescription

    def __init__(
        self,
        coordinator: RucherBorealCoordinator,
        apiary_id: str,
        node: Node,
        siblings: tuple[Node, ...],
        description: NodeSensorDescription,
    ) -> None:
        super().__init__(coordinator, apiary_id, node, siblings)
        self.entity_description = description
        self._attr_unique_id = f"{node.id}_{description.key}"

    @property
    def available(self) -> bool:
        """Readings older than 6 h are unavailable; no reading at all is an unknown state."""
        if not super().available:
            return False
        node = self._node
        if self.entity_description.stale_unavailable and node is not None and node.latest is not None:
            return is_reading_fresh(node.latest, dt_util.utcnow())
        return True

    @property
    def native_value(self) -> StateType | datetime:
        """Value of the node field."""
        node = self._node
        return self.entity_description.value_fn(node) if node else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Time and age of the reading for temperature / humidity."""
        node = self._node
        if not self.entity_description.stale_unavailable or node is None or node.latest is None:
            return None
        age = reading_age_minutes(node.latest, dt_util.utcnow())
        return {
            "recorded_at": node.latest.recorded_at.isoformat() if node.latest.recorded_at else None,
            "age_minutes": round(age) if age is not None else None,
        }


def _build(coordinator: RucherBorealCoordinator) -> list[Entity]:
    entities: list[Entity] = []
    data = coordinator.data
    if data is None:
        return entities
    for apiary_id, apiary in data.apiaries.items():
        for desc in APIARY_SENSORS:
            if desc.requires == "sensors" and not apiary.sensors_enabled:
                continue
            if desc.requires == "missions" and not apiary.missions_enabled:
                continue
            entities.append(ApiarySensor(coordinator, apiary_id, desc))
        for gateway in apiary.devices.gateways:
            for gw_desc in GATEWAY_SENSORS:
                cls = GatewaySignalSensor if gw_desc.key == "signal" else GatewaySensor
                entities.append(cls(coordinator, apiary_id, gateway, gw_desc))
        nodes = apiary.devices.nodes
        for node in nodes:
            if node.usage == "unused":
                continue
            for node_desc in NODE_SENSORS:
                if node_desc.applies_fn(node):
                    entities.append(NodeSensor(coordinator, apiary_id, node, nodes, node_desc))
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: RucherBorealConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the sensors (and add new ones as apiaries / devices appear)."""
    async_setup_dynamic(entry, async_add_entities, _build)
