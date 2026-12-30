"""Fetch prices and forecasts from Home Assistant."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .core.prices import PriceError, PricePoint, parse_prices

# Built-in integrations that give prices through an action instead of a sensor.
PRICE_INTEGRATIONS = {"nordpool": "Nord Pool", "tibber": "Tibber", "energyzero": "EnergyZero", "amberelectric": "Amber Electric"}


def points_from_sensors(hass: HomeAssistant, entity_ids: Iterable[str]) -> list[PricePoint]:
    """Read one forecast that may be spread over several entities (today and tomorrow)."""
    found: dict[datetime, PricePoint] = {}
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            continue
        try:
            points = parse_prices(state.attributes, tz=dt_util.get_default_time_zone(), today=dt_util.now().date())
        except PriceError:
            continue
        found.update({p.start: p for p in points})
    if not found:
        raise PriceError("None of the price sensors has a forecast right now")
    return [found[start] for start in sorted(found)]


def forecast_sensors(hass: HomeAssistant) -> list[tuple[str, float]]:
    """All sensors that hold a price per energy unit forecast, with their average, dearest first."""
    result = []
    for state in hass.states.async_all(("sensor", "event")):
        unit = str(state.attributes.get("unit_of_measurement") or "")
        if state.domain == "sensor" and "wh" not in unit.lower().partition("/")[2]:
            continue
        try:
            points = parse_prices(state.attributes, tz=dt_util.get_default_time_zone(), today=dt_util.now().date())
        except PriceError:
            continue
        if len(points) >= 12:
            result.append((state.entity_id, sum(p.price for p in points) / len(points)))
    return sorted(result, key=lambda item: -item[1])


def price_integrations(hass: HomeAssistant) -> dict[str, str]:
    """Choices for the setup screen: {key: label}. A key is domain|entry_id|area."""
    choices = {}
    for domain, name in PRICE_INTEGRATIONS.items():
        for entry in hass.config_entries.async_entries(domain):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            for area in entry.data.get("areas", [""]) if domain == "nordpool" else [""]:
                choices[f"{domain}|{entry.entry_id}|{area}"] = f"{name} {area or entry.title}".strip()
    return choices


async def points_from_integration(hass: HomeAssistant, key: str) -> list[PricePoint]:
    """Ask a built-in integration for the prices of today and tomorrow."""
    domain, entry_id, area = key.split("|", 2)
    tz, today = dt_util.get_default_time_zone(), dt_util.now().date()
    tomorrow, day_after = today + timedelta(days=1), today + timedelta(days=2)

    async def ask(service: str, data: dict[str, Any]) -> dict[str, Any]:
        return dict(await hass.services.async_call(domain, service, data, blocking=True, return_response=True) or {})

    unit, rows = None, []
    if domain == "nordpool":
        unit = "/MWh"
        for day in (today, tomorrow):
            answer = await ask("get_prices_for_date", {"config_entry": entry_id, "date": day, "areas": [area]})
            rows += answer.get(area, [])
    elif domain == "tibber":
        answer = await ask("get_prices", {"start": today.isoformat() + " 00:00:00", "end": day_after.isoformat() + " 00:00:00"})
        rows = next(iter(answer.get("prices", {}).values()), [])
    elif domain == "energyzero":
        data = {"config_entry": entry_id, "incl_vat": True}
        rows = (await ask("get_energy_prices", {**data, "start": today.isoformat(), "end": today.isoformat()})).get("prices", [])
        # Tomorrow is not published until the afternoon.
        with suppress(HomeAssistantError):
            rows += (await ask("get_energy_prices", {**data, "start": tomorrow.isoformat(), "end": tomorrow.isoformat()})).get("prices", [])
    elif domain == "amberelectric":
        rows = (await ask("get_forecasts", {"config_entry_id": entry_id, "channel_type": "general"})).get("forecasts", [])
    return parse_prices({"rows": rows}, tz=tz, today=today, unit=unit)


async def solar_platforms(hass: HomeAssistant) -> dict[str, Any]:
    """Solar forecast functions per integration, the same ones the Energy dashboard uses."""
    if "energy" not in hass.config.components:
        return {}
    from homeassistant.components.energy.websocket_api import async_get_energy_platforms

    return await async_get_energy_platforms(hass)


async def solar_forecast(hass: HomeAssistant, entry_ids: Iterable[str]) -> list[PricePoint]:
    """Expected solar energy as power in kW per period, summed over all chosen forecasts."""
    entry_ids = list(entry_ids)
    if not entry_ids:
        return []
    platforms, total = await solar_platforms(hass), defaultdict(float)
    for entry_id in entry_ids:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain not in platforms or entry.state is not ConfigEntryState.LOADED:
            continue
        forecast = await platforms[entry.domain](hass, entry_id)
        rows = {dt_util.parse_datetime(k): float(v) for k, v in (forecast or {}).get("wh_hours", {}).items()}
        periods = sorted(k for k in rows if k)
        for i, start in enumerate(periods):
            hour = timedelta(hours=1)
            length = min(hour, periods[i + 1] - start) if i + 1 < len(periods) else hour
            # Spread over quarters, so forecasts with different periods can be added up.
            parts = max(1, round(length / timedelta(minutes=15)))
            for q in range(parts):
                total[dt_util.as_utc(start) + q * timedelta(minutes=15)] += rows[start] / parts / 1000 * 4
    return [PricePoint(t, t + timedelta(minutes=15), kw) for t, kw in sorted(total.items())]


async def levels_since(hass: HomeAssistant, entity_id: str, begin: datetime, step: timedelta) -> dict[datetime, float]:
    """The recorded number at the start of each step from `begin`, as far as it is known."""
    if "recorder" not in hass.config.components:
        return {}
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.history import state_changes_during_period

    now = dt_util.utcnow()
    states = await get_instance(hass).async_add_executor_job(
        lambda: state_changes_during_period(hass, begin, now, entity_id, no_attributes=True, include_start_time_state=True)
    )
    found, moment = {}, begin
    while moment < now:
        before = [x for x in states.get(entity_id, []) if x.last_updated <= moment]
        with suppress(ValueError, IndexError):  # Unavailable, or nothing recorded yet.
            found[moment] = float(before[-1].state)
        moment += step
    return found


async def house_profile(hass: HomeAssistant, entity_id: str, days: int = 21) -> dict[tuple[bool, int], float]:
    """Average power in kW per hour of the day, for weekdays and weekends, from recorder statistics."""
    if "recorder" not in hass.config.components:
        return {}
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    begin = dt_util.start_of_local_day() - timedelta(days=days)
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, begin, None, {entity_id}, "hour", {"power": "kW"}, {"mean"}
    )
    return profile_from_rows(rows.get(entity_id, []))


def profile_from_rows(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[bool, int], float]:
    samples: dict[tuple[bool, int], list[float]] = defaultdict(list)
    for row in rows:
        if row.get("mean") is None:
            continue
        local = dt_util.as_local(dt_util.utc_from_timestamp(row["start"]))
        samples[local.weekday() >= 5, local.hour].append(max(0.0, row["mean"]))
    profile = {}
    for weekend in (False, True):
        for hour in range(24):
            # Too few weekends yet: use every day for that hour.
            own, both = samples[weekend, hour], samples[False, hour] + samples[True, hour]
            use = own if len(own) >= 3 else both
            if use:
                profile[weekend, hour] = sum(use) / len(use)
    return profile
