"""Native cover favorite positions, stored in the entity registry.

Home Assistant keeps a cover's favorites at ``options.cover.favorite_positions``
on its registry entry. The more-info dialog and the favorite card features read
them from there. Pure functions with no Home Assistant imports, so they can be
tested on their own.
"""

from collections.abc import Iterable, Mapping
from typing import Any

# Home Assistant's default favorites, as used by its own dialog and cards.
DEFAULT_FAVORITE_POSITIONS: tuple[int, ...] = (0, 25, 75, 100)
MAX_FAVORITES = 6
FAVORITE_KEY = "favorite_positions"
COVER_OPTIONS_DOMAIN = "cover"


def normalize_favorites(values: Iterable[object]) -> tuple[int, ...]:
    """Keep first-seen whole-number percentages from 0 to 100, at most six."""
    positions: list[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError("Favorite positions must be whole percentages from 0 to 100.")
        try:
            number = float(value)
        except ValueError as err:
            raise ValueError("Favorite positions must be whole percentages from 0 to 100.") from err
        if number != int(number) or not 0 <= number <= 100:
            raise ValueError("Favorite positions must be whole percentages from 0 to 100.")
        if int(number) not in positions:
            positions.append(int(number))
    if not positions or len(positions) > MAX_FAVORITES:
        raise ValueError(f"Choose between 1 and {MAX_FAVORITES} different favorite positions.")
    return tuple(positions)


def favorites_from_options(options: Mapping[str, Any] | None) -> tuple[int, ...] | None:
    """Read stored favorites from registry options; None when unset or unusable."""
    cover = (options or {}).get(COVER_OPTIONS_DOMAIN)
    if not isinstance(cover, Mapping):
        return None
    stored = cover.get(FAVORITE_KEY)
    if not isinstance(stored, (list, tuple)):
        return None
    try:
        return normalize_favorites(stored)
    except ValueError:
        return None


def cover_options_with_favorites(
    existing: Mapping[str, Any] | None, positions: Iterable[int]
) -> dict[str, Any]:
    """Return the whole ``cover`` options dict with only the favorites changed.

    The registry replaces the entire domain dict on write, so every other key,
    such as ``favorite_tilt_positions``, must be carried over.
    """
    options = dict(existing or {})
    options[FAVORITE_KEY] = [int(value) for value in positions]
    return options
