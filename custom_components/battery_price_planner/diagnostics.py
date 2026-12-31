"""Details for a report: the model of the inverter and battery. Without token, serial number or address."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant

from . import const as c
from .api import GrowattError
from .control import tested_modes
from .coordinator import PlannerEntry

# Only fields that are known to be harmless by their name.
USEFUL = re.compile(r"model|version|devicetype|dtc|nominalpower|capacity", re.IGNORECASE)


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: PlannerEntry) -> dict[str, Any]:
    if (coordinator := getattr(entry, "runtime_data", None)) is None:
        return {"error": "not loaded"}
    try:
        info = await coordinator.cloud.details()
    except GrowattError as err:
        return {"error": type(err).__name__}
    serial = str(entry.data[c.SERIAL])
    return {
        "device_type": entry.data[c.DEVICE_TYPE],
        "inverter": {k: v for k, v in info.items() if USEFUL.search(k) and serial not in str(v)},
        "tested_commands": sorted(tested_modes(info)),
        "control_allowed": bool(entry.options.get(c.ALLOW_CONTROL)),
        "control_active": bool(coordinator.control and coordinator.control.active),
    }
