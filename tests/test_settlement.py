"""Unit tests for the settle-up planner."""

import itertools
import random

import pytest

from app.services.settlement import (
    EXACT_LIMIT,
    exact_plan,
    greedy_plan,
    settle_up,
    zero_sum_partition,
)
from app.services.splits import SplitRequest, compute_shares


def apply(balances, payments):
    """Apply payments to balances and return the result (should be all zeros)."""
    result = dict(balances)
    for p in payments:
        assert p.amount_cents > 0, "payments must be positive"
        assert p.from_id != p.to_id
        result[p.from_id] += p.amount_cents
        result[p.to_id] -= p.amount_cents
    return result


def assert_settles(balances, payments):
    assert all(v == 0 for v in apply(balances, payments).values())


def brute_force_min(balances):
    """Minimum payments by enumerating every set partition (independent of the DP)."""
    values = [v for v in balances.values() if v != 0]

    def partitions(items):
        if not items:
            yield []
            return
        first, rest = items[0], items[1:]
        for part in partitions(rest):
            for i in range(len(part)):
                yield part[:i] + [[first] + part[i]] + part[i + 1:]
            yield [[first]] + part

    best = 0
    for part in partitions(values):
        if all(sum(p) == 0 for p in part):
            best = max(best, len(part))
    return len(values) - best


def test_empty_group_needs_no_payments():
    plan = settle_up({})
    assert plan.payments == [] and plan.method == "greedy"


def test_everyone_even_needs_no_payments():
    balances = {1: 0, 2: 0, 3: 0}
    plan = settle_up(balances)
    assert plan.payments == []
    assert plan.greedy_count == 0


def test_one_payer_for_all():
    # Member 1 paid 400.00 for 4 people equally.
    balances = {1: 30000, 2: -10000, 3: -10000, 4: -10000}
    plan = settle_up(balances)
    assert len(plan.payments) == 3
    assert all(p.to_id == 1 and p.amount_cents == 10000 for p in plan.payments)
    assert_settles(balances, plan.payments)


def test_rounding_100_divided_by_3():
    shares = compute_shares(10000, "equal", [SplitRequest(1), SplitRequest(2), SplitRequest(3)],
                            {1: "A", 2: "B", 3: "C"})
    assert [s.share_cents for s in shares] == [3334, 3333, 3333]
    assert sum(s.share_cents for s in shares) == 10000
    # Member 1 paid 100.00.
    balances = {1: 10000 - 3334, 2: -3333, 3: -3333}
    assert sum(balances.values()) == 0
    plan = settle_up(balances)
    assert [(p.from_id, p.to_id, p.amount_cents) for p in plan.payments] == [(2, 1, 3333), (3, 1, 3333)]


def test_circular_debts_cancel_out():
    # A owes B 100, B owes C 100, C owes A 100: everyone is even.
    balances = {1: -10000 + 10000, 2: 10000 - 10000, 3: 10000 - 10000}
    assert settle_up(balances).payments == []


def test_circular_debts_with_different_amounts():
    # A owes B 100, B owes C 50, C owes A 30 -> A -70, B +50, C +20.
    balances = {1: -7000, 2: 5000, 3: 2000}
    plan = settle_up(balances)
    assert len(plan.payments) == 2
    assert_settles(balances, plan.payments)


def test_greedy_not_minimal_exact_wins():
    # Worked example from PLAN.md: A +60, B +40, C +30, D -70, E -60.
    balances = {1: 6000, 2: 4000, 3: 3000, 4: -7000, 5: -6000}
    assert len(greedy_plan(balances)) == 4
    plan = settle_up(balances)
    assert plan.method == "exact"
    assert plan.greedy_count == 4 and plan.exact_count == 3
    assert len(plan.payments) == 3
    assert_settles(balances, plan.payments)
    assert sorted(map(sorted, zero_sum_partition(balances))) == [[1, 5], [2, 3, 4]]


def test_eight_members():
    balances = {1: 6000, 2: 4000, 3: 3000, 4: -7000, 5: -6000, 6: 1100, 7: -500, 8: -600}
    assert len(balances) == EXACT_LIMIT
    plan = settle_up(balances)
    assert_settles(balances, plan.payments)
    assert len(plan.payments) == brute_force_min(balances) == 5  # 8 members - 3 zero-sum parts
    assert plan.exact_count is not None
    assert len(plan.payments) <= 7


def test_eight_members_all_even_pairs():
    balances = {i: (i * 100 if i % 2 else -(i - 1) * 100) for i in range(1, 9)}
    plan = settle_up(balances)
    assert len(plan.payments) == 4
    assert_settles(balances, plan.payments)


def test_more_than_limit_falls_back_to_greedy():
    balances = {i: 100 for i in range(1, 6)} | {i: -100 for i in range(6, 11)}
    assert exact_plan(balances) is None
    plan = settle_up(balances)
    assert plan.method == "greedy" and plan.exact_count is None
    assert len(plan.payments) == 5
    assert_settles(balances, plan.payments)


def test_unbalanced_input_is_rejected():
    with pytest.raises(ValueError):
        settle_up({1: 100, 2: -50})


def test_payments_go_from_debtor_to_creditor():
    balances = {1: 2500, 2: -1000, 3: -1500}
    for p in settle_up(balances).payments:
        assert balances[p.from_id] < 0 < balances[p.to_id]


@pytest.mark.parametrize("seed", range(150))
def test_random_plans_are_minimal_and_settle(seed):
    rng = random.Random(seed)
    n = rng.randint(2, 7)
    values = [rng.choice([-1, 1]) * rng.randint(1, 6) * 500 for _ in range(n - 1)]
    values.append(-sum(values))
    balances = dict(enumerate(values, start=1))
    plan = settle_up(balances)
    assert_settles(balances, plan.payments)
    nonzero = sum(1 for v in values if v)
    assert len(greedy_plan(balances)) <= max(nonzero - 1, 0)
    assert len(plan.payments) == brute_force_min(balances)


def test_exact_partition_parts_are_zero_sum():
    balances = {1: 300, 2: -300, 3: 200, 4: -100, 5: -100}
    parts = zero_sum_partition(balances)
    assert all(sum(balances[i] for i in part) == 0 for part in parts)
    assert sorted(itertools.chain.from_iterable(parts)) == [1, 2, 3, 4, 5]
    assert len(parts) == 2
