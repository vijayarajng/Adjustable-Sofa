"""Validate seat groups and freeze the intent before asynchronous work."""

import voluptuous as vol

from .errors import SofaError

type SeatSelection = str | list[str] | tuple[str, ...]


def freeze_selection(value: SeatSelection) -> str | tuple[str, ...]:
    """Keep legacy single/all targets; accept a nonempty unique group of seats."""
    if isinstance(value, str):
        if value in ("1", "2", "3", "4", "all"):
            return value
    elif isinstance(value, (list, tuple)) and 1 <= len(value) <= 4:
        if all(type(seat) is str and seat in ("1", "2", "3", "4") for seat in value) and len(
            set(value)
        ) == len(value):
            return tuple(sorted(value))
        # The multi-select action picker can express All as a one-item list.
        if len(value) == 1 and value[0] == "all":
            return "all"
    raise SofaError("invalid_move")


def selection_schema(value: SeatSelection) -> str | tuple[str, ...]:
    try:
        return freeze_selection(value)
    except SofaError as err:
        raise vol.Invalid("Choose one or more unique seats, or all") from err
