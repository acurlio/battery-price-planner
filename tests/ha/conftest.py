import sys
from datetime import datetime, timedelta
from types import ModuleType
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

# The frontend itself is not needed to test this integration.
if "hass_frontend" not in sys.modules:
    try:
        import hass_frontend  # noqa: F401
    except ImportError:
        sys.modules["hass_frontend"] = ModuleType("hass_frontend")

REAL_DAY = [
    0.203,
    0.201,
    0.195,
    0.172,
    0.170,
    0.174,
    0.179,
    0.205,
    0.235,
    0.246,
    0.250,
    0.236,
    0.234,
    0.226,
    0.234,
    0.260,
    0.275,
    0.287,
    0.279,
    0.275,
    0.263,
    0.233,
    0.221,
    0.181,
]


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    return


@pytest.fixture(autouse=True)
def _no_frontend(hass):
    hass.config.components.update({"frontend", "http"})
    with (
        patch("custom_components.battery_price_planner.add_extra_js_url") as js,
        patch.object(hass, "http", create=True) as http,
    ):

        async def register(paths):
            http.paths = paths

        http.async_register_static_paths = register
        yield js


@pytest.fixture
async def home(hass, freezer):
    """A home in Amsterdam at 00:07 with a battery and a price sensor."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    hass.config.currency = "EUR"
    freezer.move_to(datetime(2026, 12, 28, 23, 7, tzinfo=dt_util.UTC))
    start = datetime(2026, 12, 28, 23, tzinfo=dt_util.UTC)

    def rows(factor=1.0):
        return [
            {"from": (start + timedelta(hours=i)).isoformat(), "till": (start + timedelta(hours=i + 1)).isoformat(), "price": p * factor}
            for i, p in enumerate(REAL_DAY)
        ]

    hass.states.async_set("sensor.soc", "11", {"device_class": "battery", "unit_of_measurement": "%"})
    hass.states.async_set("sensor.price", "0.2", {"prices": rows(), "unit_of_measurement": "€/kWh"})
    hass.states.async_set("sensor.market", "0.1", {"prices": rows(0.4), "unit_of_measurement": "€/kWh"})
    hass.states.async_set("sensor.gas", "1.5", {"prices": rows(5), "unit_of_measurement": "€/m³"})
    growatt = MockConfigEntry(domain="growatt_server", state=ConfigEntryState.LOADED)
    growatt.add_to_hass(hass)
    yield hass
    growatt.mock_state(hass, ConfigEntryState.NOT_LOADED)
