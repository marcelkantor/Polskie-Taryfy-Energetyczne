"""Consistency checks for manifests and translation catalogs."""

from __future__ import annotations

import json
import re
import unittest

from tests.helpers import COMPONENT_DIR, ROOT


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _key_paths(value, prefix=""):
    """Flatten a nested JSON object into dotted leaf paths."""
    if not isinstance(value, dict):
        return {prefix}
    paths = set()
    for key, child in value.items():
        path = f"{prefix}.{key}" if prefix else key
        paths |= _key_paths(child, path)
    return paths


class TranslationTest(unittest.TestCase):
    """All catalogs must expose the same complete key set."""

    def setUp(self) -> None:
        self.strings = _json(COMPONENT_DIR / "strings.json")
        self.english = _json(COMPONENT_DIR / "translations" / "en.json")
        self.polish = _json(COMPONENT_DIR / "translations" / "pl.json")
        self.key_sets = {
            "strings": _key_paths(self.strings),
            "en": _key_paths(self.english),
            "pl": _key_paths(self.polish),
        }

    def test_key_sets_match(self) -> None:
        self.assertEqual(self.key_sets["strings"], self.key_sets["en"])
        self.assertEqual(self.key_sets["en"], self.key_sets["pl"])

    def test_strings_json_is_english_source(self) -> None:
        self.assertEqual(self.strings, self.english)

    def test_new_fields_are_translated(self) -> None:
        required = {
            "config.step.user.data.active_energy_price_entity",
            "config.step.custom_rates.data.medium_rate",
            "config.step.custom_rates.data.g14_s1_rate",
            "config.step.custom_rates.data.g14_s4_rate",
            "options.step.init.data.active_energy_price_entity",
            "options.step.custom_rates.data.medium_rate",
            "entity.sensor.current_purchase_price.name",
            "entity.binary_sensor.price_below_forecast_average.name",
        }
        for name, keys in self.key_sets.items():
            with self.subTest(catalog=name):
                self.assertTrue(required <= keys, required - keys)

    def test_g13_zone_mapping_is_explained(self) -> None:
        for catalog, text in (
            (self.polish, "szczyt popołudniowy"),
            (self.english, "afternoon peak"),
        ):
            description = catalog["config"]["step"]["custom_rates"]["description"]
            self.assertIn(text, description)
            self.assertIn("G13", description)

    def test_all_leaf_values_are_non_empty_strings(self) -> None:
        for name, catalog in (
            ("strings", self.strings),
            ("en", self.english),
            ("pl", self.polish),
        ):
            stack = [catalog]
            while stack:
                value = stack.pop()
                if isinstance(value, dict):
                    stack.extend(value.values())
                else:
                    with self.subTest(catalog=name, value=value):
                        self.assertIsInstance(value, str)
                        self.assertTrue(value.strip())


class ManifestTest(unittest.TestCase):
    """Manifest/version metadata should stay consistent with the changelog."""

    def test_manifest_version_matches_changelog(self) -> None:
        manifest = _json(COMPONENT_DIR / "manifest.json")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        heading = re.search(r"^## (\d+\.\d+\.\d+)\s*$", changelog, re.MULTILINE)
        self.assertIsNotNone(heading)
        assert heading is not None
        self.assertEqual(manifest["version"], heading.group(1))

    def test_hacs_minimum_is_not_raised(self) -> None:
        hacs = _json(ROOT / "hacs.json")
        self.assertEqual(hacs["homeassistant"], "2026.1.0")

    def test_manifest_has_no_new_requirements(self) -> None:
        manifest = _json(COMPONENT_DIR / "manifest.json")
        self.assertEqual(manifest["requirements"], [])
        self.assertEqual(manifest["dependencies"], [])
        self.assertTrue(manifest["config_flow"])


if __name__ == "__main__":
    unittest.main()
