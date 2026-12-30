from datetime import UTC, datetime, timedelta

import pytest

from custom_components.battery_price_planner.core.past import price_at, real_modes
from custom_components.battery_price_planner.core.planner import Battery, Mode
from custom_components.battery_price_planner.core.prices import PricePoint

BEGIN = datetime(2026, 12, 30, tzinfo=UTC)
QUARTER = timedelta(minutes=15)


def test_real_modes():
    levels = [0.20, 0.32, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.32, None, 0.20, 0.20, 0.19, 0.19]
    modes = real_modes(Battery(20, 10, 10), levels, 0.25)
    assert modes[:2] == [Mode.CHARGE] * 2 and modes[5] is Mode.HOLD
    assert modes[8] is Mode.DISCHARGE and modes[9] is None and modes[10] is None
    assert modes[12] is Mode.SELF


def test_price_at():
    points = [PricePoint(BEGIN, BEGIN + QUARTER, 0.10), PricePoint(BEGIN + 2 * QUARTER, BEGIN + 6 * QUARTER, 0.30)]
    assert price_at(points, BEGIN, QUARTER) == pytest.approx(0.10)
    assert price_at(points, BEGIN + QUARTER, QUARTER) is None
    assert price_at(points, BEGIN + 5 * QUARTER, QUARTER) == pytest.approx(0.30)
