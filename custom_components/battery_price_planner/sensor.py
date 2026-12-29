"""Sensors that show the plan."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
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
        # Columns instead of rows: the same numbers in a quarter of the space.
        "forecast": {
            "begin": data.begin.isoformat(),
            "minutes": int(SLOT.total_seconds() // 60),
            "buy": [round(s.buy, 5) for s in data.slots],
            "sell": [round(s.sell, 5) for s in data.slots],
            "mode": [p.mode.value for p in data.plan.slots],
            "soc": [round(p.soc_start * 100, 1) for p in data.plan.slots] + [round(data.plan.slots[-1].soc_end * 100, 1)],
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
        key="expected_saving",
        translation_key="expected_saving",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value=lambda d: round(d.plan.saving, 4),
        extra=lambda d: {"until": d.start_of(len(d.slots)).isoformat()},
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: PlannerEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities(PlannerSensor(entry.runtime_data, description) for description in SENSORS)


class PlannerSensor(CoordinatorEntity[PlannerCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"plan", "forecast"})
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
