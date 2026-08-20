# Remotsy for Home Assistant

Custom integration that brings [Remotsy](https://beta.remotsy.com) boards into
Home Assistant. It talks to the v2 API over HTTPS and links the account with
OAuth2 — the same authorization code flow Alexa and Google use — so no password
is ever stored in Home Assistant.

```
Home Assistant  ──►  https://beta.remotsy.com/api/v2  ──►  AWS IoT (MQTT)  ──►  the board
        └── OAuth2 access token, refreshed on its own
```

## What you get

| Platform | Entity | Notes |
|---|---|---|
| `remote` | One per virtual remote | `remote.send_command` with any key of its codeset. Infrared and 433MHz alike: the API picks the transport from the code |
| `button` | Identify | Blinks the LED so the board can be told apart |
| `button` | Install firmware update | Disabled by default |
| `binary_sensor` | Cloud connection | The `online` flag the API keeps for the board |

Plus three services that act on a board rather than on an entity:

- `remotsy.send_rf` — replays a 433MHz frame, either as raw pulses or as a
  Princeton (PT2262) fixed code. With neither, the board repeats the last frame
  it learned.
- `remotsy.learn_rf` — asks the board to listen for a frame.
- `remotsy.set_record_mode` — puts the board into infrared record mode.

## Installation

### HACS

Add this repository as a custom repository (category *Integration*), install
**Remotsy** and restart Home Assistant.

### Manual

Copy `custom_components/remotsy` into your `config/custom_components/` and
restart Home Assistant.

## Setup

The integration ships no client credentials: each installation registers its
own OAuth2 client, the same way a skill would.

### 1. Register the client

From the Remotsy admin console (`https://beta.remotsy.com/admin/oauth/`, an
account listed in `ADMIN_EMAILS`), or straight against the API:

```bash
curl -X POST https://beta.remotsy.com/api/v2/admin/oauth/clients \
  -H "Authorization: Bearer <jwt of an admin account>" \
  -H "Content-Type: application/json" \
  -d '{
        "client_id": "home-assistant",
        "name": "Home Assistant",
        "description": "Home Assistant integration",
        "redirect_uris": [
          "https://my.home-assistant.io/redirect/oauth",
          "http://homeassistant.local:8123/auth/external/callback"
        ],
        "scopes": ["email"]
      }'
```

The secret comes back in that response **and nowhere else**. Losing it means
rotating it, which forces every installation to link again.

About the redirect URIs: Home Assistant sends the browser to
`https://my.home-assistant.io/redirect/oauth` when [My Home
Assistant](https://my.home-assistant.io/) is set up, and that page bounces back
to your instance. If you do not use it, register your instance's own
`.../auth/external/callback` URL instead — including the port, and matching the
scheme you actually browse with. Several URIs live in the same field, so both
can be registered at once.

### 2. Add the credentials to Home Assistant

**Settings → Devices & Services → ⋮ → Application Credentials → Add**, pick
*Remotsy*, and paste the client ID and the secret.

### 3. Add the integration

**Settings → Devices & Services → Add Integration → Remotsy**. The browser goes
to the Remotsy consent screen, you approve, and the account comes back linked.
The entry is named after the account's email, which is also its unique id: the
same account cannot be added twice.

## Using the remotes

A virtual remote is a codeset bound to a board — what the Remotsy app calls a
control. Its keys are exposed in the `available_commands` attribute, so an
automation can be written without guessing:

```yaml
action: remote.send_command
target:
  entity_id: remote.living_room_television
data:
  command:
    - POWER TOGGLE
    - VOL UP
  num_repeats: 2
  delay_secs: 0.4
```

Key names are matched ignoring case, and a key the codeset does not have fails
before anything is sent, listing the ones it does have.

`turn_on` and `turn_off` send `POWER ON` / `POWER OFF` when the codeset carries
them and fall back to `POWER TOGGLE`. Since an infrared blaster only ever
speaks, the resulting state is optimistic: it says what was sent, not what the
appliance did.

Sending a 433MHz frame that is not part of any codeset:

```yaml
action: remotsy.send_rf
data:
  device_id: <the board, picked in the UI>
  princeton: "5592405"
  te: 275
  repeat: 8
```

## What this integration does not do

- **It does not listen.** The board publishes what it decodes in record mode,
  the result of an OTA and its own online state over MQTT, and reading that
  needs the signed WebSocket URL from `/stream/mqtt`. This integration only
  polls, once a minute.
- **The connectivity sensor is an approximation.** `online` is written when a
  board connects and nothing clears it when one loses power; the live truth is
  the retained MQTT status topic. Read it as "has been seen", not "is there".
- **Roku control is not exposed.** The API proxies it through a command only the
  old ESP8266 firmware implements.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/pytest
.venv/bin/ruff check custom_components tests
```

The tests mock the API with `aioclient_mock`, so nothing touches the network or
a board. The fixtures in `tests/const.py` keep the shapes the API really
answers, including the fact that the list endpoints hand back the Mongo document
(`_id`, `ver`) while the detail ones serialize the typed model (`id`,
`version`).
