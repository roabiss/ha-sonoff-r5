"""End-to-end tests inside a real Home Assistant core."""

import asyncio
import time
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from bleak.backends.device import BLEDevice  # noqa: E402
from bleak.backends.scanner import AdvertisementData  # noqa: E402
from homeassistant.components import bluetooth, frontend  # noqa: E402
from homeassistant.components.bluetooth import (  # noqa: E402
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigSubentryData  # noqa: E402
from homeassistant.core import callback  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.helpers import device_registry as dr  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
    async_mock_service,
)

from custom_components.sonoff_r5 import device_trigger  # noqa: E402
from custom_components.sonoff_r5.const import DOMAIN  # noqa: E402
from custom_components.sonoff_r5.protocol import ADDRESS  # noqa: E402

B4_FIRST = "0201021b05ffffee1bc878f64a4790bfa1b2c3d48986b337d6ae9d26706f05"
B4_SECOND = "0201021b05ffffee1bc878f64a4790bea1b2c3d4a5aa9f1bfa82b1095cb3ce"
B2 = "0201021b05ffffee1bc878f64a4790bda1b2c3d40b0433b5542c1fa6f2e644"

PROXY_A = "AA:AA:AA:AA:AA:01"
PROXY_B = "AA:AA:AA:AA:AA:02"

pytestmark = pytest.mark.usefixtures("enable_bluetooth")


def _inject(hass, source: str, raw_hex: str, rssi: int = -70) -> None:
    """Feed one advertisement into the Bluetooth manager, uuids like a proxy."""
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
            raw=raw,
        )
    )


async def _setup(hass, with_remote: bool = True) -> MockConfigEntry:
    subentries = (
        [
            ConfigSubentryData(
                data={"device_id": "A1B2C3D4", "model": "R5", "mappings": []},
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
    await _setup(hass)
    for n in range(1, 7):
        assert hass.states.get(f"event.r5_2_button_{n}") is not None
    device = dr.async_get(hass).async_get_device({(DOMAIN, "A1B2C3D4")})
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
        "Button 4 — double: Toggle light.b; "
        "long: Turn on scene.seara"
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


async def test_mappings_made_with_version_0_2_still_work(hass):
    entry = await _setup(hass)
    subentry = next(iter(entry.subentries.values()))
    hass.config_entries.async_update_subentry(
        entry,
        subentry,
        data={
            **subentry.data,
            "mappings": [
                {
                    "button": 2,
                    "action": "short",
                    "kind": "scene",
                    "entities": ["scene.seara"],
                },
            ],
        },
    )
    scenes = async_mock_service(hass, "scene", "turn_on")
    _inject(hass, PROXY_A, _packet(2, 0, 1))
    await hass.async_block_till_done()
    assert len(scenes) == 1
    result = await _reconfigure(hass, entry)
    assert result["menu_options"]["button_2"] == "Button 2 — short: Turn on scene.seara"


async def test_device_trigger(hass):
    await _setup(hass)
    device = dr.async_get(hass).async_get_device({(DOMAIN, "A1B2C3D4")})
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
    device = dr.async_get(hass).async_get_device({(DOMAIN, "A1B2C3D4")})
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
        "Button 1 — short: Brighter light.b; long: Blinds stop cover.living"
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
    await _setup(hass)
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
    device = dr.async_get(hass).async_get_device({(DOMAIN, "A1B2C3D4")})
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
