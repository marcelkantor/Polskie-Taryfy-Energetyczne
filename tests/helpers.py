"""Helpers for importing integration modules without a Home Assistant install."""

from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT_DIR = (
    ROOT / "custom_components" / "polskie_taryfy_energetyczne"
)
PACKAGE_NAME = "polskie_taryfy_energetyczne"


def load_module(name: str):
    """Import a module from the integration package without executing __init__.

    The pure modules (tariff_schedule, tariff_presets) do not need Home
    Assistant.  Registering a package with __path__ lets their relative
    imports resolve while skipping the HA-dependent package __init__.py.
    """
    if PACKAGE_NAME not in sys.modules:
        package = types.ModuleType(PACKAGE_NAME)
        package.__path__ = [str(COMPONENT_DIR)]
        sys.modules[PACKAGE_NAME] = package
    return importlib.import_module(f"{PACKAGE_NAME}.{name}")
