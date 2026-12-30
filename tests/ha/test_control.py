"""Control, tested on a fake Growatt cloud."""

from datetime import datetime, timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.battery_price_planner import const as c
from custom_components.battery_price_planner import coordinator
from custom_components.battery_price_planner.config_flow import DEFAULTS
from custom_components.battery_price_planner.core.planner import Mode, make_plan

SWITCH = "switch.battery_planner_control_battery"
START = {1: 1, 23: 12, 25: 0, 26: 15, 27: 9}


async def add_planner(hass, **options):
    settings = {
        **DEFAULTS,
        c.CAPACITY: 20,
        c.CHARGE_KW: 10,
        c.DISCHARGE_KW: 10,
        c.PRICE_SOURCE: "sensor",
        c.PRICE_SENSORS: ["sensor.price"],
        c.EXPORT_MODE: "net_metering",
        c.DAILY_USE: 6,
        c.ALLOW_CONTROL: True,
        **options,
    }
    data = {c.TOKEN: "good", c.SERVER: "https://openapi.growatt.com", c.SERIAL: "ABC", c.DEVICE_TYPE: "min"}
    entry = MockConfigEntry(domain=c.DOMAIN, title="Battery planner", options=settings, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def move(hass, freezer, entry, moment):
    freezer.move_to(moment)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


@pytest.fixture(autouse=True)
def _level(growatt):
    growatt.soc = 40


async def test_no_switch_without_permission_and_nothing_written(home, growatt):
    await add_planner(home, **{c.ALLOW_CONTROL: False})
    assert home.states.get(SWITCH) is None and growatt.writes == []


async def test_switch_starts_off(home, growatt):
    await add_planner(home)
    assert home.states.get(SWITCH).state == "off" and growatt.writes == []
    assert home.states.get("sensor.battery_planner_planned_mode").attributes["observe_only"] is True


async def test_follows_a_whole_day_and_puts_everything_back(home, growatt, freezer):
    entry = await add_planner(home)
    control = entry.runtime_data.control
    await control.turn_on()
    seen, moment = [], datetime(2026, 12, 28, 23, 15, 3, tzinfo=dt_util.UTC)
    for i in range(94):
        growatt.soc = entry.runtime_data.data.plan.slots[0].soc_end * 100
        await move(home, freezer, entry, moment + i * c.SLOT)
        planned = home.states.get("sensor.battery_planner_planned_mode").state
        assert growatt.mode == planned, moment + i * c.SLOT
        seen.append(planned)
    assert {"charge", "discharge", "hold"} <= set(seen)
    assert control.active and len(growatt.writes) < 30
    await control.turn_off()
    assert growatt.settings == START


@pytest.mark.parametrize("how", ["unload", "stop"])
async def test_hands_back_when_it_stops_and_continues_afterwards(home, growatt, how):
    entry = await add_planner(home)
    await entry.runtime_data.control.turn_on()
    assert growatt.settings != START
    if how == "unload":
        assert await home.config_entries.async_unload(entry.entry_id)
    else:
        home.bus.async_fire("homeassistant_stop")
    await home.async_block_till_done()
    assert growatt.settings == START
    if how == "unload":
        await home.config_entries.async_setup(entry.entry_id)
        await home.async_block_till_done()
        assert entry.runtime_data.control.active


async def test_keeps_the_first_settings_after_a_crash(home, growatt, hass_storage):
    entry = await add_planner(home)
    control = entry.runtime_data.control
    await control.turn_on()
    control._saved = None  # As in a new process: only the disk knows.
    await control.start()
    await home.async_block_till_done()
    await control.turn_off()
    assert growatt.settings == START


async def test_no_plan_means_normal_use(home, growatt, freezer):
    entry = await add_planner(home)
    await entry.runtime_data.control.turn_on()
    home.states.async_set("sensor.price", "unavailable")
    await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
    assert growatt.mode == "self"


async def test_failure_when_turning_on_is_shown(home, growatt):
    entry = await add_planner(home)
    growatt.problem = 5
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.control.turn_on()
    assert not entry.runtime_data.control.active and growatt.settings == START


async def test_gives_up_after_repeated_failures(home, growatt, freezer):
    entry = await add_planner(home)
    control = entry.runtime_data.control
    await control.turn_on()
    growatt.problem = 6
    for _ in range(5):
        await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
    assert not control.active
    assert ir.async_get(home).async_get_issue(c.DOMAIN, f"control_failed_{entry.entry_id}")
    # The original settings come back as soon as Growatt answers again.
    growatt.problem = None
    await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
    assert growatt.settings == START


async def test_stops_when_something_else_steers(home, growatt, freezer):
    entry = await add_planner(home)
    control = entry.runtime_data.control
    await control.turn_on()
    for _ in range(4):
        growatt.settings[25] = 0
        await move(home, freezer, entry, dt_util.utcnow() + timedelta(minutes=15))
    assert not control.active
    assert ir.async_get(home).async_get_issue(c.DOMAIN, f"overruled_{entry.entry_id}")


async def test_a_command_ends_with_the_block(home, growatt, freezer):
    entry = await add_planner(home)
    now = dt_util.utcnow()
    end = now.replace(minute=0, second=0) + timedelta(hours=1)
    await entry.runtime_data.set_block(now, end, Mode.DISCHARGE)
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == "discharge" and growatt.writes[-1][0] == 26  # The duration starts the command.
    freezer.move_to(end + timedelta(minutes=2))  # Home Assistant does nothing any more.
    assert growatt.mode == "self"


async def test_option_refuses_an_inverter_without_remote_control(home, growatt):
    entry = await add_planner(home, **{c.ALLOW_CONTROL: False})
    options = home.config_entries.options
    flow = await options.async_init(entry.entry_id)
    flow = await options.async_configure(flow["flow_id"], {"next_step_id": "control"})
    growatt.problem = 7
    flow = await options.async_configure(flow["flow_id"], {c.ALLOW_CONTROL: True})
    assert flow["errors"] == {"base": "not_supported"}
    growatt.problem = None
    flow = await options.async_configure(flow["flow_id"], {c.ALLOW_CONTROL: True})
    await home.async_block_till_done()
    assert home.states.get(SWITCH).state == "off"


PLANNED = "sensor.battery_planner_planned_mode"


async def act(hass, name, **data):
    await hass.services.async_call(c.DOMAIN, name, {"entity_id": PLANNED, **data}, blocking=True)
    await hass.async_block_till_done()


async def test_user_overrules_the_running_plan(home, growatt, freezer):
    entry = await add_planner(home)
    await entry.runtime_data.control.turn_on()
    now = dt_util.utcnow().replace(minute=0, second=0)
    await act(home, "set_block", start=now.isoformat(), end=(now + timedelta(hours=1)).isoformat(), mode="discharge")
    assert growatt.mode == "discharge"
    state = home.states.get(PLANNED)
    assert state.state == "discharge" and len(state.attributes["changes"]) == 1
    # Moved to later: the battery stops at once.
    later = now + timedelta(hours=3)
    await act(home, "move_block", block=now.isoformat(), start=later.isoformat())
    assert growatt.mode != "discharge"
    await move(home, freezer, entry, later + timedelta(minutes=5))
    assert growatt.mode == "discharge"
    # It survives a restart.
    await home.config_entries.async_reload(entry.entry_id)
    await home.async_block_till_done()
    assert home.states.get(PLANNED).state == "discharge"
    await act(home, "remove_block", block=later.isoformat())
    assert home.states.get(PLANNED).state != "discharge"
    await act(home, "reset_plan")
    assert home.states.get(PLANNED).attributes["changed"] is False


async def test_shows_what_a_change_costs(home, growatt):
    await add_planner(home)
    evening = dt_util.utcnow().replace(minute=0, second=0) + timedelta(hours=17)
    await act(home, "set_block", start=evening.isoformat(), end=(evening + timedelta(hours=2)).isoformat(), mode="charge")
    assert home.states.get(PLANNED).attributes["changes_cost"] > 0.5


async def test_impossible_changes_are_refused(home, growatt):
    await add_planner(home)
    past = dt_util.utcnow() - timedelta(hours=5)
    with pytest.raises(HomeAssistantError):
        await act(home, "set_block", start=past.isoformat(), end=(past + timedelta(hours=1)).isoformat(), mode="charge")
    with pytest.raises(HomeAssistantError):
        await act(home, "remove_block", block=past.isoformat())
    assert home.states.get(PLANNED).attributes["changed"] is False


async def test_change_is_quick(home, growatt, freezer, monkeypatch):
    """No wait for the cloud, and no work that was done already."""
    await add_planner(home)
    now = dt_util.utcnow().replace(minute=0, second=0)
    evening = now + timedelta(hours=6)
    span = {"start": evening.isoformat(), "end": (evening + timedelta(hours=1)).isoformat()}
    await act(home, "set_block", **span, mode="charge")
    freezer.tick(timedelta(minutes=6))
    growatt.asked.clear()
    made = []
    monkeypatch.setattr(coordinator, "make_plan", lambda *a, **k: made.append(1) or make_plan(*a, **k))
    await act(home, "set_block", **span, mode="discharge")
    assert growatt.asked == []
    assert len(made) == 1
