"""Thin async client for the Remotsy API."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import aiohttp
from aiohttp import ClientResponseError, ContentTypeError
from homeassistant.exceptions import HomeAssistantError

from .const import API_BASE

# The token is fetched right before every call so the OAuth2 session can refresh
# it underneath us; the client never stores one.
TokenProvider = Callable[[], Awaitable[str]]

# Every call ends in a Lambda that either publishes to AWS IoT or reads Mongo.
# A cold start is the slow case; anything past this is a failure, not patience.
TIMEOUT = aiohttp.ClientTimeout(total=20)


class RemotsyError(HomeAssistantError):
    """Any failure while talking to the API."""


class RemotsyConnectionError(RemotsyError):
    """The API could not be reached."""


class RemotsyAuthError(RemotsyError):
    """The token was rejected: it expired or the account was unlinked."""


def static_token(token: str) -> TokenProvider:
    """Wrap a token nobody is going to refresh, as during the config flow."""

    async def _token() -> str:
        return token

    return _token


@dataclass(frozen=True, slots=True)
class RemotsyDevice:
    """A physical Remotsy board."""

    id: str
    location: str
    online: bool
    version: str | None

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> RemotsyDevice:
        """Build a device from either shape the API returns.

        The list endpoint hands back the Mongo document as it is stored
        (`ver`, `online` as 0/1) while the detail endpoint serializes the typed
        model (`version`). Both are accepted so callers see one shape.
        """
        return cls(
            id=str(raw["irdev"]),
            location=str(raw.get("location") or ""),
            online=bool(raw.get("online")),
            version=raw.get("version") or raw.get("ver") or None,
        )


@dataclass(frozen=True, slots=True)
class RemotsyControl:
    """A virtual remote: a codeset bound to a board."""

    id: str
    name: str
    brand: str
    devtype: str
    codeset: str
    device_id: str

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> RemotsyControl:
        """Build a remote, tolerating the `_id` / `id` difference."""
        return cls(
            id=str(raw.get("_id") or raw.get("id")),
            name=str(raw.get("name") or ""),
            brand=str(raw.get("brand") or ""),
            devtype=str(raw.get("devtype") or ""),
            codeset=str(raw.get("codeset") or ""),
            device_id=str(raw.get("iddev") or ""),
        )


class RemotsyClient:
    """Calls the Remotsy API on behalf of one linked account."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token_provider: TokenProvider,
        base_url: str = API_BASE,
    ) -> None:
        """Store the websession and the callback that yields a fresh token."""
        self._session = session
        self._token = token_provider
        self._base = base_url.rstrip("/")

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """Perform one authenticated call and return the decoded body."""
        try:
            token = await self._token()
        except ClientResponseError as err:
            # Refreshing the token is itself an HTTP call, and the backend
            # answers 400 (not 401) when a refresh token is no longer valid.
            if err.status in (HTTPStatus.BAD_REQUEST, HTTPStatus.UNAUTHORIZED):
                raise RemotsyAuthError("the refresh token was rejected") from err
            raise RemotsyConnectionError(str(err)) from err
        except aiohttp.ClientError as err:
            raise RemotsyConnectionError(str(err)) from err

        try:
            response = await self._session.request(
                method,
                f"{self._base}{path}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=TIMEOUT,
                **kwargs,
            )
            async with response:
                if response.status == HTTPStatus.UNAUTHORIZED:
                    raise RemotsyAuthError("the access token was rejected")
                try:
                    payload = await response.json()
                except (ContentTypeError, ValueError) as err:
                    raise RemotsyError(
                        f"{method} {path}: the API answered "
                        f"{response.content_type}, not JSON"
                    ) from err
                body: dict[str, Any] = payload if isinstance(payload, dict) else {}
                if response.status >= HTTPStatus.BAD_REQUEST:
                    message = body.get("error") or f"HTTP {response.status}"
                    raise RemotsyError(f"{method} {path}: {message}")
                return body
        except aiohttp.ClientError as err:
            raise RemotsyConnectionError(str(err)) from err
        except TimeoutError as err:
            raise RemotsyConnectionError(f"{method} {path} timed out") from err

    async def async_get_profile(self) -> dict[str, Any]:
        """Return the account behind the token."""
        return await self._request("GET", "/me")

    async def async_get_devices(self) -> list[RemotsyDevice]:
        """List the boards of the account."""
        body = await self._request("GET", "/devices")
        return [RemotsyDevice.from_api(row) for row in body.get("devices") or []]

    async def async_get_controls(self) -> list[RemotsyControl]:
        """List the virtual remotes of the account."""
        body = await self._request("GET", "/controls")
        return [RemotsyControl.from_api(row) for row in body.get("controls") or []]

    async def async_get_control_buttons(self, control_id: str) -> list[str]:
        """List the keys a remote can send."""
        body = await self._request("GET", f"/controls/{control_id}/buttons")
        keys = [row.get("key") for row in body.get("buttons") or []]
        return sorted({str(key) for key in keys if key})

    async def async_press(self, control_id: str, key: str, ntime: int = 1) -> None:
        """Send one key of a remote."""
        await self._request(
            "POST", f"/controls/{control_id}/press", json={"key": key, "ntime": ntime}
        )

    async def async_blink(self, device_id: str) -> None:
        """Flash the board's LED so it can be told apart."""
        await self._request("POST", f"/devices/{device_id}/blink")

    async def async_update_firmware(self, device_id: str) -> None:
        """Ask the board to install the registered release."""
        await self._request("POST", f"/devices/{device_id}/firmware-update")

    async def async_set_mode(self, device_id: str, mode: str) -> None:
        """Switch the board between `record` and `normal`."""
        await self._request("POST", f"/devices/{device_id}/mode", json={"mode": mode})

    async def async_send_rf(self, device_id: str, **frame: Any) -> None:
        """Replay a 433MHz frame.

        With neither `pulses` nor `princeton` the board repeats whatever it
        learned last.
        """
        payload = {"device_id": device_id}
        payload |= {k: v for k, v in frame.items() if v is not None}
        await self._request("POST", "/rf/blast", json=payload)

    async def async_learn_rf(self, device_id: str) -> None:
        """Ask the board to listen for a 433MHz frame.

        What it hears is published on its MQTT event topic, not returned here.
        """
        await self._request("POST", "/rf/learn", json={"device_id": device_id})
