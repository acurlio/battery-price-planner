"""The switch that lets the plan control the battery."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .control import GrowattControl
from .coordinator import PlannerCoordinator, PlannerEntry


async def async_setup_entry(hass: HomeAssistant, entry: PlannerEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    if entry.runtime_data.control and entry.runtime_data.control.modes:
        async_add_entities([ControlSwitch(entry.runtime_data, entry.runtime_data.control)])


class ControlSwitch(CoordinatorEntity[PlannerCoordinator], SwitchEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "control"
    # Keeps it out of "turn everything on" and voice commands.
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: PlannerCoordinator, control: GrowattControl) -> None:
        super().__init__(coordinator)
        self._control = control
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_control"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    @property
    def available(self) -> bool:
        return True  # Turning it off must also work without a plan.

    @property
    def is_on(self) -> bool:
        return self._control.active

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._control.turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._control.turn_off()
