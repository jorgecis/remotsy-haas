"""Polling coordinator for the Remotsy integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    RemotsyAuthError,
    RemotsyClient,
    RemotsyControl,
    RemotsyDevice,
    RemotsyError,
)
from .const import DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class RemotsyState:
    """Everything the entities read, keyed by id."""

    devices: dict[str, RemotsyDevice] = field(default_factory=dict)
    controls: dict[str, RemotsyControl] = field(default_factory=dict)
    buttons: dict[str, list[str]] = field(default_factory=dict)


class RemotsyCoordinator(DataUpdateCoordinator[RemotsyState]):
    """Keeps the account's boards and virtual remotes up to date."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: RemotsyClient
    ) -> None:
        """Set up the coordinator for one linked account."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        # A codeset does not change once the remote exists, so its keys are read
        # once and kept: otherwise every poll would cost one request per remote.
        self._buttons: dict[str, list[str]] = {}

    async def _async_update_data(self) -> RemotsyState:
        """Fetch the boards, the remotes and the keys of any new remote."""
        try:
            devices, controls = await asyncio.gather(
                self.client.async_get_devices(), self.client.async_get_controls()
            )

            missing = [c.id for c in controls if c.id not in self._buttons]
            if missing:
                keys = await asyncio.gather(
                    *(self.client.async_get_control_buttons(cid) for cid in missing)
                )
                self._buttons.update(zip(missing, keys, strict=True))
        except RemotsyAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RemotsyError as err:
            raise UpdateFailed(str(err)) from err

        alive = {c.id for c in controls}
        for gone in set(self._buttons) - alive:
            del self._buttons[gone]

        return RemotsyState(
            devices={device.id: device for device in devices},
            controls={control.id: control for control in controls},
            buttons=dict(self._buttons),
        )
