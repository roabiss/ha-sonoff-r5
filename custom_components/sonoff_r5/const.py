"""Constants for the Sonoff R5 integration."""

DOMAIN = "sonoff_r5"

SUBENTRY_REMOTE = "remote"

CONF_DEVICE_ID = "device_id"
CONF_MODEL = "model"
CONF_NAME = "name"

# The same press is retransmitted several times and may be heard by several
# Bluetooth proxies: identical payloads inside this window count once.
DEDUP_WINDOW = 5.0

# How long the "press any button" step waits for a remote.
PRESS_TIMEOUT = 60.0

# While a button is held the remote sends a new "hold" packet every
# 0.3-0.6 s. Packets closer than this to the previous one are the same hold.
HOLD_REPEAT_WINDOW = 1.5

CONF_MAPPINGS = "mappings"
CONF_BUTTON = "button"
CONF_ACTION = "action"
CONF_KIND = "kind"
CONF_ENTITIES = "entities"

KIND_TOGGLE = "toggle"
KIND_TURN_ON = "turn_on"
KIND_TURN_OFF = "turn_off"

KIND_NONE = "none"
KIND_BRIGHTNESS_UP = "brightness_up"
KIND_BRIGHTNESS_DOWN = "brightness_down"
KIND_COVER_OPEN = "cover_open"
KIND_COVER_CLOSE = "cover_close"
KIND_COVER_STOP = "cover_stop"

# Brightness change per press, and per packet while a button is held.
BRIGHTNESS_STEP = 10
BRIGHTNESS_REPEAT_STEP = 5

# kind -> (service domain, service name, extra service data)
KIND_SERVICES: dict[str, tuple[str, str, dict]] = {
    KIND_TOGGLE: ("homeassistant", "toggle", {}),
    KIND_TURN_ON: ("homeassistant", "turn_on", {}),
    KIND_TURN_OFF: ("homeassistant", "turn_off", {}),
    KIND_BRIGHTNESS_UP: ("light", "turn_on", {"brightness_step_pct": BRIGHTNESS_STEP}),
    KIND_BRIGHTNESS_DOWN: (
        "light",
        "turn_on",
        {"brightness_step_pct": -BRIGHTNESS_STEP},
    ),
    KIND_COVER_OPEN: ("cover", "open_cover", {}),
    KIND_COVER_CLOSE: ("cover", "close_cover", {}),
    KIND_COVER_STOP: ("cover", "stop_cover", {}),
}

# Kinds written by version 0.2, before "turn on" could activate a scene or run
# a script. Stored mappings are converted once, when the entry is migrated.
LEGACY_KINDS: dict[str, str] = {"scene": KIND_TURN_ON, "script": KIND_TURN_ON}

# Kinds that keep acting while the button is held (long press only).
REPEAT_KINDS: dict[str, dict] = {
    KIND_BRIGHTNESS_UP: {"brightness_step_pct": BRIGHTNESS_REPEAT_STEP},
    KIND_BRIGHTNESS_DOWN: {"brightness_step_pct": -BRIGHTNESS_REPEAT_STEP},
}

SWITCHABLE_DOMAINS = [
    "light",
    "switch",
    "fan",
    "input_boolean",
    "media_player",
    "group",
    "humidifier",
    "siren",
]

# Fired on the event bus for every press; used by the device triggers.
EVENT_PRESS = "sonoff_r5_press"

# Repairs issue: no scanner delivers raw advertisements, so nothing decodes.
ISSUE_NO_RAW = "no_raw_advertisements"

# Offered in the editor and in the button form, in this order. Turning on a
# scene activates it and turning on a script runs it.
FORM_KINDS = [
    KIND_NONE,
    KIND_TOGGLE,
    KIND_TURN_ON,
    KIND_TURN_OFF,
    KIND_BRIGHTNESS_UP,
    KIND_BRIGHTNESS_DOWN,
    KIND_COVER_OPEN,
    KIND_COVER_CLOSE,
    KIND_COVER_STOP,
]

# kind -> entity domains it can control
KIND_DOMAINS: dict[str, list[str]] = {
    KIND_TOGGLE: [*SWITCHABLE_DOMAINS, "script"],
    KIND_TURN_ON: [*SWITCHABLE_DOMAINS, "scene", "script"],
    KIND_TURN_OFF: [*SWITCHABLE_DOMAINS, "script"],
    KIND_BRIGHTNESS_UP: ["light"],
    KIND_BRIGHTNESS_DOWN: ["light"],
    KIND_COVER_OPEN: ["cover"],
    KIND_COVER_CLOSE: ["cover"],
    KIND_COVER_STOP: ["cover"],
}
TARGET_DOMAINS = [*SWITCHABLE_DOMAINS, "scene", "script", "cover"]

# The remotes' protocol has no authentication, so the editor does not offer
# covers of these device classes for the blinds actions.
BARRIER_COVER_CLASSES = ("garage", "gate", "door")
