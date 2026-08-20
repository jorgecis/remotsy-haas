"""Common fixtures for the Remotsy tests."""

from __future__ import annotations

import time

from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.remotsy.const import API_BASE, DOMAIN

from .const import (
    BUTTONS,
    CLIENT_ID,
    CLIENT_SECRET,
    CONTROL_ID,
    CONTROLS,
    DEVICES,
    EMAIL,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components in every test."""


@pytest.fixture
def token_expiry() -> float:
    """Return an expiry far enough away that nothing refreshes mid test."""
    return time.time() + 3600


@pytest.fixture
async def credentials(hass: HomeAssistant) -> None:
    """Register the OAuth2 client the flow needs."""
    assert await async_setup_component(hass, "application_credentials", {})
    await async_import_client_credential(
        hass, DOMAIN, ClientCredential(CLIENT_ID, CLIENT_SECRET), DOMAIN
    )


@pytest.fixture
def config_entry(hass: HomeAssistant, token_expiry: float) -> MockConfigEntry:
    """Return an already linked account."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=EMAIL,
        unique_id=EMAIL,
        data={
            "auth_implementation": DOMAIN,
            "token": {
                "access_token": "an-access-token",
                "refresh_token": "a-refresh-token",
                "type": "Bearer",
                "expires_in": 3600,
                "expires_at": token_expiry,
            },
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Answer the calls one poll makes."""
    aioclient_mock.get(f"{API_BASE}/devices", json={"devices": DEVICES})
    aioclient_mock.get(f"{API_BASE}/controls", json={"controls": CONTROLS})
    aioclient_mock.get(
        f"{API_BASE}/controls/{CONTROL_ID}/buttons", json={"buttons": BUTTONS}
    )
    return aioclient_mock


@pytest.fixture
async def setup_integration(
    hass: HomeAssistant,
    credentials: None,
    config_entry: MockConfigEntry,
    mock_api: AiohttpClientMocker,
) -> MockConfigEntry:
    """Set the entry up with the API mocked."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
