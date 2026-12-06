"""Receives eWeLink-Remote advertisements and dispatches button presses."""

from __future__ import annotations

from collections.abc import Callable
import logging
import time

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback

from .const import DEDUP_WINDOW
from .protocol import ADDRESS, ButtonPress, decrypt, parse

_LOGGER = logging.getLogger(__name__)

PressListener = Callable[[ButtonPress, BluetoothServiceInfoBleak], None]


class R5Hub:
    """One Bluetooth subscription shared by all remotes."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the hub."""
        self.hass = hass
        self._listeners: dict[str, list[PressListener]] = {}
        self._any_listeners: list[PressListener] = []
        self._recent: dict[bytes, float] = {}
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

        now = time.monotonic()
        if len(self._recent) > 64:
            self._recent = {
                key: seen
                for key, seen in self._recent.items()
                if now - seen < DEDUP_WINDOW
            }
        last_seen = self._recent.get(press.key)
        self._recent[press.key] = now
        duplicate = last_seen is not None and now - last_seen < DEDUP_WINDOW

        if _LOGGER.isEnabledFor(logging.DEBUG):
            dec = decrypt(raw)
            _LOGGER.debug(
                "%s remote=%s model=%s button=%d action=%s seq=%d source=%s "
                "rssi=%s uuids=%d raw=%s dec=%s",
                "DUPLICATE" if duplicate else "PRESS",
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

        if duplicate:
            return

        for listener in list(self._any_listeners):
            listener(press, service_info)
        for listener in list(self._listeners.get(press.device_id, ())):
            listener(press, service_info)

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
