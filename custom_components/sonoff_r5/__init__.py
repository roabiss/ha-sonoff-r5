"""Sonoff R5 / S-MATE2 (eWeLink-Remote) Bluetooth remotes."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .hub import R5Hub

PLATFORMS: list[Platform] = [Platform.EVENT]

type R5ConfigEntry = ConfigEntry[R5Hub]


async def async_setup_entry(hass: HomeAssistant, entry: R5ConfigEntry) -> bool:
    """Set up the integration."""
    hub = R5Hub(hass)
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hub.async_start()
    entry.async_on_unload(hub.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: R5ConfigEntry) -> bool:
    """Unload the integration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: R5ConfigEntry) -> None:
    """Reload after a remote was added, renamed or removed."""
    await hass.config_entries.async_reload(entry.entry_id)
