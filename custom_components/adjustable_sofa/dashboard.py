"""Paste-ready dashboard cards built only from Home Assistant's standard cards.

Pure functions with no Home Assistant imports so they can be tested on their own.
"""

from collections.abc import Iterable, Sequence
from typing import Any

DEFAULT_PRESETS: tuple[int, ...] = (0, 55, 90, 100)
MAX_PRESETS = 6


def normalize_presets(values: Iterable[object]) -> tuple[int, ...]:
    """Keep first-seen whole-number percentages from 0 to 100, at most six."""
    presets: list[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError("Presets must be whole percentages from 0 to 100.")
        try:
            number = float(value)
        except ValueError as err:
            raise ValueError("Presets must be whole percentages from 0 to 100.") from err
        if number != int(number) or not 0 <= number <= 100:
            raise ValueError("Presets must be whole percentages from 0 to 100.")
        if int(number) not in presets:
            presets.append(int(number))
    if not presets or len(presets) > MAX_PRESETS:
        raise ValueError(f"Choose between 1 and {MAX_PRESETS} different presets.")
    return tuple(presets)


def _controls(entity_id: str, name: str, icon: str, presets: Sequence[int]) -> dict[str, Any]:
    """A cover tile with slider and Open/Stop/Close, plus one button per preset."""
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
                "columns": len(presets),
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
    presets: Sequence[int] = DEFAULT_PRESETS,
    show_seats: bool = True,
) -> dict[str, Any]:
    """Return one vertical-stack card; ``seats`` are (name, cover entity ID) pairs.

    A one-seat sofa has no All seats cover, so its seat becomes the main control.
    Seats without a calibrated cover are simply not included.
    """
    if not all_seats_entity and not seats:
        raise ValueError("No calibrated covers were found. Calibrate a seat first.")
    cards: list[dict[str, Any]] = []
    if all_seats_entity:
        cards.append(_controls(all_seats_entity, "All seats", "mdi:sofa", presets))
    elif len(seats) == 1:
        name, entity_id = seats[0]
        cards.append(_controls(entity_id, name, "mdi:sofa", presets))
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
            _controls(entity_id, name, "mdi:seat-outline", presets) for name, entity_id in seats
        )
    return {"type": "vertical-stack", "cards": cards}
