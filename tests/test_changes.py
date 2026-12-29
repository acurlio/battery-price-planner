from datetime import UTC, datetime, timedelta

import pytest

from custom_components.battery_price_planner.core.changes import Change, allowed_modes, cut, move_block, put_block, set_block
from custom_components.battery_price_planner.core.planner import Battery, Mode, Slot, blocks, make_plan

BEGIN = datetime(2026, 12, 30, tzinfo=UTC)
HOUR = timedelta(hours=1)
BATTERY = Battery(20, 10, 10)
PRICES = [
    0.20,
    0.19,
    0.17,
    0.10,
    0.11,
    0.18,
    0.20,
    0.22,
    0.25,
    0.25,
    0.24,
    0.24,
    0.23,
    0.23,
    0.24,
    0.26,
    0.30,
    0.40,
    0.41,
    0.30,
    0.28,
    0.25,
]


def at(hour):
    return BEGIN + hour * HOUR


def plan_with(changes, soc=0.10):
    slots = [Slot(p, p) for p in PRICES]
    plan = make_plan(BATTERY, slots, soc=soc, hours=1, switch_cost=0.02, allowed=allowed_modes(changes, BEGIN, len(slots), HOUR))
    return [(at(a), at(b), m) for a, b, m in blocks(plan)]


def hours(plan, mode):
    return {h for h in range(len(PRICES)) for a, b, m in plan if m is mode and a <= at(h) < b}


def test_moved_block_goes_exactly_there_and_nowhere_else():
    plan = plan_with([])
    assert hours(plan, Mode.CHARGE) == {3, 4}
    changes, _ = move_block([], plan, at(4), (at(8), at(10)))
    moved = plan_with(changes)
    assert hours(moved, Mode.CHARGE) == {8, 9} and hours(moved, Mode.DISCHARGE) == {17, 18}
    again, _ = move_block(changes, moved, at(8), (at(2), at(4)))
    assert hours(plan_with(again), Mode.CHARGE) == {2, 3}


def test_removed_block_stays_away():
    plan = plan_with([])
    changes, _ = move_block([], plan, at(3), None)
    assert hours(plan_with(changes), Mode.CHARGE) == set()


def test_overlapping_move_and_resize():
    changes, _ = move_block([], plan_with([]), at(3), (at(4), at(7)))
    assert hours(plan_with(changes), Mode.CHARGE) == {4, 5, 6}
    changes, _ = move_block(changes, plan_with(changes), at(4), (at(5), at(6)))
    assert hours(plan_with(changes), Mode.CHARGE) == {5}


def test_two_own_blocks_do_not_disturb_each_other():
    changes = set_block([], at(1), at(2), Mode.CHARGE)
    changes = set_block(changes, at(8), at(9), Mode.CHARGE)
    changes, _ = move_block(changes, plan_with(changes), at(8), (at(10), at(11)))
    assert {1, 10} <= hours(plan_with(changes), Mode.CHARGE)


def test_own_choice_wins_even_when_it_is_senseless():
    changes = set_block([], at(17), at(19), Mode.HOLD)
    assert {17, 18} <= hours(plan_with(changes), Mode.HOLD)
    changes = set_block([], at(0), at(2), Mode.CHARGE)
    assert {0, 1} <= hours(plan_with(changes, soc=1.0), Mode.CHARGE)


def test_no_block_there():
    with pytest.raises(ValueError):
        move_block([], plan_with([]), at(99), None)


def test_cut_and_storage():
    change = Change(at(1), at(5), Mode.CHARGE)
    assert [(x.start, x.end) for x in cut([change], at(2), at(3))] == [(at(1), at(2)), (at(3), at(5))]
    assert cut([change], at(0), at(6)) == []
    assert Change.from_dict(change.as_dict()) == change


def test_partly_past_change_is_counted_from_now():
    allowed = allowed_modes([Change(at(-2), at(1), Mode.HOLD)], BEGIN, 3, HOUR)
    assert allowed == [frozenset({Mode.HOLD}), None, None]


def test_added_block_leaves_the_others_in_place():
    plan = plan_with([])
    changes = put_block([], plan, at(8), at(9), Mode.CHARGE)
    assert 8 in hours(plan_with(changes), Mode.CHARGE)
    assert hours(plan_with(changes), Mode.CHARGE) <= {3, 4, 8}
    assert hours(plan_with(changes), Mode.DISCHARGE) == {17, 18}


def test_changing_a_block_to_hold_does_not_move_it_elsewhere():
    changes = put_block([], plan_with([]), at(3), at(5), Mode.HOLD)
    assert hours(plan_with(changes), Mode.CHARGE) == set()
