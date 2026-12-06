# Changelog

## 0.6.2

- Brand images: logo added next to the icon
- Tests: the real remote ID was replaced with a made-up one; S-MATE2 is covered by simulated packets

## 0.6.1

- Brightness on a long press changes in finer steps (5% per packet while the button is held)

## 0.6.0

- Diagnostic sensors on each remote: signal strength (with the proxy that received the press) and last seen
- Editor: copy all buttons from another remote
- Automated checks on GitHub: tests, Home Assistant validation, HACS validation

## 0.5.0

- New actions under “More”: brighter, dimmer, blinds up, blinds down, blinds stop
- Brighter and dimmer on a long press keep going while the button is held
- The editor only offers what the chosen action can control (lights for brightness, covers for blinds)

## 0.4.3

- Richer description: feature list, badges, one-click buttons for HACS and for adding the integration
- HACS shows the minimum Home Assistant version (2026.2)

## 0.4.2

First public test release.

- Sonoff R5 (and, untested, S-MATE2) remotes received through Home Assistant Bluetooth adapters and proxies; no MQTT, no code on the ESP
- Add a remote by pressing one of its buttons
- Visual editor: click a button on the picture of the remote and choose what it does on a short, double and long press
- Event entities and device triggers for automations
- A long press fires once, however long the button is held
- English and Romanian

Requires a recent Home Assistant (developed against 2026.12). Restart Home Assistant after installing or updating.
