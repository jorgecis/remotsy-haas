"""Test setting up and tearing down a Remotsy account."""

from __future__ import annotations

import time

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.remotsy.const import API_BASE, DOMAIN, OAUTH2_TOKEN

from .const import DEVICE_ID


@pytest.mark.usefixtures("setup_integration")
async def test_setup_registers_the_board(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """The board becomes a device with its location as the name."""
    assert config_entry.state is ConfigEntryState.LOADED

    device = dr.async_get(hass).async_get_device({(DOMAIN, DEVICE_ID)})
    assert device is not None
    assert device.name == "Living room"
    assert device.sw_version == "2.1.0"
    assert device.connections == {(dr.CONNECTION_NETWORK_MAC, "90:70:69:2f:42:f8")}


@pytest.mark.usefixtures("setup_integration")
async def test_unload(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    """Unloading takes the entities with it."""
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.usefixtures("credentials")
async def test_expired_link_asks_for_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Osin answers 400 to a refresh token it forgot, which means reauth."""
    hass.config_entries.async_update_entry(
        config_entry,
        data={
            **config_entry.data,
            "token": {**config_entry.data["token"], "expires_at": time.time() - 10},
        },
    )
    aioclient_mock.post(OAUTH2_TOKEN, status=400, json={"error": "invalid_grant"})

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert any(config_entry.async_get_active_flows(hass, {"reauth"}))


@pytest.mark.usefixtures("credentials")
async def test_api_down_retries_later(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A failing poll leaves the entry to be retried, not broken."""
    aioclient_mock.get(f"{API_BASE}/devices", status=503, json={"error": "no database"})

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.usefixtures("setup_integration")
async def test_rejected_token_asks_for_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A 401 mid life means the link was revoked from the Remotsy site."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API_BASE}/devices", status=401, json={"error": "invalid"})
    aioclient_mock.get(f"{API_BASE}/controls", status=401, json={"error": "invalid"})

    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert not config_entry.runtime_data.last_update_success
    assert any(config_entry.async_get_active_flows(hass, {"reauth"}))
