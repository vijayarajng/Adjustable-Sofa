"""Tests for physical seat layout and positions (no Home Assistant needed).

Run from the repository root:  python3 -m unittest discover -s tests -v
"""

import importlib.util
import unittest
from pathlib import Path

_ROOT = Path(__file__).parents[1] / "custom_components" / "adjustable_sofa"
_SPEC = importlib.util.spec_from_file_location("sofa_layout", _ROOT / "layout.py")
layout = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(layout)


class SeatPositions(unittest.TestCase):
    def test_mapped_seats_carry_their_position_key(self):
        cases = {
            1: ({"single": "1"}, [("1", "Seat", "single")]),
            2: ({"left": "2", "right": "1"}, [("2", "Left", "left"), ("1", "Right", "right")]),
            3: (
                {"left": "3", "middle": "1", "right": "2"},
                [("3", "Left", "left"), ("1", "Middle", "middle"), ("2", "Right", "right")],
            ),
            4: (
                {"left": "1", "middle_left": "2", "middle_right": "3", "right": "4"},
                [
                    ("1", "Left", "left"),
                    ("2", "Middle left", "middle_left"),
                    ("3", "Middle right", "middle_right"),
                    ("4", "Right", "right"),
                ],
            ),
        }
        for count, (mapping, expected) in cases.items():
            with self.subTest(count=count):
                seats = layout.seat_layout(count, {layout.CONF_SEAT_MAPPING: mapping})
                self.assertEqual([(s.section, s.name, s.position) for s in seats], expected)

    def test_unmapped_seats_have_no_position(self):
        seats = layout.seat_layout(3, {})
        self.assertEqual([(s.section, s.name, s.position) for s in seats],
                         [("1", "Seat 1", None), ("2", "Seat 2", None), ("3", "Seat 3", None)])

    def test_info_response_includes_each_seats_position(self):
        # device_entities feeds the websocket info response the Quick controls card reads.
        source = (_ROOT / "__init__.py").read_text()
        body = source.split("def device_entities", 1)[1].split("\ndef ", 1)[0]
        self.assertIn('"position": seat.position', body)
        api = (_ROOT / "control_api.py").read_text()
        self.assertIn("device_entities(hass, runtime).items()", api)


if __name__ == "__main__":
    unittest.main()
