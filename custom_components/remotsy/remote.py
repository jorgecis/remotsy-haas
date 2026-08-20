"""Virtual remotes, one per codeset the user bound to a board."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    DEFAULT_NUM_REPEATS,
    RemoteEntity,
)
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import RemotsyConfigEntry
from .const import DOMAIN, POWER_OFF_KEYS, POWER_ON_KEYS
from .coordinator import RemotsyCoordinator
from .entity import RemotsyEntity

ATTR_AVAILABLE_COMMANDS = "available_commands"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RemotsyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one remote per virtual remote, and follow new ones."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def async_add_new() -> None:
        data = coordinator.data
        new = [
            control
            for control_id, control in data.controls.items()
            if control_id not in known
            # A remote whose board is gone has nowhere to send: skip it now and
            # pick it up on a later poll if the board comes back.
            and control.device_id in data.devices
        ]
        known.update(control.id for control in new)
        async_add_entities(RemotsyRemote(coordinator, control.id) for control in new)

    async_add_new()
    entry.async_on_unload(coordinator.async_add_listener(async_add_new))


class RemotsyRemote(RemotsyEntity, RemoteEntity, RestoreEntity):
    """A codeset that can be pressed key by key.

    Nothing reports back whether the appliance obeyed — an IR blaster only
    speaks — so the on/off state is optimistic and survives a restart.
    """

    def __init__(self, coordinator: RemotsyCoordinator, control_id: str) -> None:
        """Set up the remote for one codeset."""
        control = coordinator.data.controls[control_id]
        super().__init__(coordinator, control.device_id)
        self._control_id = control_id
        self._attr_unique_id = control_id
        self._attr_name = control.name
        self._attr_is_on = False

    @property
    def available(self) -> bool:
        """Report unavailable once the remote is deleted in the cloud."""
        return super().available and self._control_id in self.coordinator.data.controls

    @property
    def _keys(self) -> list[str]:
        """Return the keys the codeset carries."""
        return self.coordinator.data.buttons.get(self._control_id, [])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the key names so automations can be written without guessing."""
        return {ATTR_AVAILABLE_COMMANDS: self._keys}

    async def async_added_to_hass(self) -> None:
        """Restore the state this remote was left in."""
        await super().async_added_to_hass()
        if (last_state := await self.async_get_last_state()) is not None:
            self._attr_is_on = last_state.state == STATE_ON

    def _resolve(self, command: str) -> str:
        """Match a command against the codeset, ignoring case.

        The catalog stores keys as they came from the manufacturer ("POWER
        TOGGLE", "VOL UP"), which nobody types the same way twice.
        """
        wanted = command.strip().casefold()
        for key in self._keys:
            if key.casefold() == wanted:
                return key
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_command",
            translation_placeholders={
                "command": command,
                "remote": self._attr_name or self._control_id,
                "commands": ", ".join(self._keys),
            },
        )

    async def _async_press(self, key: str) -> None:
        """Send one key of this remote."""
        await self.coordinator.client.async_press(self._control_id, key)

    async def _async_power(self, keys: tuple[str, ...], turn_on: bool) -> None:
        """Send the first power key the codeset happens to have."""
        for candidate in keys:
            try:
                key = self._resolve(candidate)
            except ServiceValidationError:
                continue
            await self._async_press(key)
            self._attr_is_on = turn_on
            self.async_write_ha_state()
            return
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_power_key",
            translation_placeholders={"remote": self._attr_name or self._control_id},
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Send the power on key, or the toggle when that is all there is."""
        await self._async_power(POWER_ON_KEYS, turn_on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Send the power off key, or the toggle when that is all there is."""
        await self._async_power(POWER_OFF_KEYS, turn_on=False)

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """Send a list of keys, waiting between them.

        Repeats are sent one by one instead of through the firmware's `ntime`
        because only this loop can honour `delay_secs`.
        """
        repeats = kwargs.get(ATTR_NUM_REPEATS, DEFAULT_NUM_REPEATS)
        delay = kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS)

        keys = [self._resolve(command) for command in command]
        first = True
        for _ in range(repeats):
            for key in keys:
                if not first:
                    await asyncio.sleep(delay)
                first = False
                await self._async_press(key)
