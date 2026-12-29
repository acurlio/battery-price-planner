"""Carry out the plan on a Growatt inverter, through Home Assistant's own Growatt integration.

How each mode is made (MIN, MOD and MID models with an API token):

* self       load first, which is what the inverter does without a time segment
* hold       load first with the discharge power at 0; solar surplus is still stored
* charge     a battery first segment, with charging from the grid switched on
* discharge  a grid first segment

A segment never lasts longer than the planned block, so it ends by itself if Home Assistant stops.
The settings found at the start are saved to disk and put back when control ends.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import const as c
from .core.planner import Mode

if TYPE_CHECKING:
    from .coordinator import PlannerCoordinator

_LOGGER = logging.getLogger(__name__)
OWN_SEGMENT = 1
MAX_FAILURES = 4
MAX_OVERRULED = 3
BATT_MODE = {Mode.CHARGE: "battery_first", Mode.DISCHARGE: "grid_first"}
type Segment = dict[str, Any]


def growatt_controls(hass: HomeAssistant, soc_sensor: str) -> dict[str, str] | None:
    """The device and settings that belong to this battery, or None if they cannot be changed."""
    registry = er.async_get(hass)
    soc = registry.async_get(soc_sensor)
    if soc is None or soc.device_id is None:
        return None
    found = {"device": soc.device_id}
    for entity in er.async_entries_for_device(registry, soc.device_id):
        if entity.platform == c.GROWATT and entity.translation_key == "battery_discharge_power_limit":
            found["discharge"] = entity.entity_id
        elif entity.platform == c.GROWATT and entity.translation_key == "ac_charge":
            found["grid_charge"] = entity.entity_id
    return found if len(found) == 3 else None


class GrowattControl:
    def __init__(self, coordinator: PlannerCoordinator, controls: dict[str, str]) -> None:
        self.hass, self.coordinator, self.controls = coordinator.hass, coordinator, controls
        self.active = False
        self._saved: dict[str, Any] | None = None
        self._entry_id = coordinator.config_entry.entry_id
        self._store: Store[dict[str, Any]] = Store(self.hass, 1, f"{c.DOMAIN}.{self._entry_id}")
        self._lock = asyncio.Lock()
        self._failures = self._overruled = 0
        self._sent: tuple[Any, ...] | None = None
        self._checked: datetime | None = None

    async def start(self) -> None:
        """Continue after a restart, or clean up if the last run was cut off."""
        data = await self._store.async_load() or {}
        self.active, self._saved = data.get("active", False), data.get("saved")
        entry = self.coordinator.config_entry
        entry.async_on_unload(self.coordinator.async_add_listener(self._plan_changed))
        entry.async_on_unload(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._stopping))
        self._plan_changed()

    @callback
    def _plan_changed(self) -> None:
        if self.active or self._saved:
            self.coordinator.config_entry.async_create_task(self.hass, self._follow(), "battery control")

    async def _stopping(self, _: Any) -> None:
        await self.pause()

    async def _follow(self) -> None:
        reason = None
        async with self._lock:
            try:
                if self.active:
                    await self._apply()
                elif self._saved:
                    await self._put_back()
            except HomeAssistantError as err:
                self._failures += 1
                _LOGGER.warning("Could not change the inverter (attempt %s): %s", self._failures, err)
                if self.active and self._failures >= MAX_FAILURES:
                    reason = "control_failed"
            else:
                self._failures = 0
                if self._overruled >= MAX_OVERRULED:
                    reason = "overruled"
            if reason:
                await self._end(reason)

    async def turn_on(self) -> None:
        async with self._lock:
            self._failures = self._overruled = 0
            self._sent = None
            self.active = True
            for issue in ("control_failed", "overruled"):
                ir.async_delete_issue(self.hass, c.DOMAIN, f"{issue}_{self._entry_id}")
            try:
                await self._apply()
            except HomeAssistantError:
                await self._end()
                raise
        self.coordinator.async_update_listeners()

    async def turn_off(self) -> None:
        async with self._lock:
            self.active = False
            await self._save()
            try:
                await self._put_back()
            finally:
                self.coordinator.async_update_listeners()

    async def pause(self) -> None:
        """Hand the inverter back while Home Assistant or this integration stops."""
        async with self._lock:
            with suppress(HomeAssistantError):
                await self._put_back()

    async def _end(self, reason: str | None = None) -> None:
        self.active = False
        await self._save()
        with suppress(HomeAssistantError):
            await self._put_back()
        if reason:
            ir.async_create_issue(
                self.hass,
                c.DOMAIN,
                f"{reason}_{self._entry_id}",
                is_fixable=False,
                is_persistent=True,
                severity=ir.IssueSeverity.ERROR,
                translation_key=reason,
            )
        self.coordinator.async_update_listeners()

    async def _save(self) -> None:
        await self._store.async_save({"active": self.active, "saved": self._saved})

    async def _read(self) -> dict[str, Any]:
        answer = await self.hass.services.async_call(
            c.GROWATT, "read_time_segments", {"device_id": self.controls["device"]}, blocking=True, return_response=True
        )
        power, grid = (self.hass.states.get(self.controls[key]) for key in ("discharge", "grid_charge"))
        try:
            return {
                "discharge": round(float(power.state)),
                "grid_charge": {"on": True, "off": False}[grid.state],
                "segments": {str(s["segment_id"]): s for s in answer["time_segments"]},
            }
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise HomeAssistantError("The inverter settings are not available") from err

    async def _set_discharge(self, now: dict[str, Any], value: int) -> None:
        if now["discharge"] != value:
            await self.hass.services.async_call(
                "number", "set_value", {"entity_id": self.controls["discharge"], "value": value}, blocking=True
            )

    async def _set_grid_charge(self, now: dict[str, Any], value: bool) -> None:
        if now["grid_charge"] != value:
            service = "turn_on" if value else "turn_off"
            await self.hass.services.async_call("switch", service, {"entity_id": self.controls["grid_charge"]}, blocking=True)

    async def _set_segment(self, segment: Segment) -> None:
        data = {key: segment[key] for key in ("segment_id", "batt_mode", "start_time", "end_time", "enabled")}
        await self.hass.services.async_call(c.GROWATT, "update_time_segment", {"device_id": self.controls["device"], **data}, blocking=True)

    def _wanted(self) -> tuple[Mode, datetime, datetime]:
        """What the battery should do now, and until when."""
        begin = dt_util.utcnow()
        begin = begin.replace(minute=begin.minute // 15 * 15, second=0, microsecond=0)
        data, s = self.coordinator.data, self.coordinator.settings
        if self.coordinator.last_update_success and data:
            for start, end, name in data.blocks:
                if start <= begin < end:
                    mode = Mode(name)
                    if mode is Mode.CHARGE and not s[c.GRID_CHARGE]:
                        mode = Mode.HOLD
                    elif mode is Mode.DISCHARGE and not s[c.BATTERY_EXPORT]:
                        mode = Mode.SELF
                    return mode, begin, end
        return Mode.SELF, begin, begin + c.SLOT  # Without a plan the inverter does its normal work.

    async def _apply(self) -> None:
        now = await self._read()
        if self._saved is None:
            self._saved = now
            await self._save()
        mode, begin, end = self._wanted()
        own = now["segments"][str(OWN_SEGMENT)]
        self._watch(now, own, begin)

        normal = self._saved["discharge"] or 100
        await self._set_discharge(now, 0 if mode is Mode.HOLD else normal)
        if mode is Mode.CHARGE:
            await self._set_grid_charge(now, True)
        for key, segment in now["segments"].items():
            if key != str(OWN_SEGMENT) and segment["enabled"]:
                await self._set_segment({**segment, "enabled": False})

        if mode in BATT_MODE:
            start = dt_util.as_local(begin)
            midnight = dt_util.start_of_local_day(start) + timedelta(days=1)
            last = (min(dt_util.as_local(end), midnight) - timedelta(minutes=1)).strftime("%H:%M")
            needed = (min(dt_util.as_local(begin + c.SLOT), midnight) - timedelta(minutes=1)).strftime("%H:%M")
            first = start.strftime("%H:%M")
            # Leave a segment that still covers this quarter alone, to keep the number of changes low.
            fits = own["enabled"] and own["batt_mode"] == BATT_MODE[mode] and own["start_time"] <= first and own["end_time"] >= needed
            if not fits:
                own = {"segment_id": OWN_SEGMENT, "batt_mode": BATT_MODE[mode], "start_time": first, "end_time": last, "enabled": True}
                await self._set_segment(own)
        elif own["enabled"]:
            own = {**own, "enabled": False}
            await self._set_segment(own)
        self._sent = (0 if mode is Mode.HOLD else normal, own["enabled"], own["batt_mode"] if own["enabled"] else None)

    def _watch(self, now: dict[str, Any], own: Segment, begin: datetime) -> None:
        """Notice another system that keeps changing the same settings."""
        if self._sent is None or self._checked == begin:
            return
        self._checked = begin
        found = (now["discharge"], own["enabled"], own["batt_mode"] if own["enabled"] else None)
        self._overruled = 0 if found == self._sent else self._overruled + 1

    async def _put_back(self) -> None:
        if self._saved is None:
            return
        now, saved = await self._read(), self._saved
        await self._set_discharge(now, saved["discharge"])
        await self._set_grid_charge(now, saved["grid_charge"])
        keys = ("batt_mode", "start_time", "end_time", "enabled")
        for key, old in saved["segments"].items():
            current = now["segments"][key]
            if all(current[k] == old[k] for k in keys):
                continue
            try:
                await self._set_segment(old)
            except HomeAssistantError:
                # Growatt may refuse an empty segment. Switching it off has the same effect.
                if old["enabled"]:
                    raise
                if current["enabled"]:
                    await self._set_segment({**current, "enabled": False})
        self._saved = self._sent = None
        await self._save()
