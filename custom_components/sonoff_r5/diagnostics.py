"""Diagnostics download: what the integration received, for bug reports."""

from __future__ import annotations

from time import monotonic
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from . import R5ConfigEntry
from .const import CONF_DEVICE_ID, CONF_MAPPINGS, CONF_MODEL, DOMAIN, SUBENTRY_REMOTE


def mask_id(device_id: str) -> str:
    """Hide half of a remote ID.

    The protocol has no authentication: whoever knows the ID of a remote can
    imitate it. A diagnostics file is meant to be shared, so it only carries
    enough of the ID to tell the remotes apart.
    """
    return f"****{device_id[-4:]}"


def _mask_raw(raw: str | None, device_ids: set[str]) -> str | None:
    """Hide the remote IDs inside a raw advertisement."""
    if raw is None:
        return None
    for device_id in device_ids:
        raw = raw.replace(device_id.lower(), f"xxxx{device_id[-4:].lower()}")
    return raw


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: R5ConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of the integration."""
    hub = entry.runtime_data
    integration = await async_get_integration(hass, DOMAIN)
    now = monotonic()

    remotes = [
        {
            "name": subentry.title,
            "model": subentry.data[CONF_MODEL],
            "id": mask_id(subentry.data[CONF_DEVICE_ID]),
            "mappings": list(subentry.data.get(CONF_MAPPINGS, [])),
        }
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_REMOTE
    ]

    # IDs to hide: the configured remotes and any other remote that was heard.
    device_ids = hub.configured_ids() | {
        item["remote"] for item in hub.recent if "remote" in item
    }
    recent = []
    for item in hub.recent:
        shown = {
            key: value
            for key, value in item.items()
            if key not in ("time", "keys", "heard_by")
        }
        shown["seconds_ago"] = round(now - item["time"], 1)
        # Which scanners heard it, strongest first, with their best signal.
        shown["heard_by"] = [
            {"scanner": hub.scanner_name(source), "rssi": rssi}
            for source, rssi in sorted(
                item["heard_by"].items(), key=lambda pair: -pair[1]
            )
        ]
        shown["raw"] = _mask_raw(item["raw"], device_ids)
        if "remote" in shown:
            shown["configured"] = shown["remote"] in hub.configured_ids()
            shown["remote"] = mask_id(shown["remote"])
        recent.append(shown)

    return {
        "version": str(integration.version),
        "remotes": remotes,
        "scanners": [
            {
                "name": scanner.name,
                "source": scanner.source,
                "connectable": scanner.connectable,
                "scanning": scanner.scanning,
            }
            for scanner in bluetooth.async_current_scanners(hass)
        ],
        "scanners_without_raw": sorted(
            hub.scanner_name(source) for source in hub.sources_without_raw
        ),
        "counters": dict(hub.counters),
        "recent": recent,
    }
