"""Tests for the standard-card dashboard builder (no Home Assistant needed).

Run from the repository root:  python3 -m unittest discover -s tests -v
"""

import importlib.util
import unittest
from pathlib import Path

import yaml

_PATH = Path(__file__).parents[1] / "custom_components" / "adjustable_sofa" / "dashboard.py"
_SPEC = importlib.util.spec_from_file_location("sofa_dashboard", _PATH)
dashboard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dashboard)

THREE = [
    ("Left", "cover.sofa_left"),
    ("Middle", "cover.sofa_middle"),
    ("Right", "cover.sofa_right"),
]


def _build(**overrides):
    args = dict(
        connection_entity="switch.sofa_connection",
        all_seats_entity="cover.sofa_all_seats",
        seats=THREE,
        presets_for=lambda entity_id: (0, 55, 90, 100),
    )
    args.update(overrides)
    return dashboard.build_dashboard(**args)


def _tiles(card):
    return [c for c in card["cards"] if c["type"] == "vertical-stack"]


def _preset_targets(stack):
    grid = stack["cards"][1]
    return [
        (
            b["tap_action"]["target"]["entity_id"],
            b["tap_action"]["data"]["position"],
            b["name"],
        )
        for b in grid["cards"]
    ]


class BuildDashboard(unittest.TestCase):
    def test_three_seat_sofa_layout(self):
        card = _build()
        self.assertEqual(card["type"], "vertical-stack")
        kinds = [c["type"] for c in card["cards"]]
        self.assertEqual(
            kinds,
            ["vertical-stack", "tile", "heading", "vertical-stack", "vertical-stack", "vertical-stack"],
        )
        self.assertEqual(card["cards"][1]["entity"], "switch.sofa_connection")
        self.assertEqual(card["cards"][1]["features"], [{"type": "toggle"}])
        self.assertEqual(card["cards"][2]["heading"], "Individual seats")

    def test_all_seats_tile_has_slider_and_open_close(self):
        tile = _build()["cards"][0]["cards"][0]
        self.assertEqual(tile["type"], "tile")
        self.assertEqual(tile["entity"], "cover.sofa_all_seats")
        self.assertEqual(tile["features"], [{"type": "cover-position"}, {"type": "cover-open-close"}])

    def test_preset_buttons_target_the_right_cover(self):
        card = _build()
        stacks = [card["cards"][0], *card["cards"][3:]]
        entities = ["cover.sofa_all_seats", "cover.sofa_left", "cover.sofa_middle", "cover.sofa_right"]
        for stack, entity in zip(stacks, entities, strict=True):
            self.assertEqual(
                _preset_targets(stack),
                [(entity, 0, "0%"), (entity, 55, "55%"), (entity, 90, "90%"), (entity, 100, "100%")],
            )

    def test_buttons_use_cover_set_position(self):
        button = _build()["cards"][0]["cards"][1]["cards"][0]
        self.assertEqual(button["type"], "button")
        self.assertEqual(button["tap_action"]["action"], "perform-action")
        self.assertEqual(button["tap_action"]["perform_action"], "cover.set_cover_position")
        self.assertFalse(button["show_icon"])

    def test_custom_presets_set_grid_columns(self):
        grid = _build(presets_for=lambda entity_id: (25, 75))["cards"][0]["cards"][1]
        self.assertEqual(grid["columns"], 2)
        self.assertEqual([b["name"] for b in grid["cards"]], ["25%", "75%"])

    def test_each_cover_uses_its_own_favorites(self):
        favorites = {
            "cover.sofa_all_seats": (0, 100),
            "cover.sofa_left": (10, 20, 30),
            "cover.sofa_middle": (50,),
            "cover.sofa_right": (0, 55, 90, 100),
        }
        card = _build(presets_for=favorites.__getitem__)
        stacks = [card["cards"][0], *card["cards"][3:]]
        for stack, entity in zip(stacks, favorites, strict=True):
            self.assertEqual(
                [position for _, position, _ in _preset_targets(stack)], list(favorites[entity])
            )
            self.assertEqual(stack["cards"][1]["columns"], len(favorites[entity]))

    def test_presets_are_looked_up_only_for_covers_that_are_shown(self):
        asked = []

        def presets_for(entity_id):
            asked.append(entity_id)
            return (0, 100)

        _build(presets_for=presets_for, show_seats=False)
        self.assertEqual(asked, ["cover.sofa_all_seats"])

    def test_seat_order_and_names_follow_input(self):
        card = _build(seats=[("Right", "cover.r"), ("Left", "cover.l")])
        names = [s["cards"][0]["name"] for s in card["cards"][3:]]
        self.assertEqual(names, ["Right", "Left"])

    def test_show_seats_false_omits_seat_section(self):
        card = _build(show_seats=False)
        self.assertEqual([c["type"] for c in card["cards"]], ["vertical-stack", "tile"])

    def test_single_seat_sofa_uses_its_seat_as_main_control(self):
        card = _build(all_seats_entity=None, seats=[("Seat", "cover.sofa_single")])
        self.assertEqual([c["type"] for c in card["cards"]], ["vertical-stack", "tile"])
        self.assertEqual(card["cards"][0]["cards"][0]["entity"], "cover.sofa_single")
        self.assertEqual(card["cards"][0]["cards"][0]["name"], "Seat")

    def test_two_seats_without_all_seats_cover_lists_seats_only(self):
        card = _build(all_seats_entity=None, seats=THREE[:2])
        self.assertEqual(
            [c["type"] for c in card["cards"]],
            ["tile", "heading", "vertical-stack", "vertical-stack"],
        )

    def test_no_connection_entity_omits_connection_tile(self):
        card = _build(connection_entity=None)
        self.assertNotIn("tile", [c["type"] for c in card["cards"]])

    def test_no_covers_is_an_error(self):
        with self.assertRaises(ValueError):
            _build(all_seats_entity=None, seats=[])

    def test_output_is_plain_data_that_dumps_to_yaml(self):
        card = _build()
        text = yaml.safe_dump(card, sort_keys=False)
        self.assertEqual(yaml.safe_load(text), card)


if __name__ == "__main__":
    unittest.main()
