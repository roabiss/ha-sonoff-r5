"""Shared fixtures."""

import pytest


@pytest.fixture(autouse=True)
def _auto_enable(request):
    """Enable custom integrations for the Home Assistant tests only."""
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")


@pytest.fixture(autouse=True)
def _clear_history_api(request, monkeypatch):
    """Emulate bluetooth.async_clear_advertisement_history on older cores.

    Same effect as the real API: forget the cached advertisement so the next
    packet from the address counts as new data from any scanner.
    """
    if "hass" not in request.fixturenames:
        return
    from homeassistant.components import bluetooth
    from homeassistant.components.bluetooth import api

    if hasattr(bluetooth, "async_clear_advertisement_history"):
        return

    def _clear(hass, address):
        manager = api._get_manager(hass)
        manager._all_history.pop(address, None)
        manager._connectable_history.pop(address, None)

    monkeypatch.setattr(
        bluetooth, "async_clear_advertisement_history", _clear, raising=False
    )
