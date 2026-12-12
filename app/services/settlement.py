"""Settle-up planning: the fewest payments that bring every balance to zero.

Balances are integer cents keyed by member id: positive = the member is owed money,
negative = the member owes money. They must sum to zero.

Two planners are used:

* `greedy_plan` – repeatedly lets the biggest debtor pay the biggest creditor. Every payment
  zeroes at least one member and the last one zeroes two, so it needs at most n-1 payments.
* `exact_plan` – for up to `EXACT_LIMIT` non-zero members. Any set of payments splits the
  members into connected parts; a part with k members needs at least k-1 payments and must
  sum to zero. So the minimum is n - (most disjoint zero-sum subgroups covering everyone).
  A bitmask DP finds that partition; each part is then settled with greedy (k-1 payments).

`settle_up` runs both and returns the plan with fewer payments (greedy on a tie).
"""

from dataclasses import dataclass

EXACT_LIMIT = 8


@dataclass(frozen=True)
class Payment:
    from_id: int
    to_id: int
    amount_cents: int


@dataclass(frozen=True)
class SettlePlan:
    payments: list[Payment]
    method: str  # "greedy" or "exact"
    greedy_count: int
    exact_count: int | None  # None when the exact search was not run


def _check(balances: dict[int, int]) -> None:
    total = sum(balances.values())
    if total != 0:
        raise ValueError(f"Balances must sum to 0, got {total}")


def greedy_plan(balances: dict[int, int]) -> list[Payment]:
    """Max-creditor / max-debtor greedy plan (at most n-1 payments)."""
    _check(balances)
    bal = {k: v for k, v in balances.items() if v != 0}
    payments: list[Payment] = []
    while bal:
        creditor = max((k for k in bal if bal[k] > 0), key=lambda k: (bal[k], -k))
        debtor = min((k for k in bal if bal[k] < 0), key=lambda k: (bal[k], k))
        amount = min(bal[creditor], -bal[debtor])
        payments.append(Payment(debtor, creditor, amount))
        bal[creditor] -= amount
        bal[debtor] += amount
        for k in (creditor, debtor):
            if bal[k] == 0:
                del bal[k]
    return payments


def zero_sum_partition(balances: dict[int, int]) -> list[list[int]] | None:
    """Split the non-zero members into the largest number of zero-sum subgroups.

    Returns None when there are more than EXACT_LIMIT non-zero members.
    """
    _check(balances)
    ids = sorted(k for k, v in balances.items() if v != 0)
    n = len(ids)
    if n > EXACT_LIMIT:
        return None
    if n == 0:
        return []

    full = (1 << n) - 1
    sums = [0] * (full + 1)
    for mask in range(1, full + 1):
        low = mask & -mask
        sums[mask] = sums[mask ^ low] + balances[ids[low.bit_length() - 1]]

    # best[mask]: most zero-sum parts a zero-sum set `mask` splits into.
    # choice[mask]: the part (containing mask's lowest member) used for that optimum.
    best: dict[int, int] = {0: 0}
    choice: dict[int, int] = {}
    for mask in range(1, full + 1):
        if sums[mask] != 0:
            continue
        low = mask & -mask
        rest = mask ^ low
        best_parts, best_part = -1, mask
        sub = rest
        while True:
            part = sub | low
            if sums[part] == 0:
                parts = 1 + best[mask ^ part]  # mask ^ part < mask: already computed
                if parts > best_parts:
                    best_parts, best_part = parts, part
            if sub == 0:
                break
            sub = (sub - 1) & rest
        best[mask] = best_parts
        choice[mask] = best_part

    groups: list[list[int]] = []
    mask = full
    while mask:
        part = choice[mask]
        groups.append([ids[i] for i in range(n) if part >> i & 1])
        mask ^= part
    return groups


def exact_plan(balances: dict[int, int]) -> list[Payment] | None:
    """Provably minimal plan for up to EXACT_LIMIT non-zero members, else None."""
    groups = zero_sum_partition(balances)
    if groups is None:
        return None
    payments: list[Payment] = []
    for group in groups:
        payments.extend(greedy_plan({k: balances[k] for k in group}))
    return payments


def settle_up(balances: dict[int, int]) -> SettlePlan:
    """Return the plan with the fewest payments (greedy wins a tie)."""
    greedy = greedy_plan(balances)
    exact = exact_plan(balances)
    if exact is not None and len(exact) < len(greedy):
        return SettlePlan(exact, "exact", len(greedy), len(exact))
    return SettlePlan(greedy, "greedy", len(greedy), None if exact is None else len(exact))
