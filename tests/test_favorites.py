"""Tests for native cover favorite positions (no Home Assistant needed).

Run from the repository root:  python3 -m unittest discover -s tests -v
"""

import importlib.util
import unittest
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "adjustable_sofa" / "favorites.py"
_SPEC = importlib.util.spec_from_file_location("sofa_favorites", _PATH)
favorites = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(favorites)


class NormalizeFavorites(unittest.TestCase):
    def test_accepts_whole_percentages(self):
        self.assertEqual(favorites.normalize_favorites([0, 55, 90, 100]), (0, 55, 90, 100))

    def test_strings_and_whole_floats(self):
        self.assertEqual(favorites.normalize_favorites(["10", " 20 ", 30.0]), (10, 20, 30))

    def test_duplicates_removed_keeping_first(self):
        self.assertEqual(favorites.normalize_favorites([50, 25, 50]), (50, 25))

    def test_accepts_any_iterable(self):
        self.assertEqual(favorites.normalize_favorites(str(v) for v in (0, 55, 100)), (0, 55, 100))

    def test_order_is_preserved(self):
        self.assertEqual(favorites.normalize_favorites([100, 0, 50]), (100, 0, 50))

    def test_rejects_out_of_range_fractions_and_junk(self):
        for bad in ([101], [-1], [12.5], ["abc"], [True], [None], []):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                favorites.normalize_favorites(bad)

    def test_rejects_more_than_six(self):
        with self.assertRaises(ValueError):
            favorites.normalize_favorites([0, 10, 20, 30, 40, 50, 60])


class FavoritesFromOptions(unittest.TestCase):
    def test_reads_stored_favorites(self):
        options = {"cover": {"favorite_positions": [0, 55, 90, 100]}}
        self.assertEqual(favorites.favorites_from_options(options), (0, 55, 90, 100))

    def test_unset_returns_none(self):
        for options in (None, {}, {"cover": {}}, {"light": {"favorite_colors": []}}):
            with self.subTest(options=options):
                self.assertIsNone(favorites.favorites_from_options(options))

    def test_unusable_values_return_none_instead_of_raising(self):
        for stored in ("0,55", 5, [], ["x"], [None, True]):
            with self.subTest(stored=stored):
                options = {"cover": {"favorite_positions": stored}}
                self.assertIsNone(favorites.favorites_from_options(options))

    def test_reads_like_the_home_assistant_frontend(self):
        # The more-info dialog stores any count and non-whole values.
        cases = [
            ([1, 2, 3, 4, 5, 6, 7, 8], (1, 2, 3, 4, 5, 6, 7, 8)),
            ([0, 55.5, 90.0, 100], (0, 55.5, 90, 100)),
            ([-5, 200, 40, 40, "x"], (0, 100, 40)),
        ]
        for stored, expected in cases:
            with self.subTest(stored=stored):
                options = {"cover": {"favorite_positions": stored}}
                self.assertEqual(favorites.favorites_from_options(options), expected)

    def test_callers_pass_the_whole_registry_options(self):
        # favorites_from_options picks out the "cover" domain itself. Passing
        # entry.options.get("cover") made every cover report no favorites.
        root = _PATH.parent
        for name in ("cover.py", "__init__.py"):
            with self.subTest(file=name):
                source = (root / name).read_text()
                self.assertIn("favorites_from_options(entry.options)", source)
                self.assertNotIn('favorites_from_options(entry.options.get("cover"))', source)

    def test_non_mapping_cover_options_return_none(self):
        self.assertIsNone(favorites.favorites_from_options({"cover": "nope"}))

    def test_defaults_match_home_assistant(self):
        self.assertEqual(favorites.DEFAULT_FAVORITE_POSITIONS, (0, 25, 75, 100))


class CoverOptionsWithFavorites(unittest.TestCase):
    def test_sets_only_the_favorite_key(self):
        result = favorites.cover_options_with_favorites(None, (0, 55, 90, 100))
        self.assertEqual(result, {"favorite_positions": [0, 55, 90, 100]})

    def test_preserves_tilt_favorites_and_other_keys(self):
        existing = {"favorite_tilt_positions": [0, 50], "something_else": True, "favorite_positions": [1]}
        result = favorites.cover_options_with_favorites(existing, [10, 20])
        self.assertEqual(
            result,
            {"favorite_tilt_positions": [0, 50], "something_else": True, "favorite_positions": [10, 20]},
        )

    def test_does_not_mutate_the_existing_options(self):
        existing = {"favorite_positions": [1], "favorite_tilt_positions": [5]}
        favorites.cover_options_with_favorites(existing, [10])
        self.assertEqual(existing, {"favorite_positions": [1], "favorite_tilt_positions": [5]})

    def test_result_round_trips_through_the_reader(self):
        options = {"cover": favorites.cover_options_with_favorites({}, (0, 55, 90, 100))}
        self.assertEqual(favorites.favorites_from_options(options), (0, 55, 90, 100))


if __name__ == "__main__":
    unittest.main()
