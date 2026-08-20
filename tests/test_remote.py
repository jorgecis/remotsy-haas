"""Test the virtual remotes."""

from __future__ import annotations

from homeassistant.components.remote import (
    ATTR_COMMAND,
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    DOMAIN as REMOTE_DOMAIN,
    SERVICE_SEND_COMMAND,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.remotsy.const import API_BASE

from .const import CONTROL_ID

ENTITY_ID = "remote.living_room_television"
PRESS_URL = f"{API_BASE}/controls/{CONTROL_ID}/press"


def _presses(aioclient_mock: AiohttpClientMocker) -> list[dict]:
    """Return the bodies of every key press that went out."""
    return [
        call[2]
        for call in aioclient_mock.mock_calls
        if call[0] == "POST" and str(call[1]).endswith(f"/controls/{CONTROL_ID}/press")
    ]


@pytest.mark.usefixtures("setup_integration")
async def test_keys_are_exposed(hass: HomeAssistant) -> None:
    """The codeset's keys are readable from the entity, so nobody has to guess."""
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes["available_commands"] == [
        "POWER TOGGLE",
        "VOL DOWN",
        "VOL UP",
    ]


@pytest.mark.usefixtures("setup_integration")
async def test_send_command(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Every command is sent once per repeat, in order, matched case insensitively."""
    aioclient_mock.post(PRESS_URL, json={"sent": True})

    await hass.services.async_call(
        REMOTE_DOMAIN,
        SERVICE_SEND_COMMAND,
        {
            ATTR_ENTITY_ID: ENTITY_ID,
            ATTR_COMMAND: ["vol up", "VOL DOWN"],
            ATTR_NUM_REPEATS: 2,
            ATTR_DELAY_SECS: 0,
        },
        blocking=True,
    )

    assert _presses(aioclient_mock) == [
        {"key": "VOL UP", "ntime": 1},
        {"key": "VOL DOWN", "ntime": 1},
        {"key": "VOL UP", "ntime": 1},
        {"key": "VOL DOWN", "ntime": 1},
    ]


@pytest.mark.usefixtures("setup_integration")
async def test_unknown_command_is_refused(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A key the codeset does not have fails before anything is sent."""
    aioclient_mock.post(PRESS_URL, json={"sent": True})

    with pytest.raises(ServiceValidationError, match="NOT A KEY"):
        await hass.services.async_call(
            REMOTE_DOMAIN,
            SERVICE_SEND_COMMAND,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_COMMAND: ["VOL UP", "NOT A KEY"]},
            blocking=True,
        )

    assert _presses(aioclient_mock) == []


@pytest.mark.usefixtures("setup_integration")
async def test_turn_on_and_off_fall_back_to_the_toggle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A codeset with only a toggle still answers turn_on and turn_off."""
    aioclient_mock.post(PRESS_URL, json={"sent": True})

    await hass.services.async_call(
        REMOTE_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True
    )
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    await hass.services.async_call(
        REMOTE_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True
    )
    assert hass.states.get(ENTITY_ID).state == STATE_OFF

    assert _presses(aioclient_mock) == [
        {"key": "POWER TOGGLE", "ntime": 1},
        {"key": "POWER TOGGLE", "ntime": 1},
    ]
