"""Config flow: one entry for the integration, one subentry per remote."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    SubentryFlowResult,
    UnknownEntry,
    UnknownSubEntry,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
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
    FORM_KINDS,
    KIND_NONE,
    PRESS_TIMEOUT,
    SUBENTRY_REMOTE,
    TARGET_DOMAINS,
)
from .mappings import build_button
from .panel import panel_path
from .protocol import ACTIONS, ButtonPress, button_count, parse

type _Step = Callable[
    [RemoteSubentryFlow, dict[str, Any] | None], Awaitable[SubentryFlowResult]
]


def _abort_if_removed(step: _Step) -> _Step:
    """End the dialog if its remote was deleted while it was open."""

    @wraps(step)
    async def _wrapped(
        self: RemoteSubentryFlow, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        try:
            return await step(self, user_input)
        except (UnknownEntry, UnknownSubEntry):
            return self.async_abort(reason="remote_removed")

    return _wrapped


class SonoffR5ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add the integration (once)."""

    VERSION = 1
    # 1.2: mappings no longer use the "scene" and "script" kinds of 0.2.
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Initialize the flow."""
        self._press: ButtonPress | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm and create the entry."""
        # The same ID as a discovery, so that adding the integration by hand
        # replaces a discovery the user chose to ignore.
        await self.async_set_unique_id(DOMAIN)
        if bluetooth.async_scanner_count(self.hass, connectable=False) == 0:
            return self.async_abort(reason="no_scanners")
        if user_input is not None:
            return self.async_create_entry(title="Sonoff R5", data={})
        return self.async_show_form(step_id="user")

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """A remote was heard while the integration is not set up yet.

        Once the integration exists, Home Assistant no longer starts this
        flow (single config entry); further remotes are added from its page.
        """
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        raw = discovery_info.raw
        if raw is not None:
            self._press = parse(raw)
            if self._press is None:
                return self.async_abort(reason="not_supported")
        # Without raw data (a scanner that does not provide it) the remote
        # cannot be identified here; the integration is still offered.
        self.context["title_placeholders"] = {
            "name": self._press.model if self._press else "Sonoff R5"
        }
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the discovery; add the remote that was heard, if known."""
        press = self._press
        if press is None:
            if user_input is not None:
                return self.async_create_entry(title="Sonoff R5", data={})
            self._set_confirm_only()
            return self.async_show_form(step_id="bluetooth_confirm_plain")
        if user_input is not None:
            return self.async_create_entry(
                title="Sonoff R5",
                data={},
                subentries=[
                    ConfigSubentryData(
                        data={
                            CONF_DEVICE_ID: press.device_id,
                            CONF_MODEL: press.model,
                            CONF_MAPPINGS: [],
                        },
                        subentry_type=SUBENTRY_REMOTE,
                        title=user_input[CONF_NAME].strip() or press.device_id,
                        unique_id=press.device_id,
                    )
                ],
            )
        return self.async_show_form(
            step_id="bluetooth_confirm",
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
            },
        )

    async def async_step_bluetooth_confirm_plain(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovery whose remote could not be identified."""
        return await self.async_step_bluetooth_confirm(user_input)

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
        future = self._get_entry().runtime_data.async_wait_any()
        async with asyncio.timeout(PRESS_TIMEOUT):
            return await future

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
        except asyncio.CancelledError:
            # The integration was reloaded or unloaded while waiting.
            return self.async_show_progress_done(next_step_id="interrupted")
        return self.async_show_progress_done(next_step_id="name")

    async def async_step_no_press(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """No remote was heard in time."""
        return self.async_abort(reason="no_press")

    async def async_step_interrupted(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """The integration stopped listening while the dialog waited."""
        return self.async_abort(reason="interrupted")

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

    def _entity_name(self, entity_id: str, labels: dict[str, str]) -> str:
        """Return the name of a target, marked if it does not exist."""
        if (state := self.hass.states.get(entity_id)) is not None:
            return state.name
        missing = labels.get("label.options.missing", "missing")
        return f"{entity_id} ({missing})"

    def _summary(self, mappings: list[dict[str, Any]], labels: dict[str, str]) -> str:
        """Describe what one button does, for the menu."""
        parts = []
        for action in ACTIONS:
            for item in mappings:
                if item[CONF_ACTION] != action:
                    continue
                press = labels.get(f"press.options.{action}", action)
                kind = item[CONF_KIND]
                # the menu has its own, shorter wording for some kinds
                kind = labels.get(
                    f"label.options.{kind}", labels.get(f"kind.options.{kind}", kind)
                )
                names = ", ".join(
                    self._entity_name(entity, labels) for entity in item[CONF_ENTITIES]
                )
                parts.append(f"{press}: {kind} {names}")
        return "; ".join(parts) or labels.get("label.options.nothing", "–")

    @_abort_if_removed
    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Open the buttons of an existing remote."""
        if self._get_entry().state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        return await self.async_step_buttons()

    @_abort_if_removed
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
        future = self._get_entry().runtime_data.async_capture(self._remote()[0])
        async with asyncio.timeout(PRESS_TIMEOUT):
            return await future

    @_abort_if_removed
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
        except (TimeoutError, asyncio.CancelledError, UnknownEntry, UnknownSubEntry):
            # Nothing pressed, another dialog took over, the integration was
            # reloaded or the remote is gone: the menu sorts out which.
            return self.async_show_progress_done(next_step_id="buttons")
        return self.async_show_progress_done(next_step_id="button")

    @_abort_if_removed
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
            merged, new, problem = build_button(
                self.hass, mappings, button, user_input
            )
            if problem is None:
                self._save_mappings(merged)
                return await self.async_step_buttons()
            errors["base"] = problem
            current = {item[CONF_ACTION]: item for item in new}

        def _section(action: str) -> section:
            item = current.get(action)
            kind = item[CONF_KIND] if item else KIND_NONE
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

    @_abort_if_removed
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


def _open_button(button: int) -> _Step:
    @_abort_if_removed
    async def _step(
        self: RemoteSubentryFlow, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        self._button = button
        return await self.async_step_button()

    return _step


for _button in range(1, 7):
    setattr(RemoteSubentryFlow, f"async_step_button_{_button}", _open_button(_button))
