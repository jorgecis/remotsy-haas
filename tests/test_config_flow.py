"""Test the Remotsy config flow."""

from __future__ import annotations

from http import HTTPStatus
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.remotsy.const import (
    API_BASE,
    DOMAIN,
    OAUTH2_AUTHORIZE,
    OAUTH2_TOKEN,
)

from .const import CLIENT_ID, EMAIL, PROFILE, REDIRECT_URI

TOKEN_RESPONSE = {
    "refresh_token": "a-refresh-token",
    "access_token": "an-access-token",
    "type": "Bearer",
    "expires_in": 86400,
}


async def _authorize(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    result: config_entries.ConfigFlowResult,
) -> None:
    """Walk the browser half of the flow and redeem the code."""
    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT_URI}
    )

    assert result["type"] is FlowResultType.EXTERNAL_STEP
    assert result["url"].startswith(f"{OAUTH2_AUTHORIZE}?response_type=code")
    assert f"client_id={CLIENT_ID}" in result["url"]
    assert "scope=email" in result["url"]

    client = await hass_client_no_auth()
    response = await client.get(f"/auth/external/callback?code=the-code&state={state}")
    assert response.status == HTTPStatus.OK

    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(f"{API_BASE}/me", json=PROFILE)


@pytest.mark.usefixtures("credentials", "current_request_with_host")
async def test_full_flow(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A linked account becomes an entry named after its email."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    with patch("custom_components.remotsy.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == EMAIL
    assert result["result"].unique_id == EMAIL
    assert result["data"]["token"]["access_token"] == "an-access-token"


@pytest.mark.usefixtures("credentials", "current_request_with_host", "config_entry")
async def test_already_linked(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Linking the same account twice is refused: it would only duplicate entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("credentials", "current_request_with_host")
async def test_profile_unreachable(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Without a profile there is no unique id, so the flow gives up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT_URI}
    )
    client = await hass_client_no_auth()
    await client.get(f"/auth/external/callback?code=the-code&state={state}")
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(f"{API_BASE}/me", status=503, json={"error": "database down"})

    result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


@pytest.mark.usefixtures("credentials", "current_request_with_host")
async def test_reauth(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Re-linking updates the token of the entry instead of creating another."""
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    with patch("custom_components.remotsy.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data["token"]["refresh_token"] == "a-refresh-token"


@pytest.mark.usefixtures("credentials", "current_request_with_host")
async def test_reauth_wrong_account(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Signing in as somebody else during reauth is caught before anything is saved."""
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT_URI}
    )
    client = await hass_client_no_auth()
    await client.get(f"/auth/external/callback?code=the-code&state={state}")
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(f"{API_BASE}/me", json={**PROFILE, "email": "other@example.com"})

    result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
