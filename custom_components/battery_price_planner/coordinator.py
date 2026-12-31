"""Make a new plan every quarter of an hour and when prices change."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import sqrt
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event, async_track_utc_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import const as c
from .api import Device, GrowattCloud, GrowattError, InvalidToken
from .control import GrowattControl
from .core.changes import Change, allowed_modes, cut, move_block, put_block
from .core.past import price_at, real_modes
from .core.planner import Battery, Mode, Plan, Slot, blocks, make_plan
from .core.prices import PriceError, PricePoint, TariffBand, fixed_prices, hourly, resample
from .core.tariff import ExportMode, ExportTariff
from .sources import house_profile, levels_since, points_from_integration, points_from_sensors, solar_forecast

_LOGGER = logging.getLogger(__name__)
type Sell = Callable[[float | None, datetime], float | None]
type PlannerEntry = ConfigEntry[PlannerCoordinator]


@dataclass(frozen=True, slots=True)
class Past:
    """Today until now, per quarter of an hour. None where nothing is known."""

    begin: datetime
    buy: list[float | None]
    sell: list[float | None]
    soc: list[float | None]
    modes: list[Mode | None]


@dataclass(frozen=True, slots=True)
class PlanData:
    begin: datetime
    made_at: datetime
    soc: float
    slots: list[Slot]
    plan: Plan
    changes: list[Change]
    past: Past
    changes_cost: float  # What the changes of the user cost, compared with the free plan.
    best: list[Mode | None]  # The best choice for each quarter of today, from midnight.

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


LEVEL_EVERY = timedelta(minutes=5, seconds=5)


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
        self._quick = False  # The user waits for an answer: use the battery level that is known.
        self._plans: dict[str, tuple[Any, Plan]] = {}  # The last plans without changes, and their input.
        self._store: Store[list[dict[str, Any]]] = Store(hass, 1, f"{c.DOMAIN}.{entry.entry_id}.changes")
        # Level, buying and selling price at the start of each quarter of today.
        self._log: dict[datetime, list[float | None]] = {}
        self._log_store: Store[dict[str, list[float | None]]] = Store(hass, 1, f"{c.DOMAIN}.{entry.entry_id}.today")
        # Kept for after a restart, because Growatt may not answer again yet.
        self._level_store: Store[dict[str, Any]] = Store(hass, 1, f"{c.DOMAIN}.{entry.entry_id}.level")

    async def _async_setup(self) -> None:
        if known := await self._level_store.async_load():
            self._soc = known["level"], datetime.fromisoformat(known["at"])
        self._changes = [Change.from_dict(x) for x in await self._store.async_load() or []]
        self._log = {datetime.fromisoformat(k): v for k, v in (await self._log_store.async_load() or {}).items()}
        midnight = dt_util.as_utc(dt_util.start_of_local_day())
        entity_id = er.async_get(self.hass).async_get_entity_id("sensor", c.DOMAIN, f"{self.config_entry.entry_id}_battery_level")
        if entity_id:
            for moment, level in (await levels_since(self.hass, entity_id, midnight, c.SLOT)).items():
                self._log.setdefault(moment, [level / 100, None, None])

    async def _change(self, changes: list[Change]) -> None:
        self._changes = changes
        await self._store.async_save([x.as_dict() for x in changes])
        self._quick = True
        try:
            await self.async_refresh()
        finally:
            self._quick = False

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

    @property
    def level(self) -> tuple[float, datetime] | None:
        """The battery level and its time, if it is recent enough to discharge on."""
        return self._soc if self._soc and dt_util.utcnow() - self._soc[1] < timedelta(minutes=8) else None

    async def renew_level(self, now: datetime | None = None) -> None:
        """Ask for the level. Growatt refuses to answer more than once every five minutes."""
        now = now or dt_util.utcnow()
        if self._soc and now - self._soc[1] < LEVEL_EVERY:
            return
        try:
            if (soc := await self.cloud.state_of_charge()) is not None:
                self._soc = soc, now
                await self._level_store.async_save({"level": soc, "at": now.isoformat()})
        except InvalidToken as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except GrowattError as err:
            _LOGGER.debug("No battery level: %s", err)

    async def _state_of_charge(self, now: datetime) -> float:
        """A short outage does not stop the planner."""
        if not (self._quick and self._soc and now - self._soc[1] < timedelta(minutes=20)):
            await self.renew_level(now)
        if self._soc is None or now - self._soc[1] > timedelta(minutes=40):
            raise UpdateFailed(translation_domain=c.DOMAIN, translation_key="no_soc")
        return self._soc[0]

    def _settled(self, points: list[PricePoint]) -> list[PricePoint]:
        """The prices as the contract settles them."""
        return hourly(points, dt_util.get_default_time_zone()) if self.settings.get(c.PRICE_PERIOD) == "hour" else points

    async def _buy(self, begin: datetime, now: datetime) -> list[PricePoint]:
        """What a kWh costs, from `begin` or as early as the source knows it."""
        s = self.settings
        if s[c.PRICE_SOURCE] == "fixed":
            week = frozenset(range(5)) if s[c.WEEKEND_NIGHT] else frozenset(range(7))
            bands = [TariffBand(s[c.NIGHT_PRICE], time.fromisoformat(s[c.NIGHT_START]), time.fromisoformat(s[c.NIGHT_END]))]
            bands += [TariffBand(s[c.DAY_PRICE], weekdays=week), TariffBand(s[c.NIGHT_PRICE])]
            tz = dt_util.get_default_time_zone()
            hours = 36 + (slot_start(now) - begin) / timedelta(hours=1)
            return fixed_prices(bands, begin=begin, hours=hours, tz=tz, step=c.SLOT)
        if s[c.PRICE_SOURCE] == "integration":
            points = await self._integration_prices(s[c.PRICE_INTEGRATION], now)
        else:
            points = points_from_sensors(self.hass, s[c.PRICE_SENSORS])
        return [PricePoint(p.start, p.end, p.price * s[c.BUY_FACTOR] + s[c.BUY_OFFSET]) for p in self._settled(points)]

    async def _past(self, midnight: datetime, begin: datetime, soc: float, prices: list[PricePoint], sell: Sell) -> Past:
        """Today until now. The prices can be gone from the source already, so remember them."""
        # The first moment that a quarter is seen counts: that is the level it began with.
        entry = self._log.setdefault(begin, [soc, None, None])
        if entry[1] is None:
            entry[1] = price_at(prices, begin, c.SLOT)
            entry[2] = sell(entry[1], begin)
        self._log = {k: v for k, v in sorted(self._log.items()) if midnight <= k <= begin}
        await self._log_store.async_save({k.isoformat(): v for k, v in self._log.items()})
        times = [midnight + i * c.SLOT for i in range((begin - midnight) // c.SLOT)]
        rows = [self._log.get(t, [None, None, None]) for t in times]
        buys = [row[1] if row[1] is not None else price_at(prices, t, c.SLOT) for row, t in zip(rows, times, strict=True)]
        sells = [row[2] if row[2] is not None else sell(b, t) for row, b, t in zip(rows, buys, times, strict=True)]
        levels = [row[0] for row in rows]
        modes = real_modes(battery_from(self.settings), [*levels, entry[0]], c.SLOT / timedelta(hours=1))
        return Past(midnight, buys, sells, levels, modes)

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
            midnight = dt_util.as_utc(dt_util.start_of_local_day(dt_util.as_local(now)))
            prices = await self._buy(midnight, now)
            buy = resample(prices, begin=begin, step=c.SLOT)[: c.HORIZON // c.SLOT]
            tariff = ExportTariff(ExportMode(s[c.EXPORT_MODE]), s[c.EXPORT_PRICE], s[c.EXPORT_FACTOR], s[c.EXPORT_OFFSET])
            market, market_points = None, []
            if tariff.mode is ExportMode.SENSOR:
                market_points = self._settled(points_from_sensors(self.hass, s[c.EXPORT_SENSORS]))
                market = resample(market_points, begin=begin, step=c.SLOT)
        except PriceError as err:
            raise UpdateFailed(translation_domain=c.DOMAIN, translation_key="no_prices") from err
        sell = tariff.prices(buy, market)
        count = min(len(buy), len(sell))
        if not count:
            raise UpdateFailed(translation_domain=c.DOMAIN, translation_key="no_prices")

        def sell_at(price: float | None, moment: datetime) -> float | None:
            known = price_at(market_points, moment, c.SLOT) if market_points else None
            if price is None or (market_points and known is None):
                return None
            return tariff.prices([price], [known] if market_points else None)[0]

        past = await self._past(midnight, begin, soc, prices, sell_at)
        load = await self._load(begin, count, now)
        solar = {p.start: p.price for p in await solar_forecast(self.hass, s.get(c.SOLAR, []))}
        slots = [Slot(buy[i], sell[i], load[i], solar.get(begin + i * c.SLOT, 0.0) / 4) for i in range(count)]
        # A change of mode must earn about as much as a tenth of a kWh is worth, in any currency.
        switch_cost = 0.1 * sum(abs(x.buy) for x in slots) / count
        current = self.data.plan.slots[0].mode if self.data else None
        self._changes = cut(self._changes, datetime.min.replace(tzinfo=dt_util.UTC), begin)
        changes = list(self._changes)

        # The best that was possible today, knowing the prices from the start.
        # Start at the earliest known level after which no price is missing.
        first = len(past.soc)
        for i in reversed(range(len(past.soc))):
            if past.buy[i] is None or past.sell[i] is None:
                break
            if past.soc[i] is not None:
                first = i
        earlier = await self._load(midnight, len(past.buy), now)
        day = [Slot(past.buy[i], past.sell[i], earlier[i], solar.get(midnight + i * c.SLOT, 0.0) / 4) for i in range(first, len(past.buy))]
        level = past.soc[first] if day else soc
        today = (dt_util.as_utc(dt_util.start_of_local_day(dt_util.as_local(now)) + timedelta(days=1)) - midnight) // c.SLOT

        def work() -> tuple[Plan, float, list[Mode | None]]:
            def plan_with(allowed: list[frozenset[Mode] | None] | None) -> Plan:
                return make_plan(battery_from(s), slots, soc=soc, switch_cost=switch_cost, current=current, allowed=allowed)

            def remembered(name: str, key: Any, make: Callable[[], Plan]) -> Plan:
                if name not in self._plans or self._plans[name][0] != key:
                    self._plans[name] = key, make()
                return self._plans[name][1]

            whole = [*day, *slots]
            ideal = remembered(
                "ideal", (whole, level, switch_cost), lambda: make_plan(battery_from(s), whole, soc=level, switch_cost=switch_cost)
            )
            best = [*[None] * first, *(p.mode for p in ideal.slots)][:today]
            free = remembered("free", (slots, soc, switch_cost, current), lambda: plan_with(None))
            if not changes:
                return free, 0.0, best
            mine = plan_with(allowed_modes(changes, begin, count, c.SLOT))
            return mine, max(0.0, free.saving - mine.saving), best

        plan, changes_cost, best = await self.hass.async_add_executor_job(work)
        return PlanData(begin, now, soc, slots, plan, changes, past, changes_cost, best)
