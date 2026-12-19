"""Tests for bundled presets, validity periods and 2027 G13 data."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from tests.helpers import load_module

presets = load_module("tariff_presets")


class BundledPresetsTest(unittest.TestCase):
    """Check the real bundled files shipped with the integration."""

    def setUp(self) -> None:
        self.bundles = presets.load_preset_bundles()
        self.by_year = {bundle.year: bundle for bundle in self.bundles}

    def test_bundle_periods(self) -> None:
        self.assertIn(2026, self.by_year)
        self.assertIn(2027, self.by_year)
        self.assertEqual(self.by_year[2026].valid_from, date(2026, 1, 1))
        self.assertEqual(self.by_year[2026].valid_to, date(2026, 12, 31))
        self.assertEqual(self.by_year[2027].valid_from, date(2027, 1, 1))
        self.assertEqual(self.by_year[2027].valid_to, date(2027, 12, 31))
        self.assertEqual(self.by_year[2027].data["schema_version"], 2)

    def test_g13_is_available_in_both_years(self) -> None:
        self.assertIn("G13", self.by_year[2026].tariffs)
        self.assertIn("G13", self.by_year[2027].tariffs)
        self.assertEqual(
            set(self.by_year[2027].tariffs["G13"]["prices"]),
            {"tauron"},
        )

    def test_g13_2027_preset_values(self) -> None:
        prices = self.by_year[2027].tariffs["G13"]["prices"]["tauron"]
        self.assertEqual(Decimal(str(prices["high"])), Decimal("1.48"))
        self.assertEqual(Decimal(str(prices["medium"])), Decimal("0.89"))
        self.assertEqual(Decimal(str(prices["low"])), Decimal("0.63"))

    def test_g13_2027_values_follow_from_official_net_components(self) -> None:
        """Guard the arithmetic behind the 2027 preset.

        Sources (URE decisions of 17 Dec 2026):
        * TAURON Sprzedaż: G13 energy net 0.4668 / 0.7780 / 0.4210
        * TAURON Dystrybucja: network variable net 0.2083 / 0.3734 / 0.0386
        * quality fee 0.0358 (households, nN), OZE 0.0064, cogeneration
          0.00341 zł/kWh, excise 0.005 and VAT 23%.
        """
        energy = {"medium": "0.4668", "high": "0.7780", "low": "0.4210"}
        network = {"medium": "0.2083", "high": "0.3734", "low": "0.0386"}
        fees = Decimal("0.0358") + Decimal("0.0064") + Decimal("0.00341")
        expected = {"medium": "0.89", "high": "1.48", "low": "0.63"}
        prices = self.by_year[2027].tariffs["G13"]["prices"]["tauron"]
        for zone in ("medium", "high", "low"):
            with self.subTest(zone=zone):
                gross = (
                    Decimal(energy[zone])
                    + Decimal(network[zone])
                    + fees
                    + Decimal("0.005")
                ) * Decimal("1.23")
                rounded = gross.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                self.assertEqual(rounded, Decimal(expected[zone]))
                self.assertEqual(Decimal(str(prices[zone])), rounded)

    def test_g13_2026_preset_is_unchanged(self) -> None:
        prices = self.by_year[2026].tariffs["G13"]["prices"]["tauron"]
        self.assertEqual(str(prices["high"]), "1.5")
        self.assertEqual(str(prices["medium"]), "0.9")
        self.assertEqual(str(prices["low"]), "0.63")

    def test_resolver_switches_at_new_year(self) -> None:
        checks = [
            (date(2026, 12, 31), 2026, True),
            (date(2027, 1, 1), 2027, True),
            (date(2027, 12, 31), 2027, True),
            (date(2028, 1, 1), 2027, False),
            (date(2025, 12, 31), 2026, False),
        ]
        for on_date, year, valid in checks:
            with self.subTest(on_date=on_date.isoformat()):
                resolved = presets.resolve_preset(
                    self.bundles, "G13", on_date
                )
                self.assertIsNotNone(resolved)
                assert resolved is not None  # for type checkers
                self.assertEqual(resolved.bundle.year, year)
                self.assertEqual(resolved.valid, valid)
                self.assertEqual(resolved.tariff, "G13")

    def test_tariff_without_2027_bundle_marks_expired_fallback(self) -> None:
        resolved = presets.resolve_preset(
            self.bundles, "G11", date(2027, 1, 4)
        )
        self.assertIsNotNone(resolved)
        assert resolved is not None
        self.assertEqual(resolved.bundle.year, 2026)
        self.assertFalse(resolved.valid)
        self.assertEqual(resolved.bundle.valid_to, date(2026, 12, 31))

    def test_unknown_tariff_returns_none(self) -> None:
        self.assertIsNone(
            presets.resolve_preset(self.bundles, "G99", date(2027, 1, 1))
        )

    def test_2026_bundle_keeps_all_existing_tariffs(self) -> None:
        self.assertEqual(
            set(self.by_year[2026].tariffs),
            {"G11", "G12", "G12w", "G13", "G14dynamic"},
        )
        self.assertEqual(
            set(self.by_year[2026].tariffs["G11"]["prices"]),
            {"enea", "energa", "pge", "eon", "tauron"},
        )

    def test_2027_sources_are_present(self) -> None:
        data = self.by_year[2027].tariffs["G13"]
        self.assertIn("21400", data["source_url"])
        self.assertIn("21397", data["calculation_source_url"])


class LegacyBundleCompatibilityTest(unittest.TestCase):
    """The loader must keep accepting schema v1 files without validity fields."""

    def test_legacy_v1_bundle_gets_year_validity(self) -> None:
        data = {
            "schema_version": 1,
            "year": 2030,
            "source": "legacy",
            "source_urls": {"g11": "https://example.invalid/g11"},
            "price_type": "gross_kwh",
            "tariffs": {
                "G11": {
                    "operator_required": True,
                    "prices": {"tauron": {"single": 1.23}},
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "presets_2030.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            bundles = presets.load_preset_bundles(Path(tmp))

        self.assertEqual(len(bundles), 1)
        bundle = bundles[0]
        self.assertEqual(bundle.year, 2030)
        self.assertEqual(bundle.valid_from, date(2030, 1, 1))
        self.assertEqual(bundle.valid_to, date(2030, 12, 31))
        resolved = presets.resolve_preset(
            bundles, "G11", date(2030, 7, 1)
        )
        self.assertIsNotNone(resolved)
        assert resolved is not None
        self.assertTrue(resolved.valid)
        self.assertEqual(resolved.tariff_data["prices"]["tauron"]["single"], 1.23)

    def test_schema_v2_without_dates_falls_back_to_year(self) -> None:
        data = {
            "schema_version": 2,
            "year": 2031,
            "tariffs": {"G11": {"prices": {"x": {"single": 1.0}}}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "presets_2031.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            bundles = presets.load_preset_bundles(Path(tmp))
        self.assertEqual(bundles[0].valid_from, date(2031, 1, 1))
        self.assertEqual(bundles[0].valid_to, date(2031, 12, 31))

    def test_invalid_validity_is_rejected(self) -> None:
        data = {
            "schema_version": 2,
            "year": 2032,
            "valid_from": "2032-12-31",
            "valid_to": "2032-01-01",
            "tariffs": {"G11": {"prices": {"x": {"single": 1.0}}}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "presets_2032.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                presets.load_preset_bundles(Path(tmp))

    def test_unsupported_schema_is_rejected(self) -> None:
        data = {
            "schema_version": 99,
            "year": 2033,
            "tariffs": {"G11": {"prices": {"x": {"single": 1.0}}}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "presets_2033.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                presets.load_preset_bundles(Path(tmp))

    def test_missing_directory_content_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(
            FileNotFoundError
        ):
            presets.load_preset_bundles(Path(tmp))

    def test_overlapping_periods_pick_latest_start(self) -> None:
        def bundle(year: int, start: str, end: str, price: float):
            return presets.PresetBundle(
                year=year,
                valid_from=date.fromisoformat(start),
                valid_to=date.fromisoformat(end),
                tariffs={
                    "G11": {"prices": {"tauron": {"single": price}}},
                },
                data={"schema_version": 2, "year": year},
                path=Path("in-memory"),
            )

        bundles = [
            bundle(2026, "2026-01-01", "2026-12-31", 1.0),
            bundle(2026, "2026-07-01", "2026-12-31", 2.0),
        ]
        resolved = presets.resolve_preset(
            bundles, "G11", date(2026, 8, 1)
        )
        self.assertIsNotNone(resolved)
        assert resolved is not None
        self.assertEqual(
            resolved.tariff_data["prices"]["tauron"]["single"], 2.0
        )


if __name__ == "__main__":
    unittest.main()
