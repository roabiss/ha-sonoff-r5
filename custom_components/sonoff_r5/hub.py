"""Receives eWeLink-Remote advertisements and dispatches button presses."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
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
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.util.hass_dict import HassKey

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
    ISSUE_NO_RAW,
    KIND_SERVICES,
    REPEAT_KINDS,
    SUBENTRY_REMOTE,
)
from .mappings import rename_entity
from .protocol import ADDRESS, ButtonPress, decrypt, parse

_LOGGER = logging.getLogger(__name__)

PressListener = Callable[[ButtonPress, BluetoothServiceInfoBleak], None]

# Above this many remembered presses the expired ones are dropped.
_PURGE_SIZE = 64

# How many presses (and packets that could not be decoded) are kept for the
# diagnostics download. The copies of a press are counted on its entry.
_RECENT_EVENTS = 20


@dataclass(slots=True)
class PressMemory:
    """Which presses were already handled.

    Kept outside the hub, so a retransmission that arrives after the
    integration was reloaded is still recognized as the same press.
    """

    recent: dict[bytes, float] = field(default_factory=dict)
    last_hold: dict[tuple[str, int], float] = field(default_factory=dict)


DATA_MEMORY: HassKey[PressMemory] = HassKey(f"{DOMAIN}_press_memory")


def _purge(seen: dict[Any, float], now: float, window: float) -> None:
    """Drop the entries that are too old to matter."""
    if len(seen) <= _PURGE_SIZE:
        return
    for key in [key for key, when in seen.items() if now - when >= window]:
        del seen[key]


class R5Hub:
    """One Bluetooth subscription shared by all remotes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the hub."""
        self.hass = hass
        self._entry = entry
        # What the entities depend on; a change of it needs a reload.
        self.remotes = remote_names(entry)
        self._listeners: dict[str, list[PressListener]] = {}
        self._waiters: set[asyncio.Future[ButtonPress]] = set()
        self._captures: dict[str, asyncio.Future[ButtonPress]] = {}
        self._captured_holds: set[tuple[str, int]] = set()
        self._memory = hass.data.setdefault(DATA_MEMORY, PressMemory())
        self._sources_without_raw: set[str] = set()
        # Whether any scanner delivered a raw advertisement since the start.
        self._raw_seen = False
        # For the diagnostics download.
        self.counters: dict[str, int] = dict.fromkeys(
            (
                "received",
                "no_raw",
                "ignored",
                "duplicates",
                "hold_repeats",
                "presses",
                "unconfigured",
            ),
            0,
        )
        self.recent: deque[dict[str, Any]] = deque()
        # packet key -> the entry of ``recent`` it belongs to
        self._recent_by_key: dict[bytes, dict[str, Any]] = {}
        self._warned: set[str] = set()
        self._cancel: list[CALLBACK_TYPE] = []

    @callback
    def async_start(self) -> None:
        """Subscribe to the shared address of the remotes."""
        # Home Assistant replays the advertisement it still remembers to a
        # new callback. That one was sent while nobody listened (during a
        # reload, or with the integration turned off): forget it instead of
        # acting on a stale press.
        self._async_clear_history()
        self._cancel = [
            bluetooth.async_register_callback(
                self.hass,
                self._async_on_advertisement,
                BluetoothCallbackMatcher(address=ADDRESS, connectable=False),
                BluetoothScanningMode.PASSIVE,
            ),
            self.hass.bus.async_listen(
                er.EVENT_ENTITY_REGISTRY_UPDATED, self._async_on_entity_registry
            ),
        ]

    @callback
    def async_stop(self) -> None:
        """Unsubscribe, and end whatever was waiting for a press."""
        for cancel in self._cancel:
            cancel()
        self._cancel = []
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_NO_RAW)
        for future in (*self._captures.values(), *self._waiters):
            future.cancel()
        self._captures.clear()
        self._waiters.clear()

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
    def async_wait_any(self) -> asyncio.Future[ButtonPress]:
        """Return a future for the next press of any remote, configured or not.

        The press is still handled as usual. The future is cancelled when
        the hub stops; whoever waits may cancel it too.
        """
        future: asyncio.Future[ButtonPress] = self.hass.loop.create_future()
        self._waiters.add(future)
        future.add_done_callback(self._waiters.discard)
        return future

    @callback
    def async_capture(self, device_id: str) -> asyncio.Future[ButtonPress]:
        """Take the next press of a remote instead of acting on it.

        Used while the user picks a button in the mapping dialog, so that
        pressing it does not run the actions already mapped to it. A remote
        has one capture at a time: a new one cancels the one before it. The
        future is cancelled when the hub stops; whoever waits may cancel it.
        """
        previous = self._captures.get(device_id)
        if previous is not None:
            previous.cancel()
        future: asyncio.Future[ButtonPress] = self.hass.loop.create_future()
        self._captures[device_id] = future

        def _forget(done: asyncio.Future[ButtonPress]) -> None:
            # Only its own entry: by now another capture may have replaced it.
            if self._captures.get(device_id) is done:
                del self._captures[device_id]

        future.add_done_callback(_forget)
        return future

    @callback
    def _async_on_advertisement(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """Handle an advertisement from any scanner."""
        self.counters["received"] += 1
        raw = service_info.raw
        if raw is None:
            self.counters["no_raw"] += 1
            self._remember(service_info, "NO-RAW")
            if service_info.source not in self._sources_without_raw:
                self._sources_without_raw.add(service_info.source)
                _LOGGER.warning(
                    "Scanner %s does not provide raw advertisements; presses "
                    "heard only by it cannot be decoded",
                    service_info.source,
                )
                if not self._raw_seen:
                    # Nothing could be decoded so far: tell the user why.
                    self._async_raise_no_raw_issue()
            self._async_clear_history()
            return

        if not self._raw_seen:
            self._raw_seen = True
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_NO_RAW)

        press = parse(raw)
        if press is None:
            self.counters["ignored"] += 1
            self._remember(service_info, "IGNORED")
            _LOGGER.debug(
                "Ignored advertisement from %s: %s", service_info.source, raw.hex()
            )
            self._async_clear_history()
            return

        now = monotonic()
        recent = self._memory.recent
        last_hold = self._memory.last_hold
        _purge(recent, now, DEDUP_WINDOW)
        _purge(last_hold, now, HOLD_REPEAT_WINDOW)
        last_seen = recent.get(press.key)
        recent[press.key] = now

        button_key = (press.device_id, press.button)
        verdict = "PRESS"
        if last_seen is not None and now - last_seen < DEDUP_WINDOW:
            verdict = "DUPLICATE"
        elif press.action == "hold":
            previous = last_hold.get(button_key)
            last_hold[button_key] = now
            if previous is not None and now - previous < HOLD_REPEAT_WINDOW:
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

        self._remember(service_info, verdict, press)

        # Every remote shares one address, so Home Assistant sees them as a
        # single device: it merges their service UUIDs and prefers one
        # scanner. Clearing the history after each packet makes the next
        # press count as new data, from whichever scanner hears it.
        self._async_clear_history()

        if verdict == "DUPLICATE":
            self.counters["duplicates"] += 1
            return
        if verdict == "HOLD-REPEAT":
            self.counters["hold_repeats"] += 1
            # Still holding: only actions that continue while held run again,
            # and not for a hold whose first packet went to the dialog.
            if (
                press.device_id not in self._captures
                and button_key not in self._captured_holds
            ):
                self._async_run_mappings(press, repeat=True)
            return

        self.counters["presses"] += 1
        if press.device_id not in self.configured_ids():
            self.counters["unconfigured"] += 1
        self._captured_holds.discard(button_key)
        capture = self._captures.pop(press.device_id, None)
        if capture is not None and not capture.done():
            if press.action == "hold":
                self._captured_holds.add(button_key)
            capture.set_result(press)
            return

        for waiter in list(self._waiters):
            if not waiter.done():
                waiter.set_result(press)
        for listener in list(self._listeners.get(press.device_id, ())):
            listener(press, service_info)

        device = dr.async_get(self.hass).async_get_device_by_identifier(
            (DOMAIN, press.device_id), self._entry.entry_id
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
            kind = mapping[CONF_KIND]
            if kind not in KIND_SERVICES:
                self._warn_once(
                    f"kind:{kind}",
                    "Button %d (%s) of remote %s has the unknown action %r, "
                    "probably saved by a newer version; it is ignored",
                    press.button,
                    press.action,
                    subentry.title,
                    kind,
                )
                continue
            if repeat and kind not in REPEAT_KINDS:
                continue
            for entity_id in mapping[CONF_ENTITIES]:
                if self.hass.states.get(entity_id) is None:
                    self._warn_once(
                        f"entity:{entity_id}",
                        "Button %d (%s) of remote %s controls %s, which does "
                        "not exist (any more); choose something else for it "
                        "in the button editor",
                        press.button,
                        press.action,
                        subentry.title,
                        entity_id,
                    )
            self.hass.async_create_task(self._async_run_mapping(mapping, repeat))

    def _warn_once(self, key: str, message: str, *args: Any) -> None:
        """Log a warning the first time something is seen."""
        if key not in self._warned:
            self._warned.add(key)
            _LOGGER.warning(message, *args)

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
    def _async_on_entity_registry(
        self, event: Event[er.EventEntityRegistryUpdatedData]
    ) -> None:
        """Follow an entity that was given another entity ID."""
        if event.data["action"] != "update" or "old_entity_id" not in event.data:
            return
        old_entity_id: str = event.data["old_entity_id"]
        for subentry in list(self._entry.subentries.values()):
            mappings = subentry.data.get(CONF_MAPPINGS, [])
            if not any(old_entity_id in item[CONF_ENTITIES] for item in mappings):
                continue
            self.hass.config_entries.async_update_subentry(
                self._entry,
                subentry,
                data={
                    **subentry.data,
                    CONF_MAPPINGS: rename_entity(
                        mappings, old_entity_id, event.data["entity_id"]
                    ),
                },
            )

    def configured_ids(self) -> set[str]:
        """Return the IDs of the remotes that were added."""
        return {
            sub.unique_id
            for sub in self._entry.subentries.values()
            if sub.subentry_type == SUBENTRY_REMOTE and sub.unique_id
        }

    @property
    def sources_without_raw(self) -> set[str]:
        """Return the scanners that sent an advertisement without raw data."""
        return set(self._sources_without_raw)

    def scanner_name(self, source: str) -> str:
        """Return the name of a scanner, or its address if it has none."""
        scanner = bluetooth.async_scanner_by_source(self.hass, source)
        return getattr(scanner, "name", None) or source

    def _remember(
        self,
        service_info: BluetoothServiceInfoBleak,
        verdict: str,
        press: ButtonPress | None = None,
    ) -> None:
        """Keep what was received for the diagnostics download.

        One entry per press. A remote repeats every press about ten times and
        several scanners may hear it, so the copies are counted on the entry
        of the press instead of pushing older presses out of the list. Further
        packets of a button that is still held are counted on its long press.
        """
        raw = service_info.raw
        source = service_info.source
        rssi = service_info.rssi
        entry: dict[str, Any] | None = None
        if press is not None:
            entry = self._recent_by_key.get(press.key)
            if entry is None and verdict == "HOLD-REPEAT":
                # Belongs to the newest long press of the same button.
                entry = next(
                    (
                        item
                        for item in reversed(self.recent)
                        if item.get("remote") == press.device_id
                        and item.get("button") == press.button
                        and item.get("action") == "hold"
                    ),
                    None,
                )
                if entry is not None:
                    entry["hold_repeats"] += 1
                    entry["keys"].append(press.key)
                    self._recent_by_key[press.key] = entry
        elif self.recent and self.recent[-1]["verdict"] == verdict:
            # Copies of a packet that could not be decoded.
            last = self.recent[-1]
            if last["raw"] == (raw.hex() if raw else None):
                entry = last
        if entry is not None:
            entry["copies"] += 1
            previous = entry["heard_by"].get(source)
            if previous is None or rssi > previous:
                entry["heard_by"][source] = rssi
            return

        entry = {
            "time": monotonic(),
            "verdict": verdict,
            "copies": 1,
            "heard_by": {source: rssi},
            "raw": raw.hex() if raw else None,
            "keys": [],
        }
        if press is not None:
            entry.update(
                remote=press.device_id,
                model=press.model,
                button=press.button,
                action=press.action,
                sequence=press.sequence,
                hold_repeats=0,
            )
            entry["keys"].append(press.key)
            self._recent_by_key[press.key] = entry
        self.recent.append(entry)
        while len(self.recent) > _RECENT_EVENTS:
            for key in self.recent.popleft()["keys"]:
                self._recent_by_key.pop(key, None)

    @callback
    def _async_raise_no_raw_issue(self) -> None:
        """Explain in Repairs why no press can be decoded."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_NO_RAW,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NO_RAW,
            translation_placeholders={
                "scanners": ", ".join(
                    sorted(self.scanner_name(s) for s in self._sources_without_raw)
                )
            },
        )

    @callback
    def _async_clear_history(self) -> None:
        """Forget the cached advertisement of the shared address."""
        try:
            bluetooth.async_clear_advertisement_history(self.hass, ADDRESS)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Could not clear advertisement history", exc_info=True)


def remote_names(entry: ConfigEntry) -> dict[str, str]:
    """Return the remotes of the entry and their names, by subentry ID."""
    return {sub.subentry_id: sub.title for sub in entry.subentries.values()}
