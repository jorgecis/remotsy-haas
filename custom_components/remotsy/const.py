"""Constants for the Remotsy integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "remotsy"

# The whole API hangs off /api/v2: CloudFront routes that prefix to the Lambda
# and nothing is left at the root, so the prefix is part of every URL.
API_HOST: Final = "https://beta.remotsy.com"
API_PREFIX: Final = "/api/v2"
API_BASE: Final = f"{API_HOST}{API_PREFIX}"

OAUTH2_AUTHORIZE: Final = f"{API_BASE}/oauth/authorize"
OAUTH2_TOKEN: Final = f"{API_BASE}/oauth/token"

# The only scope the backend knows about (`_default_scopes` in oauth2client).
OAUTH2_SCOPE: Final = "email"

# The devices' online flag lives in Mongo and nothing refreshes it when a board
# goes away, so polling faster would not make it any more truthful.
UPDATE_INTERVAL: Final = timedelta(seconds=60)

# Keys tried, in order, to turn a virtual remote on and off. A codeset that only
# carries a toggle uses the same key for both.
POWER_ON_KEYS: Final = ("POWER ON", "POWER", "POWER TOGGLE")
POWER_OFF_KEYS: Final = ("POWER OFF", "POWER", "POWER TOGGLE")

ATTR_DEVICE_ID: Final = "device_id"
ATTR_PULSES: Final = "pulses"
ATTR_PRINCETON: Final = "princeton"
ATTR_TE: Final = "te"
ATTR_REPEAT: Final = "repeat"
ATTR_GAP_MS: Final = "gap_ms"
ATTR_MODE: Final = "mode"

SERVICE_SEND_RF: Final = "send_rf"
SERVICE_LEARN_RF: Final = "learn_rf"
SERVICE_SET_RECORD_MODE: Final = "set_record_mode"
