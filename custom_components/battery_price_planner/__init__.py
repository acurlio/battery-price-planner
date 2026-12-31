"""Battery Price Planner: plan a home battery on any electricity price."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .api import GrowattError
from .const import ALLOW_CONTROL, DOMAIN
from .control import GrowattControl, tested_modes
from .coordinator import PlannerCoordinator, PlannerEntry

PLATFORMS = [Platform.SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card, so it needs no separate installation."""
    version = (await async_get_integration(hass, DOMAIN)).version
    folder = Path(__file__).parent / "www"
    # The version is part of the path, so an update is never hidden by the browser cache.
    url = f"/{DOMAIN}/{version}"
    await hass.http.async_register_static_paths([StaticPathConfig(url, str(folder), True)])
    add_extra_js_url(hass, f"{url}/plan-card.js")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PlannerEntry) -> bool:
    coordinator = PlannerCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    if entry.options.get(ALLOW_CONTROL):
        try:
            modes = tested_modes(await coordinator.cloud.details())
        except GrowattError as err:
            raise ConfigEntryNotReady(str(err)) from err
        coordinator.control = GrowattControl(coordinator, modes)
    coordinator.start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    if coordinator.control:
        await coordinator.control.start()
    return True


async def _reload(hass: HomeAssistant, entry: PlannerEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PlannerEntry) -> bool:
    if control := entry.runtime_data.control:
        await control.pause()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
