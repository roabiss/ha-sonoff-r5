"""Sonoff R5 / S-MATE2 (eWeLink-Remote) Bluetooth remotes."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .hub import R5Hub

PLATFORMS: list[Platform] = [Platform.EVENT]

type R5ConfigEntry = ConfigEntry[R5Hub]


def _remotes(entry: ConfigEntry) -> dict[str, str]:
    """Return what the entities depend on: the remotes and their names."""
    return {sub.subentry_id: sub.title for sub in entry.subentries.values()}


async def async_setup_entry(hass: HomeAssistant, entry: R5ConfigEntry) -> bool:
    """Set up the integration."""
    hub = R5Hub(hass, entry)
    entry.runtime_data = hub
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = _remotes(entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hub.async_start()
    entry.async_on_unload(hub.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: R5ConfigEntry) -> bool:
    """Unload the integration."""
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_updated(hass: HomeAssistant, entry: R5ConfigEntry) -> None:
    """Reload when a remote was added or removed.

    Button mappings are read at press time, so changing them needs no reload.
    """
    if hass.data.get(DOMAIN, {}).get(entry.entry_id) != _remotes(entry):
        await hass.config_entries.async_reload(entry.entry_id)
