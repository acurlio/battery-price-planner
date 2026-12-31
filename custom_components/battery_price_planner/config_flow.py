"""Setup screens. The options screens reuse the same steps."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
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
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from . import const as c
from .api import Device, GrowattCloud, GrowattError, NoConnection, TooOften, connect
from .control import tested_modes
from .core.prices import PriceError
from .core.tariff import ExportMode
from .sources import forecast_sensors, points_from_integration, points_from_sensors, price_integrations, solar_platforms

DEFAULTS: dict[str, Any] = {
    # Only values that are reasonable for everyone. The user looks up the rest, see `_missing`.
    c.MIN_SOC: 10,
    c.EFFICIENCY: 88,
    c.WEAR: 0.0,
    c.GRID_CHARGE: True,
    c.BATTERY_EXPORT: True,
    c.ALLOW_CONTROL: False,
    c.PRICE_PERIOD: "quarter",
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

    def _missing(self, user_input: dict[str, Any], *names: str) -> dict[str, str]:
        """Errors for values that only the user knows.

        These fields are optional in the form, because Home Assistant fills in the lowest number that
        is allowed when a required number has no value.
        """
        for name in names:
            self.settings.pop(name, None)
        self.settings.update(user_input)
        return {name: "fill_in" for name in names if name not in user_input}

    async def async_step_battery(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            errors = self._missing(user_input, c.CAPACITY, c.CHARGE_KW, c.DISCHARGE_KW)
            if not errors:
                return await self._done("battery")
        fields = {
            vol.Optional(c.CAPACITY): _number(0.5, 1000, unit="kWh"),
            vol.Optional(c.CHARGE_KW): _number(0.1, 500, unit="kW"),
            vol.Optional(c.DISCHARGE_KW): _number(0.1, 500, unit="kW"),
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
        periods = SelectSelectorConfig(options=["quarter", "hour"], translation_key=c.PRICE_PERIOD, mode=SelectSelectorMode.LIST)
        return {
            vol.Required(c.PRICE_PERIOD, default="quarter"): SelectSelector(periods),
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
        errors = {}
        if user_input is not None:
            errors = self._missing(user_input, c.DAY_PRICE, c.NIGHT_PRICE)
            if not errors:
                self.settings[c.PRICE_SOURCE] = "fixed"
                return await self._done("prices")
        price = _number(-10, 1000, unit=f"{self.hass.config.currency}/kWh")
        fields = {
            vol.Optional(c.DAY_PRICE): price,
            vol.Optional(c.NIGHT_PRICE): price,
            vol.Required(c.NIGHT_START): TimeSelector(),
            vol.Required(c.NIGHT_END): TimeSelector(),
            vol.Required(c.WEEKEND_NIGHT): BooleanSelector(),
        }
        return self._form("price_fixed", fields, errors)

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
        self._cloud: GrowattCloud | None = None
        self._token = ""
        self._batteries: list[Device] = []

    async def _pair(self, token: str) -> str | None:
        """Look up the batteries of this token. Returns the error to show."""
        self._token = token.strip()
        try:
            self._cloud, self._batteries = await connect(async_get_clientsession(self.hass), self._token)
        except TooOften:
            return "too_often"
        except NoConnection:
            return "cannot_connect"
        except GrowattError:
            return "invalid_token"
        return None if self._batteries else "no_battery"

    def _token_form(self, step: str, error: str | None) -> ConfigFlowResult:
        field = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
        errors = {"base" if error in ("cannot_connect", "too_often") else c.TOKEN: error} if error else {}
        return self.async_show_form(step_id=step, data_schema=vol.Schema({vol.Required(c.TOKEN): field}), errors=errors)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        error = await self._pair(user_input[c.TOKEN]) if user_input else None
        if user_input is None or error:
            return self._token_form("user", error)
        if len(self._batteries) > 1:
            return await self.async_step_device()
        return await self._chosen(self._batteries[0])

    async def async_step_device(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._chosen(next(d for d in self._batteries if d.serial == user_input[c.SERIAL]))
        choices = SelectSelector(SelectSelectorConfig(options=[d.serial for d in self._batteries]))
        return self.async_show_form(step_id="device", data_schema=vol.Schema({vol.Required(c.SERIAL): choices}), last_step=False)

    async def _chosen(self, device: Device) -> ConfigFlowResult:
        await self.async_set_unique_id(device.serial)
        self._abort_if_unique_id_configured()
        self._cloud.device = device
        # Only suggestions, so go on without them if Growatt does not know them.
        with suppress(GrowattError):
            info = await self._cloud.details()
            if (capacity := float(info.get("batteryCapacity") or 0)) > 0:
                self.settings[c.CAPACITY] = capacity
            if (power := float(info.get("batteryNominalPower") or 0) / 1000) > 0:
                self.settings[c.CHARGE_KW] = self.settings[c.DISCHARGE_KW] = power
        with suppress(GrowattError, TypeError, ValueError):
            if 0 < (lowest := await self._cloud.read(23)) <= 95:
                self.settings[c.MIN_SOC] = lowest
        return await self.async_step_battery()

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        error = await self._pair(user_input[c.TOKEN]) if user_input else None
        if user_input and not error and entry.data[c.SERIAL] not in [d.serial for d in self._batteries]:
            error = "other_battery"
        if user_input is None or error:
            return self._token_form("reauth_confirm", error)
        return self.async_update_reload_and_abort(entry, data_updates={c.TOKEN: self._token, c.SERVER: self._cloud.server})

    async def _done(self, step: str) -> ConfigFlowResult:
        if step == "battery":
            return await self.async_step_prices()
        if step == "prices":
            return await self.async_step_export()
        if step == "export":
            return await self.async_step_house()
        return self.async_create_entry(
            title="Battery planner",
            data={
                c.TOKEN: self._token,
                c.SERVER: self._cloud.server,
                c.SERIAL: self._cloud.device.serial,
                c.DEVICE_TYPE: self._cloud.device.type,
            },
            options={**DEFAULTS, **self.settings},
        )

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
            if user_input[c.ALLOW_CONTROL] and not self.settings.get(c.ALLOW_CONTROL):
                cloud = self.config_entry.runtime_data.cloud
                try:
                    if tested_modes(await cloud.details()):
                        await cloud.read(1)
                    else:
                        errors["base"] = "not_tested"
                except GrowattError:
                    errors["base"] = "not_supported"
            if not errors:
                self.settings.update(user_input)
                return await self._done("control")
        return self._form("control", {vol.Required(c.ALLOW_CONTROL): BooleanSelector()}, errors)

    async def _done(self, step: str) -> ConfigFlowResult:
        return self.async_create_entry(data=self.settings)
