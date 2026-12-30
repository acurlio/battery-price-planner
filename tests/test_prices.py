from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.battery_price_planner.core.prices import (
    PriceError,
    PricePoint,
    TariffBand,
    fixed_prices,
    hourly,
    parse_prices,
    resample,
    unit_factor,
)

AMS, STO, LON, SYD, NYC = map(ZoneInfo, ("Europe/Amsterdam", "Europe/Stockholm", "Europe/London", "Australia/Sydney", "America/New_York"))
DAY = date(2026, 12, 29)


def read(attrs, tz=AMS, day=DAY, unit=None):
    return parse_prices(attrs, tz=tz, today=day, unit=unit)


def test_frank_energie():
    p = read(
        {
            "prices": [
                {"from": "2026-12-28T23:00:00+00:00", "till": "2026-12-29T00:00:00+00:00", "price": 0.203},
                {"from": "2026-12-29T00:00:00+00:00", "till": "2026-12-29T01:00:00+00:00", "price": 0.201},
            ],
            "unit_of_measurement": "€/kWh",
        }
    )
    assert [x.price for x in p] == [0.203, 0.201]
    assert p[0].start.astimezone(AMS).hour == 0


def test_nordpool_skips_unpublished_tomorrow():
    start = datetime(2026, 12, 29, tzinfo=STO)
    raw = [{"start": start + timedelta(hours=i), "end": start + timedelta(hours=i + 1), "value": 50 + i} for i in range(24)]
    p = read(
        {
            "raw_today": raw,
            "raw_tomorrow": [{"start": start + timedelta(days=1), "end": None, "value": None}],
            "today": [1] * 24,
            "unit_of_measurement": "öre/kWh",
        },
        STO,
    )
    assert len(p) == 24 and p[1].price == pytest.approx(0.51)


def test_entsoe_lists_do_not_count_twice_and_ends_are_inferred():
    rows = [{"time": f"2026-12-29 {h:02}:{m:02}:00+01:00", "price": h / 100} for h in range(24) for m in (0, 15, 30, 45)]
    p = read({"prices": rows, "prices_today": rows})
    assert len(p) == 96 and all(x.end - x.start == timedelta(minutes=15) for x in p)


def test_octopus():
    p = read({"rates": [{"start": "2026-12-29T00:00:00Z", "end": "2026-12-29T00:30:00Z", "value_inc_vat": 0.1512}]}, LON, unit="GBP/kWh")
    assert (p[0].end - p[0].start, p[0].price) == (timedelta(minutes=30), 0.1512)


def test_amber_late_seconds_and_negative_price():
    p = read(
        {
            "forecasts": [
                {"start_time": "2026-12-29T01:00:01+00:00", "end_time": "2026-12-29T01:30:00+00:00", "per_kwh": -0.04},
                {"start_time": "2026-12-29T01:30:01+00:00", "end_time": "2026-12-29T02:00:00+00:00", "per_kwh": 0.1},
            ]
        },
        SYD,
    )
    assert p[0].start == datetime(2026, 12, 29, 1, tzinfo=UTC) and p[0].end == p[1].start and p[0].price == -0.04


def test_tibber_uses_total_not_a_part():
    assert read({"today": [{"startsAt": "2026-12-29T00:00:00.000+01:00", "total": 0.3, "energy": 0.1, "tax": 0.2}]})[0].price == 0.3


def test_mapping_and_price_per_mwh():
    assert read({"forecast": {"2026-12-29T00:00:00": 95.0}}, unit="EUR/MWh")[0].price == pytest.approx(0.095)


@pytest.mark.parametrize(("day", "hours"), [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (DAY, 24)])
def test_bare_list_on_clock_change_days(day, hours):
    p = read({"today": list(range(hours))}, day=day)
    assert len(p) == hours and p[-1].end - p[0].start == timedelta(hours=hours)
    assert p[-1].end.astimezone(AMS).hour == 0


def test_no_forecast_is_a_clear_error():
    with pytest.raises(PriceError):
        read({"friendly_name": "Price", "currency": "EUR", "min": 1.0, "options": ["a", "b"]})


@pytest.mark.parametrize(
    ("unit", "factor"),
    [
        (None, 1),
        ("€/kWh", 1),
        ("PLN/kWh", 1),
        ("PHP/kWh", 1),
        ("p/kWh", 0.01),
        ("ct/kWh", 0.01),
        ("EUR/MWh", 0.001),
        ("SEK/kWh", 1),
        ("c/kWh", 0.01),
        ("USD/Wh", 1000),
    ],
)
def test_units(unit, factor):
    assert unit_factor(unit) == pytest.approx(factor)


def test_night_tariff_past_midnight_and_weekend():
    week = frozenset(range(5))
    bands = [TariffBand(0.10, time(23), time(7), week), TariffBand(0.12, weekdays=frozenset({5, 6})), TariffBand(0.30)]
    p = fixed_prices(bands, begin=datetime(2026, 12, 25, 22, tzinfo=NYC), hours=12, tz=NYC, step=timedelta(hours=1))
    # Friday 22:00, the Friday night band until Saturday 07:00, then weekend.
    assert [x.price for x in p] == [0.30] + [0.10] * 8 + [0.12] * 3


def test_resample_averages_fine_prices_and_stops_at_a_gap():
    t = datetime(2026, 12, 29, tzinfo=UTC)
    five = {
        "p": [{"start": t + timedelta(minutes=5 * i), "price": float(i)} for i in range(6)]
        + [{"start": t + timedelta(hours=2), "price": 9.0}]
    }
    assert resample(read(five), begin=t, step=timedelta(minutes=15)) == [1.0, 4.0]


def test_resample_from_the_middle_of_an_hour():
    t = datetime(2026, 12, 29, tzinfo=UTC)
    p = read({"p": [{"start": t, "price": 1}, {"start": t + timedelta(hours=1), "price": 2}]})
    assert resample(p, begin=t + timedelta(minutes=45), step=timedelta(minutes=15)) == [1, 2, 2, 2, 2]


def quarters(begin, prices):
    step = timedelta(minutes=15)
    return [PricePoint(begin + i * step, begin + (i + 1) * step, p) for i, p in enumerate(prices)]


def test_contract_per_hour_averages_the_quarters():
    begin = datetime(2026, 12, 29, 10, tzinfo=UTC)
    p = hourly(quarters(begin, [0.1, 0.2, 0.3, 0.4, 0.5, 0.5, 0.5, 0.9]), AMS)
    assert [x.price for x in p] == pytest.approx([0.25] * 4 + [0.6] * 4)
    assert [x.start for x in p] == [begin + i * timedelta(minutes=15) for i in range(8)]
    whole = [PricePoint(begin, begin + timedelta(hours=1), 0.3), PricePoint(begin + timedelta(hours=1), begin + timedelta(hours=2), 0.1)]
    assert hourly(whole, AMS) == whole


def test_contract_per_hour_when_the_clock_changes():
    # 02:00 to 03:00 happens twice: two hours with their own price.
    begin = datetime(2026, 10, 25, 0, tzinfo=UTC)
    p = hourly(quarters(begin, [0.1] * 4 + [0.3] * 4), AMS)
    assert [x.price for x in p] == pytest.approx([0.1] * 4 + [0.3] * 4)


def test_contract_per_hour_follows_the_local_clock():
    # In India the hour starts at half past in UTC.
    begin = datetime(2026, 12, 29, 10, 30, tzinfo=UTC)
    assert [x.price for x in hourly(quarters(begin, [0.1, 0.1, 0.3, 0.3, 0.7]), ZoneInfo("Asia/Kolkata"))] == pytest.approx(
        [0.2] * 4 + [0.7]
    )
