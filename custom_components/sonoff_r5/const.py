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
