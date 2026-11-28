"""Binary sensors: gateway connectivity and node link."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RucherBorealConfigEntry, RucherBorealCoordinator
from .entity import GatewayEntity, NodeEntity, async_setup_dynamic
from .models import Gateway, Node

PARALLEL_UPDATES = 0


class GatewayConnectivity(GatewayEntity, BinarySensorEntity):
    """On while the gateway is `online` (attribute `status` also reports `late` / `powered_off`)."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "connectivity"

    def __init__(self, coordinator: RucherBorealCoordinator, apiary_id: str, gateway: Gateway) -> None:
        super().__init__(coordinator, apiary_id, gateway)
        self._attr_unique_id = f"{gateway.id}_connectivity"

    @property
    def is_on(self) -> bool | None:
        """True when the gateway is online."""
        gateway = self._gateway
        return gateway.status == "online" if gateway else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Raw gateway status."""
        gateway = self._gateway
        return {"status": gateway.status} if gateway else None


class NodeLink(NodeEntity, BinarySensorEntity):
    """On while the node link is `alive` (heard recently by a gateway)."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "link"

    def __init__(
        self, coordinator: RucherBorealCoordinator, apiary_id: str, node: Node, siblings: tuple[Node, ...]
    ) -> None:
        super().__init__(coordinator, apiary_id, node, siblings)
        self._attr_unique_id = f"{node.id}_link"

    @property
    def is_on(self) -> bool | None:
        """True when the link is alive."""
        node = self._node
        return node.link == "alive" if node and node.link else None


def _build(coordinator: RucherBorealCoordinator) -> list[Entity]:
    entities: list[Entity] = []
    data = coordinator.data
    if data is None:
        return entities
    for apiary_id, apiary in data.apiaries.items():
        entities.extend(GatewayConnectivity(coordinator, apiary_id, g) for g in apiary.devices.gateways)
        nodes = apiary.devices.nodes
        entities.extend(NodeLink(coordinator, apiary_id, n, nodes) for n in nodes if n.usage != "unused")
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: RucherBorealConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the binary sensors (and add new ones as devices appear)."""
    async_setup_dynamic(entry, async_add_entities, _build)
