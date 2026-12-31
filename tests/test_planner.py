import itertools
import random

import pytest

from custom_components.battery_price_planner.core.planner import Battery, Mode, Slot, blocks, make_plan, step
from custom_components.battery_price_planner.core.tariff import ExportMode, ExportTariff

# Real all-in prices in the Netherlands on 29 December 2026.
REAL_DAY = [
    0.203,
    0.201,
    0.195,
    0.172,
    0.170,
    0.174,
    0.179,
    0.205,
    0.235,
    0.246,
    0.250,
    0.236,
    0.234,
    0.226,
    0.234,
    0.260,
    0.275,
    0.287,
    0.279,
    0.275,
    0.263,
    0.233,
    0.221,
    0.181,
]
HOME = Battery(20, 10, 10, charge_efficiency=0.93, discharge_efficiency=0.945)


def total(b, slots, soc, modes, hours, value):
    energy, cost = soc * b.capacity_kwh, 0.0
    for s, m in zip(slots, modes, strict=True):
        energy, _, c = step(b, s, energy, m, hours)
        cost += c
    return cost - value * energy


def test_real_day_charges_at_night_and_sells_in_the_evening():
    plan = make_plan(HOME, [Slot(p, p) for p in REAL_DAY], soc=0.11, hours=1)
    assert {i for i, p in enumerate(plan.slots) if p.soc_end > p.soc_start + 0.1} == {3, 4}
    assert {i for i, p in enumerate(plan.slots) if p.soc_end < p.soc_start - 0.1} == {17, 18}
    assert plan.saving > 0


@pytest.mark.parametrize("seed", range(40))
def test_matches_every_possible_plan(seed):
    r = random.Random(seed)
    b = Battery(
        r.uniform(4, 20),
        r.uniform(2, 8),
        r.uniform(2, 8),
        charge_efficiency=r.uniform(0.85, 1),
        discharge_efficiency=r.uniform(0.85, 1),
        wear_per_kwh=r.choice([0, 0.03]),
        allow_grid_charge=r.random() > 0.2,
        allow_export=r.random() > 0.2,
    )
    slots = [
        Slot(buy := r.uniform(-0.1, 0.5), buy * r.uniform(0.2, 1) if buy > 0 else buy, r.uniform(0, 3), r.choice([0, r.uniform(0, 5)]))
        for _ in range(6)
    ]
    soc = r.uniform(0.1, 1)
    plan = make_plan(b, slots, soc=soc, hours=1)
    best = min(total(b, slots, soc, m, 1, plan.end_value) for m in itertools.product(Mode, repeat=6))
    mine = total(b, slots, soc, [p.mode for p in plan.slots], 1, plan.end_value)
    assert mine == pytest.approx(best, abs=0.02)


@pytest.mark.parametrize("seed", range(20))
def test_never_worse_than_doing_nothing_and_within_limits(seed):
    r = random.Random(seed)
    slots = [Slot(b := r.uniform(-0.05, 0.6), b * 0.4, r.uniform(0, 1), r.uniform(0, 1.5)) for _ in range(144)]
    plan = make_plan(HOME, slots, soc=r.random())
    assert plan.saving >= -0.01
    for p in plan.slots:
        assert min(0.1, p.soc_start) - 1e-9 <= p.soc_end <= 1 + 1e-9
        assert abs(p.soc_end - p.soc_start) * 20 <= 10 * 0.25 / 0.945 + 1e-9


def test_flat_price_stays_on_self_consumption():
    plan = make_plan(HOME, [Slot(0.30, 0.05, 0.2, 0)] * 96, soc=0.5)
    assert {p.mode for p in plan.slots} == {Mode.SELF}


def test_small_spread_is_not_worth_the_losses():
    plan = make_plan(HOME, [Slot(p, p) for p in [0.226] * 4 + [0.250] * 4], soc=0.10, hours=1)
    assert all(p.soc_end == pytest.approx(0.10) for p in plan.slots)


def test_wear_cost_blocks_a_thin_trade():
    slots = [Slot(p, p) for p in [0.20] * 4 + [0.28] * 4]
    worn = Battery(20, 10, 10, wear_per_kwh=0.10)
    assert max(p.soc_end for p in make_plan(Battery(20, 10, 10), slots, soc=0.1, hours=1).slots) > 0.9
    assert max(p.soc_end for p in make_plan(worn, slots, soc=0.1, hours=1).slots) < 0.2


def test_low_export_price_keeps_energy_for_the_house():
    slots = [Slot(0.10, 0.02, 0.5)] * 4 + [Slot(0.40, 0.02, 1.5)] * 6
    plan = make_plan(HOME, slots, soc=0.10, hours=1)
    assert all(p.grid_kwh >= -1e-9 for p in plan.slots) and Mode.DISCHARGE not in {p.mode for p in plan.slots}
    assert sum(p.grid_kwh for p in plan.slots[4:]) == pytest.approx(0, abs=0.05)


def test_negative_price_charges():
    plan = make_plan(HOME, [Slot(0.2, 0.1, 0.3), Slot(-0.1, -0.1, 0.3), Slot(-0.1, -0.1, 0.3), Slot(0.3, 0.1, 0.3)], soc=0.10, hours=1)
    assert plan.slots[2].soc_end == pytest.approx(1, abs=0.02)


def test_export_ban_and_grid_charge_ban():
    b = Battery(10, 5, 5, allow_export=False, allow_grid_charge=False)
    plan = make_plan(b, [Slot(0.05, 0.05, 1), Slot(0.9, 0.9, 1)] * 3, soc=0.8, hours=1)
    assert all(-1e-9 <= p.grid_kwh <= 1 + 1e-9 for p in plan.slots)


def test_blocks_join_neighbours():
    plan = make_plan(HOME, [Slot(p, p) for p in REAL_DAY], soc=0.11, hours=1)
    joined = blocks(plan)
    assert joined[0][0] == 0 and joined[-1][1] == 24
    assert all(a[1] == b[0] and a[2] != b[2] for a, b in itertools.pairwise(joined))


def test_empty_horizon():
    assert make_plan(HOME, [], soc=0.5).slots == []


def test_export_tariffs():
    assert ExportTariff(ExportMode.NET_METERING).prices([0.2, 0.3]) == [0.2, 0.3]
    assert ExportTariff(fixed=0.05).prices([0.2, 0.3]) == [0.05, 0.05]
    assert ExportTariff(ExportMode.SENSOR, offset=0.0182).prices([0.2], [0.1]) == pytest.approx([0.1182])
    with pytest.raises(ValueError):
        ExportTariff(ExportMode.SENSOR).prices([0.2])


def test_switch_cost_removes_crumbs_and_costs_little():
    r = random.Random(4)
    slots = [Slot(p := REAL_DAY[i // 4] + r.uniform(-0.004, 0.004), p, 0.1) for i in range(96)]
    nervous = make_plan(HOME, slots, soc=0.4)
    calm = make_plan(HOME, slots, soc=0.4, switch_cost=0.025)
    assert len(blocks(calm)) < len(blocks(nervous)) / 2
    assert nervous.saving - 0.025 * len(blocks(nervous)) <= calm.saving + 0.02
    assert calm.saving > nervous.saving * 0.9


def test_stays_in_the_current_mode_when_it_hardly_matters():
    slots = [Slot(0.30, 0.30, 0.0)] * 8
    assert make_plan(HOME, slots, soc=0.10, switch_cost=0.02, current=Mode.HOLD).slots[0].mode is Mode.HOLD
    assert make_plan(HOME, slots, soc=0.10, switch_cost=0.02).slots[0].mode is Mode.SELF


def test_never_charges_a_full_battery_or_discharges_an_empty_one():
    slots = [Slot(p := REAL_DAY[i // 4], p, 0.1) for i in range(96)]
    plan = make_plan(HOME, slots, soc=0.4, switch_cost=0.025, current=Mode.CHARGE)
    assert {Mode.CHARGE, Mode.DISCHARGE} <= {p.mode for p in plan.slots}
    for p in plan.slots:
        if p.mode in (Mode.CHARGE, Mode.DISCHARGE):
            assert (p.soc_end > p.soc_start) is (p.mode is Mode.CHARGE)
            assert p.soc_end != p.soc_start


def test_sells_morning_solar_and_stores_the_cheap_midday_solar():
    b = Battery(10, 5, 5)
    slots = [Slot(0.40, 0.40, 0, 4)] * 2 + [Slot(0.05, 0.02, 0, 5)] * 3 + [Slot(0.35, 0.35, 0, 0)] * 2
    plan = make_plan(b, slots, soc=0.10, hours=1)
    assert plan.slots[1].soc_end == pytest.approx(0.10) and plan.slots[4].soc_end > 0.95


def test_hold_sells_the_solar_that_is_left_over():
    """Seen on a MOD 10KTL3-HU: at 0% the battery stands still and the surplus goes to the grid."""
    assert step(HOME, Slot(0.3, 0.1, load_kwh=0.2, solar_kwh=1.2), 5.0, Mode.HOLD, 0.25)[:2] == (5.0, pytest.approx(-1.0))
