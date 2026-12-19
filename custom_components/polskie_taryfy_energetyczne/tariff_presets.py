"""Loading and date-aware resolution of bundled tariff presets.

The loader accepts both the legacy preset format (``schema_version`` 1,
without ``valid_from``/``valid_to`` -- its validity is inferred from
``year``) and newer bundles that declare an explicit validity period.
This keeps existing bundled files and external tooling working.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

PRESET_DIR = Path(__file__).with_name("data")
SUPPORTED_SCHEMA_VERSIONS = frozenset({1, 2})


@dataclass(frozen=True, slots=True)
class PresetBundle:
    """One bundled preset file and its effective period."""

    year: int
    valid_from: date
    valid_to: date
    tariffs: dict[str, Any]
    data: dict[str, Any]
    path: Path


@dataclass(frozen=True, slots=True)
class ResolvedPreset:
    """The preset bundle and tariff entry selected for a given date."""

    bundle: PresetBundle
    tariff: str
    tariff_data: dict[str, Any]
    valid: bool


def _parse_validity(data: dict[str, Any], year: int, path: Path) -> tuple[date, date]:
    """Read validity dates, inferring them for legacy bundles."""
    try:
        valid_from = (
            date.fromisoformat(data["valid_from"])
            if data.get("valid_from")
            else date(year, 1, 1)
        )
        valid_to = (
            date.fromisoformat(data["valid_to"])
            if data.get("valid_to")
            else date(year, 12, 31)
        )
    except (KeyError, TypeError, ValueError) as err:
        raise ValueError(f"Invalid preset validity in {path}: {err}") from err

    if valid_from > valid_to:
        raise ValueError(
            f"Invalid preset validity in {path}: "
            f"valid_from {valid_from} is after valid_to {valid_to}"
        )
    return valid_from, valid_to


def _read_bundle(path: Path) -> PresetBundle:
    """Load and lightly validate one bundled preset file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Preset bundle in {path} is not a JSON object")

    schema_version = data.get("schema_version", 1)
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise ValueError(
            f"Unsupported preset schema_version {schema_version!r} in {path}"
        )

    try:
        year = int(data["year"])
        tariffs = data["tariffs"]
    except (KeyError, TypeError, ValueError) as err:
        raise ValueError(f"Invalid preset bundle in {path}: {err}") from err
    if not isinstance(tariffs, dict) or not tariffs:
        raise ValueError(f"Preset bundle in {path} has no tariffs")

    valid_from, valid_to = _parse_validity(data, year, path)
    return PresetBundle(
        year=year,
        valid_from=valid_from,
        valid_to=valid_to,
        tariffs=tariffs,
        data=data,
        path=path,
    )


def load_preset_bundles(directory: Path | None = None) -> tuple[PresetBundle, ...]:
    """Load all bundled preset files sorted by validity start."""
    preset_dir = directory or PRESET_DIR
    bundles = [_read_bundle(path) for path in preset_dir.glob("presets_*.json")]
    bundles.sort(key=lambda bundle: (bundle.valid_from, bundle.year, bundle.path.name))
    if not bundles:
        raise FileNotFoundError(f"No preset bundles found in {preset_dir}")
    return tuple(bundles)


def resolve_preset(
    bundles: tuple[PresetBundle, ...] | list[PresetBundle],
    tariff: str,
    on_date: date,
) -> ResolvedPreset | None:
    """Select the best available preset for a tariff and calendar date.

    A bundle whose validity period contains ``on_date`` wins.  If none is
    active (for example for a tariff that only has a 2026 bundle, or when the
    clock is outside the published years), fall back to the newest bundle
    that has already started, or the earliest future bundle.  The fallback is
    marked ``valid=False`` so callers can expose the stale period instead of
    silently pretending the data is current.
    """
    candidates = sorted(
        (bundle for bundle in bundles if tariff in bundle.tariffs),
        key=lambda bundle: (bundle.valid_from, bundle.year, bundle.path.name),
    )
    if not candidates:
        return None

    active = [
        bundle
        for bundle in candidates
        if bundle.valid_from <= on_date <= bundle.valid_to
    ]
    if active:
        chosen = active[-1]
    else:
        started = [bundle for bundle in candidates if bundle.valid_from <= on_date]
        chosen = started[-1] if started else candidates[0]

    return ResolvedPreset(
        bundle=chosen,
        tariff=tariff,
        tariff_data=chosen.tariffs[tariff],
        valid=chosen.valid_from <= on_date <= chosen.valid_to,
    )
