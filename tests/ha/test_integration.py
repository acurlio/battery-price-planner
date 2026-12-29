from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.battery_price_planner import const as c
from custom_components.battery_price_planner.sources import profile_from_rows

BATTERY = {
    c.SOC: "sensor.soc",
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


async def setup(hass, export=NET, prices=("price_sensor", SENSOR)):
    flow = await hass.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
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
    flow = await home.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
    flow = await go(home, flow, BATTERY)
    flow = await go(home, flow, {"next_step_id": "price_sensor"})
    key = next(k for k in flow["data_schema"].schema if k == c.PRICE_SENSORS)
    assert key.description["suggested_value"] == ["sensor.price"]


async def test_wrong_sensors_give_an_error_and_can_be_corrected(home):
    home.states.async_set("sensor.other", "unavailable", {"device_class": "battery"})
    flow = await home.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
    flow = await go(home, flow, {**BATTERY, c.SOC: "sensor.other"})
    assert flow["errors"] == {c.SOC: "no_soc"}
    flow = await go(home, flow, BATTERY)
    flow = await go(home, flow, {"next_step_id": "price_sensor"})
    flow = await go(home, flow, {**SENSOR, c.PRICE_SENSORS: ["sensor.soc"]})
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


async def test_new_plan_every_quarter_and_recovery(home, freezer):
    entry = await setup(home)
    first = home.states.get("sensor.battery_planner_planned_mode").attributes["forecast"]["begin"]
    home.states.async_set("sensor.soc", "unavailable")
    freezer.tick(timedelta(minutes=8, seconds=3))
    async_fire_time_changed(home)
    await home.async_block_till_done(wait_background_tasks=True)
    assert home.states.get("sensor.battery_planner_planned_mode").state == "unavailable"
    home.states.async_set("sensor.soc", "50")
    freezer.tick(timedelta(minutes=15))
    async_fire_time_changed(home)
    await home.async_block_till_done(wait_background_tasks=True)
    f = home.states.get("sensor.battery_planner_planned_mode").attributes["forecast"]
    assert f["begin"] > first and f["soc"][0] == 50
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


async def test_translations_cover_every_field():
    import json
    from pathlib import Path

    folder = Path(c.__file__).parent / "translations"

    def keys(node, path=""):
        return {path} if not isinstance(node, dict) else set().union(*(keys(v, f"{path}.{k}") for k, v in node.items()))

    english, dutch = (keys(json.loads((folder / f"{x}.json").read_text())) for x in ("en", "nl"))
    assert english == dutch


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
    flow = await home.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
    assert (await go(home, flow, BATTERY))["reason"] == "already_configured"


async def test_never_calls_anything_on_the_inverter(home):
    from unittest.mock import patch

    with patch("homeassistant.core.ServiceRegistry.async_call") as call:
        await setup(home)
    call.assert_not_called()


async def test_house_profile_splits_weekends(home):
    monday = dt_util.as_utc(dt_util.parse_datetime("2026-12-07T08:00:00+01:00"))
    rows = [{"start": (monday + timedelta(days=d)).timestamp(), "mean": 3.0 if d % 7 >= 5 else 1.0} for d in range(21)]
    profile = profile_from_rows(rows)
    assert profile[False, 8] == 1.0 and profile[True, 8] == 3.0 and (False, 9) not in profile


async def test_needs_the_growatt_integration(hass):
    flow = await hass.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
    assert flow["type"] is FlowResultType.ABORT and flow["reason"] == "no_growatt"


async def test_fills_in_the_growatt_battery(home):
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(home)
    load = registry.async_get_or_create("sensor", "growatt_server", "x-load", translation_key="storage_load_percentage").entity_id
    home.states.async_set(load, "5", {"device_class": "battery"})
    soc = registry.async_get_or_create("sensor", "growatt_server", "x-soc").entity_id
    limit = registry.async_get_or_create(
        "number", "growatt_server", "x-limit", translation_key="battery_discharge_soc_limit_on_grid"
    ).entity_id
    home.states.async_set(soc, "40", {"device_class": "battery"})
    home.states.async_set(limit, "15")
    flow = await home.config_entries.flow.async_init(c.DOMAIN, context={"source": "user"})
    filled = {str(k): (k.description or {}).get("suggested_value") for k in flow["data_schema"].schema}
    assert filled[c.SOC] == soc and filled[c.MIN_SOC] == 15
