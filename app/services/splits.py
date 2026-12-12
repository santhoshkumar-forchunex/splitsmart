"""Turn an expense total and a split request into exact per-member shares in cents.

The shares returned always add up exactly to the expense total, which is what keeps the
sum of all balances in a group at exactly zero.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.services.money import format_basis_points, format_cents, to_basis_points, to_cents

TOLERANCE_CENTS = 1  # exact amounts may be off by 0.01 in total
TOLERANCE_BP = 1  # percentages may be off by 0.01 in total
FULL_PERCENT_BP = 10_000


class SplitError(ValueError):
    """A split request that breaks a business rule (reported to the client as 422)."""


@dataclass(frozen=True)
class SplitRequest:
    member_id: int
    amount: Decimal | None = None
    percent: Decimal | None = None


@dataclass(frozen=True)
class Share:
    member_id: int
    share_cents: int
    percent_bp: int | None = None


def compute_shares(
    amount_cents: int,
    split_type: str,
    splits: list[SplitRequest],
    names: dict[int, str],
) -> list[Share]:
    """Validate a split and return the shares.

    `names` maps every member id of the group to its name; it is used both to check
    membership and to write readable error messages.
    """
    if amount_cents <= 0:
        raise SplitError("Amount must be greater than 0.")
    if not splits:
        raise SplitError("Select at least one member to split the expense with.")

    ids = [s.member_id for s in splits]
    if len(set(ids)) != len(ids):
        raise SplitError("Each member can appear only once in the split.")
    unknown = [i for i in ids if i not in names]
    if unknown:
        raise SplitError(f"Member id(s) {unknown} are not members of this group.")

    ordered = sorted(splits, key=lambda s: s.member_id)
    if split_type == "equal":
        return _equal(amount_cents, ordered)
    if split_type == "exact":
        return _exact(amount_cents, ordered, names)
    if split_type == "percent":
        return _percent(amount_cents, ordered, names)
    raise SplitError(f"Unknown split type '{split_type}'.")


def _equal(amount_cents: int, splits: list[SplitRequest]) -> list[Share]:
    base, remainder = divmod(amount_cents, len(splits))
    return [
        Share(s.member_id, base + (1 if i < remainder else 0)) for i, s in enumerate(splits)
    ]


def _exact(amount_cents: int, splits: list[SplitRequest], names: dict[int, str]) -> list[Share]:
    cents: list[int] = []
    for s in splits:
        if s.amount is None:
            raise SplitError(f"Exact split: enter an amount for {names[s.member_id]}.")
        if s.amount <= 0:
            raise SplitError(
                f"Exact split: the amount for {names[s.member_id]} must be greater than 0 "
                "(leave out members who owe nothing)."
            )
        try:
            cents.append(to_cents(s.amount))
        except ValueError:
            raise SplitError(
                f"Exact split: the amount for {names[s.member_id]} can have at most 2 decimals."
            ) from None

    total = sum(cents)
    diff = amount_cents - total
    if abs(diff) > TOLERANCE_CENTS:
        raise SplitError(
            f"Exact amounts add up to {format_cents(total)} but the expense total is "
            f"{format_cents(amount_cents)} (difference {format_cents(diff)})."
        )
    if diff:
        # Absorb the 1-cent rounding difference in the largest share (lowest id on a tie).
        largest = max(range(len(cents)), key=lambda i: (cents[i], -i))
        cents[largest] += diff
    return [Share(s.member_id, c) for s, c in zip(splits, cents)]


def _percent(amount_cents: int, splits: list[SplitRequest], names: dict[int, str]) -> list[Share]:
    bps: list[int] = []
    for s in splits:
        if s.percent is None:
            raise SplitError(f"Percent split: enter a percentage for {names[s.member_id]}.")
        if s.percent <= 0 or s.percent > 100:
            raise SplitError(
                f"Percent split: the percentage for {names[s.member_id]} must be more than 0 "
                "and at most 100."
            )
        try:
            bps.append(to_basis_points(s.percent))
        except ValueError:
            raise SplitError(
                f"Percent split: the percentage for {names[s.member_id]} can have at most 2 decimals."
            ) from None

    total_bp = sum(bps)
    if abs(total_bp - FULL_PERCENT_BP) > TOLERANCE_BP:
        raise SplitError(
            f"Percentages must add up to 100 but they add up to {format_basis_points(total_bp)}."
        )

    # Largest-remainder method: floor every share, then hand out the leftover cents to the
    # shares with the biggest fractional part (lowest member id on a tie). Dividing by the
    # actual total (not 10 000) makes the shares sum exactly to the amount.
    floors: list[int] = []
    remainders: list[int] = []
    for bp in bps:
        q, r = divmod(amount_cents * bp, total_bp)
        floors.append(q)
        remainders.append(r)
    leftover = amount_cents - sum(floors)
    order = sorted(range(len(bps)), key=lambda i: (-remainders[i], i))
    for i in order[:leftover]:
        floors[i] += 1
    return [Share(s.member_id, c, bp) for s, c, bp in zip(splits, floors, bps)]
