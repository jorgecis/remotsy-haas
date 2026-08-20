"""One-shot actions on a Remotsy board."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RemotsyConfigEntry
from .api import RemotsyClient
from .coordinator import RemotsyCoordinator
from .entity import RemotsyEntity


@dataclass(frozen=True, kw_only=True)
class RemotsyButtonDescription(ButtonEntityDescription):
    """A button and the call it makes on the board."""

    press_fn: Callable[[RemotsyClient, str], Awaitable[None]]


BUTTONS: tuple[RemotsyButtonDescription, ...] = (
    RemotsyButtonDescription(
        key="identify",
        device_class=ButtonDeviceClass.IDENTIFY,
        press_fn=lambda client, device: client.async_blink(device),
    ),
    RemotsyButtonDescription(
        key="firmware_update",
        translation_key="firmware_update",
        entity_category=EntityCategory.CONFIG,
        # Off by default: it installs whatever release the backend has
        # registered, which is not something to have one tap away.
        entity_registry_enabled_default=False,
        press_fn=lambda client, device: client.async_update_firmware(device),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RemotsyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons of every board, and follow new ones."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def async_add_new() -> None:
        new = set(coordinator.data.devices) - known
        known.update(new)
        async_add_entities(
            RemotsyButton(coordinator, device, description)
            for device in new
            for description in BUTTONS
        )

    async_add_new()
    entry.async_on_unload(coordinator.async_add_listener(async_add_new))


class RemotsyButton(RemotsyEntity, ButtonEntity):
    """A command with no state behind it."""

    entity_description: RemotsyButtonDescription

    def __init__(
        self,
        coordinator: RemotsyCoordinator,
        device_id: str,
        description: RemotsyButtonDescription,
    ) -> None:
        """Set up the button for one board."""
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}"

    async def async_press(self) -> None:
        """Publish the command towards the board."""
        await self.entity_description.press_fn(self.coordinator.client, self._device_id)
