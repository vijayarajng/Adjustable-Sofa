"""Collapse a burst of cover targets into the latest one.

Apple Home writes Target Position repeatedly while the slider moves. The sofa
can run only one timed move, so an early small step would jog and then reject
the percentage the finger actually released on.
"""

from typing import Final

COVER_POSITION_SETTLE_SECONDS: Final = 0.5


class PendingCoverTarget:
    def __init__(self) -> None:
        self.seq = 0
        self.pending: tuple[str, float] | None = None

    def replace(self, scope: str, target: float) -> int:
        self.seq += 1
        self.pending = (scope, target)
        return self.seq

    def cancel(self) -> None:
        self.seq += 1
        self.pending = None

    def claim(self, seq: int) -> tuple[str, float] | None:
        if seq != self.seq or self.pending is None:
            return None
        claimed = self.pending
        self.pending = None
        return claimed
