"""Live cover-percent progress and endpoint display estimates (no Home Assistant).

Run from the repository root:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).parents[1] / "custom_components" / "adjustable_sofa"
_PKG = "sofa_position_pkg"
pkg = types.ModuleType(_PKG)
pkg.__path__ = [str(_ROOT)]
sys.modules[_PKG] = pkg

# position.py only needs SofaError(code); avoid homeassistant via errors.py.
errors = types.ModuleType(f"{_PKG}.errors")


class SofaError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


errors.SofaError = SofaError
sys.modules[f"{_PKG}.errors"] = errors

_SPEC = importlib.util.spec_from_file_location(f"{_PKG}.position", _ROOT / "position.py")
position = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = position
assert _SPEC.loader is not None
_SPEC.loader.exec_module(position)
PositionEstimates = position.PositionEstimates


class PositionProgressTests(unittest.TestCase):
    def setUp(self) -> None:
        self.changes = 0
        self.positions = PositionEstimates(2, self._changed)

    def _changed(self) -> None:
        self.changes += 1

    def _calibrate(self, section: str, opening: float = 10.0, closing: float = 20.0) -> None:
        self.positions.configure(section, opening, closing)
        self.positions.reference(section)

    def test_progress_advances_from_start_not_from_live_percent(self) -> None:
        self._calibrate("1")
        self.positions.seat("1").percent = 20.0
        move = self.positions.begin(0b01, "extend")
        self.positions.progress(move, 2.0)
        self.assertAlmostEqual(self.positions.seat("1").percent, 40.0)
        self.positions.progress(move, 4.0)
        self.assertAlmostEqual(self.positions.seat("1").percent, 60.0)
        self.positions.finish(move, 5.0)
        self.assertAlmostEqual(self.positions.seat("1").percent, 70.0)

    def test_progress_notifies_only_when_rounded_percent_changes(self) -> None:
        self._calibrate("1", opening=50.0)
        self.positions.seat("1").percent = 0.0
        move = self.positions.begin(0b01, "extend")
        baseline = self.changes
        self.positions.progress(move, 0.2)  # 0.4%
        self.assertEqual(self.changes, baseline)
        self.assertEqual(round(self.positions.seat("1").percent), 0)
        self.positions.progress(move, 0.3)  # 0.6% -> rounds to 1
        self.assertEqual(self.changes, baseline + 1)
        self.assertEqual(round(self.positions.seat("1").percent), 1)
        self.positions.progress(move, 0.7)  # 1.4%
        self.assertEqual(self.changes, baseline + 1)
        self.assertAlmostEqual(self.positions.seat("1").percent, 1.4)

    def test_endpoint_keeps_numeric_percent_and_progresses_over_calibrated_time(self) -> None:
        self._calibrate("1", opening=10.0)
        self.positions.configure_buffers("1", 2.0, 0.0)
        self.positions.seat("1").percent = 25.0
        target = self.positions.endpoint_target(("1",), 100)
        self.positions.begin_endpoint(target, 0b01)
        seat = self.positions.seat("1")
        self.assertEqual(seat.state, "unknown")
        self.assertEqual(seat.reason, "endpoint_in_progress")
        self.assertAlmostEqual(seat.percent, 25.0)
        self.positions.progress_endpoint(target, 0b01, 5.0)
        self.assertAlmostEqual(seat.percent, 62.5)
        self.positions.progress_endpoint(target, 0b01, 10.0)
        self.assertAlmostEqual(seat.percent, 100.0)
        # Buffer time holds the visual endpoint without committing trust yet.
        self.positions.progress_endpoint(target, 0b01, 12.0)
        self.assertAlmostEqual(seat.percent, 100.0)
        self.assertEqual(seat.state, "unknown")
        self.positions.finish_endpoint(target, 0b01, 12.0)
        self.assertEqual(seat.state, "tracking")
        self.assertEqual(seat.percent, 100.0)

    def test_cancelled_endpoint_keeps_the_live_percent(self) -> None:
        self._calibrate("1", opening=10.0)
        self.positions.seat("1").percent = 0.0
        target = self.positions.endpoint_target(("1",), 100)
        self.positions.begin_endpoint(target, 0b01)
        self.positions.progress_endpoint(target, 0b01, 4.0)
        self.positions.release_endpoint_progress(target)
        seat = self.positions.seat("1")
        self.assertEqual(seat.state, "tracking")
        self.assertEqual(seat.reason, "endpoint_interrupted")
        self.assertAlmostEqual(seat.percent, 40.0)
        self.assertIsNotNone(self.positions.plan("1", 70.0))

    def test_group_target_includes_a_visible_unknown_seat(self) -> None:
        self._calibrate("1", opening=10.0, closing=10.0)
        self._calibrate("2", opening=10.0, closing=10.0)
        self.positions.seat("1").percent = 20.0
        self.positions.seat("2").percent = 0.0
        self.positions.invalidate_seat("2", "remote_or_app_used")
        plan = self.positions.group_target(40)
        self.assertEqual(plan.directions["1"], "extend")
        self.assertEqual(plan.directions["2"], "extend")
        self.assertEqual(self.positions.seat("2").state, "tracking")

    def test_group_stage_moves_same_direction_seats_together(self) -> None:
        self._calibrate("1", opening=10.0, closing=10.0)
        self._calibrate("2", opening=30.0, closing=30.0)
        self.positions.seat("1").percent = 0.0
        self.positions.seat("2").percent = 0.0
        plan = self.positions.group_target(50)
        first = self.positions.next_group_stage(plan)
        assert first is not None
        self.assertEqual(first.mask, 0b11)
        self.assertEqual(first.direction, "extend")
        self.assertAlmostEqual(first.seconds, 5.0)
        self.positions.seat("1").percent = 50.0
        second = self.positions.next_group_stage(plan)
        assert second is not None
        self.assertEqual(second.mask, 0b10)
        self.assertAlmostEqual(second.seconds, 15.0)

    def test_endpoint_without_prior_percent_assumes_opposite_end_for_display(self) -> None:
        self.positions.configure("1", 10.0, 10.0)
        target = self.positions.endpoint_target(("1",), 0)
        self.positions.begin_endpoint(target, 0b01)
        self.assertAlmostEqual(self.positions.seat("1").percent, 100.0)
        self.positions.progress_endpoint(target, 0b01, 5.0)
        self.assertAlmostEqual(self.positions.seat("1").percent, 50.0)


if __name__ == "__main__":
    unittest.main()
