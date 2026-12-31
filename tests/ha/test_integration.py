import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
import voluptuous as vol
from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.battery_price_planner import const as c
from custom_components.battery_price_planner.api import GrowattCloud, NoConnection
from custom_components.battery_price_planner.sources import profile_from_rows

REAL_REQUEST = GrowattCloud._request
BATTERY = {
    c.CAPACITY: 20,
    c.CHARGE_KW: 10,
    c.DISCHARGE_KW: 10,
    c.MIN_SOC: 10,
    c.EFFICIENCY: 88,
    c.WEAR: 0,
    c.GRID_CHARGE: True,
    c.BATTERY_EXPORT: True,
}
SENSOR = {c.PRICE_SENSORS: ["sensor.price"], c.BUY_FACTOR: 1, c.BUY_OFFSET: 0}
NET = ("export_net", None)


async def go(hass, flow, answer):
    return await hass.config_entries.flow.async_configure(flow["flow_id"], answer)


async def pair(hass, token="good"):
    flow = await hass.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
    assert flow["step_id"] == "user"
    return await go(hass, flow, {c.TOKEN: token})


async def setup(hass, export=NET, prices=("price_sensor", SENSOR)):
    flow = await pair(hass)
    assert flow["step_id"] == "battery", flow
    flow = await go(hass, flow, BATTERY)
    assert flow["type"] is FlowResultType.MENU
    flow = await go(hass, flow, {"next_step_id": prices[0]})
    flow = await go(hass, flow, prices[1])
    assert flow["step_id"] == "export", flow
    flow = await go(hass, flow, {"next_step_id": export[0]})
    if export[1]:
        flow = await go(hass, flow, export[1])
    assert flow["step_id"] == "house", flow
    flow = await go(hass, flow, {c.DAILY_USE: 0})
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return flow["result"]


async def test_setup_shows_the_right_plan(home):
    entry = await setup(home)
    assert entry.state is ConfigEntryState.LOADED
    state = home.states.get("sensor.battery_planner_planned_mode")
    local = {(dt_util.as_local(dt_util.parse_datetime(b["start"])).hour, b["mode"]) for b in state.attributes["plan"]}
    assert (17, "discharge") in local and any(m == "charge" and h in (3, 4) for h, m in local)
    f = state.attributes["forecast"]
    assert len(f["buy"]) == len(f["mode"]) == 96 and len(f["soc"]) == 97
    assert state.attributes["observe_only"] is True
    assert float(home.states.get("sensor.battery_planner_expected_saving").state) > 0
    assert home.states.get("sensor.battery_planner_expected_saving").attributes["unit_of_measurement"] == "EUR"


async def test_suggests_the_complete_price_and_never_gas(home):
    flow = await pair(home)
    flow = await go(home, flow, BATTERY)
    flow = await go(home, flow, {"next_step_id": "price_sensor"})
    key = next(k for k in flow["data_schema"].schema if k == c.PRICE_SENSORS)
    assert key.description["suggested_value"] == ["sensor.price"]


async def test_wrong_sensors_give_an_error_and_can_be_corrected(home):
    home.states.async_set("sensor.other", "20", {"unit_of_measurement": "%"})
    flow = await pair(home)
    flow = await go(home, flow, BATTERY)
    flow = await go(home, flow, {"next_step_id": "price_sensor"})
    flow = await go(home, flow, {**SENSOR, c.PRICE_SENSORS: ["sensor.other"]})
    assert flow["errors"] == {c.PRICE_SENSORS: "no_forecast"}


async def test_export_sensor_changes_the_plan(home):
    await setup(home, ("export_sensor", {c.EXPORT_SENSORS: ["sensor.market"], c.EXPORT_FACTOR: 1, c.EXPORT_OFFSET: 0}))
    f = home.states.get("sensor.battery_planner_planned_mode").attributes["forecast"]
    assert f["sell"][0] == pytest.approx(f["buy"][0] * 0.4, abs=1e-4)


async def test_fixed_day_and_night_price(home):
    fixed = {c.DAY_PRICE: 0.30, c.NIGHT_PRICE: 0.15, c.NIGHT_START: "23:00:00", c.NIGHT_END: "07:00:00", c.WEEKEND_NIGHT: True}
    await setup(home, prices=("price_fixed", fixed))
    f = home.states.get("sensor.battery_planner_planned_mode").attributes["forecast"]
    assert f["buy"][27:29] == [0.15, 0.30] and len(f["buy"]) == 144


async def test_new_plan_every_quarter_and_recovery(home, freezer, growatt):
    entry = await setup(home)
    sensor = "sensor.battery_planner_planned_mode"
    first = home.states.get(sensor).attributes["forecast"]["begin"]

    async def wait(**time):
        freezer.tick(timedelta(**time))
        async_fire_time_changed(home)
        await home.async_block_till_done(wait_background_tasks=True)

    growatt.problem = 5
    await wait(minutes=8, seconds=3)
    assert home.states.get(sensor).attributes["forecast"]["begin"] > first  # A short outage is no problem.
    await wait(minutes=45)
    assert home.states.get(sensor).state == "unavailable"
    growatt.problem, growatt.soc = None, 50
    await wait(minutes=15)
    assert home.states.get(sensor).attributes["forecast"]["soc"][0] == 50
    assert home.states.get("sensor.battery_planner_battery_level").state == "50.0"
    assert await home.config_entries.async_unload(entry.entry_id)


async def test_nordpool_action_prices(home):
    nordpool = MockConfigEntry(domain="nordpool", entry_id="np", data={"areas": ["NL"]}, state=ConfigEntryState.LOADED)
    nordpool.add_to_hass(home)
    calls = []

    async def prices(call):
        calls.append(str(call.data["date"]))
        if len(calls) % 2 == 0:
            return {"NL": []}
        begin = dt_util.start_of_local_day()
        return {
            "NL": [
                {"start": (begin + timedelta(hours=i)).isoformat(), "end": (begin + timedelta(hours=i + 1)).isoformat(), "price": 100 + i}
                for i in range(24)
            ]
        }

    home.services.async_register("nordpool", "get_prices_for_date", prices, supports_response="only")
    await setup(home, prices=("price_integration", {c.PRICE_INTEGRATION: "nordpool|np|NL", c.BUY_FACTOR: 1.21, c.BUY_OFFSET: 0.1}))
    f = home.states.get("sensor.battery_planner_planned_mode").attributes["forecast"]
    assert f["buy"][0] == pytest.approx(0.1 * 1.21 + 0.1) and calls[:2] == ["2026-12-29", "2026-12-30"]
    nordpool.mock_state(home, ConfigEntryState.NOT_LOADED)


def test_translations_are_complete():
    folder = Path(c.__file__).parent
    texts = {file.stem: json.loads(file.read_text()) for file in (folder / "translations").glob("*.json")}

    def flat(node, path=""):
        return {path: node} if not isinstance(node, dict) else {k: v for x, y in node.items() for k, v in flat(y, f"{path}.{x}").items()}

    english = flat(texts["en"])
    card = (folder / "www" / "plan-card.js").read_text()
    lines = dict(re.findall(r"^  (\w\w): (\{.*\}),$", card, re.MULTILINE))
    assert set(lines) == set(texts) and len(texts) == 10
    for language, text in texts.items():
        own = flat(text)
        assert own.keys() == english.keys(), language
        assert all(own[k].count("**") == v.count("**") and own[k].strip() for k, v in english.items()), language
        words = json.loads(lines[language])
        assert words.keys() == json.loads(lines["en"]).keys() and all(words.values()) and "{m}" in words["costs"]


async def test_options_change_one_part_and_reload(home):
    entry = await setup(home)
    flow = await home.config_entries.options.async_init(entry.entry_id)
    flow = await home.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "battery"})
    flow = await home.config_entries.options.async_configure(flow["flow_id"], {**BATTERY, c.CAPACITY: 10})
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    await home.async_block_till_done()
    assert entry.options[c.CAPACITY] == 10 and entry.options[c.PRICE_SENSORS] == ["sensor.price"]
    assert entry.runtime_data.settings[c.CAPACITY] == 10


async def test_same_battery_twice(home):
    await setup(home)
    assert (await pair(home))["reason"] == "already_configured"


async def test_never_changes_the_inverter_by_itself(home, growatt):
    await setup(home)
    assert growatt.writes == []


async def test_house_profile_splits_weekends(home):
    monday = dt_util.as_utc(dt_util.parse_datetime("2026-12-07T08:00:00+01:00"))
    rows = [{"start": (monday + timedelta(days=d)).timestamp(), "mean": 3.0 if d % 7 >= 5 else 1.0} for d in range(21)]
    profile = profile_from_rows(rows)
    assert profile[False, 8] == 1.0 and profile[True, 8] == 3.0 and (False, 9) not in profile


async def test_token_fills_in_the_battery_and_is_kept_out_of_the_options(home):
    flow = await pair(home, " good ")
    filled = {str(k): (k.description or {}).get("suggested_value") for k in flow["data_schema"].schema}
    assert (filled[c.CAPACITY], filled[c.CHARGE_KW], filled[c.DISCHARGE_KW], filled[c.MIN_SOC]) == (20, 10, 10, 12)
    home.config_entries.flow.async_abort(flow["flow_id"])
    entry = await setup(home)
    assert entry.data == {c.TOKEN: "good", c.SERVER: "https://openapi.growatt.com", c.SERIAL: "ABC", c.DEVICE_TYPE: "min"}
    assert "good" not in str(entry.options)


async def test_finds_the_server_of_another_region(home, growatt):
    growatt.server = "https://openapi-au.growatt.com"
    assert (await setup(home)).data[c.SERVER] == growatt.server


@pytest.mark.parametrize(
    ("problem", "devices", "error"),
    [
        (2, None, {c.TOKEN: "invalid_token"}),
        (102, None, {"base": "too_often"}),
        (NoConnection("x"), None, {"base": "cannot_connect"}),
        (None, [], {c.TOKEN: "no_battery"}),
    ],
)
async def test_pairing_errors_can_be_corrected(home, growatt, problem, devices, error):
    good = growatt.devices
    growatt.problem, growatt.devices = problem, good if devices is None else devices
    flow = await pair(home)
    assert flow["errors"] == error
    growatt.problem, growatt.devices = None, good
    assert (await go(home, flow, {c.TOKEN: "good"}))["step_id"] == "battery"


async def test_choice_between_two_batteries(home, growatt):
    growatt.devices.append({"deviceSn": "DEF", "deviceType": "min"})
    flow = await pair(home)
    assert flow["step_id"] == "device"
    assert (await go(home, flow, {c.SERIAL: "DEF"}))["step_id"] == "battery"


async def test_new_token(home, growatt, freezer):
    entry = await setup(home)
    growatt.token = "new"
    freezer.tick(timedelta(minutes=15))
    async_fire_time_changed(home)
    await home.async_block_till_done(wait_background_tasks=True)
    flow = home.config_entries.flow.async_progress()[0]
    assert flow["step_id"] == "reauth_confirm"
    assert (await go(home, flow, {c.TOKEN: "good"}))["errors"] == {c.TOKEN: "invalid_token"}
    assert (await go(home, flow, {c.TOKEN: "new"}))["reason"] == "reauth_successful"
    await home.async_block_till_done()
    assert entry.data[c.TOKEN] == "new" and entry.state is ConfigEntryState.LOADED


async def test_token_never_shows_up_in_an_error(hass, aioclient_mock, monkeypatch):
    monkeypatch.setattr(GrowattCloud, "_request", REAL_REQUEST)
    aioclient_mock.post("https://x/v4/new-api/queryDeviceList", exc=ClientError("https://x/?token=SECRET"))
    cloud = GrowattCloud(async_get_clientsession(hass), "SECRET", "https://x")
    with pytest.raises(NoConnection) as err:
        await cloud.batteries()
    assert "SECRET" not in str(err.value) and err.value.__suppress_context__


async def test_whole_day_stays_visible(home, growatt, freezer):
    entry = await setup(home)
    sensor = "sensor.battery_planner_planned_mode"
    past = home.states.get(sensor).attributes["past"]
    assert dt_util.as_local(dt_util.parse_datetime(past["begin"])).strftime("%H:%M") == "00:00"
    count = len(past["buy"])
    assert {len(past[k]) for k in ("buy", "sell", "mode", "soc")} == {count}
    for level in (24, 37, 37, 37, 37):
        growatt.soc = level
        freezer.tick(timedelta(minutes=15))
        async_fire_time_changed(home)
        await home.async_block_till_done(wait_background_tasks=True)
    await home.config_entries.async_reload(entry.entry_id)  # It is remembered.
    await home.async_block_till_done()
    state = home.states.get(sensor)
    past, forecast = state.attributes["past"], state.attributes["forecast"]
    assert past["soc"][-5:] == [11, 24, 37, 37, 37]
    assert past["mode"][-5:-3] == ["charge", "charge"] and None not in past["buy"][-5:]
    end = dt_util.parse_datetime(past["begin"]) + len(past["buy"]) * timedelta(minutes=15)
    assert end == dt_util.parse_datetime(forecast["begin"])


async def test_best_choice_of_today(home, growatt, freezer):
    freezer.move_to("2026-12-28 23:00:03+00:00")  # Midnight in Amsterdam.
    entry = await setup(home)
    sensor = "sensor.battery_planner_planned_mode"
    first = home.states.get(sensor).attributes["best"]
    assert len(first) == 96 and None not in first and {"charge", "discharge"} <= set(first)
    # The battery does nothing all night. That does not change what was best.
    for _ in range(12):
        freezer.tick(timedelta(minutes=15))
        async_fire_time_changed(home)
        await home.async_block_till_done(wait_background_tasks=True)
    assert home.states.get(sensor).attributes["best"] == first
    assert await home.config_entries.async_unload(entry.entry_id)


async def test_best_choice_starts_where_the_level_is_known(home):
    await setup(home)
    attributes = home.states.get("sensor.battery_planner_planned_mode").attributes
    count = len(attributes["past"]["buy"])
    assert attributes["best"][:count] == [None] * count and None not in attributes["best"][count:]


@pytest.mark.parametrize("period", ["quarter", "hour"])
async def test_price_per_quarter_or_hour(home, period):
    """The market has quarters. The contract decides which price counts."""
    begin = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    rows = [
        {
            "from": (begin + timedelta(minutes=15 * i)).isoformat(),
            "till": (begin + timedelta(minutes=15 * i + 15)).isoformat(),
            "price": 0.1 + i % 4 * 0.1,
        }
        for i in range(96)
    ]
    home.states.async_set("sensor.quarters", "0.1", {"prices": rows, "unit_of_measurement": "EUR/kWh"})
    prices = {**SENSOR, c.PRICE_SENSORS: ["sensor.quarters"], c.PRICE_PERIOD: period}
    export = ("export_sensor", {c.EXPORT_SENSORS: ["sensor.quarters"], c.EXPORT_FACTOR: 1, c.EXPORT_OFFSET: 0})
    await setup(home, export, prices=("price_sensor", prices))
    f = home.states.get("sensor.battery_planner_planned_mode").attributes["forecast"]
    expected = [0.25] * 4 if period == "hour" else [0.1, 0.2, 0.3, 0.4]
    assert f["buy"][:4] == pytest.approx(expected) and f["sell"][:4] == pytest.approx(expected)


async def test_nothing_is_made_up_when_growatt_does_not_know_it(home, growatt):
    """A MOD 10KTL3-HU gives 0 as its power."""
    growatt.info = {"batteryCapacity": 0.0, "batteryNominalPower": 0.0}
    flow = await pair(home)
    names = (c.CAPACITY, c.CHARGE_KW, c.DISCHARGE_KW)
    for key in flow["data_schema"].schema:
        if key in names:
            assert not key.description and isinstance(key, vol.Optional)
    left = {k: v for k, v in BATTERY.items() if k not in names}
    flow = await go(home, flow, {**left, c.CHARGE_KW: 7})
    assert flow["step_id"] == "battery" and flow["errors"] == {c.CAPACITY: "fill_in", c.DISCHARGE_KW: "fill_in"}
    shown = {str(k): (k.description or {}).get("suggested_value") for k in flow["data_schema"].schema}
    assert shown[c.CHARGE_KW] == 7
    flow = await go(home, flow, BATTERY)
    flow = await go(home, flow, {"next_step_id": "price_fixed"})
    flow = await go(home, flow, {c.NIGHT_START: "23:00:00", c.NIGHT_END: "07:00:00", c.WEEKEND_NIGHT: False})
    assert flow["errors"] == {c.DAY_PRICE: "fill_in", c.NIGHT_PRICE: "fill_in"}
