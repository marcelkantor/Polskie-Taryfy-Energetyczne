"""Regression tests for optional entity selectors in config/options flows."""

from __future__ import annotations

import sys
import types
import unittest

import voluptuous as vol

from tests.helpers import load_module


class _SelectSelectorMode:
    DROPDOWN = "dropdown"


class _SelectSelectorConfig:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _SelectSelector:
    def __init__(self, config):
        self.config = config

    def __call__(self, value):
        return value


class _EntitySelectorConfig:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _EntitySelector:
    """Small stand-in reproducing HA's rejection of a None entity value."""

    def __init__(self, config):
        self.config = config

    def __call__(self, value):
        if not isinstance(value, str) or not value.startswith("sensor."):
            raise vol.Invalid(
                f"Entity {value} is neither a valid entity ID nor a valid UUID"
            )
        return value


def _install_ha_stubs() -> None:
    """Install the small subset of Home Assistant needed by config_flow."""
    for name in (
        "homeassistant",
        "homeassistant.helpers",
        "homeassistant.config_entries",
        "homeassistant.const",
        "homeassistant.core",
    ):
        if name not in sys.modules:
            module = types.ModuleType(name)
            module.__path__ = []
            sys.modules[name] = module

    config_entries = sys.modules["homeassistant.config_entries"]

    class _ConfigFlow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

    class _OptionsFlow:
        pass

    config_entries.ConfigEntry = object
    config_entries.ConfigFlow = _ConfigFlow
    config_entries.OptionsFlow = _OptionsFlow
    config_entries.ConfigFlowResult = dict

    const = sys.modules["homeassistant.const"]
    const.CONF_NAME = "name"

    core = sys.modules["homeassistant.core"]
    core.callback = lambda func: func

    selector_module = types.ModuleType("homeassistant.helpers.selector")
    selector_module.SelectSelector = _SelectSelector
    selector_module.SelectSelectorConfig = _SelectSelectorConfig
    selector_module.SelectSelectorMode = _SelectSelectorMode
    selector_module.SelectOptionDict = dict
    selector_module.EntitySelector = _EntitySelector
    selector_module.EntitySelectorConfig = _EntitySelectorConfig
    sys.modules["homeassistant.helpers.selector"] = selector_module
    sys.modules["homeassistant.helpers"].selector = selector_module


_install_ha_stubs()
flow = load_module("config_flow")


def _required_form_data(tariff: str = "G12w") -> dict[str, str]:
    return {
        "price_source": "preset",
        "preset_operator": "tauron",
        "tariff": tariff,
    }


class BaseSchemaTest(unittest.TestCase):
    """Empty optional entity fields must not be validated as None."""

    def test_initial_schema_has_no_none_entity_defaults(self) -> None:
        schema = flow._base_schema({})
        result = schema(_required_form_data())
        self.assertNotIn("energy_entity", result)
        self.assertNotIn("active_energy_price_entity", result)

    def test_new_entry_with_empty_optional_fields_is_valid(self) -> None:
        # Before the fix, schema validation inserted
        # active_energy_price_entity=None and EntitySelector rejected it.
        schema = flow._base_schema({})
        result = schema(
            {
                **_required_form_data("G13"),
                "name": "PTE G13",
            }
        )
        self.assertEqual(result["name"], "PTE G13")
        self.assertEqual(result["tariff"], "G13")
        self.assertNotIn("active_energy_price_entity", result)

    def test_existing_energy_entity_is_preserved_as_default(self) -> None:
        values = {
            "name": "Polskie Taryfy Energetyczne",
            "price_source": "preset",
            "preset_operator": "tauron",
            "tariff": "G12w",
            "energy_entity": "sensor.deye_today_energy_import",
        }
        schema = flow._base_schema(values)
        result = schema(_required_form_data())
        self.assertEqual(
            result["energy_entity"], "sensor.deye_today_energy_import"
        )
        # This is the field that was missing in the reported options form.
        self.assertNotIn("active_energy_price_entity", result)

    def test_existing_active_price_entity_is_preserved_as_default(self) -> None:
        values = {
            "price_source": "preset",
            "preset_operator": "tauron",
            "tariff": "G13",
            "energy_entity": "sensor.deye_today_energy_import",
            "active_energy_price_entity": "sensor.rce_price",
        }
        schema = flow._base_schema(values)
        result = schema(_required_form_data("G13"))
        self.assertEqual(result["energy_entity"], "sensor.deye_today_energy_import")
        self.assertEqual(result["active_energy_price_entity"], "sensor.rce_price")

    def test_user_can_change_energy_entity(self) -> None:
        values = {"energy_entity": "sensor.old_energy"}
        schema = flow._base_schema(values)
        result = schema(
            {
                **_required_form_data(),
                "energy_entity": "sensor.new_energy",
            }
        )
        self.assertEqual(result["energy_entity"], "sensor.new_energy")

    def test_none_in_stored_values_does_not_become_default(self) -> None:
        values = {
            "energy_entity": None,
            "active_energy_price_entity": None,
        }
        schema = flow._base_schema(values)
        result = schema(_required_form_data())
        self.assertNotIn("energy_entity", result)
        self.assertNotIn("active_energy_price_entity", result)


if __name__ == "__main__":
    unittest.main()
