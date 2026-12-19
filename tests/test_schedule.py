"""Tests for the time-of-use tariff schedules."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from tests.helpers import load_module

schedule = load_module("tariff_schedule")

WARSAW = ZoneInfo("Europe/Warsaw")


def local(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int = 0,
    second: int = 0,
) -> datetime:
    """Return an aware Europe/Warsaw datetime."""
    return datetime(
        year, month, day, hour, minute, second, tzinfo=WARSAW
    )


def day_zones(day: date) -> list[str]:
    """Return the G13 zone for every hour of a local calendar day."""
    return [
        schedule.select_price_zone_for_time(
            "G13", local(day.year, day.month, day.day, hour)
        )
        for hour in range(24)
    ]


class G13ScheduleTest(unittest.TestCase):
    """Verify the TAURON G13 schedule against the 2026/2027 tariff."""

    def test_workday_winter_hours(self) -> None:
        self.assertEqual(
            day_zones(date(2026, 1, 13)),
            ["low"] * 7
            + ["medium"] * 6
            + ["low"] * 3
            + ["high"] * 5
            + ["low"] * 3,
        )

    def test_workday_summer_hours(self) -> None:
        self.assertEqual(
            day_zones(date(2026, 7, 14)),
            ["low"] * 7
            + ["medium"] * 6
            + ["low"] * 6
            + ["high"] * 3
            + ["low"] * 2,
        )

    def test_boundaries_are_half_open(self) -> None:
        # Winter workday (Monday 2026-12-21).  Jan 1/6 etc. are not relevant.
        checks = {
            local(2026, 12, 21, 6, 59, 59): "low",
            local(2026, 12, 21, 7): "medium",
            local(2026, 12, 21, 12, 59, 59): "medium",
            local(2026, 12, 21, 13): "low",
            local(2026, 12, 21, 15, 59, 59): "low",
            local(2026, 12, 21, 16): "high",
            local(2026, 12, 21, 20, 59, 59): "high",
            local(2026, 12, 21, 21): "low",
            # Summer workday (Tuesday 2026-07-14).
            local(2026, 7, 14, 18, 59, 59): "low",
            local(2026, 7, 14, 19): "high",
            local(2026, 7, 14, 21, 59, 59): "high",
            local(2026, 7, 14, 22): "low",
        }
        for moment, expected in checks.items():
            with self.subTest(moment=moment.isoformat()):
                self.assertEqual(
                    schedule.select_price_zone_for_time("G13", moment),
                    expected,
                )

    def test_season_switch(self) -> None:
        # Winter ends after 31 March, summer starts on 1 April.
        self.assertEqual(
            schedule.select_price_zone_for_time(
                "G13", local(2026, 3, 31, 16)
            ),
            "high",
        )
        self.assertEqual(
            schedule.select_price_zone_for_time(
                "G13", local(2026, 4, 1, 16)
            ),
            "low",
        )
        # Summer ends after 30 September, winter starts on 1 October.
        self.assertEqual(
            schedule.select_price_zone_for_time(
                "G13", local(2026, 9, 30, 21)
            ),
            "high",
        )
        self.assertEqual(
            schedule.select_price_zone_for_time(
                "G13", local(2026, 10, 1, 21)
            ),
            "low",
        )
        self.assertEqual(
            schedule.select_price_zone_for_time(
                "G13", local(2026, 10, 1, 16)
            ),
            "high",
        )

    def test_weekends_are_low_all_day(self) -> None:
        for day in (date(2026, 12, 19), date(2026, 12, 20)):
            self.assertEqual(set(day_zones(day)), {"low"})

    def test_public_holidays_2026_are_low_all_day(self) -> None:
        holidays = [
            date(2026, 1, 1),
            date(2026, 1, 6),
            date(2026, 4, 6),   # Poniedziałek Wielkanocny
            date(2026, 5, 1),
            date(2026, 5, 3),
            date(2026, 6, 4),   # Boże Ciało
            date(2026, 8, 15),
            date(2026, 11, 1),
            date(2026, 11, 11),
            date(2026, 12, 24),
            date(2026, 12, 25),
            date(2026, 12, 26),
        ]
        for day in holidays:
            with self.subTest(day=day.isoformat()):
                self.assertEqual(set(day_zones(day)), {"low"})

    def test_public_holidays_2027_are_low_all_day(self) -> None:
        holidays = [
            date(2027, 1, 1),
            date(2027, 1, 6),
            date(2027, 3, 29),  # Poniedziałek Wielkanocny
            date(2027, 5, 1),
            date(2027, 5, 3),
            date(2027, 5, 27),  # Boże Ciało
            date(2027, 8, 15),
            date(2027, 11, 1),
            date(2027, 11, 11),
            date(2027, 12, 24),
            date(2027, 12, 25),
            date(2027, 12, 26),
        ]
        for day in holidays:
            with self.subTest(day=day.isoformat()):
                self.assertEqual(set(day_zones(day)), {"low"})

    def test_easter_dates(self) -> None:
        self.assertEqual(schedule.easter_sunday(2026), date(2026, 4, 5))
        self.assertEqual(schedule.easter_sunday(2027), date(2027, 3, 28))
        self.assertEqual(schedule.easter_sunday(2028), date(2028, 4, 16))

    def test_weekly_zone_hours(self) -> None:
        for start, expected in (
            (date(2026, 1, 12), {"low": 113, "medium": 30, "high": 25}),
            (date(2026, 7, 13), {"low": 123, "medium": 30, "high": 15}),
        ):
            counts = {"low": 0, "medium": 0, "high": 0}
            for offset in range(7):
                day = start + timedelta(days=offset)
                for zone in day_zones(day):
                    counts[zone] += 1
            self.assertEqual(counts, expected)

    def test_rate_selection(self) -> None:
        high, medium, low = Decimal("1.50"), Decimal("0.90"), Decimal("0.63")
        self.assertEqual(
            schedule.select_rate_for_time(
                "G13", local(2026, 12, 21, 16), high, medium, low
            ),
            high,
        )
        self.assertEqual(
            schedule.select_rate_for_time(
                "G13", local(2026, 12, 21, 7), high, medium, low
            ),
            medium,
        )
        self.assertEqual(
            schedule.select_rate_for_time(
                "G13", local(2026, 12, 21, 22), high, medium, low
            ),
            low,
        )


class OtherTariffsTest(unittest.TestCase):
    """Regression tests for the schedules existing before G13 support."""

    def test_g11_is_single_zone(self) -> None:
        for hour in range(24):
            self.assertEqual(
                schedule.select_price_zone_for_time(
                    "G11", local(2026, 12, 21, hour)
                ),
                "single",
            )
        self.assertIsNone(
            schedule.find_next_price_zone_change(
                "G11", local(2026, 12, 21, 12), "single"
            )
        )

    def test_g12_workday(self) -> None:
        zones = [
            schedule.select_price_zone_for_time(
                "G12", local(2026, 12, 21, hour)
            )
            for hour in range(24)
        ]
        self.assertEqual(
            zones,
            ["low"] * 6
            + ["high"] * 7
            + ["low"] * 2
            + ["high"] * 7
            + ["low"] * 2,
        )

    def test_g12w_weekend_and_holiday_are_low(self) -> None:
        for day in (date(2026, 12, 19), date(2026, 12, 25)):
            for hour in range(24):
                self.assertEqual(
                    schedule.select_price_zone_for_time(
                        "G12w", local(day.year, day.month, day.day, hour)
                    ),
                    "low",
                )

    def test_g12w_workday(self) -> None:
        zones = [
            schedule.select_price_zone_for_time(
                "G12w", local(2026, 12, 21, hour)
            )
            for hour in range(24)
        ]
        self.assertEqual(
            zones,
            ["low"] * 6
            + ["high"] * 7
            + ["low"] * 2
            + ["high"] * 7
            + ["low"] * 2,
        )


class NextPriceZoneChangeTest(unittest.TestCase):
    """Tests for the boundary search beyond the old 48-hour horizon."""

    def next_change(
        self, moment: datetime, tariff: str = "G13"
    ) -> datetime | None:
        zone = schedule.select_price_zone_for_time(tariff, moment)
        return schedule.find_next_price_zone_change(tariff, moment, zone)

    def test_weekend_wait_is_more_than_48_hours(self) -> None:
        # Saturday morning: the next switch is Monday 07:00, ~48.5 h away
        # at this instant.  The previous minute-based 48 h scan returned None.
        self.assertEqual(
            self.next_change(local(2026, 12, 19, 6, 30)),
            local(2026, 12, 21, 7),
        )
        self.assertEqual(
            self.next_change(local(2026, 12, 18, 23, 0)),
            local(2026, 12, 21, 7),
        )

    def test_long_christmas_holiday_weekend(self) -> None:
        self.assertEqual(
            self.next_change(local(2026, 12, 24, 12, 0)),
            local(2026, 12, 28, 7),
        )

    def test_exact_boundaries(self) -> None:
        self.assertEqual(
            self.next_change(local(2026, 12, 21, 6, 59, 59)),
            local(2026, 12, 21, 7),
        )
        self.assertEqual(
            self.next_change(local(2026, 12, 21, 7, 0, 0)),
            local(2026, 12, 21, 13),
        )
        self.assertEqual(
            self.next_change(local(2026, 12, 21, 16, 0, 0)),
            local(2026, 12, 21, 21),
        )

    def test_next_change_across_spring_dst(self) -> None:
        self.assertEqual(
            self.next_change(local(2026, 3, 28, 21, 30)),
            local(2026, 3, 30, 7, 0),
        )
        self.assertEqual(
            self.next_change(local(2026, 3, 29, 1, 30), "G12"),
            local(2026, 3, 29, 6, 0),
        )

    def test_next_change_across_autumn_dst(self) -> None:
        self.assertEqual(
            self.next_change(local(2026, 10, 24, 21, 30)),
            local(2026, 10, 26, 7, 0),
        )
        self.assertEqual(
            self.next_change(local(2026, 10, 25, 1, 30), "G12"),
            local(2026, 10, 25, 6, 0),
        )

    def test_safety_horizon_returns_none_for_impossible_search(self) -> None:
        self.assertIsNone(
            schedule.find_next_price_zone_change(
                "G13", local(2026, 12, 19, 6, 30), "low", max_days=1
            )
        )


if __name__ == "__main__":
    unittest.main()
