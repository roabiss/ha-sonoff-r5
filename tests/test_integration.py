"""End-to-end tests inside a real Home Assistant core."""

import asyncio
import time

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from bleak.backends.device import BLEDevice  # noqa: E402
from bleak.backends.scanner import AdvertisementData  # noqa: E402
from homeassistant.components import bluetooth  # noqa: E402
from homeassistant.components.bluetooth import (  # noqa: E402
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigSubentryData  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.helpers import device_registry as dr  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
)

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
                data={"device_id": "5ADFA1D7", "model": "R5"},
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
