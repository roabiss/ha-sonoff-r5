"""Receives eWeLink-Remote advertisements and dispatches button presses."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
import logging
from time import monotonic
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import (
    CONF_ACTION,
    CONF_BUTTON,
    CONF_ENTITIES,
    CONF_KIND,
    CONF_MAPPINGS,
    DEDUP_WINDOW,
    DOMAIN,
    EVENT_PRESS,
    HOLD_REPEAT_WINDOW,
    KIND_SERVICES,
    REPEAT_KINDS,
    SUBENTRY_REMOTE,
)
from .protocol import ADDRESS, ButtonPress, decrypt, parse

_LOGGER = logging.getLogger(__name__)

PressListener = Callable[[ButtonPress, BluetoothServiceInfoBleak], None]


class R5Hub:
    """One Bluetooth subscription shared by all remotes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the hub."""
        self.hass = hass
        self._entry = entry
        self._listeners: dict[str, list[PressListener]] = {}
        self._any_listeners: list[PressListener] = []
        self._captures: dict[str, asyncio.Future[ButtonPress]] = {}
        self._recent: dict[bytes, float] = {}
        self._last_hold: dict[tuple[str, int], float] = {}
        self._sources_without_raw: set[str] = set()
        self._warned_no_clear = False
        self._cancel: CALLBACK_TYPE | None = None

    @callback
    def async_start(self) -> None:
        """Subscribe to the shared address of the remotes."""
        self._cancel = bluetooth.async_register_callback(
            self.hass,
            self._async_on_advertisement,
            BluetoothCallbackMatcher(address=ADDRESS, connectable=False),
            BluetoothScanningMode.PASSIVE,
        )

    @callback
    def async_stop(self) -> None:
        """Unsubscribe."""
        if self._cancel is not None:
            self._cancel()
            self._cancel = None
        for future in self._captures.values():
            future.cancel()
        self._captures.clear()

    @callback
    def async_listen(self, device_id: str, listener: PressListener) -> CALLBACK_TYPE:
        """Listen for presses of one remote."""
        listeners = self._listeners.setdefault(device_id, [])
        listeners.append(listener)

        @callback
        def _remove() -> None:
            listeners.remove(listener)

        return _remove

    @callback
    def async_listen_any(self, listener: PressListener) -> CALLBACK_TYPE:
        """Listen for presses of any remote, configured or not."""
        self._any_listeners.append(listener)

        @callback
        def _remove() -> None:
            self._any_listeners.remove(listener)

        return _remove

    @callback
    def async_capture(self, device_id: str) -> asyncio.Future[ButtonPress]:
        """Take the next press of a remote instead of acting on it.

        Used while the user picks a button in the mapping dialog, so that
        pressing it does not run the actions already mapped to it.
        """
        self.async_cancel_capture(device_id)
        future: asyncio.Future[ButtonPress] = self.hass.loop.create_future()
        self._captures[device_id] = future
        return future

    @callback
    def async_cancel_capture(self, device_id: str) -> None:
        """Stop capturing."""
        future = self._captures.pop(device_id, None)
        if future is not None and not future.done():
            future.cancel()

    @callback
    def _async_on_advertisement(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """Handle an advertisement from any scanner."""
        raw = service_info.raw
        if raw is None:
            if service_info.source not in self._sources_without_raw:
                self._sources_without_raw.add(service_info.source)
                _LOGGER.warning(
                    "Scanner %s does not provide raw advertisements; presses "
                    "heard only by it cannot be decoded",
                    service_info.source,
                )
            self._async_clear_history()
            return

        press = parse(raw)
        if press is None:
            _LOGGER.debug(
                "Ignored advertisement from %s: %s", service_info.source, raw.hex()
            )
            self._async_clear_history()
            return

        now = monotonic()
        if len(self._recent) > 64:
            self._recent = {
                key: seen
                for key, seen in self._recent.items()
                if now - seen < DEDUP_WINDOW
            }
        last_seen = self._recent.get(press.key)
        self._recent[press.key] = now

        verdict = "PRESS"
        if last_seen is not None and now - last_seen < DEDUP_WINDOW:
            verdict = "DUPLICATE"
        elif press.action == "hold":
            hold_key = (press.device_id, press.button)
            last_hold = self._last_hold.get(hold_key)
            self._last_hold[hold_key] = now
            if last_hold is not None and now - last_hold < HOLD_REPEAT_WINDOW:
                verdict = "HOLD-REPEAT"

        if _LOGGER.isEnabledFor(logging.DEBUG):
            dec = decrypt(raw)
            _LOGGER.debug(
                "%s remote=%s model=%s button=%d action=%s seq=%d source=%s "
                "rssi=%s uuids=%d raw=%s dec=%s",
                verdict,
                press.device_id,
                press.model,
                press.button,
                press.action,
                press.sequence,
                service_info.source,
                service_info.rssi,
                len(service_info.service_uuids),
                raw.hex(),
                dec.hex() if dec else None,
            )

        # Every remote shares one address, so Home Assistant sees them as a
        # single device: it merges their service UUIDs and prefers one
        # scanner. Clearing the history after each packet makes the next
        # press count as new data, from whichever scanner hears it.
        self._async_clear_history()

        if verdict == "DUPLICATE":
            return
        if verdict == "HOLD-REPEAT":
            # Still holding: only actions that continue while held run again.
            if press.device_id not in self._captures:
                self._async_run_mappings(press, repeat=True)
            return

        capture = self._captures.pop(press.device_id, None)
        if capture is not None and not capture.done():
            capture.set_result(press)
            return

        for listener in list(self._any_listeners):
            listener(press, service_info)
        for listener in list(self._listeners.get(press.device_id, ())):
            listener(press, service_info)

        device = dr.async_get(self.hass).async_get_device(
            identifiers={(DOMAIN, press.device_id)}
        )
        if device is not None:
            self.hass.bus.async_fire(
                EVENT_PRESS,
                {
                    "device_id": device.id,
                    "remote_id": press.device_id,
                    "type": press.action,
                    "subtype": f"button_{press.button}",
                },
            )
        self._async_run_mappings(press, repeat=False)

    @callback
    def _async_run_mappings(self, press: ButtonPress, *, repeat: bool) -> None:
        """Run what is mapped to a press of a configured remote."""
        subentry = next(
            (
                sub
                for sub in self._entry.subentries.values()
                if sub.subentry_type == SUBENTRY_REMOTE
                and sub.unique_id == press.device_id
            ),
            None,
        )
        if subentry is None:
            return
        for mapping in subentry.data.get(CONF_MAPPINGS, ()):
            if (
                mapping[CONF_BUTTON] != press.button
                or mapping[CONF_ACTION] != press.action
            ):
                continue
            if repeat and mapping[CONF_KIND] not in REPEAT_KINDS:
                continue
            self.hass.async_create_task(self._async_run_mapping(mapping, repeat))

    async def _async_run_mapping(self, mapping: Mapping[str, Any], repeat: bool) -> None:
        """Run the action mapped to a button."""
        kind = mapping[CONF_KIND]
        domain, service, extra = KIND_SERVICES[kind]
        if repeat:
            extra = REPEAT_KINDS[kind]
        try:
            await self.hass.services.async_call(
                domain,
                service,
                {"entity_id": list(mapping[CONF_ENTITIES]), **extra},
                blocking=True,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Action %s.%s on %s failed: %s",
                domain,
                service,
                mapping[CONF_ENTITIES],
                err,
            )

    @callback
    def _async_clear_history(self) -> None:
        """Forget the cached advertisement of the shared address."""
        clear = getattr(bluetooth, "async_clear_advertisement_history", None)
        if clear is None:
            if not self._warned_no_clear:
                self._warned_no_clear = True
                _LOGGER.warning(
                    "This Home Assistant version cannot clear the Bluetooth "
                    "advertisement history; with several proxies or several "
                    "remotes some presses may be missed. Please update Home "
                    "Assistant"
                )
            return
        try:
            clear(self.hass, ADDRESS)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Could not clear advertisement history", exc_info=True)
