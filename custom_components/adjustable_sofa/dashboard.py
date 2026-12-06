"""Paste-ready dashboard cards built only from Home Assistant's standard cards.

Pure functions with no Home Assistant imports so they can be tested on their own.
Preset buttons use each cover's own favorite positions.
"""

from collections.abc import Callable, Sequence
from typing import Any


def _preset_columns(count: int) -> int:
    """Up to four buttons fit on one row; more wrap onto two balanced rows."""
    return count if count <= 4 else -(-count // 2)


def _controls(
    entity_id: str, name: str, icon: str, presets: Sequence[int | float]
) -> dict[str, Any]:
    """A cover tile with slider and Open/Close, plus one button per preset."""
    return {
        "type": "vertical-stack",
        "cards": [
            {
                "type": "tile",
                "entity": entity_id,
                "name": name,
                "icon": icon,
                "tap_action": {"action": "more-info"},
                "features": [{"type": "cover-position"}, {"type": "cover-open-close"}],
            },
            {
                "type": "grid",
                "columns": _preset_columns(len(presets)),
                "square": False,
                "cards": [
                    {
                        "type": "button",
                        "name": f"{preset}%",
                        "show_icon": False,
                        "show_name": True,
                        "tap_action": {
                            "action": "perform-action",
                            "perform_action": "cover.set_cover_position",
                            "target": {"entity_id": entity_id},
                            "data": {"position": preset},
                        },
                    }
                    for preset in presets
                ],
            },
        ],
    }


def build_dashboard(
    *,
    connection_entity: str | None,
    all_seats_entity: str | None,
    seats: Sequence[tuple[str, str]],
    presets_for: Callable[[str], Sequence[int]],
    show_seats: bool = True,
) -> dict[str, Any]:
    """Return one vertical-stack card.

    ``seats`` are (name, cover entity ID) pairs. ``presets_for`` returns the
    preset positions for a cover entity ID. A one-seat sofa has no All seats
    cover, so its seat becomes the main control.
    """
    if not all_seats_entity and not seats:
        raise ValueError("No calibrated covers were found. Calibrate a seat first.")
    cards: list[dict[str, Any]] = []
    if all_seats_entity:
        cards.append(_controls(all_seats_entity, "All seats", "mdi:sofa", presets_for(all_seats_entity)))
    elif len(seats) == 1:
        name, entity_id = seats[0]
        cards.append(_controls(entity_id, name, "mdi:sofa", presets_for(entity_id)))
    if connection_entity:
        cards.append(
            {
                "type": "tile",
                "entity": connection_entity,
                "name": "Connection",
                "icon": "mdi:bluetooth-connect",
                "features": [{"type": "toggle"}],
            }
        )
    if show_seats and len(seats) > 1:
        cards.append(
            {"type": "heading", "heading": "Individual seats", "heading_style": "subtitle"}
        )
        cards.extend(
            _controls(entity_id, name, "mdi:seat-outline", presets_for(entity_id))
            for name, entity_id in seats
        )
    return {"type": "vertical-stack", "cards": cards}
