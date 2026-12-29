"""Find the cheapest battery plan with dynamic programming.

The planner chooses between four modes that real inverters offer, rather than free
power levels, so a plan can always be carried out:

* SELF       cover the house, store solar surplus (normal self-consumption)
* HOLD       keep the energy for later; solar surplus is still stored
* CHARGE     charge at full power, from the grid where solar falls short
* DISCHARGE  discharge at full power, exporting what the house does not use; solar is sold, not stored
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class Mode(StrEnum):
    SELF = "self"
    HOLD = "hold"
    CHARGE = "charge"
    DISCHARGE = "discharge"


@dataclass(frozen=True, slots=True)
class Battery:
    capacity_kwh: float
    max_charge_kw: float
    max_discharge_kw: float
    min_soc: float = 0.10
    max_soc: float = 1.00
    charge_efficiency: float = 0.95
    discharge_efficiency: float = 0.95
    wear_per_kwh: float = 0.0  # Cost per kWh taken out of the battery.
    allow_grid_charge: bool = True
    allow_export: bool = True  # Export from the battery; solar may always export.

    def __post_init__(self) -> None:
        if self.capacity_kwh <= 0 or self.max_charge_kw < 0 or self.max_discharge_kw < 0:
            raise ValueError("Capacity must be positive and power cannot be negative")
        if not 0 <= self.min_soc < self.max_soc <= 1:
            raise ValueError("Minimum charge must be below maximum charge, both between 0 and 1")
        if not (0 < self.charge_efficiency <= 1 and 0 < self.discharge_efficiency <= 1):
            raise ValueError("Efficiency must be above 0 and at most 1")

    @property
    def floor(self) -> float:
        return self.capacity_kwh * self.min_soc

    @property
    def ceiling(self) -> float:
        return self.capacity_kwh * self.max_soc


@dataclass(frozen=True, slots=True)
class Slot:
    buy: float
    sell: float
    load_kwh: float = 0.0
    solar_kwh: float = 0.0


@dataclass(frozen=True, slots=True)
class PlannedSlot:
    mode: Mode
    soc_start: float
    soc_end: float
    grid_kwh: float  # Positive is import, negative is export.
    cost: float  # Energy cost plus wear.


@dataclass(frozen=True, slots=True)
class Plan:
    slots: list[PlannedSlot]
    cost: float
    baseline_cost: float  # The same period on SELF only.
    end_value: float  # Value given to each kWh left at the end.
    saving: float  # Against SELF only, with the energy left over counted in.


def step(b: Battery, s: Slot, energy: float, mode: Mode, hours: float) -> tuple[float, float, float]:
    """Run one slot. Returns (energy in battery, grid kWh, cost)."""
    surplus = s.solar_kwh - s.load_kwh
    into = out = 0.0  # Measured at the house side, before and after losses.
    # A battery outside its limits may move back towards them, never further away.
    room = max(0.0, b.ceiling - energy) / b.charge_efficiency
    stock = max(0.0, energy - b.floor) * b.discharge_efficiency
    most_in, most_out = min(b.max_charge_kw * hours, room), min(b.max_discharge_kw * hours, stock)
    if mode is Mode.SELF or (mode is Mode.DISCHARGE and not b.allow_export):
        into, out = min(most_in, max(0.0, surplus)), min(most_out, max(0.0, -surplus))
    elif mode is Mode.HOLD or (mode is Mode.CHARGE and not b.allow_grid_charge):
        into = min(most_in, max(0.0, surplus))
    elif mode is Mode.CHARGE:
        into = most_in
    else:
        out = most_out
    grid = into - out - surplus
    taken = out / b.discharge_efficiency
    cost = grid * (s.buy if grid > 0 else s.sell) + taken * b.wear_per_kwh
    return energy + into * b.charge_efficiency - taken, grid, cost


def leftover_value(b: Battery, slots: Sequence[Slot]) -> float:
    """What a kWh left at the end is worth: the cost of refilling it in cheap hours.

    Never more than it could earn at the best moment, so the plan does not hoard.
    """
    if not slots:
        return 0.0
    cheap = sorted(s.buy for s in slots)[: max(1, len(slots) // 4)]
    refill = sum(cheap) / len(cheap) / b.charge_efficiency
    best_use = max(max(s.buy, s.sell) for s in slots) * b.discharge_efficiency - b.wear_per_kwh
    return max(0.0, min(refill, best_use))


def make_plan(
    b: Battery,
    slots: Sequence[Slot],
    *,
    soc: float,
    hours: float = 0.25,
    end_value: float | None = None,
    levels: int = 200,
    switch_cost: float = 0.0,
    current: Mode | None = None,
    allowed: Sequence[frozenset[Mode] | None] | None = None,
) -> Plan:
    """Plan `slots` of `hours` each, starting at state of charge `soc` (0 to 1).

    `switch_cost` is what a change of mode must at least earn. It keeps the plan calm and is not
    part of the costs that are reported. `current` is the mode that the battery is in now.
    `allowed` limits the modes per slot, for choices that the user made.
    """
    if not 0 <= soc <= 1:
        raise ValueError("State of charge must be between 0 and 1")
    begin = soc * b.capacity_kwh
    value = leftover_value(b, slots) if end_value is None else end_value
    low, high = min(b.floor, begin), max(b.ceiling, begin)
    width = (high - low) / levels
    grid = [low + i * width for i in range(levels + 1)]

    def ahead(table: list[float], energy: float) -> float:
        x = min(max((energy - low) / width, 0.0), levels)
        i = min(int(x), levels - 1)
        return table[i] + (table[i + 1] - table[i]) * (x - i)

    def best(i: int, energy: float, after_mode: dict[Mode, list[float]]) -> dict[Mode | None, tuple[float, Mode]]:
        """The best choice for each mode that the battery can come from."""
        s, limit = slots[i], allowed[i] if allowed else None
        kept = step(b, s, energy, Mode.HOLD, hours)[0]
        totals = {}
        for mode in Mode:
            if limit and mode not in limit:
                totals[mode] = float("inf")
                continue
            after, _, cost = step(b, s, energy, mode, hours)
            # A full battery is not charging. An empty one is not discharging, unless that sells solar.
            idle = mode in (Mode.CHARGE, Mode.DISCHARGE) and limit != {mode} and abs(after - kept) < b.capacity_kwh / 1000
            totals[mode] = float("inf") if idle else cost + ahead(after_mode[mode], after)
        choice = Mode.SELF
        for mode in Mode:
            # Normal self-consumption comes first; another mode has to be really cheaper.
            if totals[mode] < totals[choice] - 1e-6:
                choice = mode
        found: dict[Mode | None, tuple[float, Mode]] = {None: (totals[choice], choice)}
        for mode in Mode:
            stay = totals[mode] <= totals[choice] + switch_cost if switch_cost else mode is choice
            found[mode] = (totals[mode], mode) if stay else (totals[choice] + switch_cost, choice)
        return found

    # For each slot and each mode before it: the lowest cost from there, per energy level.
    tables = [{mode: [-value * e for e in grid] for mode in Mode}]
    for i in reversed(range(len(slots))):
        rows = [best(i, e, tables[-1]) for e in grid]
        tables.append({mode: [row[mode][0] for row in rows] for mode in Mode})
    tables.reverse()

    planned, energy, idle, idle_cost = [], begin, begin, 0.0
    for i, s in enumerate(slots):
        current = mode = best(i, energy, tables[i + 1])[current][1]
        after, power, cost = step(b, s, energy, mode, hours)
        planned.append(PlannedSlot(mode, energy / b.capacity_kwh, after / b.capacity_kwh, power, cost))
        energy = after
        idle, _, cost = step(b, s, idle, Mode.SELF, hours)
        idle_cost += cost
    total = sum(p.cost for p in planned)
    return Plan(planned, total, idle_cost, value, idle_cost - total + value * (energy - idle))


def blocks(plan: Plan) -> list[tuple[int, int, Mode]]:
    """Join neighbouring slots with the same mode into (first, last + 1, mode)."""
    joined: list[tuple[int, int, Mode]] = []
    for i, p in enumerate(plan.slots):
        if joined and joined[-1][2] is p.mode:
            joined[-1] = (joined[-1][0], i + 1, p.mode)
        else:
            joined.append((i, i + 1, p.mode))
    return joined
