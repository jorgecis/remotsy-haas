"""Shared entity plumbing for Remotsy."""

from __future__ import annotations

from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import RemotsyDevice
from .const import API_HOST, DOMAIN
from .coordinator import RemotsyCoordinator


def device_info(device: RemotsyDevice) -> DeviceInfo:
    """Describe a board for the device registry.

    Its id is the MAC in lowercase hex without separators, which is also the
    MQTT client id and the thing name in AWS IoT.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, device.id)},
        connections={(CONNECTION_NETWORK_MAC, format_mac(device.id))},
        manufacturer="Remotsy",
        model="Remotsy",
        name=device.location or f"Remotsy {device.id[-6:]}",
        sw_version=device.version,
        configuration_url=f"{API_HOST}/devices",
    )


class RemotsyEntity(CoordinatorEntity[RemotsyCoordinator]):
    """Base for everything that belongs to a board."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: RemotsyCoordinator, device_id: str) -> None:
        """Bind the entity to the board it lives on."""
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_device_info = device_info(coordinator.data.devices[device_id])

    @property
    def device(self) -> RemotsyDevice | None:
        """Return the board as of the last poll, or None once it is gone."""
        return self.coordinator.data.devices.get(self._device_id)

    @property
    def available(self) -> bool:
        """Report unavailable when the account no longer lists the board.

        The board's own online flag is not used here: it lives in Mongo and
        nothing writes to it when a board loses power, so an entity keyed on it
        would go unavailable for the wrong reason. That flag is exposed as its
        own connectivity sensor instead.
        """
        return super().available and self.device is not None
