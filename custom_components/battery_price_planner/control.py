"""Carry out the plan with Growatt's remote control (VPP), through the Growatt cloud.

Found on a MOD 10KTL3-HU with an APX battery, 30 and 31 December 2026:

* With remote control on and no power command, the battery covers the house: normal use.
* A power command starts when its power is written AND when its duration is written, each time with the
  last known value of the other. So every change goes through 0%: first 0%, then the duration, then the
  power. Whatever gets lost on the way, an old power or an old duration never comes back to life.
* A power command ends by itself after its duration. The battery then does its normal work.
* Switching remote control off and on does NOT end a power command: it continues. To end one, a command
  of 0% for one minute takes its place.
* 0% keeps the battery still. Solar surplus goes to the grid.
* While remote control is on, Growatt's own schedule waits. It continues within seconds after remote
  control is switched off, and is not changed.

Only inverters and commands in `TESTED` are used. A power command never lasts longer than the planned
block, and a discharge stops at the lowest level that the user chose. The settings found at the start are saved
to disk and put back when control ends.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import const as c
from .core.planner import Mode

if TYPE_CHECKING:
    from .coordinator import PlannerCoordinator

_LOGGER = logging.getLogger(__name__)
AUTHORITY, REMOTE, MINUTES, POWER = 1, 25, 26, 27  # Numbers of the settings.
MAX_FAILURES = 4
MAX_OVERRULED = 3
LOOK = 310  # Seconds between two looks at the battery level while discharging.

# What was seen to work on a real inverter, with the commands sent by this integration. Each entry holds
# the fields of Growatt's device information that identify the inverter, and its commands. Add a command
# only after its effect *and* its end without Home Assistant were seen, and describe it in docs/control.md.
# Every entry needs normal use, because that ends a command.
TESTED: list[tuple[dict[str, Any], frozenset[Mode]]] = [
    ({"deviceModel": "MOD 10KTL3-HU"}, frozenset(Mode)),  # Firmware DOAA060303, 31 December 2026.
]

PERCENT = {Mode.CHARGE: 100, Mode.DISCHARGE: -100, Mode.HOLD: 0}


def tested_modes(info: dict[str, Any]) -> frozenset[Mode]:
    """The commands that may be used on the inverter with this device information."""
    return next((modes for fields, modes in TESTED if fields.items() <= info.items()), frozenset())


class GrowattControl:
    def __init__(self, coordinator: PlannerCoordinator, modes: frozenset[Mode]) -> None:
        self.modes = modes
        self._timer: CALLBACK_TYPE | None = None
        self._draining = False  # A discharge was sent and not ended yet.
        self._drained_from: datetime | None = None
        self._used: dict[datetime, float] = {}  # Seconds of discharge since the level of that time.
        self._closed = False  # Nothing may be sent any more, also not by a task that still waits.
        self.hass, self.coordinator, self.cloud = coordinator.hass, coordinator, coordinator.cloud
        self.active = False
        self._saved: dict[str, int] | None = None
        self._entry_id = coordinator.config_entry.entry_id
        self._store: Store[dict[str, Any]] = Store(self.hass, 1, f"{c.DOMAIN}.{self._entry_id}")
        self._lock = asyncio.Lock()
        self._failures = self._overruled = 0
        self._sent: tuple[Mode, datetime] | None = None
        self._checked: datetime | None = None

    async def start(self) -> None:
        """Continue after a restart, or clean up if the last run was cut off."""
        data = await self._store.async_load() or {}
        self.active, self._saved = data.get("active", False), data.get("saved")
        if self.active and not self.modes:
            _LOGGER.warning("Control is off: it has not been tested on this inverter")
            self.active = False
            await self._save()
        self.coordinator.async_update_listeners()  # The switch was made before this was known.
        entry = self.coordinator.config_entry
        entry.async_on_unload(self.coordinator.async_add_listener(self._plan_changed))
        entry.async_on_unload(self._close)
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
            if self._closed:
                return
            try:
                if self.active:
                    await self._apply()
                elif self._saved:
                    await self._put_back()
            except HomeAssistantError as err:
                self._sent = None  # Not everything may have arrived.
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
            self._look_again()

    @callback
    def _close(self) -> None:
        self._closed = True
        self._stop_looking()

    def _stop_looking(self) -> None:
        if self._timer:
            self._timer()
            self._timer = None

    def _look_again(self) -> None:
        """Keep an eye on a discharge between two plans. Try again soon if it could not be ended."""
        self._stop_looking()
        if self._closed or not self._draining or not (self.active or self._saved):
            return

        @callback
        def look(_: datetime) -> None:
            self._timer = None
            self._plan_changed()

        self._timer = async_call_later(self.hass, max(30 if self._sent else 60, min(LOOK if self._sent else 0, self._seconds_left())), look)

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
            self._look_again()
        self.coordinator.async_update_listeners()

    async def turn_off(self) -> None:
        async with self._lock:
            self.active = False
            await self._save()
            try:
                await self._put_back()
            finally:
                self._look_again()
                self.coordinator.async_update_listeners()

    async def pause(self) -> None:
        """Hand the inverter back while Home Assistant or this integration stops."""
        self._close()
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

    def _blocks(self) -> list[tuple[datetime, datetime, str]]:
        return self.coordinator.data.blocks if self.coordinator.last_update_success and self.coordinator.data else []

    def _seconds_left(self) -> float:
        """How long the battery can discharge before the lowest level. An unknown level counts as empty.

        Growatt gives a new level every five minutes at most. In between, count with full power.
        """
        if self.coordinator.level is None:
            return 0.0
        s, (level, at) = self.coordinator.settings, self.coordinator.level
        left = (level - s[c.MIN_SOC] / 100) * s[c.CAPACITY] / s[c.DISCHARGE_KW] * 3600
        return left - self._used.get(at, 0.0) - self._running(at)

    def _running(self, at: datetime) -> float:
        return (dt_util.utcnow() - max(at, self._drained_from)).total_seconds() if self._drained_from else 0.0

    def _drained(self) -> None:
        """The discharge has ended. Remember it until there is a new level."""
        if self.coordinator.level and self._drained_from:
            at = self.coordinator.level[1]
            self._used = {at: self._used.get(at, 0.0) + self._running(at)}
        self._draining, self._drained_from = False, None

    def _wanted(self) -> tuple[Mode, datetime, datetime]:
        """What the battery should do now, and until when."""
        begin = dt_util.utcnow()
        begin = begin.replace(minute=begin.minute // 15 * 15, second=0, microsecond=0)
        s = self.coordinator.settings
        for start, end, name in self._blocks():
            if start <= begin < end:
                mode = Mode(name)
                if (mode is Mode.CHARGE and not s[c.GRID_CHARGE]) or (mode is Mode.DISCHARGE and not s[c.BATTERY_EXPORT]):
                    mode = Mode.SELF
                if mode not in self.modes:
                    mode = Mode.SELF
                # Also for a block that the user made. Starting for only a moment has no use.
                if mode is Mode.DISCHARGE and self._seconds_left() <= (0 if self._draining else 120):
                    mode = Mode.SELF
                return mode, begin, end
        return Mode.SELF, begin, begin + c.SLOT  # Without a plan the battery does its normal work.

    async def _apply(self) -> None:
        if self._saved is None:
            self._saved = {str(n): await self.cloud.read(n) for n in (AUTHORITY, REMOTE, MINUTES, POWER)}
            await self._save()
            if self._saved[str(AUTHORITY)] != 1:
                await self.cloud.write(AUTHORITY, 1)
        problem = None
        try:
            await self._watch()
        except HomeAssistantError as err:
            # The command below still goes out, because it may end a discharge. It counts as a failure.
            problem, self._sent = err, None
        await self._send()
        if problem:
            raise problem

    async def _send(self) -> None:
        if any(start <= dt_util.utcnow() < end and name == Mode.DISCHARGE for start, end, name in self._blocks()):
            await self.coordinator.renew_level()
        mode, begin, end = self._wanted()
        if self._sent and self._sent[0] is mode and (mode is Mode.SELF or self._sent[1] >= begin + c.SLOT):
            return
        if self._sent is None:
            await self.cloud.write(REMOTE, 1)
        # One minute extra, so that the next command arrives in time.
        minutes = max(1, min(1440, 1 - (dt_util.utcnow() - end) // timedelta(minutes=1)))
        if mode is Mode.SELF:
            minutes = 1  # A short 0% ends a command that is still running.
        if self._sent is None or self._sent[0] is not mode:
            await self.cloud.write(POWER, 0)
            self._drained()
            if mode in (Mode.CHARGE, Mode.DISCHARGE):
                await self.cloud.write(MINUTES, minutes)
                if mode is Mode.DISCHARGE:  # Also if the answer gets lost.
                    self._draining, self._drained_from = True, dt_util.utcnow()
                await self.cloud.write(POWER, PERCENT[mode])
        await self.cloud.write(MINUTES, minutes)
        self._sent = mode, end

    async def _watch(self) -> None:
        """Notice another system that keeps changing the same settings."""
        slot = self._wanted()[1]
        if self._checked == slot or (self._sent is None and not self._failures):
            return
        remote = await self.cloud.read(REMOTE)
        if self._sent is None:  # After a failure: only see if Growatt answers again.
            self._checked = slot
            return
        mode = self._sent[0]
        same = remote == 1 and (mode is Mode.SELF or await self.cloud.read(POWER) == PERCENT[mode])
        self._checked = slot
        self._overruled = 0 if same else self._overruled + 1
        if not same:
            self._sent = None

    async def _put_back(self) -> None:
        self._stop_looking()
        if self._saved is None:
            return
        await self.cloud.write(REMOTE, 0)  # First, because this hands the battery back at once.
        self._drained()
        await self.cloud.write(POWER, self._saved[str(POWER)])
        await self.cloud.write(MINUTES, self._saved[str(MINUTES)])
        for number in (REMOTE, AUTHORITY):
            if self._saved[str(number)] != (0 if number == REMOTE else 1):
                await self.cloud.write(number, self._saved[str(number)])
        self._saved = self._sent = None
        await self._save()
