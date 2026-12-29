"""Carry out the plan with Growatt's remote control (VPP), through the Growatt cloud.

Found on a MOD 10KTL3-HU with an APX battery, 30 December 2026:

* With remote control on and no power command, the battery covers the house: normal use.
* A power command starts when its *duration* is written, so that comes last.
* While remote control is on, Growatt's own schedule waits. It continues within seconds after remote
  control is switched off, and is not changed.

A power command never lasts longer than the planned block. The settings found at the start are saved
to disk and put back when control ends.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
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
PERCENT = {Mode.CHARGE: 100, Mode.DISCHARGE: -100, Mode.HOLD: 0}


class GrowattControl:
    def __init__(self, coordinator: PlannerCoordinator) -> None:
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
        return Mode.SELF, begin, begin + c.SLOT  # Without a plan the battery does its normal work.

    async def _apply(self) -> None:
        if self._saved is None:
            self._saved = {str(n): await self.cloud.read(n) for n in (AUTHORITY, REMOTE, MINUTES, POWER)}
            await self._save()
            if self._saved[str(AUTHORITY)] != 1:
                await self.cloud.write(AUTHORITY, 1)
        await self._watch()
        mode, begin, end = self._wanted()
        if self._sent and self._sent[0] is mode and (mode is Mode.SELF or self._sent[1] >= begin + c.SLOT):
            return
        if mode is Mode.SELF:
            # Off and on again ends a power command that is still running.
            await self.cloud.write(REMOTE, 0)
            await self.cloud.write(REMOTE, 1)
        else:
            if self._sent is None:
                await self.cloud.write(REMOTE, 1)
            await self.cloud.write(POWER, PERCENT[mode])
            # One minute extra, so that the next command arrives in time.
            minutes = -((dt_util.utcnow() - end) // timedelta(minutes=1)) + 1
            await self.cloud.write(MINUTES, max(1, min(1440, minutes)))
        self._sent = mode, end

    async def _watch(self) -> None:
        """Notice another system that keeps changing the same settings."""
        slot = self._wanted()[1]
        if self._sent is None or self._checked == slot:
            return
        self._checked = slot
        mode = self._sent[0]
        same = await self.cloud.read(REMOTE) == 1 and (mode is Mode.SELF or await self.cloud.read(POWER) == PERCENT[mode])
        self._overruled = 0 if same else self._overruled + 1
        if not same:
            self._sent = None

    async def _put_back(self) -> None:
        if self._saved is None:
            return
        await self.cloud.write(REMOTE, 0)  # First, because this hands the battery back at once.
        await self.cloud.write(POWER, self._saved[str(POWER)])
        await self.cloud.write(MINUTES, self._saved[str(MINUTES)])
        for number in (REMOTE, AUTHORITY):
            if self._saved[str(number)] != (0 if number == REMOTE else 1):
                await self.cloud.write(number, self._saved[str(number)])
        self._saved = self._sent = None
        await self._save()
