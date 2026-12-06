"""Local physical seat names; section IDs always retain their wire meaning."""

from collections.abc import Mapping
from dataclasses import dataclass

CONF_SEAT_MAPPING = "seat_mapping"
POSITIONS = {
    1: (("single", "Seat"),),
    2: (("left", "Left"), ("right", "Right")),
    3: (("left", "Left"), ("middle", "Middle"), ("right", "Right")),
    4: (
        ("left", "Left"),
        ("middle_left", "Middle left"),
        ("middle_right", "Middle right"),
        ("right", "Right"),
    ),
}


@dataclass(frozen=True, slots=True)
class Seat:
    section: str
    name: str
    # Physical position key from POSITIONS ("left", "middle", ...); None until mapped.
    position: str | None = None


def seat_layout(count: int, options: Mapping[str, object]) -> tuple[Seat, ...]:
    """Require a complete one-to-one mapping; never assume a physical order."""
    sections = tuple(str(i) for i in range(1, count + 1))
    if CONF_SEAT_MAPPING not in options:
        return tuple(Seat(section, f"Seat {section}") for section in sections)
    mapping = options[CONF_SEAT_MAPPING]
    positions = POSITIONS[count]
    if (
        not isinstance(mapping, dict)
        or set(mapping) != {key for key, _ in positions}
        or not all(type(value) is str for value in mapping.values())
        or sorted(mapping.values()) != list(sections)
    ):
        raise ValueError("Each physical seat must map to a different available section.")
    return tuple(Seat(mapping[key], name, key) for key, name in positions)
