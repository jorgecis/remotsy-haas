"""Config flow for Remotsy: OAuth2 account linking."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlowResult
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_TOKEN
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RemotsyClient, RemotsyError, static_token
from .const import DOMAIN, OAUTH2_SCOPE


class RemotsyOAuth2FlowHandler(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN
):
    """Link a Remotsy account through the authorization code flow."""

    DOMAIN = DOMAIN
    VERSION = 1

    @property
    def logger(self) -> logging.Logger:
        """Return the logger of this flow."""
        return logging.getLogger(__name__)

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        """Ask for the only scope the backend issues."""
        return {"scope": OAUTH2_SCOPE}

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Name the entry after the account the token belongs to.

        The email doubles as the unique id: the API scopes everything by the
        user behind the token, so linking the same account twice would only
        duplicate every entity.
        """
        client = RemotsyClient(
            async_get_clientsession(self.hass),
            static_token(data[CONF_TOKEN][CONF_ACCESS_TOKEN]),
        )
        try:
            profile = await client.async_get_profile()
        except RemotsyError as err:
            self.logger.error("Could not read the Remotsy profile: %s", err)
            return self.async_abort(reason="cannot_connect")

        email = profile.get("email")
        if not email:
            return self.async_abort(reason="no_account")

        await self.async_set_unique_id(email)

        if self.source != SOURCE_REAUTH:
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=email, data=data)

        self._abort_if_unique_id_mismatch(reason="wrong_account")
        return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start over when the token can no longer be refreshed."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm before sending the user back to the consent screen."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()
