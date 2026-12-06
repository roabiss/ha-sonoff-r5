"""Shared device description of a remote."""

from __future__ import annotations

from homeassistant.config_entries import ConfigSubentry
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_DEVICE_ID, CONF_MODEL, DOMAIN
from .panel import PANEL_URL


def remote_device_info(subentry: ConfigSubentry) -> DeviceInfo:
    """Return the device of a remote; every platform must give all of it.

    Platforms are set up concurrently, so whichever creates the device first
    has to provide its name, or entity IDs would lack it.
    """
    device_id: str = subentry.data[CONF_DEVICE_ID]
    return DeviceInfo(
        identifiers={(DOMAIN, device_id)},
        name=subentry.title,
        manufacturer="SONOFF",
        model=subentry.data[CONF_MODEL],
        serial_number=device_id,
        configuration_url=(
            f"homeassistant://{PANEL_URL}?remote={subentry.subentry_id}"
        ),
    )
