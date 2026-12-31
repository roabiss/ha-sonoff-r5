# Notice: sources, licenses, trademarks

Status checked on 2026-12-06.

## This project

Code, tests, documentation and artwork in this repository are released under
the MIT License (see `LICENSE`). The logo and the icon (`assets/logo.svg`, `assets/icon.svg` and the files in
`custom_components/sonoff_r5/brand/`) is original artwork made for this
project and is covered by the same license.

## Sources used

| Source | What it was used for | License | Code copied |
|---|---|---|---|
| [Flobul/Tasmota-eWeLinkRemote](https://github.com/Flobul/Tasmota-eWeLinkRemote) (`ewe_remote.be` v0.7.0) | Description of the eWeLink-Remote protocol: field positions, the XOR decryption step and its key table, the device type codes | No license file or license statement in the repository | No. `protocol.py` is an independent Python implementation written from the protocol description. The key table and field positions are properties of the remotes' own protocol. |
| [ESPHome Devices: Sonoff BLE](https://devices.esphome.io/devices/sonoff-ble/) | Background: the advertisement is a list of 32-bit service UUIDs, with a `0x78F6` marker | Community documentation page | No. Its button code table is not used. |
| [Home Assistant](https://github.com/home-assistant/core) and its [developer documentation](https://developers.home-assistant.io/docs/core/bluetooth/api) | Public APIs the integration calls (Bluetooth, config entries, event entities, device triggers) | Apache-2.0 | No. The integration only uses the public APIs. |
| [habluetooth](https://github.com/Bluetooth-Devices/habluetooth) | Read to understand how advertisements are merged and deduplicated | Apache-2.0 | No. |
| [aaron13223/ha-ewelink-remote-local](https://github.com/aaron13223/ha-ewelink-remote-local) | Read for comparison (another Home Assistant integration for these remotes). Ideas taken for version 0.8.0: discovering a remote by the service UUID `0x1BEEFFFF`, a diagnostics download, a Repairs message when raw advertisements are missing | MIT | No. Those features were written for this integration's own structure. |
| [SONOFF help: integrating R5 / S-MATE](https://help.sonoff.tech/docs/How-to-Integrate-SONOFF-R5-SMate-into-Home-Assistant) | Product background | Vendor documentation | No. |
| [pytest-homeassistant](https://pypi.org/project/pytest-homeassistant/) | Test dependency only, not distributed | Apache-2.0 | No. |
| [jsdom](https://github.com/jsdom/jsdom) | Test dependency of the editor tests only, not distributed | MIT | No. |

The test packets in `tests/` were captured from the author's own remote; the
remote ID inside them was replaced with a made-up one. S-MATE2 support is
covered only by simulated packets.

## Trademarks and affiliation

SONOFF, eWeLink, SwitchMan, R5 and S-MATE are trademarks of their respective
owners. Bluetooth is a trademark of Bluetooth SIG. Home Assistant is a
trademark of the Open Home Foundation. The names are used only to say which
devices and software this integration works with.

This is an independent, unofficial project. It is not affiliated with,
endorsed by or supported by SONOFF, eWeLink (CoolKit), the Home Assistant
project or the authors of the sources above.

## No warranty

The software is provided "as is", without warranty of any kind, as stated in
`LICENSE`. It works by decoding radio advertisements that the remotes
broadcast; the protocol has no authentication, so do not use it to control
anything where a missed or forged button press could cause harm (locks,
alarms, heating appliances, garage doors).
