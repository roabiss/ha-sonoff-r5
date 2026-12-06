"""Presses through real remote scanners, as Bluetooth proxies deliver them.

The other tests hand finished advertisements to the Bluetooth manager. Here
two ``BaseHaRemoteScanner`` objects receive raw bytes, so the packets pass
through everything Home Assistant does with a device that is heard by
several scanners: it keeps one scanner as the source of an address and drops
what a much weaker one hears. All remotes share one address, so without
``bluetooth.async_clear_advertisement_history`` after every packet a press
heard only by the far proxy is lost. These tests fail if that call goes away.
"""

import random
import time

from habluetooth import BaseHaRemoteScanner
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigSubentryData
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from custom_components.sonoff_r5.const import DOMAIN
from custom_components.sonoff_r5.protocol import ADDRESS

pytestmark = pytest.mark.usefixtures("enable_bluetooth")

REMOTES = {"A1B2C3D4": "one", "A1B2C3E5": "two"}
_TABLE = (15, 57, 190, 95, 39, 5, 190, 249, 102, 181)


def _packet(button: int, counter: int, remote: str) -> bytes:
    """Build the raw advertisement of a short press, as the remote sends it."""
    seed = (counter * 37 + 11) & 0xFF
    dec = [0, button - 1, 0, 0, 0, 0x11, counter, 0, 0x5A, 0xA5]
    enc = bytes(d ^ t ^ seed for d, t in zip(dec, _TABLE, strict=True))
    head = bytes.fromhex("0201021b05ffffee1bc878f64a4790") + bytes([0xFF - counter])
    return head + bytes.fromhex(remote) + bytes([seed]) + enc


class Proxy(BaseHaRemoteScanner):
    """A remote scanner fed with raw advertisements, like an ESPHome proxy."""

    def hear(self, raw: bytes, rssi: int) -> None:
        self._async_on_raw_advertisement(ADDRESS, rssi, raw, {}, time.monotonic())


@pytest.fixture
async def proxies(hass):
    """Two proxies: the remotes are near the first and far from the second."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sonoff R5",
        data={},
        subentries_data=[
            ConfigSubentryData(
                data={
                    "device_id": remote_id,
                    "model": "R5",
                    "mappings": [
                        {
                            "button": button,
                            "action": "short",
                            "kind": "toggle",
                            "entities": [f"light.{name}_{button}"],
                        }
                        for button in range(1, 7)
                    ],
                },
                subentry_type="remote",
                title=name,
                unique_id=remote_id,
            )
            for remote_id, name in REMOTES.items()
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    scanners = []
    cleanup = []
    for number in (1, 2):
        scanner = Proxy(f"AA:AA:AA:AA:AA:0{number}", f"proxy-{number}", None, False)
        cleanup.append(scanner.async_setup())
        cleanup.append(bluetooth.async_register_scanner(hass, scanner))
        scanners.append(scanner)
    yield scanners
    for undo in reversed(cleanup):
        undo()


def _toggled(calls) -> list[str]:
    return [call.data["entity_id"][0] for call in calls]


async def test_press_heard_only_by_the_far_proxy(hass, proxies):
    near, far = proxies
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    near.hear(_packet(1, 1, "A1B2C3D4"), rssi=-40)
    far.hear(_packet(2, 2, "A1B2C3D4"), rssi=-98)  # the next press, far only
    far.hear(_packet(2, 2, "A1B2C3D4"), rssi=-98)  # its retransmission
    near.hear(_packet(3, 3, "A1B2C3D4"), rssi=-40)
    await hass.async_block_till_done()
    assert _toggled(toggles) == ["light.one_1", "light.one_2", "light.one_3"]


async def test_other_remote_heard_only_by_the_far_proxy(hass, proxies):
    """Two remotes are one Bluetooth device to Home Assistant."""
    near, far = proxies
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    near.hear(_packet(1, 1, "A1B2C3D4"), rssi=-40)
    far.hear(_packet(1, 1, "A1B2C3E5"), rssi=-98)
    near.hear(_packet(1, 2, "A1B2C3D4"), rssi=-40)
    await hass.async_block_till_done()
    assert _toggled(toggles) == ["light.one_1", "light.two_1", "light.one_1"]


async def test_every_press_runs_once_with_two_proxies_and_two_remotes(hass, proxies):
    toggles = async_mock_service(hass, "homeassistant", "toggle")
    rnd = random.Random(3)
    expected = []
    for counter in range(1, 61):
        remote_id, name = rnd.choice(list(REMOTES.items()))
        button = rnd.randrange(1, 7)
        raw = _packet(button, counter, remote_id)
        expected.append(f"light.{name}_{button}")
        heard = rnd.choice(("both", "both", "near", "far"))
        strong, weak = proxies if rnd.random() < 0.5 else reversed(proxies)
        for _ in range(rnd.randrange(1, 5)):  # retransmissions
            if heard != "far":
                strong.hear(raw, rssi=-55)
            if heard != "near":
                weak.hear(raw, rssi=-92)
    await hass.async_block_till_done()
    assert _toggled(toggles) == expected
