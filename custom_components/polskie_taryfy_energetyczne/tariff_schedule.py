"""Time-of-use schedule calculations for Polish energy tariffs.

This module is deliberately free of Home Assistant imports so the schedule
rules can be unit-tested directly.  All ``local`` arguments are expected to
be timezone-aware datetimes in the local (wall-clock) timezone used for the
tariff schedule -- ``dt_util.as_local()`` is used by the API wrapper.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from .const import (
    PRICE_ZONE_HIGH,
    PRICE_ZONE_LOW,
    PRICE_ZONE_MEDIUM,
    PRICE_ZONE_SINGLE,
    TARIFF_G11,
    TARIFF_G12W,
    TARIFF_G13,
)

# Public holiday dates are local calendar dates.  Keep in sync with the
# Polish Act on non-working days; Easter-related holidays are calculated.
_FIXED_PUBLIC_HOLIDAYS = (
    (1, 1),   # Nowy Rok
    (1, 6),   # Święto Trzech Króli
    (5, 1),   # Święto Pracy
    (5, 3),   # Święto Konstytucji 3 Maja
    (8, 15),  # Wniebowzięcie Najświętszej Maryi Panny
    (11, 1),  # Wszystkich Świętych
    (11, 11), # Narodowe Święto Niepodległości
    (12, 24), # Wigilia Bożego Narodzenia (od 2025 r.)
    (12, 25), # Boże Narodzenie
    (12, 26), # Drugi dzień Bożego Narodzenia
)


def easter_sunday(year: int) -> date:
    """Calculate Easter Sunday date for the Gregorian calendar."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    leaping = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * leaping) // 451
    month = (h + leaping - 7 * m + 114) // 31
    day = ((h + leaping - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def is_non_working_day(day: date) -> bool:
    """Return true for weekends and Polish statutory public holidays."""
    if day.weekday() >= 5:
        return True

    if (day.month, day.day) in _FIXED_PUBLIC_HOLIDAYS:
        return True

    easter = easter_sunday(day.year)
    return day in {
        easter + timedelta(days=1),   # Poniedziałek Wielkanocny
        easter + timedelta(days=60),  # Boże Ciało
    }


def select_price_zone_for_time(tariff: str, local: datetime) -> str:
    """Return the active price zone for a tariff and local timestamp."""
    hour = local.hour

    if tariff == TARIFF_G11:
        return PRICE_ZONE_SINGLE

    if tariff == TARIFF_G13:
        if is_non_working_day(local.date()):
            return PRICE_ZONE_LOW

        is_summer = 4 <= local.month <= 9
        if 7 <= hour < 13:
            return PRICE_ZONE_MEDIUM
        if is_summer and 19 <= hour < 22:
            return PRICE_ZONE_HIGH
        if not is_summer and 16 <= hour < 21:
            return PRICE_ZONE_HIGH
        return PRICE_ZONE_LOW

    is_low_late_window = hour < 6 or hour >= 22
    is_low_afternoon_window = 13 <= hour < 15
    is_non_working = is_non_working_day(local.date())

    if tariff == TARIFF_G12W and is_non_working:
        return PRICE_ZONE_LOW

    if is_low_late_window or is_low_afternoon_window:
        return PRICE_ZONE_LOW

    return PRICE_ZONE_HIGH


def select_rate_for_time(
    tariff: str,
    local: datetime,
    high_rate: Decimal,
    medium_rate: Decimal,
    low_rate: Decimal,
) -> Decimal:
    """Return the active energy rate for a tariff and local timestamp."""
    price_zone = select_price_zone_for_time(tariff, local)
    if price_zone == PRICE_ZONE_LOW:
        return low_rate
    if price_zone == PRICE_ZONE_MEDIUM:
        return medium_rate
    return high_rate


def find_next_price_zone_change(
    tariff: str,
    local_moment: datetime,
    current_price_zone: str,
    *,
    max_days: int = 366,
) -> datetime | None:
    """Find the next price-zone boundary for a tariff.

    Tariff boundaries only occur at whole local hours.  Walking whole hours
    instead of minutes keeps this cheap even when the next change is several
    days away (for example G13 after the Friday evening peak, through the
    weekend and holidays until Monday 07:00).  The previous 48-hour search
    returned ``None`` in those cases.

    The returned datetime is timezone-aware and expressed in the same
    timezone as ``local_moment``.  ``None`` means either the tariff has no
    zone changes (G11/``single``) or no boundary was found within the safety
    horizon.
    """
    if current_price_zone == PRICE_ZONE_SINGLE:
        return None

    # Start at the next local whole hour.  Converting via UTC and stepping
    # in whole hours keeps each candidate a real elapsed hour also across
    # daylight-saving transitions.
    first_boundary = (
        local_moment.replace(minute=0, second=0, microsecond=0)
        + timedelta(hours=1)
    )
    candidate_utc = first_boundary.astimezone(UTC)
    deadline_utc = candidate_utc + timedelta(days=max_days)

    while candidate_utc < deadline_utc:
        candidate_local = candidate_utc.astimezone(local_moment.tzinfo)
        if select_price_zone_for_time(tariff, candidate_local) != current_price_zone:
            return candidate_local
        candidate_utc += timedelta(hours=1)

    return None
