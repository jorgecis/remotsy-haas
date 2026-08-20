"""Services that act on a board rather than on an entity."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
import voluptuous as vol

from .const import (
    ATTR_DEVICE_ID,
    ATTR_GAP_MS,
    ATTR_MODE,
    ATTR_PRINCETON,
    ATTR_PULSES,
    ATTR_REPEAT,
    ATTR_TE,
    DOMAIN,
    SERVICE_LEARN_RF,
    SERVICE_SEND_RF,
    SERVICE_SET_RECORD_MODE,
)
from .coordinator import RemotsyCoordinator

# The bounds are the firmware's, copied by the backend: sending anything outside
# them buys a rejection the board only reports on its MQTT topic, where nobody
# in Home Assistant is listening.
DEVICE_SCHEMA = vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string})

SEND_RF_SCHEMA = DEVICE_SCHEMA.extend(
    {
        vol.Exclusive(ATTR_PULSES, "frame"): vol.All(
            cv.ensure_list,
            vol.Length(min=2, max=768),
            [vol.All(vol.Coerce(int), vol.NotIn([0], msg="pulses must be non-zero"))],
        ),
        vol.Exclusive(ATTR_PRINCETON, "frame"): cv.string,
        vol.Optional(ATTR_TE): vol.All(vol.Coerce(int), vol.Range(min=50, max=2000)),
        vol.Optional(ATTR_REPEAT): vol.All(vol.Coerce(int), vol.Range(min=1, max=64)),
        vol.Optional(ATTR_GAP_MS): vol.All(vol.Coerce(int), vol.Range(min=0, max=5000)),
    }
)

SET_RECORD_MODE_SCHEMA = DEVICE_SCHEMA.extend(
    {vol.Required(ATTR_MODE): vol.In(["record", "normal"])}
)


def _resolve(hass: HomeAssistant, call: ServiceCall) -> tuple[RemotsyCoordinator, str]:
    """Turn the targeted Home Assistant device into a board and its account."""
    entry_device = dr.async_get(hass).async_get(call.data[ATTR_DEVICE_ID])
    board: str | None = None
    if entry_device is not None:
        board = next(
            (ident[1] for ident in entry_device.identifiers if ident[0] == DOMAIN), None
        )
    if entry_device is None or board is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="device_not_found",
            translation_placeholders={"device_id": call.data[ATTR_DEVICE_ID]},
        )

    for entry_id in entry_device.config_entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.domain == DOMAIN and hasattr(entry, "runtime_data"):
            return entry.runtime_data, board

    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="entry_not_loaded"
    )


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration level services."""

    async def async_send_rf(call: ServiceCall) -> None:
        """Replay a 433MHz frame through the board's radio."""
        coordinator, board = _resolve(hass, call)
        frame: dict[str, Any] = {
            key: call.data.get(key)
            for key in (ATTR_PULSES, ATTR_PRINCETON, ATTR_TE, ATTR_REPEAT, ATTR_GAP_MS)
        }
        await coordinator.client.async_send_rf(board, **frame)

    async def async_learn_rf(call: ServiceCall) -> None:
        """Ask the board to capture a frame from an original remote."""
        coordinator, board = _resolve(hass, call)
        await coordinator.client.async_learn_rf(board)

    async def async_set_record_mode(call: ServiceCall) -> None:
        """Put the board into IR record mode, or take it back to normal."""
        coordinator, board = _resolve(hass, call)
        await coordinator.client.async_set_mode(board, call.data[ATTR_MODE])

    hass.services.async_register(DOMAIN, SERVICE_SEND_RF, async_send_rf, SEND_RF_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_LEARN_RF, async_learn_rf, DEVICE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_RECORD_MODE, async_set_record_mode, SET_RECORD_MODE_SCHEMA
    )
