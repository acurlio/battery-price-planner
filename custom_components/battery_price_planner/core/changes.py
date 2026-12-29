"""Changes that the user makes to the plan. They always win from the planner."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from .planner import Mode

type Block = tuple[datetime, datetime, Mode]
OPPOSITE = {Mode.CHARGE: Mode.DISCHARGE, Mode.DISCHARGE: Mode.CHARGE}


@dataclass(frozen=True, slots=True)
class Change:
    start: datetime
    end: datetime
    mode: Mode
    avoid: bool = False  # True: anything but this mode. False: exactly this mode.

    def as_dict(self) -> dict[str, Any]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat(), "mode": self.mode.value, "avoid": self.avoid}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Change:
        return cls(datetime.fromisoformat(data["start"]), datetime.fromisoformat(data["end"]), Mode(data["mode"]), data["avoid"])


def cut(changes: Iterable[Change], start: datetime, end: datetime) -> list[Change]:
    """Remove everything between start and end."""
    left = []
    for change in changes:
        if change.start < start:
            left.append(replace(change, end=min(change.end, start)))
        if change.end > end:
            left.append(replace(change, start=max(change.start, end)))
    return left


def set_block(changes: Iterable[Change], start: datetime, end: datetime, mode: Mode) -> list[Change]:
    return [*cut(changes, start, end), Change(start, end, mode)]


def _confine(changes: Iterable[Change], plan: Sequence[Block], index: int, mode: Mode, gone: int | None = None) -> list[Change]:
    """Limit `mode` to the blocks that are there now, between the neighbouring opposite blocks.

    Without this, the planner would put a moved or removed block in the next best hour, and shift
    blocks that the user did not touch. Block number `gone` does not count as a place to stay.
    """
    first = last = index
    if mode in OPPOSITE:
        while first > 0 and plan[first - 1][2] is not OPPOSITE[mode]:
            first -= 1
        while last + 1 < len(plan) and plan[last + 1][2] is not OPPOSITE[mode]:
            last += 1
    result = list(changes)
    for i in range(first, last + 1):
        a, b, planned = plan[i]
        if i != gone and planned is mode:
            continue
        free = [Change(a, b, mode, avoid=True)]
        for own in (c for c in result if not c.avoid):
            free = cut(free, own.start, own.end)
        result = [c for c in result if not (c.avoid and c.mode is mode and a <= c.start and c.end <= b)] + free
    return result


def put_block(changes: Iterable[Change], plan: Sequence[Block], start: datetime, end: datetime, mode: Mode) -> list[Change]:
    """Set a block and leave the other blocks where they are."""
    result = list(changes)
    for i, (a, b, planned) in enumerate(plan):
        if planned in OPPOSITE and planned is not mode and a < end and b > start:
            result = _confine(result, plan, i, planned)
    index = next((i for i, (a, b, _) in enumerate(plan) if a <= start < b), None)
    if index is not None and mode in OPPOSITE and plan[index][2] is not OPPOSITE[mode]:
        result = _confine(result, plan, index, mode)
    return set_block(result, start, end, mode)


def move_block(
    changes: Iterable[Change], plan: Sequence[Block], at: datetime, new: tuple[datetime, datetime] | None
) -> tuple[list[Change], Block]:
    """Move the planned block that contains `at`, or remove it if `new` is None."""
    index = next((i for i, (start, end, _) in enumerate(plan) if start <= at < end), None)
    if index is None:
        raise ValueError("There is no block at that time")
    start, end, mode = block = plan[index]
    kept = cut((c for c in changes if not c.avoid), start, end) + [c for c in changes if c.avoid]
    result = _confine(kept, plan, index, mode, gone=index)
    return (set_block(result, *new, mode) if new else result), block


def allowed_modes(changes: Iterable[Change], begin: datetime, count: int, step: timedelta) -> list[frozenset[Mode] | None]:
    """The modes the planner may use in each slot. None means that it is free to choose."""
    result: list[frozenset[Mode] | None] = [None] * count
    for change in sorted(changes, key=lambda c: not c.avoid):  # Exact choices last: those win.
        for i in range(max(0, (change.start - begin) // step), min(count, -((begin - change.end) // step))):
            result[i] = (result[i] or frozenset(Mode)) - {change.mode} if change.avoid else frozenset({change.mode})
    return result
