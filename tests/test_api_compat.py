"""Smoke tests for the API layer using minimal Home Assistant stubs.

They verify that existing configuration shapes (custom rates, preset
entries without any new options, legacy presets) keep working and that the
date-aware preset selection is wired into the API client.
"""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from tests.helpers import load_module

WARSAW = ZoneInfo("Europe/Warsaw")
_NOW = {"value": datetime(2026, 12, 31, 12, 0, tzinfo=WARSAW)}


def _install_ha_stubs() -> None:
    """Install the tiny part of Home Assistant imported by api.py."""
    for name in ("homeassistant", "homeassistant.helpers", "homeassistant.util"):
        module = types.ModuleType(name)
        module.__path__ = []
        sys.modules[name] = module

    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = object
    sys.modules["homeassistant.core"] = core

    aiohttp_client = types.ModuleType("homeassistant.helpers.aiohttp_client")
    aiohttp_client.async_get_clientsession = lambda hass: None
    sys.modules["homeassistant.helpers.aiohttp_client"] = aiohttp_client

    dt_util = types.ModuleType("homeassistant.util.dt")
    dt_util.now = lambda: _NOW["value"]
    dt_util.utcnow = lambda: _NOW["value"].astimezone(UTC)
    dt_util.as_local = lambda value: value.astimezone(WARSAW)
    dt_util.as_utc = lambda value: value.astimezone(UTC)
    dt_util.DEFAULT_TIME_ZONE = WARSAW
    sys.modules["homeassistant.util.dt"] = dt_util


_install_ha_stubs()
api = load_module("api")


class PresetSelectionTest(unittest.TestCase):
    """API client should select valid presets by date."""

    def setUp(self) -> None:
        self.bundles = api._load_presets()
        self.client = api.PTEApiClient(
            None,
            {
                "tariff": "G13",
                "price_source": "preset",
                "preset_operator": "tauron",
            },
        )

    def tearDown(self) -> None:
        _NOW["value"] = datetime(2026, 12, 31, 12, 0, tzinfo=WARSAW)

    def test_g13_2026_uses_2026_bundle(self) -> None:
        _NOW["value"] = datetime(2026, 12, 31, 12, 0, tzinfo=WARSAW)
        data = self.client._build_preset_data(self.bundles)
        self.assertEqual(data.preset_year, 2026)
        self.assertTrue(data.preset_valid)
        self.assertEqual(data.preset_valid_from, date(2026, 1, 1))
        self.assertEqual(data.preset_valid_to, date(2026, 12, 31))
        self.assertEqual(data.operator, "tauron")
        self.assertEqual(data.price_type, "gross_kwh")
        self.assertEqual(data.current_price_zone, "medium")
        self.assertEqual(data.current_price, Decimal("0.90"))
        self.assertEqual(
            data.next_price_zone_change,
            datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
        )

    def test_g13_2027_uses_2027_bundle(self) -> None:
        _NOW["value"] = datetime(2027, 1, 4, 12, 0, tzinfo=WARSAW)
        data = self.client._build_preset_data(self.bundles)
        self.assertEqual(data.preset_year, 2027)
        self.assertTrue(data.preset_valid)
        self.assertEqual(data.preset_valid_from, date(2027, 1, 1))
        self.assertEqual(data.preset_valid_to, date(2027, 12, 31))
        self.assertEqual(data.operator, "tauron")
        self.assertEqual(data.current_price_zone, "medium")
        self.assertEqual(data.current_price, self._g13_2027_price("medium"))
        self.assertIn("21400", data.source_url or "")

    def _g13_2027_price(self, zone: str):
        resolved = api.tariff_presets.resolve_preset(
            self.bundles, "G13", date(2027, 1, 4)
        )
        self.assertIsNotNone(resolved)
        return Decimal(str(resolved.tariff_data["prices"]["tauron"][zone]))

    def test_g11_2027_uses_2027_bundle(self) -> None:
        _NOW["value"] = datetime(2027, 1, 4, 12, 0, tzinfo=WARSAW)
        client = api.PTEApiClient(
            None,
            {
                "tariff": "G11",
                "price_source": "preset",
                "preset_operator": "enea",
            },
        )
        data = client._build_preset_data(self.bundles)
        self.assertEqual(data.preset_year, 2027)
        self.assertTrue(data.preset_valid)
        self.assertEqual(data.preset_valid_to, date(2027, 12, 31))
        self.assertEqual(data.operator, "enea")
        self.assertEqual(data.current_price_zone, "single")
        self.assertEqual(data.current_price, Decimal("0.97"))

    def test_g12_2027_uses_average_price(self) -> None:
        _NOW["value"] = datetime(2027, 1, 4, 12, 0, tzinfo=WARSAW)
        client = api.PTEApiClient(
            None,
            {
                "tariff": "G12",
                "price_source": "preset",
                "preset_operator": "enea",
            },
        )
        data = client._build_preset_data(self.bundles)
        self.assertEqual(data.preset_year, 2027)
        self.assertTrue(data.preset_valid)
        self.assertEqual(data.operator, "average")
        self.assertEqual(data.current_price_zone, "high")
        self.assertEqual(data.current_price, Decimal("1.18"))

    def test_expired_data_after_2027_falls_back_with_flag(self) -> None:
        _NOW["value"] = datetime(2028, 1, 4, 12, 0, tzinfo=WARSAW)
        client = api.PTEApiClient(
            None,
            {
                "tariff": "G11",
                "price_source": "preset",
                "preset_operator": "enea",
            },
        )
        data = client._build_preset_data(self.bundles)
        self.assertEqual(data.preset_year, 2027)
        self.assertFalse(data.preset_valid)
        self.assertEqual(data.preset_valid_to, date(2027, 12, 31))
        self.assertEqual(data.operator, "enea")
        self.assertEqual(data.current_price, Decimal("0.97"))

    def test_g14dynamic_2027_loads_2027_distribution_rates(self) -> None:
        _NOW["value"] = datetime(2027, 1, 4, 12, 0, tzinfo=WARSAW)
        client = api.PTEApiClient(
            None,
            {
                "tariff": "G14dynamic",
                "price_source": "preset",
                "preset_operator": "tauron",
            },
        )
        start = datetime(2027, 1, 4, 11, 0, tzinfo=UTC)
        schedule = [
            {
                "start": start,
                "end": datetime(2027, 1, 4, 12, 0, tzinfo=UTC),
                "price_zone": "s1",
            }
        ]

        async def fake_schedule():
            return schedule

        client._async_fetch_g14dynamic_schedule = fake_schedule
        data = asyncio.run(client._async_build_g14dynamic_data(self.bundles))
        self.assertEqual(data.preset_year, 2027)
        self.assertTrue(data.preset_valid)
        self.assertEqual(data.preset_valid_from, date(2027, 1, 1))
        self.assertEqual(data.preset_valid_to, date(2027, 12, 31))
        self.assertEqual(data.current_price, Decimal("0.0274"))
        self.assertEqual(data.current_distribution_price, Decimal("0.0274"))
        self.assertEqual(data.current_price_zone, "s1")
        self.assertIsNone(data.current_purchase_price)
        self.assertIn("g14dynamic", data.source_url or "")

    def test_legacy_custom_rates_still_work(self) -> None:
        # Only the options that existed before this change are supplied.
        client = api.PTEApiClient(
            None,
            {
                "tariff": "G13",
                "price_source": "custom",
                "high_rate": 1.50,
                "medium_rate": 0.90,
                "low_rate": 0.63,
            },
        )
        _NOW["value"] = datetime(2026, 12, 31, 12, 0, tzinfo=WARSAW)
        data = client._build_custom_rate_data()
        self.assertIsNone(data.preset_year)
        self.assertIsNone(data.preset_valid)
        self.assertIsNone(data.preset_valid_from)
        self.assertIsNone(data.preset_valid_to)
        self.assertEqual(data.current_price, Decimal("0.90"))

    def test_missing_medium_rate_keeps_old_fallback(self) -> None:
        # Before G13 support custom entries had no medium_rate; the old
        # fallback (medium = high) still applies to legacy data.
        client = api.PTEApiClient(
            None,
            {
                "tariff": "G13",
                "price_source": "custom",
                "high_rate": 1.50,
                "low_rate": 0.63,
            },
        )
        _NOW["value"] = datetime(2026, 12, 31, 12, 0, tzinfo=WARSAW)
        data = client._build_custom_rate_data()
        self.assertEqual(data.current_price, Decimal("1.50"))

    def test_next_change_wrapper_goes_beyond_48_hours(self) -> None:
        moment = datetime(2026, 12, 19, 5, 30, tzinfo=UTC)
        self.assertEqual(
            api.PTEApiClient._find_next_price_zone_change(
                "G13", moment, "low"
            ),
            datetime(2026, 12, 21, 6, 0, tzinfo=UTC),
        )

    def test_wrapper_uses_local_timezone_for_utc_moments(self) -> None:
        # 2026-12-21 06:30 UTC is 07:30 local (winter, +01:00): medium.
        moment = datetime(2026, 12, 21, 6, 30, tzinfo=UTC)
        self.assertEqual(
            api.PTEApiClient._select_price_zone_for_time("G13", moment),
            "medium",
        )


if __name__ == "__main__":
    unittest.main()
