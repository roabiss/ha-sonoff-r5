"""End-to-end tests inside a real Home Assistant core."""

import asyncio
import json
import logging
from pathlib import Path
import time
from unittest.mock import patch

import pytest
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant.components import bluetooth, frontend
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from custom_components.sonoff_r5 import device_trigger
from custom_components.sonoff_r5.const import DOMAIN, ISSUE_NO_RAW
from custom_components.sonoff_r5.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.sonoff_r5.hub import DATA_MEMORY
from custom_components.sonoff_r5.protocol import ADDRESS

B4_FIRST = "0201021b05ffffee1bc878f64a4790bfa1b2c3d48986b337d6ae9d26706f05"
B4_SECOND = "0201021b05ffffee1bc878f64a4790bea1b2c3d4a5aa9f1bfa82b1095cb3ce"
B2 = "0201021b05ffffee1bc878f64a4790bda1b2c3d40b0433b5542c1fa6f2e644"

PROXY_A = "AA:AA:AA:AA:AA:01"
PROXY_B = "AA:AA:AA:AA:AA:02"

pytestmark = pytest.mark.usefixtures("enable_bluetooth")


def _inject(
    hass, source: str, raw_hex: str, rssi: int = -70, with_raw: bool = True
) -> None:
    """Feed one advertisement into the Bluetooth manager, uuids like a proxy.

    With ``with_raw=False`` it arrives as from an adapter that only gives the
    parsed fields, not the raw bytes.
    """
    raw = bytes.fromhex(raw_hex)
    payload = raw[5:29]
    uuids = [
        f"{int.from_bytes(payload[i : i + 4], 'little'):08x}"
        "-0000-1000-8000-00805f9b34fb"
        for i in range(0, 24, 4)
    ]
    bluetooth.async_get_advertisement_callback(hass)(
        BluetoothServiceInfoBleak(
            name=ADDRESS,
            address=ADDRESS,
            rssi=rssi,
            manufacturer_data={},
            service_data={},
            service_uuids=uuids,
            source=source,
            device=BLEDevice(ADDRESS, ADDRESS, {}),
            advertisement=AdvertisementData(
                local_name=None,
                manufacturer_data={},
                service_data={},
                service_uuids=uuids,
                tx_power=None,
                rssi=rssi,
                platform_data=(),
            ),
            connectable=False,
            time=time.monotonic(),
            tx_power=None,
            raw=raw if with_raw else None,
        )
    )


async def _setup(hass, with_remote: bool = True, mappings=()) -> MockConfigEntry:
    subentries = (
        [
            ConfigSubentryData(
                data={
                    "device_id": "A1B2C3D4",
                    "model": "R5",
                    "mappings": list(mappings),
                },
                subentry_type="remote",
                title="R5.2",
                unique_id="A1B2C3D4",
            )
        ]
        if with_remote
        else []
    )
    entry = MockConfigEntry(
        domain=DOMAIN, title="Sonoff R5", data={}, subentries_data=subentries
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _named(hass, **names: str) -> None:
    """Create the entities the buttons control: light__b="Lamp B"."""
    for key, name in names.items():
        hass.states.async_set(key.replace("__", "."), "off", {"friendly_name": name})


def _device(hass, entry, remote_id: str = "A1B2C3D4"):
    return dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, remote_id), entry.entry_id
    )


def _events(hass):
    seen = []

    @callback
    def _listener(event):
        new = event.data["new_state"]
        if new and event.data["entity_id"].startswith("event.r5_2_"):
            seen.append((event.data["entity_id"], new.attributes.get("event_type")))

    hass.bus.async_listen("state_changed", _listener)
    return seen


async def test_entities_and_presses(hass):
    entry = await _setup(hass)
    for n in range(1, 7):
        assert hass.states.get(f"event.r5_2_button_{n}") is not None
    device = _device(hass, entry)
    assert device.name == "R5.2"

    seen = _events(hass)
    _inject(hass, PROXY_A, B4_FIRST)
    _inject(hass, PROXY_A, B4_FIRST)  # retransmission, same scanner
    _inject(hass, PROXY_B, B4_FIRST)  # same press heard by another proxy
    await hass.async_block_till_done()
    assert seen == [("event.r5_2_button_4", "short")]

    await asyncio.sleep(0.01)  # event state is a millisecond timestamp
    _inject(hass, PROXY_A, B4_SECOND)  # same button pressed again
    _inject(hass, PROXY_B, B2, rssi=-95)  # weaker proxy right after
    await hass.async_block_till_done()
    assert seen == [
        ("event.r5_2_button_4", "short"),
        ("event.r5_2_button_4", "short"),
        ("event.r5_2_button_2", "short"),
    ]
    state = hass.states.get("event.r5_2_button_2")
    assert state.attributes["source"] == PROXY_B
    assert state.attributes["rssi"] == -95


async def test_unknown_remote_is_ignored(hass):
    await _setup(hass, with_remote=False)
    _inject(hass, PROXY_A, B2)
    await hass.async_block_till_done()
    assert not hass.states.async_all("event")


async def test_config_flow(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_add_remote_by_pressing(hass):
    entry = await _setup(hass, with_remote=False)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "remote"), context={"source": "user"}
    )
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["progress_action"] == "wait_press"

    await asyncio.sleep(0)  # let the flow start listening
    _inject(hass, PROXY_A, B2)
    await hass.async_block_till_done()

    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.FORM, result
    assert result["step_id"] == "name"
    assert result["description_placeholders"]["device_id"] == "A1B2C3D4"

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "R5.2"}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "buttons"
    assert list(result["menu_options"])[-1] == "finish"
    assert result["menu_options"]["finish"] == "Save the remote"

    # Set button 3 right away, identified by pressing it, then save.
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "find"}
    )
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0)
    _inject(hass, PROXY_A, _packet(3, 0, 40))
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert result["step_id"] == "button", result
    assert result["description_placeholders"]["button"] == "3"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "short": {"kind": "toggle", "entities": ["light.b"]},
            "double": {"kind": "none"},
            "hold": {"kind": "none"},
        },
    )
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "finish"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("event.r5_2_button_1") is not None
    _inject(hass, PROXY_A, _packet(3, 0, 41))
    await hass.async_block_till_done()
    assert len(toggles) == 1

    # Adding the same remote again is refused.
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "remote"), context={"source": "user"}
    )
    await asyncio.sleep(0)
    _inject(hass, PROXY_A, B4_FIRST)
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# ----- stage 2: hold handling, mappings, device triggers ---------------------

_TABLE = (15, 57, 190, 95, 39, 5, 190, 249, 102, 181)


def _packet(
    button: int,
    action: int,
    counter: int,
    remote: str = "A1B2C3D4",
    device_type: int = 0x47,
) -> str:
    """Build a raw advertisement the way the remote encrypts it."""
    seed = (counter * 37 + 11) & 0xFF
    dec = [0, button - 1, action, 0, 0, 0x11, counter, 0, 0x5A, 0xA5]
    enc = bytes(d ^ t ^ seed for d, t in zip(dec, _TABLE, strict=True))
    head = (
        bytes.fromhex("0201021b05ffffee1bc878f64a")
        + bytes([device_type, 0x90, 0xFF - counter])
    )
    return (head + bytes.fromhex(remote) + bytes([seed]) + enc).hex()


async def test_hold_fires_once_while_held(hass):
    await _setup(hass)
    seen = _events(hass)
    clock = 1000.0
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        for counter in range(5):  # one long hold: a packet every 0.5 s
            _inject(hass, PROXY_A, _packet(3, 2, counter))
            clock += 0.5
        await hass.async_block_till_done()
        assert seen == [("event.r5_2_button_3", "hold")]

        clock += 3.0  # released, then held again
        await asyncio.sleep(0.01)
        _inject(hass, PROXY_A, _packet(3, 2, 9))
        await hass.async_block_till_done()
        assert len(seen) == 2

        _inject(hass, PROXY_A, _packet(4, 2, 10))  # other button: its own hold
        await hass.async_block_till_done()
        assert seen[-1] == ("event.r5_2_button_4", "hold")


async def _reconfigure(hass, entry):
    subentry_id = next(iter(entry.subentries))
    return await hass.config_entries.subentries.async_init(
        (entry.entry_id, "remote"),
        context={"source": "reconfigure", "subentry_id": subentry_id},
    )


async def _open(hass, flow_id, step):
    return await hass.config_entries.subentries.async_configure(
        flow_id, {"next_step_id": step}
    )


NONE = {"kind": "none"}


async def test_set_buttons_from_ui_and_run_them(hass):
    entry = await _setup(hass)
    _named(hass, light__a="Lamp A", light__b="Lamp B", scene__seara="Evening")
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    ons = async_mock_service(hass, "homeassistant", "turn_on")
    offs = async_mock_service(hass, "homeassistant", "turn_off")

    result = await _reconfigure(hass, entry)
    assert result["type"] is FlowResultType.MENU
    assert list(result["menu_options"]) == [
        *(f"button_{n}" for n in range(1, 7)),
        "find",
        "finish",
    ]
    assert result["menu_options"]["button_4"] == "Button 4 — no action"
    flow_id = result["flow_id"]

    # Button 4: double -> toggle a light, long -> activate a scene.
    result = await _open(hass, flow_id, "button_4")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "button"

    # An action without a target, and a scene with "toggle", are refused.
    result = await hass.config_entries.subentries.async_configure(
        flow_id, {"short": {"kind": "toggle"}, "double": NONE, "hold": NONE}
    )
    assert result["errors"] == {"base": "no_entities"}
    result = await hass.config_entries.subentries.async_configure(
        flow_id,
        {
            "short": {"kind": "toggle", "entities": ["scene.seara"]},
            "double": NONE,
            "hold": NONE,
        },
    )
    assert result["errors"] == {"base": "scene_only_on"}

    result = await hass.config_entries.subentries.async_configure(
        flow_id,
        {
            "short": NONE,
            "double": {"kind": "toggle", "entities": ["light.b"]},
            "hold": {"kind": "turn_on", "entities": ["scene.seara"]},
        },
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"]["button_4"] == (
        "Button 4 — double: Toggle Lamp B; "
        "long: Turn on Evening"
    )

    # Button 1: short -> turn off two lights. Then close the dialog.
    result = await _open(hass, flow_id, "button_1")
    result = await hass.config_entries.subentries.async_configure(
        flow_id,
        {
            "short": {"kind": "turn_off", "entities": ["light.a", "light.b"]},
            "double": NONE,
            "hold": NONE,
        },
    )
    result = await _open(hass, flow_id, "finish")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    # They run, only for the exact button and press type, once per press.
    _inject(hass, PROXY_A, _packet(4, 0, 3))  # button 4 short: nothing set
    await hass.async_block_till_done()
    assert toggles == [] and ons == [] and offs == []
    _inject(hass, PROXY_A, _packet(4, 1, 4))
    _inject(hass, PROXY_B, _packet(4, 1, 4))  # same press via second proxy
    await hass.async_block_till_done()
    assert [call.data for call in toggles] == [{"entity_id": ["light.b"]}]
    _inject(hass, PROXY_A, _packet(4, 2, 5))
    _inject(hass, PROXY_A, _packet(4, 2, 6))  # still holding
    await hass.async_block_till_done()
    assert [call.data for call in ons] == [{"entity_id": ["scene.seara"]}]
    _inject(hass, PROXY_A, _packet(1, 0, 7))
    await hass.async_block_till_done()
    assert [call.data for call in offs] == [{"entity_id": ["light.a", "light.b"]}]
    assert hass.states.get("event.r5_2_button_4") is not None  # no reload

    # Reopen: clearing the form removes the actions of that button only.
    result = await _reconfigure(hass, entry)
    flow_id = result["flow_id"]
    result = await _open(hass, flow_id, "button_4")
    result = await hass.config_entries.subentries.async_configure(
        flow_id, {"short": NONE, "double": NONE, "hold": NONE}
    )
    assert result["menu_options"]["button_4"] == "Button 4 — no action"
    assert result["menu_options"]["button_1"].startswith("Button 1 — short: Turn off")
    _inject(hass, PROXY_A, _packet(4, 1, 8))
    await hass.async_block_till_done()
    assert len(toggles) == 1


async def test_find_button_by_pressing_and_timeout(hass):
    entry = await _setup(hass)
    seen = _events(hass)
    result = await _reconfigure(hass, entry)
    flow_id = result["flow_id"]

    result = await _open(hass, flow_id, "find")
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0)
    _inject(hass, PROXY_A, _packet(5, 1, 1))
    await hass.async_block_till_done()
    assert seen == []  # the press was taken by the dialog, nothing ran
    result = await hass.config_entries.subentries.async_configure(flow_id)
    assert result["step_id"] == "button"
    assert result["description_placeholders"] == {"button": "5", "name": "R5.2"}
    result = await hass.config_entries.subentries.async_configure(
        flow_id, {"short": NONE, "double": NONE, "hold": NONE}
    )

    with patch("custom_components.sonoff_r5.config_flow.PRESS_TIMEOUT", 0.01):
        result = await _open(hass, flow_id, "find")
        await asyncio.sleep(0.05)
        await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(flow_id)
    assert result["type"] is FlowResultType.MENU


async def test_mappings_made_with_version_0_2_are_migrated(hass):
    """The "scene" and "script" kinds become "turn on" and keep working."""
    old = [
        {"button": 2, "action": "short", "kind": "scene", "entities": ["scene.seara"]},
        {"button": 2, "action": "hold", "kind": "script", "entities": ["script.x"]},
        {"button": 3, "action": "short", "kind": "toggle", "entities": ["light.b"]},
    ]
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sonoff R5",
        data={},
        version=1,
        minor_version=1,
        subentries_data=[
            ConfigSubentryData(
                data={"device_id": "A1B2C3D4", "model": "R5", "mappings": old},
                subentry_type="remote",
                title="R5.2",
                unique_id="A1B2C3D4",
            )
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert (entry.version, entry.minor_version) == (1, 2)
    subentry = next(iter(entry.subentries.values()))
    assert subentry.data["device_id"] == "A1B2C3D4"
    assert subentry.data["mappings"] == [
        {**old[0], "kind": "turn_on"},
        {**old[1], "kind": "turn_on"},
        old[2],
    ]

    # Turning on a scene activates it, turning on a script runs it.
    _named(hass, scene__seara="Evening", script__x="Routine")
    ons = async_mock_service(hass, "homeassistant", "turn_on")
    _inject(hass, PROXY_A, _packet(2, 0, 1))
    _inject(hass, PROXY_A, _packet(2, 2, 2))
    await hass.async_block_till_done()
    assert [call.data for call in ons] == [
        {"entity_id": ["scene.seara"]},
        {"entity_id": ["script.x"]},
    ]
    result = await _reconfigure(hass, entry)
    assert result["menu_options"]["button_2"] == (
        "Button 2 — short: Turn on Evening; long: Turn on Routine"
    )

    # Both editors show them as "turn on".
    result = await _open(hass, result["flow_id"], "button_2")
    schema = result["data_schema"].schema
    assert schema["short"].schema({})["kind"] == "turn_on"

    # Nothing is converted twice and nothing else is touched.
    before = dict(subentry.data)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert dict(next(iter(entry.subentries.values())).data) == before


async def test_entry_from_a_newer_minor_version_still_loads(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="Sonoff R5", data={}, minor_version=3)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.minor_version == 3


async def test_device_trigger(hass):
    entry = await _setup(hass)
    device = _device(hass, entry)
    triggers = await device_trigger.async_get_triggers(hass, device.id)
    assert len(triggers) == 18

    calls = async_mock_service(hass, "test", "automation")
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "trigger": {
                    "platform": "device",
                    "domain": DOMAIN,
                    "device_id": device.id,
                    "type": "double",
                    "subtype": "button_5",
                },
                "action": {"service": "test.automation"},
            }
        },
    )
    await hass.async_block_till_done()
    _inject(hass, PROXY_A, _packet(5, 0, 1))
    _inject(hass, PROXY_A, _packet(6, 1, 2))
    await hass.async_block_till_done()
    assert calls == []
    _inject(hass, PROXY_A, _packet(5, 1, 3))
    await hass.async_block_till_done()
    assert len(calls) == 1


# ----- visual editor: panel and websocket commands ---------------------------


async def test_panel_is_registered_but_not_in_sidebar(hass):
    entry = await _setup(hass)
    panel = hass.data[frontend.DATA_PANELS]["sonoff-r5"]
    assert panel.sidebar_title is None
    assert panel.require_admin is True
    assert panel.config_panel_domain == DOMAIN
    assert panel.config["_panel_custom"]["module_url"].startswith(
        "/sonoff_r5_static/panel.js?v="
    )

    subentry_id = next(iter(entry.subentries))
    device = _device(hass, entry)
    assert device.configuration_url == f"homeassistant://sonoff-r5?remote={subentry_id}"

    result = await _reconfigure(hass, entry)
    assert f"(/sonoff-r5?remote={subentry_id})" in result["description_placeholders"][
        "visual"
    ]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "sonoff-r5" not in hass.data[frontend.DATA_PANELS]
    assert await hass.config_entries.async_setup(entry.entry_id)  # and back
    assert "sonoff-r5" in hass.data[frontend.DATA_PANELS]


async def test_panel_script_is_served(hass, hass_client):
    await _setup(hass)
    client = await hass_client()
    response = await client.get("/sonoff_r5_static/panel.js")
    assert response.status == 200
    assert "sonoff-r5-panel" in await response.text()


async def test_websocket_editor(hass, hass_ws_client):
    entry = await _setup(hass)
    subentry_id = next(iter(entry.subentries))
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": "sonoff_r5/remotes"})
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"]["remotes"] == [
        {
            "subentry_id": subentry_id,
            "name": "R5.2",
            "remote_id": "A1B2C3D4",
            "model": "R5",
            "buttons": 6,
            "mappings": [],
        }
    ]
    assert msg["result"]["kinds"]["brightness_up"] == ["light"]
    assert "scene" in msg["result"]["kinds"]["turn_on"]
    assert "scene" not in msg["result"]["kinds"]["toggle"]

    async def set_button(button, actions):
        await client.send_json_auto_id(
            {
                "type": "sonoff_r5/set_button",
                "subentry_id": subentry_id,
                "button": button,
                "actions": actions,
            }
        )
        return await client.receive_json()

    msg = await set_button(2, {"short": {"kind": "toggle", "entities": []}})
    assert msg["error"]["code"] == "no_entities"
    msg = await set_button(2, {"hold": {"kind": "toggle", "entities": ["scene.x"]}})
    assert msg["error"]["code"] == "scene_only_on"
    msg = await set_button(2, {"short": {"kind": "explode", "entities": ["light.b"]}})
    assert not msg["success"]

    msg = await set_button(
        2,
        {
            "short": {"kind": "toggle", "entities": ["light.b", "light.b"]},
            "double": {"kind": "none", "entities": []},
            "hold": {"kind": "turn_on", "entities": ["scene.seara"]},
        },
    )
    assert msg["success"]
    assert msg["result"]["mappings"] == [
        {"button": 2, "action": "short", "kind": "toggle", "entities": ["light.b"]},
        {
            "button": 2,
            "action": "hold",
            "kind": "turn_on",
            "entities": ["scene.seara"],
        },
    ]

    # It applies immediately, without a reload.
    _inject(hass, PROXY_A, _packet(2, 0, 1))
    await hass.async_block_till_done()
    assert len(toggles) == 1
    assert hass.states.get("event.r5_2_button_2") is not None

    # Setting another button keeps this one; clearing removes only that one.
    msg = await set_button(5, {"short": {"kind": "turn_off", "entities": ["light.a"]}})
    assert len(msg["result"]["mappings"]) == 3
    msg = await set_button(2, {})
    assert [item["button"] for item in msg["result"]["mappings"]] == [5]

    msg = await set_button(2, {"short": {"kind": "toggle", "entities": ["light.b"]}})
    await client.send_json_auto_id(
        {
            "type": "sonoff_r5/set_button",
            "subentry_id": "missing",
            "button": 1,
            "actions": {},
        }
    )
    assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_websocket_needs_admin(hass, hass_ws_client, hass_admin_user):
    await _setup(hass)
    hass_admin_user.groups = []
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "sonoff_r5/remotes"})
    msg = await client.receive_json()
    assert msg["error"]["code"] == "unauthorized"


# ----- brightness and blinds --------------------------------------------------


async def _set(hass, entry, mappings):
    subentry = next(iter(entry.subentries.values()))
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, "mappings": mappings}
    )


async def test_brightness_steps_and_keeps_going_while_held(hass):
    entry = await _setup(hass)
    await _set(
        hass,
        entry,
        [
            {"button": 1, "action": "short", "kind": "brightness_up",
             "entities": ["light.b"]},
            {"button": 1, "action": "hold", "kind": "brightness_down",
             "entities": ["light.b"]},
            {"button": 2, "action": "hold", "kind": "toggle",
             "entities": ["light.b"]},
        ],
    )
    lights = async_mock_service(hass, "light", "turn_on")
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    seen = _events(hass)

    _inject(hass, PROXY_A, _packet(1, 0, 1))
    await hass.async_block_till_done()
    assert [call.data for call in lights] == [
        {"entity_id": ["light.b"], "brightness_step_pct": 10}
    ]

    lights.clear()
    clock = 500.0
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        for counter in range(10, 14):  # held: four packets, 0.5 s apart
            _inject(hass, PROXY_A, _packet(1, 2, counter))
            _inject(hass, PROXY_B, _packet(1, 2, counter))  # second proxy
            clock += 0.5
        await hass.async_block_till_done()
    assert [call.data["brightness_step_pct"] for call in lights] == [-10, -5, -5, -5]
    # the event entity still reports one long press
    assert seen.count(("event.r5_2_button_1", "hold")) == 1

    # an ordinary action on a long press does not repeat
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        for counter in range(20, 24):
            _inject(hass, PROXY_A, _packet(2, 2, counter))
            clock += 0.5
        await hass.async_block_till_done()
    assert len(toggles) == 1


async def test_blinds(hass):
    entry = await _setup(hass)
    await _set(
        hass,
        entry,
        [
            {"button": 3, "action": "short", "kind": "cover_open",
             "entities": ["cover.living"]},
            {"button": 6, "action": "short", "kind": "cover_close",
             "entities": ["cover.living"]},
            {"button": 6, "action": "double", "kind": "cover_stop",
             "entities": ["cover.living"]},
        ],
    )
    opened = async_mock_service(hass, "cover", "open_cover")
    closed = async_mock_service(hass, "cover", "close_cover")
    stopped = async_mock_service(hass, "cover", "stop_cover")
    _inject(hass, PROXY_A, _packet(3, 0, 1))
    _inject(hass, PROXY_A, _packet(6, 0, 2))
    _inject(hass, PROXY_A, _packet(6, 1, 3))
    await hass.async_block_till_done()
    assert len(opened) == len(closed) == len(stopped) == 1
    assert stopped[0].data == {"entity_id": ["cover.living"]}


async def test_action_must_fit_the_target(hass, hass_ws_client):
    entry = await _setup(hass)
    _named(hass, light__b="Lamp B", cover__living="Living blinds")
    subentry_id = next(iter(entry.subentries))
    client = await hass_ws_client(hass)

    async def set_button(actions):
        await client.send_json_auto_id(
            {
                "type": "sonoff_r5/set_button",
                "subentry_id": subentry_id,
                "button": 1,
                "actions": actions,
            }
        )
        return await client.receive_json()

    msg = await set_button(
        {"short": {"kind": "brightness_up", "entities": ["switch.priza"]}}
    )
    assert msg["error"]["code"] == "wrong_domain"
    msg = await set_button({"short": {"kind": "cover_open", "entities": ["light.b"]}})
    assert msg["error"]["code"] == "wrong_domain"
    msg = await set_button(
        {
            "short": {"kind": "brightness_up", "entities": ["light.b"]},
            "hold": {"kind": "cover_stop", "entities": ["cover.living"]},
        }
    )
    assert msg["success"]

    # the list dialog applies the same rule
    result = await _reconfigure(hass, entry)
    flow_id = result["flow_id"]
    assert result["menu_options"]["button_1"] == (
        "Button 1 — short: Brighter Lamp B; long: Blinds stop Living blinds"
    )
    result = await _open(hass, flow_id, "button_2")
    result = await hass.config_entries.subentries.async_configure(
        flow_id,
        {
            "short": {"kind": "brightness_down", "entities": ["cover.living"]},
            "double": NONE,
            "hold": NONE,
        },
    )
    assert result["errors"] == {"base": "wrong_domain"}


# ----- diagnostic sensors and copying ----------------------------------------


async def test_signal_and_last_seen_sensors(hass):
    entry = await _setup(hass)
    assert hass.states.get("sensor.r5_2_signal").state == "unknown"
    assert hass.states.get("sensor.r5_2_last_seen").state == "unknown"

    _inject(hass, PROXY_B, _packet(2, 0, 1), rssi=-81)
    await hass.async_block_till_done()
    signal = hass.states.get("sensor.r5_2_signal")
    assert signal.state == "-81"
    assert signal.attributes["source"] == PROXY_B
    assert signal.attributes["received_by"] == PROXY_B  # no scanner name known
    assert signal.attributes["unit_of_measurement"] == "dBm"
    assert hass.states.get("sensor.r5_2_last_seen").state not in ("unknown", "")

    # same device as the buttons
    device = _device(hass, entry)
    registry = er.async_get(hass)
    entries = er.async_entries_for_device(registry, device.id)
    assert len(entries) == 8
    assert registry.async_get("sensor.r5_2_signal").entity_category == "diagnostic"


async def test_copy_buttons_between_remotes(hass, hass_ws_client):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sonoff R5",
        data={},
        subentries_data=[
            ConfigSubentryData(
                data={
                    "device_id": "A1B2C3D4",
                    "model": "R5",
                    "mappings": [
                        {"button": 1, "action": "short", "kind": "toggle",
                         "entities": ["light.a"]},
                        {"button": 5, "action": "hold", "kind": "turn_off",
                         "entities": ["light.b"]},
                    ],
                },
                subentry_type="remote",
                title="R5.2",
                unique_id="A1B2C3D4",
            ),
            ConfigSubentryData(
                data={
                    "device_id": "A1B2C3E5",
                    "model": "R5",
                    "mappings": [
                        {"button": 2, "action": "short", "kind": "toggle",
                         "entities": ["light.old"]},
                    ],
                },
                subentry_type="remote",
                title="R5.1",
                unique_id="A1B2C3E5",
            ),
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    by_title = {sub.title: sub.subentry_id for sub in entry.subentries.values()}
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {
            "type": "sonoff_r5/copy",
            "from_subentry_id": by_title["R5.2"],
            "to_subentry_id": by_title["R5.1"],
        }
    )
    msg = await client.receive_json()
    assert msg["success"]
    assert [item["button"] for item in msg["result"]["mappings"]] == [1, 5]

    # the copy works on the second remote, the source is untouched
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    _inject(hass, PROXY_A, _packet(1, 0, 1, remote="A1B2C3E5"))
    _inject(hass, PROXY_A, _packet(2, 0, 2, remote="A1B2C3E5"))  # old mapping gone
    await hass.async_block_till_done()
    assert [call.data for call in toggles] == [{"entity_id": ["light.a"]}]
    assert len(entry.subentries[by_title["R5.2"]].data["mappings"]) == 2

    await client.send_json_auto_id(
        {
            "type": "sonoff_r5/copy",
            "from_subentry_id": by_title["R5.2"],
            "to_subentry_id": by_title["R5.2"],
        }
    )
    assert (await client.receive_json())["error"]["code"] == "not_found"


# ----- S-MATE2 (simulated: no real device was available) ---------------------


async def test_s_mate2_simulated(hass, hass_ws_client):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sonoff R5",
        data={},
        subentries_data=[
            ConfigSubentryData(
                data={
                    "device_id": "0A0B0C0D",
                    "model": "S-MATE2",
                    "mappings": [
                        {"button": 3, "action": "double", "kind": "toggle",
                         "entities": ["light.hol"]},
                    ],
                },
                subentry_type="remote",
                title="Mate",
                unique_id="0A0B0C0D",
            )
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert [hass.states.get(f"event.mate_button_{n}") is not None for n in (1, 2, 3, 4)] == [
        True,
        True,
        True,
        False,
    ]
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    _inject(hass, PROXY_A, _packet(3, 1, 1, remote="0A0B0C0D", device_type=0x46))
    _inject(hass, PROXY_A, _packet(5, 0, 2, remote="0A0B0C0D", device_type=0x46))
    await hass.async_block_till_done()
    assert [call.data for call in toggles] == [{"entity_id": ["light.hol"]}]

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "sonoff_r5/remotes"})
    remote = (await client.receive_json())["result"]["remotes"][0]
    assert (remote["model"], remote["buttons"]) == ("S-MATE2", 3)
    await client.send_json_auto_id(
        {
            "type": "sonoff_r5/set_button",
            "subentry_id": remote["subentry_id"],
            "button": 4,
            "actions": {},
        }
    )
    assert (await client.receive_json())["error"]["code"] == "invalid_button"


# ----- fixes of version 0.7.0 -------------------------------------------------

TOGGLE_B1 = [
    {"button": 1, "action": "short", "kind": "toggle", "entities": ["light.b"]}
]


def _warnings(caplog) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith("custom_components.sonoff_r5")
        and record.levelno >= logging.WARNING
    ]


async def test_press_does_not_use_the_deprecated_device_lookup(hass):
    """DeviceRegistry.async_get_device stops working in Home Assistant 2027.8."""
    entry = await _setup(hass)
    device = _device(hass, entry)
    fired = []
    hass.bus.async_listen("sonoff_r5_press", lambda event: fired.append(event.data))
    with patch.object(
        dr.DeviceRegistry, "async_get_device", side_effect=AssertionError("deprecated")
    ):
        _inject(hass, PROXY_A, _packet(6, 1, 1))
        await hass.async_block_till_done()
    assert fired == [
        {
            "device_id": device.id,
            "remote_id": "A1B2C3D4",
            "type": "double",
            "subtype": "button_6",
        }
    ]


async def test_press_made_while_unloaded_is_not_replayed(hass):
    """Home Assistant replays the advertisement it remembers to a new callback."""
    entry = await _setup(hass, mappings=TOGGLE_B1)
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    seen = _events(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    _inject(hass, PROXY_A, _packet(1, 0, 1))  # nobody is listening
    await hass.async_block_till_done()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert toggles == []
    assert [item for item in seen if item[1] is not None] == []

    _inject(hass, PROXY_A, _packet(1, 0, 2))  # a new press works as usual
    await hass.async_block_till_done()
    assert len(toggles) == 1


async def test_retransmission_after_a_reload_is_still_a_duplicate(hass):
    entry = await _setup(hass, mappings=TOGGLE_B1)
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    _inject(hass, PROXY_A, _packet(1, 0, 1))
    await hass.async_block_till_done()
    assert len(toggles) == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    _inject(hass, PROXY_B, _packet(1, 0, 1))  # same press, heard late
    await hass.async_block_till_done()
    assert len(toggles) == 1

    # A hold that started before the reload is still the same hold after it.
    clock = 100.0
    presses = []
    hass.bus.async_listen("sonoff_r5_press", lambda event: presses.append(event.data))
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        _inject(hass, PROXY_A, _packet(2, 2, 10))
        await hass.async_block_till_done()
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        clock += 0.5
        _inject(hass, PROXY_A, _packet(2, 2, 11))
        await hass.async_block_till_done()
    assert [(press["subtype"], press["type"]) for press in presses] == [
        ("button_2", "hold")
    ]

    # Removing the integration forgets it.
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert DATA_MEMORY not in hass.data


async def test_press_memory_stays_small(hass):
    """Forged packets with ever new remote IDs must not grow it forever."""
    await _setup(hass)
    clock = 0.0
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        for number in range(400):
            _inject(hass, PROXY_A, _packet(1, 2, number % 250, remote=f"{number:08X}"))
            clock += 2.0
    memory = hass.data[DATA_MEMORY]
    assert len(memory.last_hold) <= 66
    assert len(memory.recent) <= 66


async def test_hold_taken_by_the_dialog_does_not_start_repeating(hass):
    """Identifying a button by holding it must not dim the lights meanwhile."""
    entry = await _setup(
        hass,
        mappings=[
            {"button": 1, "action": "hold", "kind": "brightness_up",
             "entities": ["light.b"]},
        ],
    )
    lights = async_mock_service(hass, "light", "turn_on")
    flow_id = (await _reconfigure(hass, entry))["flow_id"]
    result = await _open(hass, flow_id, "find")
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0)

    clock = 50.0
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        for counter in range(1, 5):  # held: a packet every 0.5 s
            _inject(hass, PROXY_A, _packet(1, 2, counter))
            clock += 0.5
            await hass.async_block_till_done()
        assert lights == []
        result = await hass.config_entries.subentries.async_configure(flow_id)
        assert result["step_id"] == "button"
        assert result["description_placeholders"]["button"] == "1"

        clock += 3.0  # released; the next hold is an ordinary one again
        _inject(hass, PROXY_A, _packet(1, 2, 20))
        clock += 0.5
        _inject(hass, PROXY_A, _packet(1, 2, 21))
        await hass.async_block_till_done()
    assert [call.data["brightness_step_pct"] for call in lights] == [10, 5]


async def test_dialog_ends_when_its_remote_is_removed(hass):
    entry = await _setup(hass)
    subentry_id = next(iter(entry.subentries))
    at_menu = (await _reconfigure(hass, entry))["flow_id"]
    at_form = (await _reconfigure(hass, entry))["flow_id"]
    await _open(hass, at_form, "button_2")
    waiting = (await _reconfigure(hass, entry))["flow_id"]
    result = await _open(hass, waiting, "find")
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0)

    assert hass.config_entries.async_remove_subentry(entry, subentry_id)
    await hass.async_block_till_done()

    result = await _open(hass, at_menu, "button_3")
    assert (result["type"], result["reason"]) == (
        FlowResultType.ABORT,
        "remote_removed",
    )
    result = await hass.config_entries.subentries.async_configure(
        at_form,
        {
            "short": {"kind": "toggle", "entities": ["light.b"]},
            "double": NONE,
            "hold": NONE,
        },
    )
    assert (result["type"], result["reason"]) == (
        FlowResultType.ABORT,
        "remote_removed",
    )
    result = await hass.config_entries.subentries.async_configure(waiting)
    assert (result["type"], result["reason"]) == (
        FlowResultType.ABORT,
        "remote_removed",
    )


async def test_add_remote_ends_when_the_integration_reloads(hass):
    """It used to keep waiting on the old hub until the 60 s timeout."""
    entry = await _setup(hass, with_remote=False)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "remote"), context={"source": "user"}
    )
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert (result["type"], result["reason"]) == (
        FlowResultType.ABORT,
        "interrupted",
    )

    # Starting again listens on the new hub.
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "remote"), context={"source": "user"}
    )
    await asyncio.sleep(0)
    _inject(hass, PROXY_A, B2)
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert result["step_id"] == "name"


async def test_two_find_dialogs_on_one_remote(hass):
    """The dialog opened last gets the press; the other returns to its menu."""
    entry = await _setup(hass)
    first = (await _reconfigure(hass, entry))["flow_id"]
    second = (await _reconfigure(hass, entry))["flow_id"]
    await _open(hass, first, "find")
    await asyncio.sleep(0)
    await _open(hass, second, "find")
    for _ in range(3):  # let the first dialog notice that it lost the remote
        await asyncio.sleep(0)

    result = await hass.config_entries.subentries.async_configure(first)
    assert result["type"] is FlowResultType.MENU

    seen = _events(hass)
    _inject(hass, PROXY_A, _packet(5, 0, 1))
    await hass.async_block_till_done()
    assert seen == []  # still taken by the second dialog
    result = await hass.config_entries.subentries.async_configure(second)
    assert result["step_id"] == "button"
    assert result["description_placeholders"]["button"] == "5"

    _inject(hass, PROXY_A, _packet(5, 0, 2))  # no capture is left behind
    await hass.async_block_till_done()
    assert seen == [("event.r5_2_button_5", "short")]


async def test_unknown_action_is_skipped(hass, caplog):
    """Data written by a newer version must not break the other buttons."""
    await _setup(
        hass,
        mappings=[
            {"button": 1, "action": "short", "kind": "explode",
             "entities": ["light.b"]},
            *TOGGLE_B1,
        ],
    )
    _named(hass, light__b="Lamp B")
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    _inject(hass, PROXY_A, _packet(1, 0, 1))
    _inject(hass, PROXY_A, _packet(1, 0, 2))
    await hass.async_block_till_done()
    assert len(toggles) == 2
    assert len([text for text in _warnings(caplog) if "'explode'" in text]) == 1
    assert "Traceback" not in caplog.text


async def test_missing_target_is_shown_and_logged(hass, caplog):
    entry = await _setup(hass, mappings=TOGGLE_B1)
    async_mock_service(hass, "homeassistant", "toggle")
    result = await _reconfigure(hass, entry)
    assert result["menu_options"]["button_1"] == (
        "Button 1 — short: Toggle light.b (missing)"
    )

    _inject(hass, PROXY_A, _packet(1, 0, 1))
    _inject(hass, PROXY_A, _packet(1, 0, 2))
    await hass.async_block_till_done()
    warnings = [text for text in _warnings(caplog) if "light.b" in text]
    assert len(warnings) == 1  # said once, with the place to fix it
    assert "Button 1 (short) of remote R5.2" in warnings[0]


async def test_renamed_entity_is_followed(hass):
    entry = await _setup(hass)
    registry = er.async_get(hass)
    lamp = registry.async_get_or_create("light", "test", "1", suggested_object_id="old")
    other = registry.async_get_or_create("light", "test", "2", suggested_object_id="x")
    await _set(
        hass,
        entry,
        [
            {"button": 1, "action": "short", "kind": "toggle",
             "entities": [lamp.entity_id, other.entity_id]},
            {"button": 2, "action": "hold", "kind": "turn_off",
             "entities": [other.entity_id]},
        ],
    )
    toggles = async_mock_service(hass, "homeassistant", "toggle")

    registry.async_update_entity(lamp.entity_id, new_entity_id="light.new")
    await hass.async_block_till_done()
    mappings = next(iter(entry.subentries.values())).data["mappings"]
    assert [item["entities"] for item in mappings] == [
        ["light.new", "light.x"],
        ["light.x"],
    ]
    assert hass.states.get("event.r5_2_button_1") is not None  # no reload needed
    _inject(hass, PROXY_A, _packet(1, 0, 1))
    await hass.async_block_till_done()
    assert toggles[0].data == {"entity_id": ["light.new", "light.x"]}


async def test_garage_doors_and_gates_are_not_offered(hass, hass_ws_client):
    """The protocol has no authentication: a forged press must not open them."""
    entry = await _setup(
        hass,
        mappings=[
            # chosen with an earlier version: keeps working and may stay
            {"button": 3, "action": "short", "kind": "cover_open",
             "entities": ["cover.garage"]},
        ],
    )
    subentry_id = next(iter(entry.subentries))
    hass.states.async_set("cover.garage", "closed", {"device_class": "garage"})
    hass.states.async_set("cover.front_door", "closed", {"device_class": "door"})
    hass.states.async_set("cover.living", "open", {"device_class": "blind"})
    hass.states.async_set("cover.plain", "open")
    # known to the registry only, for example while its integration is down
    er.async_get(hass).async_get_or_create(
        "cover", "test", "g", suggested_object_id="gate", original_device_class="gate"
    )
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": "sonoff_r5/remotes"})
    result = (await client.receive_json())["result"]
    assert result["barrier_cover_classes"] == ["garage", "gate", "door"]

    async def set_button(button, entities, kind="cover_open"):
        await client.send_json_auto_id(
            {
                "type": "sonoff_r5/set_button",
                "subentry_id": subentry_id,
                "button": button,
                "actions": {"double": {"kind": kind, "entities": entities}},
            }
        )
        return await client.receive_json()

    for barrier in ("cover.garage", "cover.front_door", "cover.gate"):
        for kind in ("cover_open", "cover_close", "cover_stop"):
            msg = await set_button(4, ["cover.living", barrier], kind)
            assert msg["error"]["code"] == "barrier_cover", (barrier, kind)
    assert (await set_button(4, ["cover.living", "cover.plain"]))["success"]

    # The one that was already on button 3 can stay there, nowhere else.
    msg = await set_button(3, ["cover.garage", "cover.living"], "cover_close")
    assert msg["success"]
    assert [item["entities"] for item in msg["result"]["mappings"]][0] == [
        "cover.garage",
        "cover.living",
    ]
    opened = async_mock_service(hass, "cover", "close_cover")
    _inject(hass, PROXY_A, _packet(3, 1, 1))
    await hass.async_block_till_done()
    assert len(opened) == 1

    # the list dialog applies the same rule
    flow_id = (await _reconfigure(hass, entry))["flow_id"]
    await _open(hass, flow_id, "button_5")
    result = await hass.config_entries.subentries.async_configure(
        flow_id,
        {
            "short": {"kind": "cover_open", "entities": ["cover.garage"]},
            "double": NONE,
            "hold": NONE,
        },
    )
    assert result["errors"] == {"base": "barrier_cover"}


async def test_websocket_button_must_be_a_number(hass, hass_ws_client):
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    for button in (True, 2.0, "2", 0, 7):
        await client.send_json_auto_id(
            {
                "type": "sonoff_r5/set_button",
                "subentry_id": next(iter(entry.subentries)),
                "button": button,
                "actions": {},
            }
        )
        msg = await client.receive_json()
        assert msg["error"]["code"] == "invalid_format", button


async def test_editor_commands_need_admin(hass, hass_ws_client, hass_admin_user):
    entry = await _setup(hass)
    subentry_id = next(iter(entry.subentries))
    hass_admin_user.groups = []
    client = await hass_ws_client(hass)
    for command in (
        {"type": "sonoff_r5/set_button", "subentry_id": subentry_id, "button": 1,
         "actions": {}},
        {"type": "sonoff_r5/copy", "from_subentry_id": subentry_id,
         "to_subentry_id": subentry_id},
    ):
        await client.send_json_auto_id(command)
        assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_editor_is_told_when_the_integration_is_not_loaded(
    hass, hass_ws_client
):
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "sonoff_r5/remotes"})
    result = (await client.receive_json())["result"]
    assert result["loaded"] is True
    assert len(result["remotes"]) == 1

    assert await hass.config_entries.async_unload(entry.entry_id)
    await client.send_json_auto_id({"type": "sonoff_r5/remotes"})
    result = (await client.receive_json())["result"]
    assert result["loaded"] is False
    assert result["remotes"] == []


async def test_panel_stays_when_unloading_fails(hass):
    entry = await _setup(hass)
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await hass.config_entries.async_unload(entry.entry_id)
    assert frontend.async_panel_exists(hass, "sonoff-r5")


async def test_diagnostics_show_what_was_received_without_the_remote_ids(hass):
    entry = await _setup(hass)
    _inject(hass, PROXY_A, B4_FIRST, rssi=-60)
    _inject(hass, PROXY_B, B4_FIRST, rssi=-80)  # the same press, other proxy
    _inject(hass, PROXY_A, "0201021b05ffff0000")  # not a press
    _inject(hass, PROXY_A, B2, with_raw=False)
    await hass.async_block_till_done()

    data = await async_get_config_entry_diagnostics(hass, entry)
    manifest = json.loads(
        (Path(__file__).parent.parent / "custom_components" / DOMAIN / "manifest.json")
        .read_text()
    )
    assert data["version"] == manifest["version"]
    assert data["counters"] == {
        "received": 4,
        "no_raw": 1,
        "ignored": 1,
        "duplicates": 1,
        "hold_repeats": 0,
        "presses": 1,
        "unconfigured": 0,
    }
    assert data["remotes"] == [
        {"name": "R5.2", "model": "R5", "id": "****C3D4", "mappings": []}
    ]
    assert data["scanners_without_raw"] == [PROXY_A]
    # One entry per press: its copy is counted on it, not listed.
    verdicts = [item["verdict"] for item in data["recent"]]
    assert verdicts == ["PRESS", "IGNORED", "NO-RAW"]
    press = data["recent"][0]
    assert press["button"] == 4 and press["action"] == "short"
    assert press["copies"] == 2
    assert press["heard_by"] == [
        {"scanner": PROXY_A, "rssi": -60},
        {"scanner": PROXY_B, "rssi": -80},
    ]
    assert press["configured"] is True
    assert press["raw"] == B4_FIRST.replace("a1b2c3d4", "xxxxc3d4")
    assert data["recent"][2]["raw"] is None
    assert "keys" not in press and "time" not in press
    # A diagnostics file gets shared: the full remote ID must not be in it.
    assert "a1b2c3d4" not in str(data).lower()


async def test_diagnostics_hide_the_id_of_a_remote_that_was_not_added(hass):
    entry = await _setup(hass, with_remote=False)
    _inject(hass, PROXY_A, B2)
    await hass.async_block_till_done()

    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["counters"]["presses"] == 1
    assert data["counters"]["unconfigured"] == 1
    assert data["recent"][0]["configured"] is False
    assert "a1b2c3d4" not in str(data).lower()


async def test_diagnostics_keep_the_last_presses_not_the_last_packets(hass):
    entry = await _setup(hass)
    hub = entry.runtime_data
    # 25 presses, each sent ten times and heard by two proxies, as in real use.
    for counter in range(25):
        raw = _packet(1 + counter % 6, 0, counter)
        for _ in range(10):
            _inject(hass, PROXY_A, raw, rssi=-60)
            _inject(hass, PROXY_B, raw, rssi=-85)
    await hass.async_block_till_done()

    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["counters"]["presses"] == 25
    assert data["counters"]["duplicates"] == 25 * 19
    recent = data["recent"]
    assert len(recent) == 20
    assert [item["sequence"] for item in recent] == [0xFF - n for n in range(5, 25)]
    assert all(item["verdict"] == "PRESS" and item["copies"] == 20 for item in recent)
    assert recent[-1]["heard_by"] == [
        {"scanner": PROXY_A, "rssi": -60},
        {"scanner": PROXY_B, "rssi": -85},
    ]
    # What dropped out of the list is forgotten, nothing piles up.
    assert len(hub._recent_by_key) == 20


async def test_diagnostics_count_a_held_button_on_its_long_press(hass):
    entry = await _setup(hass)
    clock = 1000.0
    with patch("custom_components.sonoff_r5.hub.monotonic", lambda: clock):
        for counter in range(5):  # one long hold: a new packet every 0.5 s
            for _ in range(3):
                _inject(hass, PROXY_A, _packet(3, 2, counter))
            clock += 0.5
        await hass.async_block_till_done()
        data = await async_get_config_entry_diagnostics(hass, entry)

    assert data["counters"]["presses"] == 1
    assert data["counters"]["hold_repeats"] == 4
    (hold,) = data["recent"]
    assert hold["verdict"] == "PRESS" and hold["action"] == "hold"
    assert hold["hold_repeats"] == 4
    assert hold["copies"] == 15


async def test_repair_issue_while_no_scanner_gives_raw_advertisements(hass):
    entry = await _setup(hass)
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, ISSUE_NO_RAW) is None

    _inject(hass, PROXY_A, B2, with_raw=False)
    await hass.async_block_till_done()
    issue = issues.async_get_issue(DOMAIN, ISSUE_NO_RAW)
    assert issue is not None
    assert issue.translation_placeholders == {"scanners": PROXY_A}
    assert issue.is_fixable is False

    # A proxy that does give raw data hears the remote: nothing to repair.
    _inject(hass, PROXY_B, B2)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, ISSUE_NO_RAW) is None

    # From now on a scanner without raw data is only a line in the log:
    # the remotes do work through the other one.
    _inject(hass, "AA:AA:AA:AA:AA:03", B4_FIRST, with_raw=False)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, ISSUE_NO_RAW) is None
    assert entry.runtime_data.counters["no_raw"] == 2


async def test_repair_issue_is_removed_with_the_integration(hass):
    entry = await _setup(hass)
    _inject(hass, PROXY_A, B2, with_raw=False)
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, ISSUE_NO_RAW) is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, ISSUE_NO_RAW) is None


def _discovery_flows(hass) -> list:
    return [
        flow
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if flow["context"]["source"] == "bluetooth"
    ]


async def _discovered(hass) -> None:
    """Wait for the discovery flows, which start as background tasks."""
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_remote_is_discovered_and_added_with_the_integration(hass):
    _inject(hass, PROXY_A, B2)
    await _discovered(hass)

    flows = _discovery_flows(hass)
    assert len(flows) == 1
    assert flows[0]["step_id"] == "bluetooth_confirm"
    assert flows[0]["context"]["title_placeholders"] == {"name": "R5"}

    # More presses, also of another button, do not open a second card.
    _inject(hass, PROXY_B, B4_FIRST)
    await _discovered(hass)
    assert len(_discovery_flows(hass)) == 1

    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"name": " Hall "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    (entry,) = hass.config_entries.async_entries(DOMAIN)
    (subentry,) = entry.subentries.values()
    assert subentry.title == "Hall"
    assert subentry.unique_id == "A1B2C3D4"
    assert subentry.data == {"device_id": "A1B2C3D4", "model": "R5", "mappings": []}
    assert hass.states.get("event.hall_button_1") is not None

    # The remote works at once.
    _inject(hass, PROXY_A, B4_SECOND)
    await hass.async_block_till_done()
    assert hass.states.get("event.hall_button_4").attributes["event_type"] == "short"


async def test_discovery_without_raw_data_offers_the_integration_only(hass):
    _inject(hass, PROXY_A, B2, with_raw=False)
    await _discovered(hass)

    (flow,) = _discovery_flows(hass)
    assert flow["step_id"] == "bluetooth_confirm_plain"
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert not entry.subentries


async def test_no_discovery_once_the_integration_exists(hass):
    await _setup(hass, with_remote=False)
    _inject(hass, PROXY_A, B2)
    await _discovered(hass)
    assert _discovery_flows(hass) == []


async def test_adding_by_hand_replaces_an_ignored_discovery(hass):
    _inject(hass, PROXY_A, B2)
    await _discovered(hass)
    (flow,) = _discovery_flows(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "ignore"},
        data={"unique_id": flow["context"]["unique_id"], "title": "Sonoff R5"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert _discovery_flows(hass) == []

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.source == "user"
