"""Sensors that show the plan."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback, async_get_current_platform
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, SLOT
from .coordinator import PlanData, PlannerCoordinator, PlannerEntry
from .core.planner import Mode


@dataclass(frozen=True, kw_only=True)
class PlannerSensorDescription(SensorEntityDescription):
    value: Callable[[PlanData], str | float | datetime | None]
    extra: Callable[[PlanData], dict[str, Any]] = lambda _: {}


def _next_block(data: PlanData) -> tuple[datetime, datetime, str] | None:
    return data.blocks[1] if len(data.blocks) > 1 else None


def _plan_attributes(data: PlanData) -> dict[str, Any]:
    return {
        "plan": [{"start": a.isoformat(), "end": b.isoformat(), "mode": mode} for a, b, mode in data.blocks],
        "changes": [x.as_dict() for x in data.changes if not x.avoid],
        "changed": bool(data.changes),
        "changes_cost": round(data.changes_cost, 4),
        # Columns instead of rows: the same numbers in a quarter of the space.
        "forecast": {
            "begin": data.begin.isoformat(),
            "minutes": int(SLOT.total_seconds() // 60),
            "buy": [round(s.buy, 5) for s in data.slots],
            "sell": [round(s.sell, 5) for s in data.slots],
            "mode": [p.mode.value for p in data.plan.slots],
            "soc": [round(p.soc_start * 100, 1) for p in data.plan.slots] + [round(data.plan.slots[-1].soc_end * 100, 1)],
        },
        "best": data.best,
        # Today until now: what the battery really did.
        "past": {
            "begin": data.past.begin.isoformat(),
            "buy": [None if v is None else round(v, 5) for v in data.past.buy],
            "sell": [None if v is None else round(v, 5) for v in data.past.sell],
            "mode": data.past.modes,
            "soc": [None if v is None else round(v * 100, 1) for v in data.past.soc],
        },
    }


SENSORS = (
    PlannerSensorDescription(
        key="planned_mode",
        translation_key="planned_mode",
        device_class=SensorDeviceClass.ENUM,
        options=[m.value for m in Mode],
        value=lambda d: d.plan.slots[0].mode.value,
        extra=_plan_attributes,
    ),
    PlannerSensorDescription(
        key="next_change",
        translation_key="next_change",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda d: b[0] if (b := _next_block(d)) else None,
        extra=lambda d: {"mode": b[2] if (b := _next_block(d)) else None},
    ),
    PlannerSensorDescription(
        key="battery_level",
        translation_key="battery_level",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value=lambda d: round(d.soc * 100, 1),
    ),
    PlannerSensorDescription(
        key="expected_saving",
        translation_key="expected_saving",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value=lambda d: round(d.plan.saving, 4),
        extra=lambda d: {"until": d.start_of(len(d.slots)).isoformat()},
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: PlannerEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    platform = async_get_current_platform()
    mode = vol.In([m.value for m in Mode])
    for name, schema in {
        "set_block": {vol.Required("start"): cv.datetime, vol.Required("end"): cv.datetime, vol.Required("mode"): mode},
        "move_block": {vol.Required("block"): cv.datetime, vol.Required("start"): cv.datetime, vol.Optional("end"): cv.datetime},
        "remove_block": {vol.Required("block"): cv.datetime},
        "reset_plan": {},
    }.items():
        platform.async_register_entity_service(name, schema, f"async_{name}")
    async_add_entities(PlannerSensor(entry.runtime_data, description) for description in SENSORS)


class PlannerSensor(CoordinatorEntity[PlannerCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"plan", "forecast", "changes", "past", "best"})
    entity_description: PlannerSensorDescription

    def __init__(self, coordinator: PlannerCoordinator, description: PlannerSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, entry_type=DeviceEntryType.SERVICE)
        if description.device_class is SensorDeviceClass.MONETARY:
            self._attr_native_unit_of_measurement = coordinator.hass.config.currency

    @property
    def native_value(self) -> str | float | datetime | None:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        extra = self.entity_description.extra(self.coordinator.data)
        if self.entity_description.key == "planned_mode":
            control = self.coordinator.control
            extra["observe_only"] = not (control and control.active)
        return extra

    async def async_set_block(self, start: datetime, end: datetime, mode: str) -> None:
        await self.coordinator.set_block(start, end, Mode(mode))

    async def async_move_block(self, block: datetime, start: datetime, end: datetime | None = None) -> None:
        await self.coordinator.move_block(block, start, end)

    async def async_remove_block(self, block: datetime) -> None:
        await self.coordinator.remove_block(block)

    async def async_reset_plan(self) -> None:
        await self.coordinator.reset_plan()
