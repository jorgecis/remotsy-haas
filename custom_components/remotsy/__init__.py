"""The Remotsy integration."""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import ClientError, ClientResponseError
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ACCESS_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_entry_oauth2_flow, config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import RemotsyClient
from .const import DOMAIN
from .coordinator import RemotsyCoordinator
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.REMOTE]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type RemotsyConfigEntry = ConfigEntry[RemotsyCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services, which exist independently of any account."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RemotsyConfigEntry) -> bool:
    """Set up one linked Remotsy account."""
    implementation = (
        await config_entry_oauth2_flow.async_get_config_entry_implementation(
            hass, entry
        )
    )
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)

    try:
        await session.async_ensure_token_valid()
    except ClientResponseError as err:
        # osin answers 400 to a refresh token it no longer knows, so anything in
        # the 4xx range means the link is broken and only the user can fix it.
        if HTTPStatus.BAD_REQUEST <= err.status < HTTPStatus.INTERNAL_SERVER_ERROR:
            raise ConfigEntryAuthFailed("the account link is no longer valid") from err
        raise ConfigEntryNotReady from err
    except ClientError as err:
        raise ConfigEntryNotReady from err

    async def async_token() -> str:
        """Return an access token, refreshing it when it is about to expire."""
        await session.async_ensure_token_valid()
        return str(session.token[CONF_ACCESS_TOKEN])

    client = RemotsyClient(async_get_clientsession(hass), async_token)
    coordinator = RemotsyCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RemotsyConfigEntry) -> bool:
    """Unload the account and its entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
