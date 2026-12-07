"""Decoder for the eWeLink-Remote BLE protocol (Sonoff R5, S-MATE2).

Pure Python, no Home Assistant imports, so it can be tested on its own.

The protocol (field positions, XOR decryption and its key table) was
documented by the Tasmota Berry driver of Flobul:
https://github.com/Flobul/Tasmota-eWeLinkRemote
This is an independent implementation; see NOTICE.md for all sources.

Every remote advertises from the same MAC address. The advertisement holds
one "incomplete list of 32-bit service UUIDs" structure (AD type 0x05) with
26 bytes of payload, called ``p`` below:

    p[5:7]    marker 0x78 0xF6
    p[8]      device type (0x47 = R5, 0x46 = S-MATE2)
    p[10]     sequence, decreases by one on every press
    p[11:15]  device id
    p[15]     seed
    p[16:26]  encrypted data: dec[i] = p[16 + i] ^ XOR_TABLE[i] ^ seed
              dec[1] = button index (0-based), dec[2] = action index
"""

from __future__ import annotations

from dataclasses import dataclass

ADDRESS = "66:55:44:33:22:11"

ACTIONS: tuple[str, ...] = ("short", "double", "hold")

# device type byte -> (model, number of buttons)
DEVICE_TYPES: dict[int, tuple[str, int]] = {
    0x46: ("S-MATE2", 3),
    0x47: ("R5", 6),
}

_XOR_TABLE = (15, 57, 190, 95, 39, 5, 190, 249, 102, 181)

_AD_TYPE_UUID32_INCOMPLETE = 0x05
_PAYLOAD_LEN = 26


@dataclass(frozen=True, slots=True)
class ButtonPress:
    """One decoded button press."""

    device_id: str
    model: str
    button: int
    action: str
    sequence: int
    key: bytes
    """Bytes that identify this exact press; equal for retransmissions."""


def button_count(model: str) -> int:
    """Return the number of buttons of a model."""
    for name, count in DEVICE_TYPES.values():
        if name == model:
            return count
    return 6


def _find_payload(raw: bytes) -> bytes | None:
    """Return the payload of the 32-bit UUID list structure, if present."""
    pos = 0
    end = len(raw)
    while pos + 1 < end:
        length = raw[pos]
        if length == 0:
            return None
        nxt = pos + 1 + length
        if nxt > end:
            return None
        if raw[pos + 1] == _AD_TYPE_UUID32_INCOMPLETE:
            return raw[pos + 2 : nxt]
        pos = nxt
    return None


def _press_payload(raw: bytes) -> bytes | None:
    """Return ``p`` if the advertisement has the size of a press."""
    p = _find_payload(raw)
    if p is None or len(p) < _PAYLOAD_LEN:
        return None
    return p


def _decrypt(p: bytes) -> bytes:
    seed = p[15]
    return bytes(p[16 + i] ^ _XOR_TABLE[i] ^ seed for i in range(10))


def parse(raw: bytes | None) -> ButtonPress | None:
    """Decode a raw advertisement; return None if it is not a valid press."""
    if not raw:
        return None
    p = _press_payload(raw)
    if p is None:
        return None
    if p[5] != 0x78 or p[6] != 0xF6:
        return None
    device_type = DEVICE_TYPES.get(p[8])
    if device_type is None:
        return None
    model, buttons = device_type

    dec = _decrypt(p)
    button, action = dec[1], dec[2]
    if button >= buttons or action >= len(ACTIONS):
        return None

    return ButtonPress(
        device_id=p[11:15].hex().upper(),
        model=model,
        button=button + 1,
        action=ACTIONS[action],
        sequence=p[10],
        key=bytes(p[8:_PAYLOAD_LEN]),
    )


def decrypt(raw: bytes) -> bytes | None:
    """Return the 10 decrypted bytes, for diagnostics."""
    p = _press_payload(raw)
    return None if p is None else _decrypt(p)
