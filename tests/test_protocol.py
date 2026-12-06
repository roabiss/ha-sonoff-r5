"""Protocol tests on packets captured from a real R5 (id 5ADFA1D7)."""

import importlib.util
import pathlib
import sys

_PATH = (
    pathlib.Path(__file__).parent.parent
    / "custom_components"
    / "sonoff_r5"
    / "protocol.py"
)
_SPEC = importlib.util.spec_from_file_location("sonoff_r5_protocol", _PATH)
protocol = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = protocol
_SPEC.loader.exec_module(protocol)

# Button 4 short, button 4 short again, button 2 short.
PACKETS = [
    ("0201021b05ffffee1bc878f64a4790bf5adfa1d78986b337d6ae9d26706f05", 4, 0xBF),
    ("0201021b05ffffee1bc878f64a4790be5adfa1d7a5aa9f1bfa82b1095cb3ce", 4, 0xBE),
    ("0201021b05ffffee1bc878f64a4790bd5adfa1d70b0433b5542c1fa6f2e644", 2, 0xBD),
]


def test_real_packets():
    for hexdata, button, sequence in PACKETS:
        press = protocol.parse(bytes.fromhex(hexdata))
        assert press is not None
        assert press.device_id == "5ADFA1D7"
        assert press.model == "R5"
        assert press.button == button
        assert press.action == "short"
        assert press.sequence == sequence


def test_same_button_twice_has_different_keys():
    first = protocol.parse(bytes.fromhex(PACKETS[0][0]))
    second = protocol.parse(bytes.fromhex(PACKETS[1][0]))
    assert first.key != second.key


def test_retransmission_has_same_key():
    raw = bytes.fromhex(PACKETS[0][0])
    assert protocol.parse(raw).key == protocol.parse(bytes(raw)).key


def test_without_flags_structure():
    raw = bytes.fromhex(PACKETS[0][0])[3:]
    assert protocol.parse(raw).button == 4


def test_rejects_garbage():
    good = bytearray.fromhex(PACKETS[0][0])
    assert protocol.parse(None) is None
    assert protocol.parse(b"") is None
    assert protocol.parse(bytes(good[:20])) is None
    bad_marker = bytearray(good)
    bad_marker[10] = 0x00
    assert protocol.parse(bytes(bad_marker)) is None
    bad_type = bytearray(good)
    bad_type[13] = 0x12
    assert protocol.parse(bytes(bad_type)) is None
    bad_button = bytearray(good)
    bad_button[22] ^= 0x08
    assert protocol.parse(bytes(bad_button)) is None


def test_decrypt_matches_manual_decoding():
    dec = protocol.decrypt(bytes.fromhex(PACKETS[0][0]))
    assert dec.hex() == "00030000001111008039"
