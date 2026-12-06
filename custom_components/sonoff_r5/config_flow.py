"""Config flow: one entry for the integration, one subentry per remote."""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback

from .const import (
    CONF_DEVICE_ID,
    CONF_MODEL,
    CONF_NAME,
    DOMAIN,
    PRESS_TIMEOUT,
    SUBENTRY_REMOTE,
)
from .protocol import ButtonPress


class SonoffR5ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add the integration (once)."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm and create the entry."""
        if bluetooth.async_scanner_count(self.hass, connectable=False) == 0:
            return self.async_abort(reason="no_scanners")
        if user_input is not None:
            return self.async_create_entry(title="Sonoff R5", data={})
        return self.async_show_form(step_id="user")

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the subentry types."""
        return {SUBENTRY_REMOTE: RemoteSubentryFlow}


class RemoteSubentryFlow(ConfigSubentryFlow):
    """Add a remote by pressing one of its buttons."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._task: asyncio.Task[ButtonPress] | None = None
        self._press: ButtonPress | None = None

    @callback
    def async_remove(self) -> None:
        """Stop waiting when the dialog is closed."""
        if self._task is not None and not self._task.done():
            self._task.cancel()

    async def _async_wait_for_press(self) -> ButtonPress:
        """Wait until any remote sends a press."""
        hub = self._get_entry().runtime_data
        future: asyncio.Future[ButtonPress] = self.hass.loop.create_future()

        @callback
        def _on_press(press: ButtonPress, info: BluetoothServiceInfoBleak) -> None:
            if not future.done():
                future.set_result(press)

        remove = hub.async_listen_any(_on_press)
        try:
            async with asyncio.timeout(PRESS_TIMEOUT):
                return await future
        finally:
            remove()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Wait for a button press."""
        if self._get_entry().state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        if self._task is None:
            self._task = self.hass.async_create_task(
                self._async_wait_for_press(), eager_start=False
            )
        if not self._task.done():
            return self.async_show_progress(
                step_id="user",
                progress_action="wait_press",
                progress_task=self._task,
            )
        try:
            self._press = self._task.result()
        except TimeoutError:
            return self.async_show_progress_done(next_step_id="no_press")
        return self.async_show_progress_done(next_step_id="name")

    async def async_step_no_press(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """No remote was heard in time."""
        return self.async_abort(reason="no_press")

    async def async_step_name(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Name the detected remote."""
        press = self._press
        assert press is not None
        for subentry in self._get_entry().subentries.values():
            if subentry.unique_id == press.device_id:
                return self.async_abort(
                    reason="already_configured",
                    description_placeholders={"name": subentry.title},
                )
        if user_input is not None:
            return self.async_create_entry(
                title=user_input[CONF_NAME].strip() or press.device_id,
                data={CONF_DEVICE_ID: press.device_id, CONF_MODEL: press.model},
                unique_id=press.device_id,
            )
        return self.async_show_form(
            step_id="name",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, default=f"{press.model} {press.device_id[-4:]}"
                    ): str
                }
            ),
            description_placeholders={
                "device_id": press.device_id,
                "model": press.model,
                "button": str(press.button),
            },
        )
