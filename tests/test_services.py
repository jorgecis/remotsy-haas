"""Test the services that act on a board."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
import voluptuous as vol

from custom_components.remotsy.const import (
    API_BASE,
    DOMAIN,
    SERVICE_LEARN_RF,
    SERVICE_SEND_RF,
    SERVICE_SET_RECORD_MODE,
)

from .const import DEVICE_ID


def _board(hass: HomeAssistant) -> str:
    """Return the Home Assistant device id of the board."""
    device = dr.async_get(hass).async_get_device({(DOMAIN, DEVICE_ID)})
    assert device is not None
    return device.id


@pytest.mark.usefixtures("setup_integration")
async def test_send_rf_pulses(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The frame reaches the API with only the fields that were given."""
    aioclient_mock.post(f"{API_BASE}/rf/blast", json={"sent": True})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_RF,
        {
            "device_id": _board(hass),
            "pulses": [350, -1050, 1050, -350],
            "repeat": 4,
        },
        blocking=True,
    )

    assert aioclient_mock.mock_calls[-1][2] == {
        "device_id": DEVICE_ID,
        "pulses": [350, -1050, 1050, -350],
        "repeat": 4,
    }


@pytest.mark.usefixtures("setup_integration")
async def test_send_rf_rejects_a_zero_pulse(hass: HomeAssistant) -> None:
    """A zero is not a short pulse: the firmware cannot place it."""
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_RF,
            {"device_id": _board(hass), "pulses": [350, 0, -350]},
            blocking=True,
        )


@pytest.mark.usefixtures("setup_integration")
async def test_learn_rf(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Learning only acknowledges: what the board hears travels over MQTT."""
    aioclient_mock.post(f"{API_BASE}/rf/learn", json={"listening": True})

    await hass.services.async_call(
        DOMAIN, SERVICE_LEARN_RF, {"device_id": _board(hass)}, blocking=True
    )

    assert aioclient_mock.mock_calls[-1][2] == {"device_id": DEVICE_ID}


@pytest.mark.usefixtures("setup_integration")
async def test_set_record_mode(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Record mode is a command on the board, not a state to read back."""
    aioclient_mock.post(f"{API_BASE}/devices/{DEVICE_ID}/mode", json={"mode": "record"})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SET_RECORD_MODE,
        {"device_id": _board(hass), "mode": "record"},
        blocking=True,
    )

    assert aioclient_mock.mock_calls[-1][2] == {"mode": "record"}


@pytest.mark.usefixtures("setup_integration")
async def test_unknown_device(hass: HomeAssistant) -> None:
    """Targeting something that is not a board says so."""
    with pytest.raises(ServiceValidationError, match="not-a-device"):
        await hass.services.async_call(
            DOMAIN, SERVICE_LEARN_RF, {"device_id": "not-a-device"}, blocking=True
        )
