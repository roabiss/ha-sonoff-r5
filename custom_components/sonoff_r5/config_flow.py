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

from homeassistant.data_entry_flow import section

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
    FORM_KINDS,
    KIND_NONE,
    KIND_SCENE,
    KIND_SCRIPT,
    KIND_TURN_ON,
    PRESS_TIMEOUT,
    SUBENTRY_REMOTE,
    TARGET_DOMAINS,
)
from .panel import panel_path
from .protocol import ACTIONS, ButtonPress, button_count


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
        self._name: str | None = None
        self._new_mappings: list[dict[str, Any]] = []
        self._button = 1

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
        task, self._task = self._task, None
        try:
            self._press = task.result()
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
            self._name = user_input[CONF_NAME].strip() or press.device_id
            return await self.async_step_buttons()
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

    # ----- buttons: what each one does ------------------------------------

    @property
    def _is_new(self) -> bool:
        """Return True while a remote is being added."""
        return self.source != "reconfigure"

    def _remote(self) -> tuple[str, str, str]:
        """Return (device id, model, name) of the remote being edited."""
        if self._is_new:
            press = self._press
            assert press is not None and self._name is not None
            return press.device_id, press.model, self._name
        subentry = self._get_reconfigure_subentry()
        return subentry.data[CONF_DEVICE_ID], subentry.data[CONF_MODEL], subentry.title

    def _mappings(self) -> list[dict[str, Any]]:
        """Return a copy of the mappings of the remote."""
        if self._is_new:
            return [dict(item) for item in self._new_mappings]
        subentry = self._get_reconfigure_subentry()
        return [dict(item) for item in subentry.data.get(CONF_MAPPINGS, [])]

    def _save_mappings(self, mappings: list[dict[str, Any]]) -> None:
        """Store the mappings; for an existing remote they apply at once."""
        if self._is_new:
            self._new_mappings = mappings
            return
        subentry = self._get_reconfigure_subentry()
        self.hass.config_entries.async_update_subentry(
            self._get_entry(),
            subentry,
            data={**subentry.data, CONF_MAPPINGS: mappings},
        )

    async def _async_labels(self) -> dict[str, str]:
        """Return the translated words used in menus."""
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

    @staticmethod
    def _form_kind(kind: str) -> str:
        """Scene and script mappings of version 0.2 are shown as "turn on"."""
        return KIND_TURN_ON if kind in (KIND_SCENE, KIND_SCRIPT) else kind

    def _summary(self, mappings: list[dict[str, Any]], labels: dict[str, str]) -> str:
        """Describe what one button does, for the menu."""
        parts = []
        for action in ACTIONS:
            for item in mappings:
                if item[CONF_ACTION] != action:
                    continue
                press = labels.get(f"press.options.{action}", action)
                kind = self._form_kind(item[CONF_KIND])
                # the "scene" label is the short wording of "turn on"
                key = KIND_SCENE if kind == KIND_TURN_ON else kind
                kind = labels.get(f"kind.options.{key}", kind)
                names = ", ".join(self._entity_name(e) for e in item[CONF_ENTITIES])
                parts.append(f"{press}: {kind} {names}")
        return "; ".join(parts) or labels.get("label.options.nothing", "–")

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Open the buttons of an existing remote."""
        if self._get_entry().state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        return await self.async_step_buttons()

    async def async_step_buttons(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """List the buttons and what each one does."""
        labels = await self._async_labels()
        _, model, name = self._remote()
        mappings = self._mappings()
        word = labels.get("label.options.button", "Button")
        options: dict[str, str] = {}
        for button in range(1, button_count(model) + 1):
            mine = [item for item in mappings if item[CONF_BUTTON] == button]
            options[f"button_{button}"] = (
                f"{word} {button} — {self._summary(mine, labels)}"
            )
        options["find"] = labels.get("label.options.find", "Find a button")
        options["finish"] = labels.get(
            "label.options.save" if self._is_new else "label.options.done", "Done"
        )
        visual = ""
        if not self._is_new:
            link = panel_path(self._get_reconfigure_subentry().subentry_id)
            text = labels.get("label.options.visual", "Open the visual editor")
            visual = f"**[{text}]({link})**\n\n"
        return self.async_show_menu(
            step_id="buttons",
            menu_options=options,
            description_placeholders={"name": name, "visual": visual},
        )

    async def _async_wait_for_button(self) -> ButtonPress:
        """Wait for a press of this remote, without running its actions."""
        hub = self._get_entry().runtime_data
        device_id = self._remote()[0]
        future = hub.async_capture(device_id)
        try:
            async with asyncio.timeout(PRESS_TIMEOUT):
                return await future
        finally:
            hub.async_cancel_capture(device_id)

    async def async_step_find(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Identify a button by pressing it on the remote."""
        if self._task is None:
            self._task = self.hass.async_create_task(
                self._async_wait_for_button(), eager_start=False
            )
        if not self._task.done():
            return self.async_show_progress(
                step_id="find",
                progress_action="wait_button",
                progress_task=self._task,
                description_placeholders={"name": self._remote()[2]},
            )
        task, self._task = self._task, None
        try:
            self._button = task.result().button
        except (TimeoutError, asyncio.CancelledError):
            return self.async_show_progress_done(next_step_id="buttons")
        return self.async_show_progress_done(next_step_id="button")

    async def async_step_button(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Choose what one button does on short, double and long press."""
        button = self._button
        mappings = self._mappings()
        current = {
            item[CONF_ACTION]: item
            for item in reversed(mappings)
            if item[CONF_BUTTON] == button
        }
        errors: dict[str, str] = {}
        if user_input is not None:
            new: list[dict[str, Any]] = []
            for action in ACTIONS:
                chosen = user_input.get(action, {})
                kind = chosen.get(CONF_KIND, KIND_NONE)
                entities = list(chosen.get(CONF_ENTITIES) or [])
                if kind == KIND_NONE:
                    continue
                if not entities:
                    errors["base"] = "no_entities"
                elif kind != KIND_TURN_ON and any(
                    entity.startswith("scene.") for entity in entities
                ):
                    errors["base"] = "scene_only_on"
                new.append(
                    {
                        CONF_BUTTON: button,
                        CONF_ACTION: action,
                        CONF_KIND: kind,
                        CONF_ENTITIES: entities,
                    }
                )
            if not errors:
                kept = [item for item in mappings if item[CONF_BUTTON] != button]
                self._save_mappings(
                    sorted(
                        [*kept, *new],
                        key=lambda item: (
                            item[CONF_BUTTON],
                            ACTIONS.index(item[CONF_ACTION]),
                        ),
                    )
                )
                return await self.async_step_buttons()
            current = {item[CONF_ACTION]: item for item in new}

        def _section(action: str) -> section:
            item = current.get(action)
            kind = self._form_kind(item[CONF_KIND]) if item else KIND_NONE
            entities = list(item[CONF_ENTITIES]) if item else []
            return section(
                vol.Schema(
                    {
                        vol.Required(CONF_KIND, default=kind): selector.SelectSelector(
                            selector.SelectSelectorConfig(
                                options=FORM_KINDS,
                                translation_key="kind",
                                mode=selector.SelectSelectorMode.DROPDOWN,
                            )
                        ),
                        vol.Optional(
                            CONF_ENTITIES,
                            description={"suggested_value": entities},
                        ): selector.EntitySelector(
                            selector.EntitySelectorConfig(
                                domain=TARGET_DOMAINS, multiple=True
                            )
                        ),
                    }
                ),
                {"collapsed": False},
            )

        return self.async_show_form(
            step_id="button",
            data_schema=vol.Schema(
                {vol.Required(action): _section(action) for action in ACTIONS}
            ),
            errors=errors,
            description_placeholders={
                "button": str(button),
                "name": self._remote()[2],
            },
        )

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Save a new remote, or close the dialog of an existing one."""
        if not self._is_new:
            return self.async_abort(reason="reconfigure_successful")
        device_id, model, name = self._remote()
        return self.async_create_entry(
            title=name,
            data={
                CONF_DEVICE_ID: device_id,
                CONF_MODEL: model,
                CONF_MAPPINGS: self._new_mappings,
            },
            unique_id=device_id,
        )


def _open_button(button: int):
    async def _step(
        self: RemoteSubentryFlow, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        self._button = button
        return await self.async_step_button()

    return _step


for _button in range(1, 7):
    setattr(RemoteSubentryFlow, f"async_step_button_{_button}", _open_button(_button))
