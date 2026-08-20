"""Connectivity reported by the Remotsy cloud for each board."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RemotsyConfigEntry
from .coordinator import RemotsyCoordinator
from .entity import RemotsyEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RemotsyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one connectivity sensor per board, and follow new ones."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def async_add_new() -> None:
        new = set(coordinator.data.devices) - known
        known.update(new)
        async_add_entities(RemotsyConnectivity(coordinator, device) for device in new)

    async_add_new()
    entry.async_on_unload(coordinator.async_add_listener(async_add_new))


class RemotsyConnectivity(RemotsyEntity, BinarySensorEntity):
    """The `online` flag the API keeps for a board.

    It is written when the board connects and never cleared when it goes away,
    so it says "it has been seen" rather than "it is there right now". The live
    truth is the retained MQTT status topic, which this integration does not
    subscribe to.
    """

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "connectivity"

    def __init__(self, coordinator: RemotsyCoordinator, device_id: str) -> None:
        """Set up the sensor for one board."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_connectivity"

    @property
    def is_on(self) -> bool | None:
        """Return whether the cloud believes the board is connected."""
        device = self.device
        return None if device is None else device.online
