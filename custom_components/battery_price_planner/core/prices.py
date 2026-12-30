"""Read electricity prices from any Home Assistant sensor.

Every price integration publishes its forecast in its own attribute layout. Instead
of one parser per supplier, this module recognises the few shapes they all share:
a list of {start, (end), price}, a mapping {start: price}, or a bare list of numbers
for one local day.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from itertools import pairwise
from math import isfinite
from typing import Any

# Order matters: the first key present wins, final prices before partial ones.
START_KEYS = ("start_time", "start", "from", "startsAt", "starts_at", "valid_from", "datetime", "time", "hour")
END_KEYS = ("end_time", "end", "till", "until", "valid_to")
PRICE_KEYS = ("total", "value_inc_vat", "price_per_kwh", "per_kwh", "price", "value")
TODAY_KEYS = ("today", "prices_today_list")
TOMORROW_KEYS = ("tomorrow", "prices_tomorrow_list")


class PriceError(ValueError):
    """The sensor holds no usable price forecast."""


@dataclass(frozen=True, slots=True)
class PricePoint:
    """A price per kWh, in the main currency unit, for [start, end)."""

    start: datetime
    end: datetime
    price: float


def unit_factor(unit: str | None) -> float:
    """Factor that turns a price in `unit` into main currency per kWh."""
    if not unit:
        return 1.0
    money, _, energy = unit.strip().partition("/")
    money, energy = money.strip().lower(), energy.strip().lower()
    factor = {"mwh": 0.001, "wh": 1000.0}.get(energy, 1.0)
    # 'p' is pence, but 'PLN' and 'PHP' are whole currencies: compare full tokens.
    if money in {"c", "ct", "cent", "cents", "¢", "p", "pence", "öre", "øre", "ore", "gr", "snt"} or money.endswith(
        ("cent", "cents", " öre", " øre")
    ):
        factor /= 100
    return factor


def _moment(value: Any, tz: tzinfo) -> datetime | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=tz)
    # Some feeds start a period one second late (10:00:01) or end it one early (10:29:59).
    seconds = value.second + value.microsecond / 1e6
    value -= timedelta(seconds=seconds)
    return value + timedelta(minutes=1) if seconds >= 30 else value


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def _first(row: Mapping[str, Any], keys: Iterable[str]) -> Any:
    return next((row[k] for k in keys if row.get(k) is not None), None)


def _rows(value: Any, tz: tzinfo) -> list[tuple[datetime, datetime | None, float]]:
    """Return (start, end or None, price) for one attribute, or nothing if it is not a price list."""
    found: list[tuple[datetime, datetime | None, float]] = []
    if isinstance(value, Mapping):
        items: Iterable[Any] = [{"start": k, "price": v} for k, v in value.items()]
    elif isinstance(value, (list, tuple)):
        items = value
    else:
        return found
    for row in items:
        if not isinstance(row, Mapping):
            return []
        start, price = _moment(_first(row, START_KEYS), tz), _number(_first(row, PRICE_KEYS))
        if start is not None and price is not None:
            found.append((start, _moment(_first(row, END_KEYS), tz), price))
    return found


def _local_midnight(day: date, tz: tzinfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz)


def _whole_day(values: Any, day: date, tz: tzinfo) -> list[tuple[datetime, datetime | None, float]]:
    """Spread a bare list of numbers over one local day of 23, 24 or 25 hours."""
    if not isinstance(values, (list, tuple)) or len(values) < 23:
        return []
    begin = _local_midnight(day, tz).astimezone(UTC)
    length = _local_midnight(day + timedelta(days=1), tz).astimezone(UTC) - begin
    step = length / len(values)
    if step.total_seconds() % 60:
        return []
    numbers = [_number(v) for v in values]
    return [(begin + i * step, begin + (i + 1) * step, n) for i, n in enumerate(numbers) if n is not None]


def parse_prices(attributes: Mapping[str, Any], *, tz: tzinfo, today: date, unit: str | None = None) -> list[PricePoint]:
    """Turn the attributes of a price sensor into a sorted list without overlaps."""
    rows: list[tuple[datetime, datetime | None, float]] = []
    for value in attributes.values():
        rows += _rows(value, tz)
    if not rows:
        for keys, day in ((TODAY_KEYS, today), (TOMORROW_KEYS, today + timedelta(days=1))):
            rows += _whole_day(_first(attributes, keys), day, tz)
    if not rows:
        raise PriceError("No price forecast found in the attributes of this sensor")

    factor = unit_factor(unit or attributes.get("unit_of_measurement"))
    # The same period can be listed twice (all / today / tomorrow): keep one.
    unique = {start.astimezone(UTC): (end.astimezone(UTC) if end else None, price * factor) for start, end, price in rows}
    starts = sorted(unique)
    steps = Counter(b - a for a, b in pairwise(starts))
    usual = steps.most_common(1)[0][0] if steps else timedelta(hours=1)
    points = []
    for i, start in enumerate(starts):
        end, price = unique[start]
        following = starts[i + 1] if i + 1 < len(starts) else None
        if end is None or end <= start:
            end = min(start + usual, following) if following else start + usual
        if following and end > following:
            end = following
        points.append(PricePoint(start, end, price))
    return points


@dataclass(frozen=True, slots=True)
class TariffBand:
    """A fixed price that repeats, for contracts without a price sensor."""

    price: float
    start: time = time.min
    end: time = time.min  # Midnight as the end means the end of the day.
    weekdays: frozenset[int] = frozenset(range(7))

    def covers(self, moment: datetime) -> bool:
        now, after = moment.timetz().replace(tzinfo=None), self.start
        if self.start < self.end or self.end == time.min:
            return moment.weekday() in self.weekdays and after <= now and (self.end == time.min or now < self.end)
        # A band past midnight belongs to the day it started on.
        if now >= after:
            return moment.weekday() in self.weekdays
        return now < self.end and (moment.weekday() - 1) % 7 in self.weekdays


def fixed_prices(
    bands: Iterable[TariffBand], *, begin: datetime, hours: float, tz: tzinfo, step: timedelta = timedelta(minutes=15)
) -> list[PricePoint]:
    """Expand tariff bands into price points. The first band that covers a moment wins."""
    bands, points, moment = list(bands), [], begin.astimezone(UTC)
    stop = moment + timedelta(hours=hours)
    while moment < stop:
        band = next((b for b in bands if b.covers(moment.astimezone(tz))), None)
        if band is None:
            raise PriceError(f"No tariff covers {moment.astimezone(tz):%A %H:%M}")
        points.append(PricePoint(moment, moment + step, band.price))
        moment += step
    return points


def hourly(points: list[PricePoint], tz: tzinfo) -> list[PricePoint]:
    """Give every period the average price of its clock hour, for contracts that settle per hour."""
    hours: dict[datetime, list[PricePoint]] = {}
    for p in points:
        local = p.start.astimezone(tz)
        # Counted back from the start itself, so the double hour in autumn stays two hours.
        hours.setdefault(p.start - timedelta(minutes=local.minute, seconds=local.second), []).append(p)
    result = []
    for group in hours.values():
        seconds = [(p.end - p.start).total_seconds() for p in group]
        price = sum(p.price * s for p, s in zip(group, seconds, strict=True)) / sum(seconds)
        result += [PricePoint(p.start, p.end, price) for p in group]
    return result


def resample(points: list[PricePoint], *, begin: datetime, step: timedelta) -> list[float]:
    """Average prices onto equal slots from `begin`, stopping at the first gap."""
    slots, i = [], 0
    points = [p for p in points if p.end > begin]
    while True:
        end, seconds, total = begin + step, 0.0, 0.0
        while i < len(points) and points[i].end <= begin:
            i += 1
        for p in points[i:]:
            if p.start >= end:
                break
            overlap = (min(p.end, end) - max(p.start, begin)).total_seconds()
            seconds, total = seconds + overlap, total + overlap * p.price
        if seconds < step.total_seconds():
            return slots
        slots.append(total / seconds)
        begin = end
