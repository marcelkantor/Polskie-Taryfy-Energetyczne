"""Config flow for Polskie Taryfy Energetyczne."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ACTIVE_ENERGY_PRICE_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_G14_S1_RATE,
    CONF_G14_S2_RATE,
    CONF_G14_S3_RATE,
    CONF_G14_S4_RATE,
    CONF_HIGH_RATE,
    CONF_LOW_RATE,
    CONF_MEDIUM_RATE,
    CONF_PRESET_OPERATOR,
    CONF_PRICE_SOURCE,
    CONF_TARIFF,
    DEFAULT_NAME,
    DOMAIN,
    OPERATORS,
    PRICE_SOURCE_CUSTOM,
    PRICE_SOURCE_PRESET,
    TARIFF_G13,
    TARIFF_G14DYNAMIC,
    TARIFFS,
)


class PTEConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Polskie Taryfy Energetyczne."""

    VERSION = 1
    _config_data: dict[str, Any]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Create the options flow."""
        return PTEOptionsFlow()

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            _normalize_preset_operator(user_input)
            self._config_data = user_input
            if user_input[CONF_PRICE_SOURCE] == PRICE_SOURCE_CUSTOM:
                return await self.async_step_custom_rates()

            await self.async_set_unique_id(
                f"{user_input[CONF_PRICE_SOURCE]}_{user_input[CONF_TARIFF]}_"
                f"{user_input.get(CONF_PRESET_OPERATOR, 'average')}"
            )
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=user_input.get(CONF_NAME, DEFAULT_NAME),
                data=user_input,
            )

        return self.async_show_form(
            step_id="user",
            data_schema=self._user_schema(),
            errors=errors,
        )

    def _user_schema(self) -> vol.Schema:
        """Return the user step schema."""
        return _base_schema()

    async def async_step_custom_rates(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle custom gross price rates."""
        if user_input is not None:
            data = self._config_data | user_input
            await self.async_set_unique_id(
                f"{data[CONF_PRICE_SOURCE]}_{data[CONF_TARIFF]}"
            )
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=data.get(CONF_NAME, DEFAULT_NAME),
                data=data,
            )

        return self.async_show_form(
            step_id="custom_rates",
            data_schema=_custom_rates_schema(self._config_data),
        )


class PTEOptionsFlow(OptionsFlow):
    """Handle options for Polskie Taryfy Energetyczne."""

    _options_data: dict[str, Any]

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage integration options."""
        if user_input is not None:
            _normalize_preset_operator(user_input)
            self._options_data = user_input
            if user_input[CONF_PRICE_SOURCE] == PRICE_SOURCE_CUSTOM:
                return await self.async_step_custom_rates()
            return self.async_create_entry(title="", data=user_input)

        values = self.config_entry.data | self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=_base_schema(values),
        )

    async def async_step_custom_rates(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage custom gross price rates."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data=self._options_data | user_input,
            )

        values = self.config_entry.data | self.config_entry.options | self._options_data
        return self.async_show_form(
            step_id="custom_rates",
            data_schema=_custom_rates_schema(values),
        )


def _base_schema(values: dict[str, Any] | None = None) -> vol.Schema:
    """Return the base tariff configuration schema."""
    values = values or {}
    fields: dict[Any, Any] = {
        vol.Optional(
            CONF_NAME,
            default=values.get(CONF_NAME, DEFAULT_NAME),
        ): str,
        vol.Required(
            CONF_PRICE_SOURCE,
            default=values.get(CONF_PRICE_SOURCE, PRICE_SOURCE_PRESET),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(
                        value=PRICE_SOURCE_PRESET,
                        label="Preset wbudowany",
                    ),
                    selector.SelectOptionDict(
                        value=PRICE_SOURCE_CUSTOM,
                        label="Własne ceny brutto",
                    ),
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(
            CONF_PRESET_OPERATOR,
            default=values.get(CONF_PRESET_OPERATOR, next(iter(OPERATORS))),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=value, label=label)
                    for value, label in OPERATORS.items()
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(
            CONF_TARIFF,
            default=values.get(CONF_TARIFF, TARIFFS[0]),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=value, label=value)
                    for value in TARIFFS
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
    }

    # Do not pass default=None to EntitySelector.  Home Assistant validates
    # every default through the selector, and None is not a valid entity ID
    # ("Entity None is neither a valid entity ID nor a valid UUID").  Leaving
    # the key out of the defaults keeps an empty optional field truly empty.
    for key in (CONF_ENERGY_ENTITY, CONF_ACTIVE_ENERGY_PRICE_ENTITY):
        entity_selector = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor")
        )
        if values.get(key):
            fields[vol.Optional(key, default=values[key])] = entity_selector
        else:
            fields[vol.Optional(key)] = entity_selector

    return vol.Schema(fields)


def _custom_rates_schema(values: dict[str, Any] | None = None) -> vol.Schema:
    """Return the custom gross rates schema."""
    values = values or {}
    if values.get(CONF_TARIFF) == TARIFF_G14DYNAMIC:
        return vol.Schema(
            {
                vol.Required(
                    CONF_G14_S1_RATE,
                    default=values.get(CONF_G14_S1_RATE, 0.0276),
                ): vol.Coerce(float),
                vol.Required(
                    CONF_G14_S2_RATE,
                    default=values.get(CONF_G14_S2_RATE, 0.1098),
                ): vol.Coerce(float),
                vol.Required(
                    CONF_G14_S3_RATE,
                    default=values.get(CONF_G14_S3_RATE, 0.4774),
                ): vol.Coerce(float),
                vol.Required(
                    CONF_G14_S4_RATE,
                    default=values.get(CONF_G14_S4_RATE, 2.9220),
                ): vol.Coerce(float),
            }
        )

    fields: dict[Any, Any] = {
        vol.Required(
            CONF_HIGH_RATE,
            default=values.get(CONF_HIGH_RATE, 1.19),
        ): vol.Coerce(float),
    }

    if values.get(CONF_TARIFF) == TARIFF_G13:
        fields[
            vol.Required(
                CONF_MEDIUM_RATE,
                default=values.get(CONF_MEDIUM_RATE, 0.90),
            )
        ] = vol.Coerce(float)

    fields[
        vol.Optional(
            CONF_LOW_RATE,
            default=values.get(CONF_LOW_RATE, 0.64),
        )
    ] = vol.Coerce(float)

    return vol.Schema(fields)


def _normalize_preset_operator(data: dict[str, Any]) -> None:
    """Use the only supported preset operator for G13."""
    if (
        data.get(CONF_PRICE_SOURCE) == PRICE_SOURCE_PRESET
        and data.get(CONF_TARIFF) in {TARIFF_G13, TARIFF_G14DYNAMIC}
    ):
        data[CONF_PRESET_OPERATOR] = "tauron"
