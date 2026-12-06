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
KIND_SCENE = "scene"
KIND_SCRIPT = "script"

# kind -> (service domain, service name)
KIND_SERVICES: dict[str, tuple[str, str]] = {
    KIND_TOGGLE: ("homeassistant", "toggle"),
    KIND_TURN_ON: ("homeassistant", "turn_on"),
    KIND_TURN_OFF: ("homeassistant", "turn_off"),
    KIND_SCENE: ("scene", "turn_on"),
    KIND_SCRIPT: ("script", "turn_on"),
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

# kind -> entity domains offered as target
KIND_DOMAINS: dict[str, list[str]] = {
    KIND_TOGGLE: SWITCHABLE_DOMAINS,
    KIND_TURN_ON: SWITCHABLE_DOMAINS,
    KIND_TURN_OFF: SWITCHABLE_DOMAINS,
    KIND_SCENE: ["scene"],
    KIND_SCRIPT: ["script"],
}

# Fired on the event bus for every press; used by the device triggers.
EVENT_PRESS = "sonoff_r5_press"

KIND_NONE = "none"
# Offered in the button form. Turning on a scene activates it and turning on
# a script runs it, so three actions cover every case.
FORM_KINDS = [KIND_NONE, KIND_TOGGLE, KIND_TURN_ON, KIND_TURN_OFF]
TARGET_DOMAINS = [*SWITCHABLE_DOMAINS, "scene", "script"]
