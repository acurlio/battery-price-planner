"""Setup screens. The options screens reuse the same steps."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TimeSelector,
)

from . import const as c
from .control import growatt_controls
from .core.prices import PriceError
from .core.tariff import ExportMode
from .sources import forecast_sensors, points_from_integration, points_from_sensors, price_integrations, solar_platforms, state_of_charge

DEFAULTS: dict[str, Any] = {
    # Without a value, Home Assistant fills in the lowest number that is allowed.
    c.CAPACITY: 10.0,
    c.CHARGE_KW: 5.0,
    c.DISCHARGE_KW: 5.0,
    c.DAY_PRICE: 0.30,
    c.NIGHT_PRICE: 0.20,
    c.MIN_SOC: 10,
    c.EFFICIENCY: 88,
    c.WEAR: 0.0,
    c.GRID_CHARGE: True,
    c.BATTERY_EXPORT: True,
    c.ALLOW_CONTROL: False,
    c.BUY_FACTOR: 1.0,
    c.BUY_OFFSET: 0.0,
    c.WEEKEND_NIGHT: False,
    c.NIGHT_START: "23:00:00",
    c.NIGHT_END: "07:00:00",
    c.EXPORT_MODE: ExportMode.FIXED.value,
    c.EXPORT_PRICE: 0.0,
    c.EXPORT_FACTOR: 1.0,
    c.EXPORT_OFFSET: 0.0,
    c.DAILY_USE: 8.0,
    c.SOLAR: [],
}


def _number(low: float, high: float, step: float | str = "any", unit: str | None = None) -> NumberSelector:
    config = NumberSelectorConfig(min=low, max=high, step=step, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _suggest_battery(hass: HomeAssistant) -> dict[str, Any]:
    """Fill in what a Growatt battery already tells Home Assistant."""
    found: dict[str, Any] = {}
    for entity in er.async_get(hass).entities.values():
        # Growatt also marks the load of a storage inverter as a battery percentage.
        if entity.platform != c.GROWATT or entity.disabled_by or entity.translation_key == "storage_load_percentage":
            continue
        state = hass.states.get(entity.entity_id)
        if state is None:
            continue
        if entity.domain == "sensor" and state.attributes.get("device_class") == "battery":
            found.setdefault(c.SOC, entity.entity_id)
        elif entity.translation_key == "battery_discharge_soc_limit_on_grid":
            try:
                found[c.MIN_SOC] = float(state.state)
            except ValueError:
                continue
    return found


class _Steps:
    """The steps, shared by first setup and later changes."""

    hass: HomeAssistant
    settings: dict[str, Any]
    several_steps = False

    async def _done(self, step: str) -> ConfigFlowResult:
        raise NotImplementedError

    def _form(self, step: str, fields: dict[Any, Any], errors: dict[str, str] | None = None) -> ConfigFlowResult:
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), {**DEFAULTS, **self.settings})
        return self.async_show_form(
            step_id=step, data_schema=schema, errors=errors or {}, last_step=step == "house" or not self.several_steps
        )

    async def async_step_battery(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            self.settings.update(user_input)
            if state_of_charge(self.hass, user_input[c.SOC]) is None:
                errors[c.SOC] = "no_soc"
            else:
                return await self._done("battery")
        elif c.SOC not in self.settings:
            self.settings.update(_suggest_battery(self.hass))
        fields = {
            vol.Required(c.SOC): EntitySelector(EntitySelectorConfig(integration=c.GROWATT, domain="sensor", device_class="battery")),
            vol.Required(c.CAPACITY): _number(0.5, 1000, unit="kWh"),
            vol.Required(c.CHARGE_KW): _number(0.1, 500, unit="kW"),
            vol.Required(c.DISCHARGE_KW): _number(0.1, 500, unit="kW"),
            vol.Required(c.MIN_SOC): _number(0, 95, 1, "%"),
            vol.Required(c.EFFICIENCY): _number(50, 100, 1, "%"),
            vol.Required(c.WEAR): _number(0, 10, unit=f"{self.hass.config.currency}/kWh"),
            vol.Required(c.GRID_CHARGE): BooleanSelector(),
            vol.Required(c.BATTERY_EXPORT): BooleanSelector(),
        }
        return self._form("battery", fields, errors)

    async def async_step_prices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = ["price_sensor", "price_fixed"]
        if price_integrations(self.hass):
            options.insert(0, "price_integration")
        return self.async_show_menu(step_id="prices", menu_options=options)

    def _adjust(self) -> dict[Any, Any]:
        return {
            vol.Required(c.BUY_FACTOR): _number(0, 10),
            vol.Required(c.BUY_OFFSET): _number(-10, 1000, unit=f"{self.hass.config.currency}/kWh"),
        }

    async def async_step_price_sensor(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            self.settings.update(user_input)
            try:
                points_from_sensors(self.hass, user_input[c.PRICE_SENSORS])
            except PriceError:
                errors[c.PRICE_SENSORS] = "no_forecast"
            else:
                self.settings[c.PRICE_SOURCE] = "sensor"
                return await self._done("prices")
        elif c.PRICE_SENSORS not in self.settings and (candidates := forecast_sensors(self.hass)):
            # The dearest forecast is the one that includes taxes and fees.
            self.settings[c.PRICE_SENSORS] = [candidates[0][0]]
        fields = {vol.Required(c.PRICE_SENSORS): EntitySelector(EntitySelectorConfig(domain=["sensor", "event"], multiple=True))}
        return self._form("price_sensor", fields | self._adjust(), errors)

    async def async_step_price_integration(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors, choices = {}, price_integrations(self.hass)
        if user_input is not None:
            self.settings.update(user_input)
            try:
                await points_from_integration(self.hass, user_input[c.PRICE_INTEGRATION])
            except Exception:  # noqa: BLE001 - other integrations raise their own errors
                errors["base"] = "no_answer"
            else:
                self.settings[c.PRICE_SOURCE] = "integration"
                return await self._done("prices")
        self.settings.setdefault(c.PRICE_INTEGRATION, next(iter(choices), None))
        options = [SelectOptionDict(value=k, label=v) for k, v in choices.items()]
        fields = {vol.Required(c.PRICE_INTEGRATION): SelectSelector(SelectSelectorConfig(options=options))}
        return self._form("price_integration", fields | self._adjust(), errors)

    async def async_step_price_fixed(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self.settings.update(user_input)
            self.settings[c.PRICE_SOURCE] = "fixed"
            return await self._done("prices")
        price = _number(-10, 1000, unit=f"{self.hass.config.currency}/kWh")
        fields = {
            vol.Required(c.DAY_PRICE): price,
            vol.Required(c.NIGHT_PRICE): price,
            vol.Required(c.NIGHT_START): TimeSelector(),
            vol.Required(c.NIGHT_END): TimeSelector(),
            vol.Required(c.WEEKEND_NIGHT): BooleanSelector(),
        }
        return self._form("price_fixed", fields)

    async def async_step_export(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="export", menu_options=["export_net", "export_fixed", "export_sensor"])

    async def async_step_export_net(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self.settings[c.EXPORT_MODE] = ExportMode.NET_METERING.value
        return await self._done("export")

    async def async_step_export_fixed(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self.settings.update(user_input)
            self.settings[c.EXPORT_MODE] = ExportMode.FIXED.value
            return await self._done("export")
        return self._form("export_fixed", {vol.Required(c.EXPORT_PRICE): _number(-10, 1000, unit=f"{self.hass.config.currency}/kWh")})

    async def async_step_export_sensor(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            self.settings.update(user_input)
            try:
                points_from_sensors(self.hass, user_input[c.EXPORT_SENSORS])
            except PriceError:
                errors[c.EXPORT_SENSORS] = "no_forecast"
            else:
                self.settings[c.EXPORT_MODE] = ExportMode.SENSOR.value
                return await self._done("export")
        elif c.EXPORT_SENSORS not in self.settings and (candidates := forecast_sensors(self.hass)):
            # The cheapest forecast is the bare market price.
            self.settings[c.EXPORT_SENSORS] = [candidates[-1][0]]
        fields = {
            vol.Required(c.EXPORT_SENSORS): EntitySelector(EntitySelectorConfig(domain=["sensor", "event"], multiple=True)),
            vol.Required(c.EXPORT_FACTOR): _number(0, 10),
            vol.Required(c.EXPORT_OFFSET): _number(-10, 1000, unit=f"{self.hass.config.currency}/kWh"),
        }
        return self._form("export_sensor", fields, errors)

    async def async_step_house(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self.settings.pop(c.LOAD_SENSOR, None)
            self.settings.pop(c.SOLAR, None)
            self.settings.update(user_input)
            return await self._done("house")
        platforms = await solar_platforms(self.hass)
        solar = [
            SelectOptionDict(value=e.entry_id, label=e.title)
            for domain in platforms
            for e in self.hass.config_entries.async_entries(domain, include_ignore=False, include_disabled=False)
        ]
        fields: dict[Any, Any] = {
            vol.Optional(c.LOAD_SENSOR): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="power")),
            vol.Required(c.DAILY_USE): _number(0, 1000, unit="kWh"),
        }
        if solar:
            fields[vol.Optional(c.SOLAR)] = vol.All(cv.ensure_list, SelectSelector(SelectSelectorConfig(options=solar, multiple=True)))
        return self._form("house", fields)


class PlannerConfigFlow(_Steps, ConfigFlow, domain=c.DOMAIN):
    VERSION = 1
    several_steps = True

    def __init__(self) -> None:
        self.settings = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        # Only Growatt for now. The planner itself does not depend on a brand.
        if not self.hass.config_entries.async_loaded_entries(c.GROWATT):
            return self.async_abort(reason="no_growatt")
        return await self.async_step_battery()

    async def _done(self, step: str) -> ConfigFlowResult:
        if step == "battery":
            await self.async_set_unique_id(self.settings[c.SOC])
            self._abort_if_unique_id_configured()
            return await self.async_step_prices()
        if step == "prices":
            return await self.async_step_export()
        if step == "export":
            return await self.async_step_house()
        return self.async_create_entry(title="Battery planner", data={}, options={**DEFAULTS, **self.settings})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PlannerOptionsFlow(config_entry)


class PlannerOptionsFlow(_Steps, OptionsFlow):
    def __init__(self, entry: ConfigEntry) -> None:
        self.settings = dict(entry.options)

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["battery", "prices", "export", "house", "control"])

    async def async_step_control(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            if user_input[c.ALLOW_CONTROL] and growatt_controls(self.hass, self.settings[c.SOC]) is None:
                errors["base"] = "not_supported"
            else:
                self.settings.update(user_input)
                return await self._done("control")
        return self._form("control", {vol.Required(c.ALLOW_CONTROL): BooleanSelector()}, errors)

    async def _done(self, step: str) -> ConfigFlowResult:
        return self.async_create_entry(data=self.settings)
