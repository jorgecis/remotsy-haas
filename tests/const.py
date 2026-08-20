"""Fixtures shared by the tests, kept close to what the API really answers."""

CLIENT_ID = "home-assistant"
CLIENT_SECRET = "a-secret"
REDIRECT_URI = "https://example.com/auth/external/callback"

EMAIL = "user@example.com"
DEVICE_ID = "9070692f42f8"
CONTROL_ID = "651f1e2b6f4a3c0012ab34cd"

PROFILE = {
    "id": "651f0000000000000000abcd",
    "email": EMAIL,
    "firstname": "Jorge",
    "lastname": "Cisneros",
}

# GET /devices returns the Mongo document as it is stored: `_id`, `ver`, and
# `online` as a number. GET /devices/:id returns the typed model instead.
DEVICES = [
    {
        "_id": "651f0000000000000000dead",
        "irdev": DEVICE_ID,
        "location": "Living room",
        "online": 1,
        "ver": "2.1.0",
    }
]

CONTROLS = [
    {
        "_id": CONTROL_ID,
        "brand": "SAMSUNG",
        "devtype": "TV",
        "name": "Television",
        "codeset": "1234",
        "iddev": DEVICE_ID,
        "location": "Living room",
    }
]

BUTTONS = [
    {"_id": "651f0000000000000000000a", "key": "POWER TOGGLE"},
    {"_id": "651f0000000000000000000b", "key": "VOL UP"},
    {"_id": "651f0000000000000000000c", "key": "VOL DOWN"},
]
