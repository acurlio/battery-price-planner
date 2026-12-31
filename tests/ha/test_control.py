"""Control, tested on a fake Growatt cloud."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.battery_price_planner import const as c
from custom_components.battery_price_planner import control, coordinator
from custom_components.battery_price_planner.config_flow import DEFAULTS
from custom_components.battery_price_planner.control import GrowattControl
from custom_components.battery_price_planner.core.planner import Mode, make_plan
from custom_components.battery_price_planner.diagnostics import async_get_config_entry_diagnostics

REAL_TESTED = control.TESTED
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
def _level(growatt, monkeypatch):
    growatt.soc = 40
    monkeypatch.setattr(control, "TESTED", [({"model": "TEST"}, frozenset(Mode))])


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


async def discharge_block(home, growatt, soc):
    """A discharge block of three hours that the user made, with 20% as the lowest level."""
    growatt.soc = soc
    entry = await add_planner(home, **{c.MIN_SOC: 20})
    now = dt_util.utcnow()
    await entry.runtime_data.set_block(now, now.replace(minute=0, second=0) + timedelta(hours=3), Mode.DISCHARGE)
    return entry


async def later(home, freezer, **span):
    freezer.tick(timedelta(**span))
    async_fire_time_changed(home, dt_util.utcnow())
    await home.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize("soc", [20, 15, None])
async def test_own_block_does_not_discharge_at_the_lowest_level(home, growatt, freezer, soc):
    entry = await discharge_block(home, growatt, 40)
    growatt.soc = soc
    freezer.tick(timedelta(minutes=6 if soc else 9))
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == "self" and (27, -100) not in growatt.writes


async def test_discharge_stops_between_two_plans(home, growatt, freezer):
    entry = await discharge_block(home, growatt, 40)
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == "discharge"
    growatt.soc = 30
    await later(home, freezer, minutes=2)
    assert growatt.mode == "discharge"
    growatt.soc = 20
    await later(home, freezer, minutes=5, seconds=15)  # 00:14, before the plan of 00:15.
    assert growatt.mode == "self"


async def test_ending_a_discharge_is_tried_again_soon(home, growatt, freezer):
    entry = await discharge_block(home, growatt, 40)
    await entry.runtime_data.control.turn_on()
    growatt.soc, growatt.problem = 20, 6
    await later(home, freezer, minutes=5, seconds=1)
    await later(home, freezer, minutes=1, seconds=1)
    assert growatt.mode == "discharge"
    growatt.problem = None
    await later(home, freezer, minutes=1, seconds=1)
    assert growatt.mode == "self"


async def test_empty_answer_when_turning_on(home, growatt):
    entry = await add_planner(home)
    growatt.empty = True
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.control.turn_on()
    assert not entry.runtime_data.control.active and growatt.writes == []


async def test_empty_answers_stop_control_and_tell_the_user(home, growatt, freezer):
    entry = await add_planner(home)
    await entry.runtime_data.control.turn_on()
    growatt.empty = True
    for _ in range(5):
        await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
    assert not entry.runtime_data.control.active and growatt.settings == START
    assert ir.async_get(home).async_get_issue(c.DOMAIN, f"control_failed_{entry.entry_id}")


def test_every_offered_inverter_is_described():
    """An inverter is only added together with a described test in docs/control.md."""
    table = (Path(__file__).parents[2] / "docs" / "control.md").read_text().split("## How it works")[0]
    for fields, modes in REAL_TESTED:
        assert f"| {fields['deviceModel']} " in table and Mode.SELF in modes


@pytest.mark.parametrize(("model", "allowed"), [("MOD 10KTL3-HU", 4), ("MOD 9KTL3-HU", 0), ("MOD 10KTL3-XH", 0), (None, 0)])
def test_only_the_tested_model_is_offered(monkeypatch, model, allowed):
    monkeypatch.setattr(control, "TESTED", REAL_TESTED)
    assert len(control.tested_modes({"deviceModel": model} if model else {})) == allowed


async def test_untested_inverter_is_refused(home, growatt, monkeypatch):
    monkeypatch.setattr(control, "TESTED", [({"model": "OTHER"}, frozenset(Mode))])
    entry = await add_planner(home, **{c.ALLOW_CONTROL: False})
    options = home.config_entries.options
    flow = await options.async_init(entry.entry_id)
    flow = await options.async_configure(flow["flow_id"], {"next_step_id": "control"})
    flow = await options.async_configure(flow["flow_id"], {c.ALLOW_CONTROL: True})
    assert flow["errors"] == {"base": "not_tested"} and growatt.writes == []


async def test_untested_inverter_that_was_controlled_is_handed_back(home, growatt, monkeypatch):
    entry = await add_planner(home)
    await entry.runtime_data.control.turn_on()
    monkeypatch.setattr(GrowattControl, "pause", GrowattControl._save)  # As after a crash.
    assert await home.config_entries.async_unload(entry.entry_id)
    monkeypatch.setattr(control, "TESTED", [])
    assert growatt.settings != START
    await home.config_entries.async_setup(entry.entry_id)
    await home.async_block_till_done()
    assert growatt.settings == START and not entry.runtime_data.control.active
    assert home.states.get(SWITCH) is None or home.states.get(SWITCH).state == "unavailable"


async def test_nothing_is_sent_after_closing(home, growatt):
    entry = await add_planner(home)
    running = entry.runtime_data.control
    await running.turn_on()
    await running.pause()
    await running._follow()  # A task that was still waiting.
    assert growatt.settings == START


async def test_only_tested_commands_are_sent(home, growatt, monkeypatch):
    monkeypatch.setattr(control, "TESTED", [({"model": "TEST"}, frozenset({Mode.SELF, Mode.DISCHARGE}))])
    entry = await add_planner(home)
    now = dt_util.utcnow()
    end = now + timedelta(hours=1)
    await entry.runtime_data.control.turn_on()
    for mode in (Mode.CHARGE, Mode.HOLD):
        await entry.runtime_data.set_block(now, end, mode)
        await home.async_block_till_done()
        assert growatt.mode == "self"
    await entry.runtime_data.set_block(now, end, Mode.DISCHARGE)
    await home.async_block_till_done()
    assert growatt.mode == "discharge"


async def test_diagnostics_hold_no_secrets(home, growatt):
    entry = await add_planner(home)
    report = await async_get_config_entry_diagnostics(home, entry)
    assert report["inverter"] == {"batteryCapacity": 20, "batteryNominalPower": 10000, "model": "TEST"}
    assert "ABC" not in str(report) and "good" not in str(report)


async def test_never_starts_with_an_old_duration(home, growatt, monkeypatch):
    """A command can start when its power is written. The write after that can get lost."""
    growatt.settings[26] = 1440
    entry = await discharge_block(home, growatt, 40)
    write = entry.runtime_data.cloud.write

    async def lost_after_power(number, value):
        if number == 26 and growatt.settings[27] == -100:
            raise HomeAssistantError("lost")
        await write(number, value)

    ended = []
    monkeypatch.setattr(entry.runtime_data.control, "_end", lambda *_: ended.append(1) or home.async_add_executor_job(int))
    monkeypatch.setattr(entry.runtime_data.cloud, "write", lost_after_power)
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.control.turn_on()
    assert growatt.mode == "discharge" and growatt.command[1] <= dt_util.utcnow() + timedelta(hours=3, minutes=1)


async def test_counts_along_until_growatt_gives_a_new_level(home, growatt, freezer):
    """From 23 to 20% of 20 kWh is 3.6 minutes at 10 kW. A new level comes after 5."""
    entry = await discharge_block(home, growatt, 23)
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == "discharge"
    await later(home, freezer, seconds=218)
    assert growatt.mode == "self"


async def test_does_not_start_for_a_moment(home, growatt):
    entry = await discharge_block(home, growatt, 21)
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == "self"


async def test_level_is_remembered_after_a_restart(home, growatt, freezer):
    """Growatt does not answer twice within five minutes."""
    entry = await add_planner(home)
    asked = len([1 for _, endpoint in growatt.asked if endpoint == "queryLastData"])
    freezer.tick(timedelta(minutes=1))
    await home.config_entries.async_reload(entry.entry_id)
    await home.async_block_till_done()
    assert home.states.get(PLANNED).state != "unavailable"
    assert len([1 for _, endpoint in growatt.asked if endpoint == "queryLastData"]) == asked


@pytest.mark.parametrize("mode", [Mode.CHARGE, Mode.DISCHARGE, Mode.HOLD])
async def test_normal_use_ends_a_running_command(home, growatt, mode):
    """Seen on a real inverter: switching remote control off and on lets the command continue."""
    entry = await add_planner(home)
    now = dt_util.utcnow()
    await entry.runtime_data.set_block(now, now + timedelta(hours=1), mode)
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == mode
    await entry.runtime_data.set_block(now, now + timedelta(hours=1), Mode.SELF)
    await home.async_block_till_done()
    assert growatt.mode == "self" and growatt.command[1] <= dt_util.utcnow() + timedelta(minutes=1)


async def test_picks_up_after_a_cut_without_the_old_command(home, growatt, freezer, monkeypatch):
    """Seen on a real inverter: writing a duration starts the last power again."""
    entry = await discharge_block(home, growatt, 40)
    await entry.runtime_data.control.turn_on()
    with monkeypatch.context() as cut:
        cut.setattr(GrowattControl, "pause", GrowattControl._save)
        assert await home.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(hours=4))
    assert growatt.mode == "self" and growatt.settings[27] == -100
    growatt.started.clear()
    growatt.soc = 20
    await home.config_entries.async_setup(entry.entry_id)
    await home.async_block_till_done()
    assert growatt.started and all(power != -100 for power, _ in growatt.started)
    assert home.states.get(SWITCH).state == "on"


@pytest.mark.parametrize("mode", [Mode.CHARGE, Mode.DISCHARGE])
async def test_a_new_command_never_has_an_old_power_or_duration(home, growatt, mode):
    entry = await add_planner(home)
    growatt.settings.update({26: 1440, 27: 100 if mode is Mode.DISCHARGE else -100})
    now = dt_util.utcnow().replace(minute=0, second=0)
    await entry.runtime_data.set_block(now, now + timedelta(hours=1), mode)
    await entry.runtime_data.control.turn_on()
    assert growatt.mode == mode
    assert all(power == 0 or (power == {"charge": 100, "discharge": -100}[mode] and minutes <= 61) for power, minutes in growatt.started)
