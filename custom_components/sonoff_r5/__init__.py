"""Sonoff R5 / S-MATE2 (eWeLink-Remote) Bluetooth remotes."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .hub import R5Hub
from .panel import async_remove_panel, async_setup_panel

PLATFORMS: list[Platform] = [Platform.EVENT, Platform.SENSOR]

_LOGGER = logging.getLogger(__name__)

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
    try:
        integration = await async_get_integration(hass, DOMAIN)
        await async_setup_panel(hass, str(integration.version))
    except Exception:  # noqa: BLE001
        # The remotes work without the visual editor; the dialog still exists.
        _LOGGER.exception("Could not set up the visual button editor")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: R5ConfigEntry) -> bool:
    """Unload the integration."""
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    async_remove_panel(hass)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_updated(hass: HomeAssistant, entry: R5ConfigEntry) -> None:
    """Reload when a remote was added or removed.

    Button mappings are read at press time, so changing them needs no reload.
    """
    if hass.data.get(DOMAIN, {}).get(entry.entry_id) != _remotes(entry):
        await hass.config_entries.async_reload(entry.entry_id)
