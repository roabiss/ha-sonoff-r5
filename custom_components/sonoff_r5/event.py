"""Event entities: one per button."""

from __future__ import annotations

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import R5ConfigEntry
from .const import CONF_DEVICE_ID, CONF_MODEL, DOMAIN, SUBENTRY_REMOTE
from .hub import R5Hub
from .panel import PANEL_URL
from .protocol import ACTIONS, ButtonPress, button_count


async def async_setup_entry(
    hass: HomeAssistant,
    entry: R5ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the button entities of every configured remote."""
    hub = entry.runtime_data
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_REMOTE:
            continue
        device_id: str = subentry.data[CONF_DEVICE_ID]
        model: str = subentry.data[CONF_MODEL]
        async_add_entities(
            (
                R5ButtonEvent(
                    hub, device_id, model, subentry.title, button, subentry.subentry_id
                )
                for button in range(1, button_count(model) + 1)
            ),
            config_subentry_id=subentry.subentry_id,
        )


class R5ButtonEvent(EventEntity):
    """A button of a remote."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = list(ACTIONS)
    _attr_translation_key = "button"

    def __init__(
        self,
        hub: R5Hub,
        device_id: str,
        model: str,
        name: str,
        button: int,
        subentry_id: str,
    ) -> None:
        """Initialize the entity."""
        self._hub = hub
        self._device_id = device_id
        self._button = button
        self._attr_name = f"Button {button}"
        self._attr_unique_id = f"{device_id}_button_{button}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=name,
            manufacturer="SONOFF",
            model=model,
            serial_number=device_id,
            configuration_url=f"homeassistant://{PANEL_URL}?remote={subentry_id}",
        )

    async def async_added_to_hass(self) -> None:
        """Start listening for presses."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._hub.async_listen(self._device_id, self._async_on_press)
        )

    @callback
    def _async_on_press(
        self, press: ButtonPress, service_info: BluetoothServiceInfoBleak
    ) -> None:
        """Fire the event for this button."""
        if press.button != self._button:
            return
        self._trigger_event(
            press.action,
            {"rssi": service_info.rssi, "source": service_info.source},
        )
        self.async_write_ha_state()
