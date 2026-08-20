"""Application credentials platform for Remotsy.

The client_id and client_secret are not ours to ship: each installation
registers its own OAuth2 client (Settings → Devices & Services → Application
Credentials) against the same authorization server.
"""

from __future__ import annotations

from homeassistant.components.application_credentials import AuthorizationServer
from homeassistant.core import HomeAssistant

from .const import API_HOST, OAUTH2_AUTHORIZE, OAUTH2_TOKEN


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    """Return the Remotsy authorization server."""
    return AuthorizationServer(authorize_url=OAUTH2_AUTHORIZE, token_url=OAUTH2_TOKEN)


async def async_get_description_placeholders(hass: HomeAssistant) -> dict[str, str]:
    """Fill in the instructions shown on the credentials dialog."""
    return {
        "console_url": f"{API_HOST}/admin/oauth/",
        "redirect_url": "https://my.home-assistant.io/redirect/oauth",
    }
