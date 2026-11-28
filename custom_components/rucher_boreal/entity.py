"""Base entities and dynamic entity creation for the Rucher Boréal platforms."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ApiaryData, RucherBorealConfigEntry, RucherBorealCoordinator
from .logic import node_display_name
from .models import Gateway, Node

MANUFACTURER = "Rucher Boréal"

# PRIVACY INVARIANT for every platform (entity state attributes, device info, calendar events): only values the
# server already scopes to the key's owner may be exposed, and never ids of other users, e-mails, locations / GPS,
# MAC addresses, serial numbers or SIM identifiers (the MCP tools do not return them; do not add them). Current
# attributes: gateway `status` / `signal_kind`, reading `recorded_at` / `age_minutes`. Names and titles are
# display-only text, sanitised and capped in `models.clean_text`.


class RucherBorealEntity(CoordinatorEntity[RucherBorealCoordinator]):
    """Entity bound to an apiary of the coordinator data.

    Availability does not follow `last_update_success`: transient failures (rate limit, network) keep the last data
    visible; `coordinator.is_data_usable` turns entities unavailable after 6 h without a successful update.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: RucherBorealCoordinator, apiary_id: str) -> None:
        super().__init__(coordinator)
        self._apiary_id = apiary_id

    @property
    def _apiary(self) -> ApiaryData | None:
        data = self.coordinator.data
        return data.apiaries.get(self._apiary_id) if data else None

    def _exists(self) -> bool:
        return self._apiary is not None

    @property
    def available(self) -> bool:
        """Available while the source object still exists and the data is not stale."""
        return self.coordinator.is_data_usable and self._exists()


class ApiaryEntity(RucherBorealEntity):
    """Entity attached to the apiary device (service-type device)."""

    def __init__(self, coordinator: RucherBorealCoordinator, apiary_id: str) -> None:
        super().__init__(coordinator, apiary_id)
        apiary = self._apiary
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"apiary_{apiary_id}")},
            name=apiary.info.name if apiary else "Rucher",
            manufacturer=MANUFACTURER,
            model="Rucher",
            entry_type=DeviceEntryType.SERVICE,
        )


class GatewayEntity(RucherBorealEntity):
    """Entity attached to a gateway device."""

    def __init__(self, coordinator: RucherBorealCoordinator, apiary_id: str, gateway: Gateway) -> None:
        super().__init__(coordinator, apiary_id)
        self._gateway_id = gateway.id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"gateway_{gateway.id}")},
            name=gateway.name,
            manufacturer=MANUFACTURER,
            model="Passerelle",
            sw_version=gateway.firmware,
            via_device=(DOMAIN, f"apiary_{apiary_id}"),
        )

    @property
    def _gateway(self) -> Gateway | None:
        apiary = self._apiary
        if apiary is None:
            return None
        return next((g for g in apiary.devices.gateways if g.id == self._gateway_id), None)

    def _exists(self) -> bool:
        return self._gateway is not None


class NodeEntity(RucherBorealEntity):
    """Entity attached to a sensor node device (in-hive or outdoor)."""

    def __init__(
        self, coordinator: RucherBorealCoordinator, apiary_id: str, node: Node, siblings: tuple[Node, ...]
    ) -> None:
        super().__init__(coordinator, apiary_id)
        self._node_id = node.id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"node_{node.id}")},
            name=node_display_name(node, siblings),
            manufacturer=MANUFACTURER,
            model="Capteur tiers" if node.kind == "thirdparty" else "Capteur BLE",
            sw_version=node.firmware,
            via_device=(DOMAIN, f"apiary_{apiary_id}"),
        )

    @property
    def _node(self) -> Node | None:
        apiary = self._apiary
        if apiary is None:
            return None
        node = next((n for n in apiary.devices.nodes if n.id == self._node_id), None)
        return node if node is not None and node.usage != "unused" else None

    def _exists(self) -> bool:
        return self._node is not None


@callback
def async_setup_dynamic(
    entry: RucherBorealConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    build: Callable[[RucherBorealCoordinator], list[Entity]],
) -> None:
    """Add the entities `build` returns now and whenever new apiaries / gateways / nodes show up."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new = [e for e in build(coordinator) if e.unique_id is not None and e.unique_id not in known]
        if new:
            known.update(e.unique_id for e in new if e.unique_id is not None)
            async_add_entities(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))
