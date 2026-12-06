"""Diagnostic sensors: signal strength and last reception of each remote."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import R5ConfigEntry
from .const import CONF_DEVICE_ID, SUBENTRY_REMOTE
from .entity import remote_device_info
from .hub import R5Hub
from .protocol import ButtonPress


async def async_setup_entry(
    hass: HomeAssistant,
    entry: R5ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the diagnostic sensors of every configured remote."""
    hub = entry.runtime_data
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_REMOTE:
            continue
        device_id: str = subentry.data[CONF_DEVICE_ID]
        async_add_entities(
            [
                R5SignalSensor(hub, device_id, remote_device_info(subentry)),
                R5LastSeenSensor(hub, device_id, remote_device_info(subentry)),
            ],
            config_subentry_id=subentry.subentry_id,
        )


class _R5Sensor(RestoreSensor):
    """Base: updated whenever a press of the remote is received."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, hub: R5Hub, device_id: str, device_info: DeviceInfo, key: str
    ) -> None:
        """Initialize the sensor."""
        self._hub = hub
        self._device_id = device_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_device_info = device_info

    async def async_added_to_hass(self) -> None:
        """Restore the last value and start listening."""
        await super().async_added_to_hass()
        if (data := await self.async_get_last_sensor_data()) is not None:
            self._attr_native_value = data.native_value
        self.async_on_remove(
            self._hub.async_listen(self._device_id, self._async_on_press)
        )

    @callback
    def _async_on_press(
        self, press: ButtonPress, service_info: BluetoothServiceInfoBleak
    ) -> None:
        raise NotImplementedError


class R5SignalSensor(_R5Sensor):
    """Signal strength of the last press, as heard by the receiving proxy."""

    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub: R5Hub, device_id: str, device_info: DeviceInfo) -> None:
        """Initialize the sensor."""
        super().__init__(hub, device_id, device_info, "signal")
        self._attr_extra_state_attributes: dict[str, Any] = {}

    @callback
    def _async_on_press(
        self, press: ButtonPress, service_info: BluetoothServiceInfoBleak
    ) -> None:
        self._attr_native_value = service_info.rssi
        scanner = bluetooth.async_scanner_by_source(self.hass, service_info.source)
        self._attr_extra_state_attributes = {
            "received_by": getattr(scanner, "name", None) or service_info.source,
            "source": service_info.source,
        }
        self.async_write_ha_state()


class R5LastSeenSensor(_R5Sensor):
    """When the remote was last heard."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, hub: R5Hub, device_id: str, device_info: DeviceInfo) -> None:
        """Initialize the sensor."""
        super().__init__(hub, device_id, device_info, "last_seen")

    @callback
    def _async_on_press(
        self, press: ButtonPress, service_info: BluetoothServiceInfoBleak
    ) -> None:
        self._attr_native_value: datetime = dt_util.utcnow()
        self.async_write_ha_state()
