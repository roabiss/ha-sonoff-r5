"""End-to-end tests inside a real Home Assistant core."""

import asyncio
import time
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from bleak.backends.device import BLEDevice  # noqa: E402
from bleak.backends.scanner import AdvertisementData  # noqa: E402
from homeassistant.components import bluetooth  # noqa: E402
from homeassistant.components.bluetooth import (  # noqa: E402
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigSubentryData  # noqa: E402
from homeassistant.core import callback  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.helpers import device_registry as dr  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
    async_mock_service,
)

from custom_components.sonoff_r5 import device_trigger  # noqa: E402
from custom_components.sonoff_r5.const import DOMAIN  # noqa: E402
from custom_components.sonoff_r5.protocol import ADDRESS  # noqa: E402

B4_FIRST = "0201021b05ffffee1bc878f64a4790bf5adfa1d78986b337d6ae9d26706f05"
B4_SECOND = "0201021b05ffffee1bc878f64a4790be5adfa1d7a5aa9f1bfa82b1095cb3ce"
B2 = "0201021b05ffffee1bc878f64a4790bd5adfa1d70b0433b5542c1fa6f2e644"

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
                data={"device_id": "5ADFA1D7", "model": "R5", "mappings": []},
                subentry_type="remote",
                title="R5.2",
                unique_id="5ADFA1D7",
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
    device = dr.async_get(hass).async_get_device({(DOMAIN, "5ADFA1D7")})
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
    assert result["description_placeholders"]["device_id"] == "5ADFA1D7"

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "R5.2"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("event.r5_2_button_1") is not None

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


def _packet(button: int, action: int, counter: int, remote: str = "5ADFA1D7") -> str:
    """Build a raw advertisement the way the remote encrypts it."""
    seed = (counter * 37 + 11) & 0xFF
    dec = [0, button - 1, action, 0, 0, 0x11, counter, 0, 0x5A, 0xA5]
    enc = bytes(d ^ t ^ seed for d, t in zip(dec, _TABLE, strict=True))
    head = bytes.fromhex("0201021b05ffffee1bc878f64a4790") + bytes([0xFF - counter])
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


async def test_map_button_from_ui_and_run_it(hass):
    entry = await _setup(hass)
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    scenes = async_mock_service(hass, "scene", "turn_on")
    seen = _events(hass)

    result = await _reconfigure(hass, entry)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["add_mapping", "finish"]

    # Add: press button 4 double -> toggle light.b
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "add_mapping"}
    )
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0)
    _inject(hass, PROXY_A, _packet(4, 1, 1))
    await hass.async_block_till_done()
    assert seen == []  # the press was captured by the dialog, nothing ran
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert result["step_id"] == "kind", result
    assert result["description_placeholders"] == {"button": "4", "press": "double"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"kind": "toggle"}
    )
    assert result["step_id"] == "target"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"entities": ["light.b"]}
    )
    assert result["type"] is FlowResultType.MENU
    assert "4 · double → Toggle: light.b" in result["description_placeholders"][
        "mappings"
    ]
    assert result["menu_options"] == ["add_mapping", "remove_mapping", "finish"]

    # Add a second one in the same dialog: button 1 short -> scene
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "add_mapping"}
    )
    await asyncio.sleep(0)
    _inject(hass, PROXY_A, _packet(1, 0, 2))
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"kind": "scene"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"entities": ["scene.seara"]}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "finish"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    # The mappings work, and only for the exact button and press type.
    _inject(hass, PROXY_A, _packet(4, 0, 3))  # button 4 short: not mapped
    await hass.async_block_till_done()
    assert toggles == []
    _inject(hass, PROXY_A, _packet(4, 1, 4))
    _inject(hass, PROXY_B, _packet(4, 1, 4))  # same press via second proxy
    await hass.async_block_till_done()
    assert len(toggles) == 1
    assert toggles[0].data == {"entity_id": ["light.b"]}
    _inject(hass, PROXY_A, _packet(1, 0, 5))
    await hass.async_block_till_done()
    assert len(scenes) == 1
    assert scenes[0].data == {"entity_id": ["scene.seara"]}
    assert hass.states.get("event.r5_2_button_4") is not None  # no reload broke it

    # Remove the first mapping.
    result = await _reconfigure(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "remove_mapping"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"remove": ["1"]}
    )
    assert result["type"] is FlowResultType.MENU
    _inject(hass, PROXY_A, _packet(4, 1, 6))
    await hass.async_block_till_done()
    assert len(toggles) == 1


async def test_mapping_dialog_timeout_returns_to_menu(hass):
    entry = await _setup(hass)
    result = await _reconfigure(hass, entry)
    with patch("custom_components.sonoff_r5.config_flow.PRESS_TIMEOUT", 0.01):
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"next_step_id": "add_mapping"}
        )
        await asyncio.sleep(0.05)
        await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.MENU


async def test_device_trigger(hass):
    await _setup(hass)
    device = dr.async_get(hass).async_get_device({(DOMAIN, "5ADFA1D7")})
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
