"""What the battery did earlier today, worked out from its level."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from datetime import datetime, timedelta

from .planner import Battery, Mode
from .prices import PricePoint, resample


def price_at(points: Sequence[PricePoint], begin: datetime, step: timedelta) -> float | None:
    """The average price in one slot, or None if it is not completely known."""
    inside = [p for p in points if p.start < begin + step and p.end > begin]
    return next(iter(resample(inside, begin=begin, step=step)), None)


def real_modes(b: Battery, levels: Sequence[float | None], hours: float) -> list[Mode | None]:
    """What happened between each two levels (0 to 1). None if a level is missing."""
    modes: list[Mode | None] = []
    for i, (before, after) in enumerate(itertools.pairwise(levels)):
        if before is None or after is None:
            modes.append(None)
            continue
        change = (after - before) * b.capacity_kwh
        if change >= 0.25 * b.max_charge_kw * hours:
            modes.append(Mode.CHARGE)
        elif -change >= 0.25 * b.max_discharge_kw * hours:
            modes.append(Mode.DISCHARGE)
        else:
            # Levels come in whole percents, so a slow change only shows over a longer time.
            near = [v for v in levels[max(0, i - 2) : i + 4] if v is not None]
            modes.append(Mode.SELF if max(near) - min(near) >= 0.0099 else Mode.HOLD)
    return modes
