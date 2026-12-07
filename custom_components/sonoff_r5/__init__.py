"""Sonoff R5 / S-MATE2 (eWeLink-Remote) Bluetooth remotes."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_MAPPINGS, DOMAIN
from .hub import DATA_MEMORY, R5Hub, remote_names
from .mappings import migrate_legacy_kinds
from .panel import async_remove_panel, async_setup_panel

PLATFORMS: list[Platform] = [Platform.EVENT, Platform.SENSOR]

_LOGGER = logging.getLogger(__name__)

type R5ConfigEntry = ConfigEntry[R5Hub]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Bring an entry saved by an older version up to date."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        # 1.2: the "scene" and "script" actions of version 0.2 become
        # "turn on", which does the same for a scene and for a script.
        for subentry in list(entry.subentries.values()):
            mappings = list(subentry.data.get(CONF_MAPPINGS, []))
            migrated = migrate_legacy_kinds(mappings)
            if migrated != mappings:
                hass.config_entries.async_update_subentry(
                    entry, subentry, data={**subentry.data, CONF_MAPPINGS: migrated}
                )
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: R5ConfigEntry) -> bool:
    """Set up the integration."""
    hub = R5Hub(hass, entry)
    entry.runtime_data = hub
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
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        async_remove_panel(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget what was kept between reloads."""
    hass.data.pop(DATA_MEMORY, None)


async def _async_updated(hass: HomeAssistant, entry: R5ConfigEntry) -> None:
    """Reload when a remote was added, removed or renamed.

    Button mappings are read at press time, so changing them needs no reload.
    """
    if entry.runtime_data.remotes != remote_names(entry):
        await hass.config_entries.async_reload(entry.entry_id)
