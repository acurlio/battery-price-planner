"""Make a new plan every quarter of an hour and when prices change."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import sqrt
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event, async_track_utc_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import const as c
from .api import Device, GrowattCloud, GrowattError, InvalidToken
from .control import GrowattControl
from .core.changes import Change, allowed_modes, cut, move_block, put_block
from .core.planner import Battery, Mode, Plan, Slot, blocks, make_plan
from .core.prices import PriceError, PricePoint, TariffBand, fixed_prices, resample
from .core.tariff import ExportMode, ExportTariff
from .sources import house_profile, points_from_integration, points_from_sensors, solar_forecast

_LOGGER = logging.getLogger(__name__)
type PlannerEntry = ConfigEntry[PlannerCoordinator]


@dataclass(frozen=True, slots=True)
class PlanData:
    begin: datetime
    made_at: datetime
    soc: float
    slots: list[Slot]
    plan: Plan
    changes: list[Change]
    changes_cost: float  # What the changes of the user cost, compared with the free plan.

    def start_of(self, index: int) -> datetime:
        return self.begin + index * c.SLOT

    @property
    def blocks(self) -> list[tuple[datetime, datetime, str]]:
        return [(self.start_of(a), self.start_of(b), mode.value) for a, b, mode in blocks(self.plan)]


def slot_start(moment: datetime) -> datetime:
    return moment.replace(minute=moment.minute // 15 * 15, second=0, microsecond=0)


def battery_from(s: dict[str, Any]) -> Battery:
    one_way = sqrt(s[c.EFFICIENCY] / 100)
    return Battery(
        s[c.CAPACITY],
        s[c.CHARGE_KW],
        s[c.DISCHARGE_KW],
        min_soc=s[c.MIN_SOC] / 100,
        charge_efficiency=one_way,
        discharge_efficiency=one_way,
        wear_per_kwh=s[c.WEAR],
        allow_grid_charge=s[c.GRID_CHARGE],
        allow_export=s[c.BATTERY_EXPORT],
    )


class PlannerCoordinator(DataUpdateCoordinator[PlanData]):
    """Reads everything and plans. Only `control` may touch the battery."""

    config_entry: PlannerEntry

    def __init__(self, hass: HomeAssistant, entry: PlannerEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=entry.title, always_update=True)
        self.settings = dict(entry.options)
        self.control: GrowattControl | None = None
        device = Device(entry.data[c.SERIAL], entry.data[c.DEVICE_TYPE])
        self.cloud = GrowattCloud(async_get_clientsession(hass), entry.data[c.TOKEN], entry.data[c.SERVER], device)
        self._soc: tuple[float, datetime] | None = None
        self._profile: dict[tuple[bool, int], float] = {}
        self._profile_at: datetime | None = None
        self._fetched: list[PricePoint] = []
        self._fetched_at: datetime | None = None
        self._changes: list[Change] = []
        self._store: Store[list[dict[str, Any]]] = Store(hass, 1, f"{c.DOMAIN}.{entry.entry_id}.changes")

    async def _async_setup(self) -> None:
        self._changes = [Change.from_dict(x) for x in await self._store.async_load() or []]

    async def _change(self, changes: list[Change]) -> None:
        self._changes = changes
        await self._store.async_save([x.as_dict() for x in changes])
        await self.async_refresh()

    def _span(self, start: datetime, end: datetime) -> tuple[datetime, datetime]:
        """Whole quarters, from now until the planner looks no further."""
        first = slot_start(dt_util.utcnow())
        start, end = (slot_start(dt_util.as_utc(x) + c.SLOT / 2) for x in (start, end))
        start = max(start, first)
        if not start < end <= first + c.HORIZON:
            raise ServiceValidationError(translation_domain=c.DOMAIN, translation_key="wrong_time")
        return start, end

    async def set_block(self, start: datetime, end: datetime, mode: Mode) -> None:
        start, end = self._span(start, end)
        plan = [(a, b, Mode(m)) for a, b, m in self.data.blocks]
        await self._change(put_block(self._changes, plan, start, end, mode))

    async def move_block(self, block: datetime, start: datetime, end: datetime | None) -> None:
        plan = [(a, b, Mode(m)) for a, b, m in self.data.blocks]
        try:
            _, (a, b, _) = move_block(self._changes, plan, dt_util.as_utc(block), None)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=c.DOMAIN, translation_key="no_block") from err
        new = self._span(start, end or dt_util.as_utc(start) + (b - a))
        await self._change(move_block(self._changes, plan, dt_util.as_utc(block), new)[0])

    async def remove_block(self, block: datetime) -> None:
        plan = [(a, b, Mode(m)) for a, b, m in self.data.blocks]
        try:
            changes, _ = move_block(self._changes, plan, dt_util.as_utc(block), None)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=c.DOMAIN, translation_key="no_block") from err
        await self._change(changes)

    async def reset_plan(self) -> None:
        await self._change([])

    @callback
    def start(self) -> None:
        """Follow the clock and the price sensors."""

        async def renew(_: Any) -> None:
            await self.async_request_refresh()

        entry, s = self.config_entry, self.settings
        entry.async_on_unload(async_track_utc_time_change(self.hass, renew, minute=[0, 15, 30, 45], second=2))
        watched = [*s.get(c.PRICE_SENSORS, []), *s.get(c.EXPORT_SENSORS, [])]
        if watched:
            entry.async_on_unload(async_track_state_change_event(self.hass, watched, renew))

    async def _integration_prices(self, key: str, now: datetime) -> list[PricePoint]:
        """Ask only when tomorrow is still missing, and at most twice an hour."""
        wanted = dt_util.start_of_local_day() + timedelta(days=2)
        complete = bool(self._fetched) and self._fetched[-1].end >= dt_util.as_utc(wanted) - timedelta(hours=1)
        if not self._fetched or (not complete and now - self._fetched_at >= timedelta(minutes=30)):
            try:
                self._fetched = await points_from_integration(self.hass, key)
            except (HomeAssistantError, PriceError) as err:
                if not self._fetched:
                    raise PriceError(str(err)) from err
            self._fetched_at = now
        return self._fetched

    async def _state_of_charge(self, now: datetime) -> float:
        """Growatt has new numbers every five minutes. A short outage does not stop the planner."""
        if self._soc is None or now - self._soc[1] >= timedelta(minutes=5):
            try:
                if (soc := await self.cloud.state_of_charge()) is not None:
                    self._soc = soc, now
            except InvalidToken as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except GrowattError as err:
                _LOGGER.debug("No battery level: %s", err)
        if self._soc is None or now - self._soc[1] > timedelta(minutes=40):
            raise UpdateFailed(translation_domain=c.DOMAIN, translation_key="no_soc")
        return self._soc[0]

    async def _buy(self, begin: datetime, now: datetime) -> list[float]:
        s = self.settings
        if s[c.PRICE_SOURCE] == "fixed":
            week = frozenset(range(5)) if s[c.WEEKEND_NIGHT] else frozenset(range(7))
            bands = [TariffBand(s[c.NIGHT_PRICE], time.fromisoformat(s[c.NIGHT_START]), time.fromisoformat(s[c.NIGHT_END]))]
            bands += [TariffBand(s[c.DAY_PRICE], weekdays=week), TariffBand(s[c.NIGHT_PRICE])]
            tz = dt_util.get_default_time_zone()
            return resample(fixed_prices(bands, begin=begin, hours=36, tz=tz, step=c.SLOT), begin=begin, step=c.SLOT)
        if s[c.PRICE_SOURCE] == "integration":
            points = await self._integration_prices(s[c.PRICE_INTEGRATION], now)
        else:
            points = points_from_sensors(self.hass, s[c.PRICE_SENSORS])
        return [p * s[c.BUY_FACTOR] + s[c.BUY_OFFSET] for p in resample(points, begin=begin, step=c.SLOT)]

    async def _load(self, begin: datetime, count: int, now: datetime) -> list[float]:
        s, flat = self.settings, self.settings[c.DAILY_USE] / 24
        if s.get(c.LOAD_SENSOR) and (self._profile_at is None or now - self._profile_at > timedelta(hours=6)):
            self._profile, self._profile_at = await house_profile(self.hass, s[c.LOAD_SENSOR]), now
        local = [dt_util.as_local(begin + i * c.SLOT) for i in range(count)]
        return [self._profile.get((t.weekday() >= 5, t.hour), flat) / 4 for t in local]

    async def _async_update_data(self) -> PlanData:
        s, now = self.settings, dt_util.utcnow()
        begin = slot_start(now)
        soc = await self._state_of_charge(now)
        try:
            buy = (await self._buy(begin, now))[: c.HORIZON // c.SLOT]
            tariff = ExportTariff(ExportMode(s[c.EXPORT_MODE]), s[c.EXPORT_PRICE], s[c.EXPORT_FACTOR], s[c.EXPORT_OFFSET])
            market = None
            if tariff.mode is ExportMode.SENSOR:
                market = resample(points_from_sensors(self.hass, s[c.EXPORT_SENSORS]), begin=begin, step=c.SLOT)
        except PriceError as err:
            raise UpdateFailed(translation_domain=c.DOMAIN, translation_key="no_prices") from err
        sell = tariff.prices(buy, market)
        count = min(len(buy), len(sell))
        if not count:
            raise UpdateFailed(translation_domain=c.DOMAIN, translation_key="no_prices")

        load = await self._load(begin, count, now)
        solar = {p.start: p.price for p in await solar_forecast(self.hass, s.get(c.SOLAR, []))}
        slots = [Slot(buy[i], sell[i], load[i], solar.get(begin + i * c.SLOT, 0.0) / 4) for i in range(count)]
        # A change of mode must earn about as much as a tenth of a kWh is worth, in any currency.
        switch_cost = 0.1 * sum(abs(x.buy) for x in slots) / count
        current = self.data.plan.slots[0].mode if self.data else None
        self._changes = cut(self._changes, datetime.min.replace(tzinfo=dt_util.UTC), begin)
        changes = list(self._changes)

        def work() -> tuple[Plan, float]:
            def plan_with(allowed: list[frozenset[Mode] | None] | None) -> Plan:
                return make_plan(battery_from(s), slots, soc=soc, switch_cost=switch_cost, current=current, allowed=allowed)

            if not changes:
                return plan_with(None), 0.0
            mine = plan_with(allowed_modes(changes, begin, count, c.SLOT))
            return mine, max(0.0, plan_with(None).saving - mine.saving)

        plan, changes_cost = await self.hass.async_add_executor_job(work)
        return PlanData(begin, now, soc, slots, plan, changes, changes_cost)
