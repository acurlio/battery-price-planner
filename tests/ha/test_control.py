"""Control, tested on a fake inverter that keeps its settings like the real integration does."""

from datetime import datetime, timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.battery_price_planner import const as c
from custom_components.battery_price_planner.config_flow import DEFAULTS

SWITCH = "switch.battery_planner_control_battery"


class Inverter:
    def __init__(self, hass):
        self.hass, self.writes, self.broken = hass, [], False
        self.segments = {
            i: {"segment_id": i, "batt_mode": "load_first", "start_time": "00:00", "end_time": "00:00", "enabled": False}
            for i in range(1, 10)
        }
        self.segments[3] |= {"batt_mode": "battery_first", "start_time": "02:00", "end_time": "03:00", "enabled": True}
        entry = hass.config_entries.async_entries("growatt_server")[0]
        device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("growatt_server", "X")})
        add = er.async_get(hass).async_get_or_create
        common = {"config_entry": entry, "device_id": device.id}
        self.soc = add("sensor", "growatt_server", "soc", **common).entity_id
        self.power = add("number", "growatt_server", "p", translation_key="battery_discharge_power_limit", **common).entity_id
        self.grid = add("switch", "growatt_server", "g", translation_key="ac_charge", **common).entity_id
        hass.states.async_set(self.soc, "40", {"device_class": "battery"})
        hass.states.async_set(self.power, "90")
        hass.states.async_set(self.grid, "off")
        hass.services.async_register("growatt_server", "read_time_segments", self.read, supports_response="only")
        hass.services.async_register("growatt_server", "update_time_segment", self.segment)
        self.start = self.state()

    def state(self):
        get = self.hass.states.get
        return {k: dict(v) for k, v in self.segments.items()}, get(self.power).state, get(self.grid).state

    def write(self, what):
        if self.broken:
            raise HomeAssistantError("refused")
        self.writes.append(what)

    async def read(self, call):
        return {"time_segments": [dict(s) for s in self.segments.values()]}

    async def segment(self, call):
        assert call.data["start_time"] < call.data["end_time"] or not call.data["enabled"]
        self.write("segment")
        self.segments[call.data["segment_id"]] = {k: v for k, v in call.data.items() if k != "device_id"}

    def fake_entities(self):
        async def number(call):
            self.write("power")
            self.hass.states.async_set(self.power, str(call.data["value"]))

        async def switch(call):
            self.write("grid")
            self.hass.states.async_set(self.grid, call.service.removeprefix("turn_"))

        self.hass.services.async_register("number", "set_value", number)
        for name in ("turn_on", "turn_off"):
            self.hass.services.async_register("switch", name, switch)

    @property
    def mode(self):
        """What a real inverter would now do."""
        time = dt_util.now().strftime("%H:%M")
        for s in self.segments.values():
            if s["enabled"] and s["start_time"] <= time <= s["end_time"]:
                if s["batt_mode"] == "battery_first":
                    assert self.hass.states.get(self.grid).state == "on"
                return {"battery_first": "charge", "grid_first": "discharge"}[s["batt_mode"]]
        return "hold" if self.hass.states.get(self.power).state == "0" else "self"


@pytest.fixture
async def inverter(home):
    return Inverter(home)


async def add_planner(hass, inverter, **options):
    settings = {
        **DEFAULTS,
        c.SOC: inverter.soc,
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
    entry = MockConfigEntry(domain=c.DOMAIN, title="Battery planner", options=settings)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # After the switch platform, which would otherwise replace the fakes.
    inverter.fake_entities()
    return entry


async def move(hass, freezer, entry, moment):
    freezer.move_to(moment)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_no_switch_without_permission_and_nothing_written(home, inverter):
    await add_planner(home, inverter, **{c.ALLOW_CONTROL: False})
    assert home.states.get(SWITCH) is None and inverter.writes == []


async def test_switch_starts_off(home, inverter):
    await add_planner(home, inverter)
    assert home.states.get(SWITCH).state == "off" and inverter.writes == []
    assert home.states.get("sensor.battery_planner_planned_mode").attributes["observe_only"] is True


async def test_follows_a_whole_day_and_puts_everything_back(home, inverter, freezer):
    entry = await add_planner(home, inverter)
    control = entry.runtime_data.control
    await control.turn_on()
    seen, moment = [], datetime(2026, 12, 28, 23, 15, 3, tzinfo=dt_util.UTC)
    for i in range(94):
        home.states.async_set(inverter.soc, str(round(entry.runtime_data.data.plan.slots[0].soc_end * 100, 2)), {"device_class": "battery"})
        await move(home, freezer, entry, moment + i * c.SLOT)
        planned = home.states.get("sensor.battery_planner_planned_mode").state
        assert inverter.mode == planned, moment + i * c.SLOT
        seen.append(planned)
    assert {"charge", "discharge", "hold"} <= set(seen)
    assert control.active and len(inverter.writes) < 25
    await control.turn_off()
    assert inverter.state() == inverter.start


@pytest.mark.parametrize("how", ["unload", "stop"])
async def test_hands_back_when_it_stops_and_continues_afterwards(home, inverter, how):
    entry = await add_planner(home, inverter)
    await entry.runtime_data.control.turn_on()
    assert inverter.state() != inverter.start
    if how == "unload":
        assert await home.config_entries.async_unload(entry.entry_id)
    else:
        home.bus.async_fire("homeassistant_stop")
    await home.async_block_till_done()
    assert inverter.state() == inverter.start
    if how == "unload":
        await home.config_entries.async_setup(entry.entry_id)
        await home.async_block_till_done()
        assert entry.runtime_data.control.active


async def test_keeps_the_first_settings_after_a_crash(home, inverter, hass_storage):
    entry = await add_planner(home, inverter)
    control = entry.runtime_data.control
    await control.turn_on()
    control._saved = None  # As in a new process: only the disk knows.
    await control.start()
    await home.async_block_till_done()
    await control.turn_off()
    assert inverter.state() == inverter.start


async def test_no_plan_means_normal_use(home, inverter, freezer):
    entry = await add_planner(home, inverter)
    await entry.runtime_data.control.turn_on()
    home.states.async_set(inverter.soc, "unavailable")
    await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
    assert inverter.mode == "self"


async def test_failure_when_turning_on_is_shown(home, inverter):
    entry = await add_planner(home, inverter)
    inverter.broken = True
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.control.turn_on()
    assert not entry.runtime_data.control.active and inverter.state() == inverter.start


async def test_gives_up_after_repeated_failures(home, inverter, freezer):
    entry = await add_planner(home, inverter)
    control = entry.runtime_data.control
    await control.turn_on()
    inverter.broken = True
    for _ in range(12 * 4):
        await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
        inverter.segments[3]["enabled"] = True  # Something to write in every quarter.
    assert not control.active
    assert ir.async_get(home).async_get_issue(c.DOMAIN, f"control_failed_{entry.entry_id}")
    # The original settings come back as soon as the inverter answers again.
    inverter.broken = False
    await move(home, freezer, entry, dt_util.utcnow() + c.SLOT)
    assert inverter.state() == inverter.start


async def test_stops_when_something_else_steers(home, inverter, freezer):
    entry = await add_planner(home, inverter)
    control = entry.runtime_data.control
    await control.turn_on()
    for _ in range(4):
        inverter.segments[1] |= {"batt_mode": "load_first", "enabled": True, "start_time": "00:00", "end_time": "23:59"}
        await move(home, freezer, entry, dt_util.utcnow() + timedelta(minutes=15))
    assert not control.active
    assert ir.async_get(home).async_get_issue(c.DOMAIN, f"overruled_{entry.entry_id}")


async def test_option_refuses_an_inverter_without_settings(home, inverter):
    entry = await add_planner(home, inverter, **{c.ALLOW_CONTROL: False})
    er.async_get(home).async_remove(inverter.power)
    options = home.config_entries.options
    flow = await options.async_init(entry.entry_id)
    flow = await options.async_configure(flow["flow_id"], {"next_step_id": "control"})
    flow = await options.async_configure(flow["flow_id"], {c.ALLOW_CONTROL: True})
    assert flow["errors"] == {"base": "not_supported"}


PLANNED = "sensor.battery_planner_planned_mode"


async def act(hass, name, **data):
    await hass.services.async_call(c.DOMAIN, name, {"entity_id": PLANNED, **data}, blocking=True)
    await hass.async_block_till_done()


async def test_user_overrules_the_running_plan(home, inverter, freezer):
    entry = await add_planner(home, inverter)
    await entry.runtime_data.control.turn_on()
    now = dt_util.utcnow().replace(minute=0, second=0)
    await act(home, "set_block", start=now.isoformat(), end=(now + timedelta(hours=1)).isoformat(), mode="discharge")
    assert inverter.mode == "discharge"
    state = home.states.get(PLANNED)
    assert state.state == "discharge" and len(state.attributes["changes"]) == 1
    # Moved to later: the battery stops at once.
    later = now + timedelta(hours=3)
    await act(home, "move_block", block=now.isoformat(), start=later.isoformat())
    assert inverter.mode != "discharge"
    await move(home, freezer, entry, later + timedelta(minutes=5))
    assert inverter.mode == "discharge"
    # It survives a restart.
    await home.config_entries.async_reload(entry.entry_id)
    await home.async_block_till_done()
    assert home.states.get(PLANNED).state == "discharge"
    await act(home, "remove_block", block=later.isoformat())
    assert home.states.get(PLANNED).state != "discharge"
    await act(home, "reset_plan")
    assert home.states.get(PLANNED).attributes["changed"] is False


async def test_shows_what_a_change_costs(home, inverter):
    await add_planner(home, inverter)
    evening = dt_util.utcnow().replace(minute=0, second=0) + timedelta(hours=17)
    await act(home, "set_block", start=evening.isoformat(), end=(evening + timedelta(hours=2)).isoformat(), mode="charge")
    assert home.states.get(PLANNED).attributes["changes_cost"] > 0.5


async def test_impossible_changes_are_refused(home, inverter):
    await add_planner(home, inverter)
    past = dt_util.utcnow() - timedelta(hours=5)
    with pytest.raises(HomeAssistantError):
        await act(home, "set_block", start=past.isoformat(), end=(past + timedelta(hours=1)).isoformat(), mode="charge")
    with pytest.raises(HomeAssistantError):
        await act(home, "remove_block", block=past.isoformat())
    assert home.states.get(PLANNED).attributes["changed"] is False
