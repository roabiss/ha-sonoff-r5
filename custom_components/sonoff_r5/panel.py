"""Visual button editor: a hidden panel page and its websocket commands."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_ACTION,
    CONF_BUTTON,
    CONF_DEVICE_ID,
    CONF_ENTITIES,
    CONF_KIND,
    CONF_MAPPINGS,
    CONF_MODEL,
    DOMAIN,
    FORM_KINDS,
    KIND_DOMAINS,
    KIND_NONE,
    SUBENTRY_REMOTE,
    mapping_problem,
)
from .protocol import ACTIONS, button_count

_LOGGER = logging.getLogger(__name__)

PANEL_URL = "sonoff-r5"
STATIC_URL = "/sonoff_r5_static"
_DATA_READY = f"{DOMAIN}_panel_ready"


def panel_path(subentry_id: str) -> str:
    """Return the path of the editor opened on one remote."""
    return f"/{PANEL_URL}?remote={subentry_id}"


async def async_setup_panel(hass: HomeAssistant, version: str) -> None:
    """Register the websocket commands, the static files and the panel."""
    if not hass.data.get(_DATA_READY):
        hass.data[_DATA_READY] = True
        websocket_api.async_register_command(hass, ws_remotes)
        websocket_api.async_register_command(hass, ws_set_button)
        websocket_api.async_register_command(hass, ws_copy)
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    STATIC_URL, str(Path(__file__).parent / "frontend"), False
                )
            ]
        )
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        return
    # No sidebar title: the page is reached from the integration and device
    # pages only.
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="sonoff-r5-panel",
        module_url=f"{STATIC_URL}/panel.js?v={version}",
        embed_iframe=False,
        trust_external=False,
        require_admin=True,
        config_panel_domain=DOMAIN,
    )


@callback
def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the panel."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL)


def _entry(hass: HomeAssistant) -> ConfigEntry | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry
    return None


def _remote_json(subentry: Any) -> dict[str, Any]:
    model = subentry.data[CONF_MODEL]
    return {
        "subentry_id": subentry.subentry_id,
        "name": subentry.title,
        "remote_id": subentry.data[CONF_DEVICE_ID],
        "model": model,
        "buttons": button_count(model),
        "mappings": [dict(item) for item in subentry.data.get(CONF_MAPPINGS, [])],
    }


@websocket_api.websocket_command({vol.Required("type"): "sonoff_r5/remotes"})
@websocket_api.require_admin
@callback
def ws_remotes(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """List the remotes and what their buttons do."""
    entry = _entry(hass)
    remotes = (
        [
            _remote_json(subentry)
            for subentry in entry.subentries.values()
            if subentry.subentry_type == SUBENTRY_REMOTE
        ]
        if entry
        else []
    )
    remotes.sort(key=lambda remote: remote["name"])
    connection.send_result(msg["id"], {"remotes": remotes, "kinds": KIND_DOMAINS})


_ACTION_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_KIND): vol.In(FORM_KINDS),
        vol.Optional(CONF_ENTITIES, default=list): [cv.entity_id],
    }
)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "sonoff_r5/set_button",
        vol.Required("subentry_id"): str,
        vol.Required("button"): vol.All(int, vol.Range(min=1, max=6)),
        vol.Required("actions"): vol.Schema(
            {vol.Optional(action): _ACTION_SCHEMA for action in ACTIONS}
        ),
    }
)
@websocket_api.require_admin
@callback
def ws_set_button(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Replace what one button does."""
    entry = _entry(hass)
    subentry = entry.subentries.get(msg["subentry_id"]) if entry else None
    if entry is None or subentry is None:
        connection.send_error(msg["id"], "not_found", "Remote not found")
        return
    button: int = msg["button"]
    if button > button_count(subentry.data[CONF_MODEL]):
        connection.send_error(msg["id"], "invalid_button", "No such button")
        return

    new: list[dict[str, Any]] = []
    for action in ACTIONS:
        chosen = msg["actions"].get(action)
        if not chosen or chosen[CONF_KIND] == KIND_NONE:
            continue
        entities = list(dict.fromkeys(chosen[CONF_ENTITIES]))
        problem = mapping_problem(chosen[CONF_KIND], entities)
        if problem:
            connection.send_error(msg["id"], problem, "Action and target do not match")
            return
        new.append(
            {
                CONF_BUTTON: button,
                CONF_ACTION: action,
                CONF_KIND: chosen[CONF_KIND],
                CONF_ENTITIES: entities,
            }
        )

    kept = [
        dict(item)
        for item in subentry.data.get(CONF_MAPPINGS, [])
        if item[CONF_BUTTON] != button
    ]
    mappings = sorted(
        [*kept, *new],
        key=lambda item: (item[CONF_BUTTON], ACTIONS.index(item[CONF_ACTION])),
    )
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, CONF_MAPPINGS: mappings}
    )
    connection.send_result(msg["id"], {"mappings": mappings})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "sonoff_r5/copy",
        vol.Required("from_subentry_id"): str,
        vol.Required("to_subentry_id"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_copy(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Replace what the buttons of one remote do with those of another."""
    entry = _entry(hass)
    source = entry.subentries.get(msg["from_subentry_id"]) if entry else None
    target = entry.subentries.get(msg["to_subentry_id"]) if entry else None
    if entry is None or source is None or target is None or source is target:
        connection.send_error(msg["id"], "not_found", "Remote not found")
        return
    buttons = button_count(target.data[CONF_MODEL])
    mappings = [
        dict(item)
        for item in source.data.get(CONF_MAPPINGS, [])
        if item[CONF_BUTTON] <= buttons
    ]
    hass.config_entries.async_update_subentry(
        entry, target, data={**target.data, CONF_MAPPINGS: mappings}
    )
    connection.send_result(msg["id"], {"mappings": mappings})
