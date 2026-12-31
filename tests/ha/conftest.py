import sys
from datetime import datetime, timedelta
from types import ModuleType
from unittest.mock import patch

import pytest
from homeassistant.util import dt as dt_util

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
def _custom(growatt, enable_custom_integrations):
    return


@pytest.fixture(autouse=True)
def _no_frontend(growatt, hass):
    hass.config.components.update({"frontend", "http"})
    with (
        patch("custom_components.battery_price_planner.add_extra_js_url") as js,
        patch.object(hass, "http", create=True) as http,
    ):

        async def register(paths):
            http.paths = paths

        http.async_register_static_paths = register
        yield js


class FakeGrowatt:
    """A Growatt cloud and inverter that behave like the MOD 10KTL3-HU that was measured."""

    def __init__(self):
        self.soc, self.token, self.server = 11, "good", "https://openapi.growatt.com"
        self.devices = [{"deviceSn": "ABC", "deviceType": "min"}, {"deviceSn": "LOG", "deviceType": "other"}]
        self.info = {"batteryCapacity": 20, "batteryNominalPower": 10000, "model": "TEST", "serialNum": "ABC"}
        self.settings = {1: 1, 23: 12, 25: 0, 26: 15, 27: 9}
        self.asked_level = None
        self.empty = False  # Answers without a value when a setting is read.
        self.problem = None  # A code for every answer, or an exception.
        self.writes, self.asked, self.command = [], [], None
        self.started = []  # Every power with its duration, however short.

    async def answer(self, cloud, endpoint, params):
        self.asked.append((cloud.server, endpoint))
        if isinstance(self.problem, Exception):
            raise self.problem
        if self.problem:
            return {"code": self.problem, "message": "refused", "data": None}
        if cloud.server != self.server or cloud._token != self.token:
            return {"code": 2, "message": "INVALID_TOKEN", "data": None}
        data = None
        if endpoint == "queryDeviceList":
            data = {"count": len(self.devices), "data": self.devices}
        elif endpoint == "queryDeviceInfoParam":
            data = self.info
        elif endpoint == "queryLastData":
            now = dt_util.utcnow()
            if self.asked_level and now - self.asked_level < timedelta(minutes=5):
                return {"code": 102, "message": "FREQUENTLY_ACCESS", "data": None}
            self.asked_level = now
            data = {"min": [{"bmsSoc": 0, "bdc1Soc": self.soc, "soc1": 0}]} if self.soc is not None else {"min": []}
        elif endpoint == "readVppParameter":
            value = self.settings[int(params["setType"].removeprefix("set_param_"))]
            data = "" if self.empty else value % 65536
        elif endpoint == "setVppParameter":
            number, value = int(params["setType"].removeprefix("set_param_")), params["value"]
            self.writes.append((number, value))
            self.settings[number] = value
            # Switching remote control off (25) only pauses a command that is running.
            if number in (26, 27) and self.settings[25] == 1 and self.settings[27] in (100, 0, -100):
                self.command = self.settings[27], dt_util.utcnow() + timedelta(minutes=self.settings[26])
                self.started.append((self.settings[27], self.settings[26]))
        return {"code": 0, "message": "success", "data": data}

    @property
    def mode(self):
        """What the battery would do now."""
        if self.settings[25] == 0:
            return "growatt"
        left = self.command[1] - dt_util.utcnow() if self.command else timedelta(0)
        if left > timedelta(0) and not (self.command[0] == 0 and left <= timedelta(minutes=1)):  # 0% for a minute ends a command.
            return {100: "charge", 0: "hold", -100: "discharge"}[self.command[0]]
        return "self"


@pytest.fixture
def growatt():
    fake = FakeGrowatt()

    async def request(cloud, endpoint, params):
        return await fake.answer(cloud, endpoint, params)

    with (
        patch("custom_components.battery_price_planner.api.GrowattCloud._request", request),
        patch("custom_components.battery_price_planner.api.PAUSE", 0),
    ):
        yield fake


@pytest.fixture
async def home(hass, freezer, growatt):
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

    hass.states.async_set("sensor.price", "0.2", {"prices": rows(), "unit_of_measurement": "€/kWh"})
    hass.states.async_set("sensor.market", "0.1", {"prices": rows(0.4), "unit_of_measurement": "€/kWh"})
    hass.states.async_set("sensor.gas", "1.5", {"prices": rows(5), "unit_of_measurement": "€/m³"})
    return hass
