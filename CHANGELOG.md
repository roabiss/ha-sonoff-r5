# Changelog

## 0.8.1

Restart Home Assistant after updating.

- Diagnostics: the download lists the last 20 presses instead of the last 20 packets. A remote sends every press about ten times, so the old list held only the last two presses. Each press now shows how many copies arrived and which scanners heard it, strongest first; further packets of a held button are counted on its long press
- The icon in the integrations list has a transparent background; the logo is unchanged

## 0.8.0

Restart Home Assistant after updating.

Added

- Discovery: while the integration is not set up yet, pressing a button on a remote makes Home Assistant offer it under “Discovered”; confirming adds the integration together with that remote. Further remotes are added with “Add remote”, as before
- Diagnostics download (integration page → three-dot menu): remotes, Bluetooth scanners, counters and the last 20 received packets. Remote IDs are shortened in the file
- A Repairs message when a remote is heard only by Bluetooth adapters that do not provide raw advertisements, so nothing can be decoded; it disappears when the first press is decoded

Documentation

- README: the brightness steps (10% per press, 5% while held) and a note that the code was written with the help of an AI assistant

## 0.7.0

Requires Home Assistant 2026.8 or newer (was 2026.2). Restart Home Assistant after updating.

Fixed

- A press no longer uses a device lookup that Home Assistant will remove in 2027.8 (it already logged a warning)
- A press made while the integration was reloading or turned off is no longer carried out when it starts again, and a late retransmission after a reload no longer runs the action a second time
- Identifying a button by holding it (“let me press it”) no longer changes the brightness mapped to that button
- Deleting a remote while its dialog is open ends the dialog with a message instead of an error
- “Add remote” ends at once when the integration is reloaded, instead of waiting 60 seconds for nothing
- Two “let me press it” dialogs on the same remote no longer cancel each other
- A button with an action this version does not know is skipped instead of failing on every press
- Editor: a change made just before opening another button, another remote or leaving the page is saved
- Editor: when a button is incomplete (an action without a target) it says “Not saved yet” instead of silently keeping the old setting
- Editor: no event subscription is left behind when the page is closed while loading
- Editor: the list of remotes is refreshed when you return to the page; an integration that is not loaded is no longer shown as “No remote yet”
- The editor stays available if unloading the integration fails

Changed

- Something a button controls that no longer exists is marked as *missing* in the editor and in the dialog, and named once in the log; if it only got another entity ID, the button follows it
- Garage doors, gates and doors are no longer offered for the blinds actions, because the remotes cannot tell a real press from a forged one. One that is already set keeps working and can stay on its button
- “Scene” and “script” actions saved by version 0.2 are converted to “Turn on” once, at the first start; they behave the same
- Editor on phones: 16 px text in the search field (no zoom on iOS) and larger touch targets; selected buttons, the search field and the save status are exposed to screen readers
- Menu of the dialog: clearer wording for a new remote

Under the hood

- One piece of code builds and checks what a button does, for both the dialog and the editor
- Tests run on Home Assistant 2026.12 (Python 3.14) with the official `pytest-homeassistant` package, with pinned versions; new tests send raw packets through two real remote scanners and fail if the advertisement history is no longer cleared; the editor has its own tests
- A release is published only after all checks passed
- Removed compatibility code for Home Assistant versions older than 2026.8 and unused texts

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
