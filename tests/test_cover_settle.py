"""HomeKit slider targets collapse to the latest percentage."""

from __future__ import annotations

import asyncio
import importlib.util
import unittest
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "adjustable_sofa" / "cover_settle.py"
_SPEC = importlib.util.spec_from_file_location("sofa_cover_settle", _PATH)
settle = importlib.util.module_from_spec(_SPEC)
assert _SPEC.loader is not None
_SPEC.loader.exec_module(settle)


class PendingCoverTargetTests(unittest.TestCase):
    def test_only_the_latest_target_is_claimed(self) -> None:
        pending = settle.PendingCoverTarget()
        first = pending.replace("1", 10)
        second = pending.replace("1", 55)
        self.assertIsNone(pending.claim(first))
        self.assertEqual(pending.claim(second), ("1", 55))
        self.assertIsNone(pending.claim(second))

    def test_cancel_drops_a_pending_slider_target(self) -> None:
        pending = settle.PendingCoverTarget()
        seq = pending.replace("all", 40)
        pending.cancel()
        self.assertIsNone(pending.claim(seq))

    def test_a_burst_runs_once_at_the_released_percentage(self) -> None:
        pending = settle.PendingCoverTarget()
        ran: list[tuple[str, float]] = []

        async def call(target: float) -> None:
            seq = pending.replace("1", target)
            await asyncio.sleep(0.05)
            claimed = pending.claim(seq)
            if claimed is not None:
                ran.append(claimed)

        async def burst() -> None:
            await asyncio.gather(call(5), call(20), call(50))

        asyncio.run(burst())
        self.assertEqual(ran, [("1", 50)])

    def test_one_cover_does_not_drop_another_covers_target(self) -> None:
        pending = settle.PendingCoverTarget()
        seat = pending.replace("1", 10)
        shared = pending.replace("all", 40)
        self.assertEqual(pending.claim(seat), ("1", 10))
        self.assertEqual(pending.claim(shared), ("all", 40))

    def test_all_seats_direction_follows_the_average(self) -> None:
        self.assertEqual(settle.group_cover_direction(30, 80), "extend")
        self.assertEqual(settle.group_cover_direction(80, 30), "retract")
        self.assertIsNone(settle.group_cover_direction(50, 50))


if __name__ == "__main__":
    unittest.main()
