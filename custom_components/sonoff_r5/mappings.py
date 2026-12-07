"""What the buttons do: checking, building and migrating the stored mappings.

A mapping is ``{"button": 4, "action": "double", "kind": "toggle",
"entities": ["light.x"]}``; a remote stores a list of them, sorted by button
and press type. The list dialog and the visual editor both go through
``build_button`` so they apply the same rules.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from homeassistant.const import ATTR_DEVICE_CLASS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import (
    BARRIER_COVER_CLASSES,
    CONF_ACTION,
    CONF_BUTTON,
    CONF_ENTITIES,
    CONF_KIND,
    KIND_DOMAINS,
    KIND_NONE,
    LEGACY_KINDS,
)
from .protocol import ACTIONS


def mapping_problem(kind: str, entities: list[str]) -> str | None:
    """Return an error code if the action cannot be applied to the targets."""
    if kind == KIND_NONE:
        return None
    if not entities:
        return "no_entities"
    allowed = KIND_DOMAINS[kind]
    wrong = [entity for entity in entities if entity.split(".")[0] not in allowed]
    if not wrong:
        return None
    if all(entity.startswith("scene.") for entity in wrong) and "light" in allowed:
        return "scene_only_on"
    return "wrong_domain"


@callback
def is_barrier_cover(hass: HomeAssistant, entity_id: str) -> bool:
    """Return True for a cover that is a garage door, a gate or a door."""
    if not entity_id.startswith("cover."):
        return False
    if (state := hass.states.get(entity_id)) is not None:
        device_class = state.attributes.get(ATTR_DEVICE_CLASS)
    elif (entry := er.async_get(hass).async_get(entity_id)) is not None:
        device_class = entry.device_class or entry.original_device_class
    else:
        device_class = None
    return device_class in BARRIER_COVER_CLASSES


@callback
def build_button(
    hass: HomeAssistant,
    mappings: Iterable[Mapping[str, Any]],
    button: int,
    chosen: Mapping[str, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    """Replace what one button does.

    ``chosen`` maps a press type to ``{"kind": ..., "entities": [...]}``;
    press types left out, or set to "nothing", do nothing.

    Returns the complete new list, the part of it that belongs to the button
    and an error code. When there is an error the list must not be saved.
    """
    current = [dict(item) for item in mappings]
    # A garage door mapped by an earlier version keeps working and can stay
    # where it is; only choosing a new one is refused.
    grandfathered = {
        entity
        for item in current
        if item[CONF_BUTTON] == button
        for entity in item[CONF_ENTITIES]
    }
    new: list[dict[str, Any]] = []
    problem: str | None = None
    for action in ACTIONS:
        item = chosen.get(action) or {}
        kind = item.get(CONF_KIND, KIND_NONE)
        if kind == KIND_NONE:
            continue
        entities = list(dict.fromkeys(item.get(CONF_ENTITIES) or []))
        if problem is None:
            problem = mapping_problem(kind, entities)
        if problem is None and any(
            entity not in grandfathered and is_barrier_cover(hass, entity)
            for entity in entities
        ):
            problem = "barrier_cover"
        new.append(
            {
                CONF_BUTTON: button,
                CONF_ACTION: action,
                CONF_KIND: kind,
                CONF_ENTITIES: entities,
            }
        )
    merged = sorted(
        [*(item for item in current if item[CONF_BUTTON] != button), *new],
        key=lambda item: (item[CONF_BUTTON], ACTIONS.index(item[CONF_ACTION])),
    )
    return merged, new, problem


def migrate_legacy_kinds(
    mappings: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return the mappings with the kinds of version 0.2 replaced."""
    return [
        {**item, CONF_KIND: LEGACY_KINDS.get(item.get(CONF_KIND), item.get(CONF_KIND))}
        for item in mappings
    ]


def rename_entity(
    mappings: Iterable[Mapping[str, Any]], old_entity_id: str, new_entity_id: str
) -> list[dict[str, Any]]:
    """Return the mappings with one entity ID replaced by another."""
    return [
        {
            **item,
            CONF_ENTITIES: list(
                dict.fromkeys(
                    new_entity_id if entity == old_entity_id else entity
                    for entity in item.get(CONF_ENTITIES, ())
                )
            ),
        }
        for item in mappings
    ]
