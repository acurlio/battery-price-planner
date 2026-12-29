"""What a kWh sent to the grid is worth. This is where countries differ most."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class ExportMode(StrEnum):
    NET_METERING = "net_metering"  # Exported energy is worth the import price.
    FIXED = "fixed"  # A fixed amount per kWh; 0 when export is unpaid.
    SENSOR = "sensor"  # Prices from a separate export or market price sensor.


@dataclass(frozen=True, slots=True)
class ExportTariff:
    mode: ExportMode = ExportMode.FIXED
    fixed: float = 0.0
    factor: float = 1.0  # For SENSOR: price * factor + offset.
    offset: float = 0.0

    def prices(self, buy: Sequence[float], sensor: Sequence[float] | None = None) -> list[float]:
        if self.mode is ExportMode.NET_METERING:
            return list(buy)
        if self.mode is ExportMode.FIXED:
            return [self.fixed] * len(buy)
        if sensor is None:
            raise ValueError("This export tariff needs an export price sensor")
        return [p * self.factor + self.offset for p in sensor[: len(buy)]]
