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
from homeassistant.helpers import selector, translation

from .const import (
    CONF_ACTION,
    CONF_BUTTON,
    CONF_DEVICE_ID,
    CONF_ENTITIES,
    CONF_KIND,
    CONF_MAPPINGS,
    CONF_MODEL,
    CONF_NAME,
    DOMAIN,
    KIND_DOMAINS,
    KIND_SERVICES,
    PRESS_TIMEOUT,
    SUBENTRY_REMOTE,
)
from .protocol import ButtonPress

CONF_REMOVE = "remove"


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
    """Add a remote by pressing a button; map its buttons to actions."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._task: asyncio.Task[ButtonPress] | None = None
        self._press: ButtonPress | None = None
        self._kind: str | None = None
        self._capturing: str | None = None

    @callback
    def async_remove(self) -> None:
        """Stop waiting when the dialog is closed."""
        if self._task is not None and not self._task.done():
            self._task.cancel()

    # ----- adding a remote -------------------------------------------------

    async def _async_wait_for_any_press(self) -> ButtonPress:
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
                self._async_wait_for_any_press(), eager_start=False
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
                data={
                    CONF_DEVICE_ID: press.device_id,
                    CONF_MODEL: press.model,
                    CONF_MAPPINGS: [],
                },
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

    # ----- mapping buttons -------------------------------------------------

    def _mappings(self) -> list[dict[str, Any]]:
        """Return a copy of the mappings of the remote."""
        subentry = self._get_reconfigure_subentry()
        return [dict(item) for item in subentry.data.get(CONF_MAPPINGS, [])]

    def _save_mappings(self, mappings: list[dict[str, Any]]) -> None:
        """Store the mappings; they take effect immediately."""
        subentry = self._get_reconfigure_subentry()
        self.hass.config_entries.async_update_subentry(
            self._get_entry(),
            subentry,
            data={**subentry.data, CONF_MAPPINGS: mappings},
        )

    async def _async_labels(self) -> dict[str, str]:
        """Return the translated names of press types and action kinds."""
        strings = await translation.async_get_translations(
            self.hass, self.hass.config.language, "selector", [DOMAIN]
        )
        prefix = f"component.{DOMAIN}.selector."
        return {
            key[len(prefix) :]: value
            for key, value in strings.items()
            if key.startswith(prefix)
        }

    def _entity_name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    async def _async_describe(self, mappings: list[dict[str, Any]]) -> list[str]:
        """Return one readable line per mapping."""
        labels = await self._async_labels()
        lines = []
        for item in mappings:
            press = labels.get(
                f"press.options.{item[CONF_ACTION]}", item[CONF_ACTION]
            )
            kind = labels.get(f"kind.options.{item[CONF_KIND]}", item[CONF_KIND])
            names = ", ".join(self._entity_name(e) for e in item[CONF_ENTITIES])
            lines.append(f"{item[CONF_BUTTON]} · {press} → {kind}: {names}")
        return lines

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Show the mappings of the remote."""
        if self._get_entry().state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        mappings = self._mappings()
        lines = await self._async_describe(mappings)
        options = ["add_mapping"]
        if mappings:
            options.append("remove_mapping")
        options.append("finish")
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=options,
            description_placeholders={
                "name": self._get_reconfigure_subentry().title,
                "mappings": "\n".join(f"- {line}" for line in lines) or "–",
            },
        )

    async def _async_wait_for_button(self) -> ButtonPress:
        """Wait for a press of this remote, without running its actions."""
        hub = self._get_entry().runtime_data
        device_id: str = self._get_reconfigure_subentry().data[CONF_DEVICE_ID]
        future = hub.async_capture(device_id)
        try:
            async with asyncio.timeout(PRESS_TIMEOUT):
                return await future
        finally:
            hub.async_cancel_capture(device_id)

    async def async_step_add_mapping(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Ask the user to press the button to configure."""
        if self._task is None:
            self._task = self.hass.async_create_task(
                self._async_wait_for_button(), eager_start=False
            )
        if not self._task.done():
            return self.async_show_progress(
                step_id="add_mapping",
                progress_action="wait_button",
                progress_task=self._task,
                description_placeholders={
                    "name": self._get_reconfigure_subentry().title
                },
            )
        task, self._task = self._task, None
        try:
            self._press = task.result()
        except (TimeoutError, asyncio.CancelledError):
            return self.async_show_progress_done(next_step_id="reconfigure")
        return self.async_show_progress_done(next_step_id="kind")

    async def _async_press_placeholders(self) -> dict[str, str]:
        press = self._press
        assert press is not None
        labels = await self._async_labels()
        return {
            "button": str(press.button),
            "press": labels.get(f"press.options.{press.action}", press.action),
        }

    async def async_step_kind(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Choose what the button does."""
        if user_input is not None:
            self._kind = user_input[CONF_KIND]
            return await self.async_step_target()
        return self.async_show_form(
            step_id="kind",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_KIND, default="toggle"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(KIND_SERVICES),
                            translation_key="kind",
                            mode=selector.SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
            description_placeholders=await self._async_press_placeholders(),
        )

    async def async_step_target(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Choose the entities the action applies to."""
        press = self._press
        kind = self._kind
        assert press is not None and kind is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            entities = list(user_input.get(CONF_ENTITIES) or [])
            if not entities:
                errors["base"] = "no_entities"
            else:
                new = {
                    CONF_BUTTON: press.button,
                    CONF_ACTION: press.action,
                    CONF_KIND: kind,
                    CONF_ENTITIES: entities,
                }
                mappings = [item for item in self._mappings() if item != new]
                mappings.append(new)
                mappings.sort(key=lambda item: (item[CONF_BUTTON], item[CONF_ACTION]))
                self._save_mappings(mappings)
                return await self.async_step_reconfigure()
        return self.async_show_form(
            step_id="target",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ENTITIES): selector.EntitySelector(
                        selector.EntitySelectorConfig(
                            domain=KIND_DOMAINS[kind], multiple=True
                        )
                    )
                }
            ),
            errors=errors,
            description_placeholders=await self._async_press_placeholders(),
        )

    async def async_step_remove_mapping(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Delete mappings."""
        mappings = self._mappings()
        if user_input is not None:
            remove = {int(index) for index in user_input.get(CONF_REMOVE, [])}
            self._save_mappings(
                [item for index, item in enumerate(mappings) if index not in remove]
            )
            return await self.async_step_reconfigure()
        lines = await self._async_describe(mappings)
        return self.async_show_form(
            step_id="remove_mapping",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_REMOVE, default=[]): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(value=str(index), label=line)
                                for index, line in enumerate(lines)
                            ],
                            multiple=True,
                            mode=selector.SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Close the dialog."""
        return self.async_abort(reason="reconfigure_successful")
