"""Test the buttons and the connectivity sensor of a board."""

from __future__ import annotations

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.remotsy.const import API_BASE

from .const import DEVICE_ID


@pytest.mark.usefixtures("setup_integration")
async def test_connectivity(hass: HomeAssistant) -> None:
    """The cloud's online flag becomes a diagnostic sensor."""
    state = hass.states.get("binary_sensor.living_room_cloud_connection")
    assert state is not None
    assert state.state == STATE_ON


@pytest.mark.usefixtures("setup_integration")
async def test_identify_button(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Pressing identify publishes the blink command."""
    aioclient_mock.post(f"{API_BASE}/devices/{DEVICE_ID}/blink", json={"sent": True})

    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: "button.living_room_identify"},
        blocking=True,
    )

    assert aioclient_mock.mock_calls[-1][0] == "POST"
    assert str(aioclient_mock.mock_calls[-1][1]).endswith(f"/devices/{DEVICE_ID}/blink")


@pytest.mark.usefixtures("setup_integration")
async def test_firmware_button_is_off_by_default(hass: HomeAssistant) -> None:
    """Installing firmware is not something to have one tap away."""
    entry = er.async_get(hass).async_get("button.living_room_install_firmware_update")
    assert entry is not None
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
