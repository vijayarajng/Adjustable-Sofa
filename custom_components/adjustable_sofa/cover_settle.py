"""Collapse a burst of cover targets into the latest one.

Apple Home writes Target Position repeatedly while the slider moves. The sofa
can run only one timed move, so an early small step would jog and then reject
the percentage the finger actually released on.

Each cover keeps its own latest target. A write to one seat must not discard
an All seats target, or the other way around.
"""

from typing import Final

COVER_POSITION_SETTLE_SECONDS: Final = 0.5


def group_cover_direction(mean: float, target: float) -> str | None:
    """Opening/closing for one All seats percentage, not a single batch.

    HomeKit decides the direction by comparing that percentage with the target.
    A retract-first batch can move one high seat while the average still has to
    rise; reporting that batch makes HomeKit rewrite the target to 0% or 100%.
    """
    if target > mean + 0.5:
        return "extend"
    if target < mean - 0.5:
        return "retract"
    return None


class PendingCoverTarget:
    def __init__(self) -> None:
        self._next = 0
        self._seq: dict[str, int] = {}
        self._target: dict[str, float] = {}

    def replace(self, scope: str, target: float) -> int:
        self._next += 1
        self._seq[scope] = self._next
        self._target[scope] = target
        return self._next

    def cancel(self) -> None:
        self._target.clear()
        for scope in self._seq:
            self._seq[scope] = 0

    def claim(self, seq: int) -> tuple[str, float] | None:
        scope = next((name for name, number in self._seq.items() if number == seq), None)
        if scope is None or scope not in self._target:
            return None
        return scope, self._target.pop(scope)

    def current(self, scope: str, seq: int) -> bool:
        return self._seq.get(scope) == seq

    def waiting(self, scope: str) -> bool:
        return scope in self._target
