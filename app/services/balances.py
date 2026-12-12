"""Balances and trip summary, computed from the stored expenses and settlements."""

from dataclasses import dataclass

from app.models import CATEGORIES, Group


@dataclass(frozen=True)
class MemberBalance:
    member_id: int
    name: str
    paid_cents: int  # expenses this member paid for
    owed_cents: int  # this member's share of all expenses
    sent_cents: int  # confirmed settlement payments made
    received_cents: int  # confirmed settlement payments received

    @property
    def net_cents(self) -> int:
        """Positive: the group owes this member. Negative: this member owes the group."""
        return self.paid_cents - self.owed_cents + self.sent_cents - self.received_cents


def compute_balances(group: Group) -> list[MemberBalance]:
    paid = {m.id: 0 for m in group.members}
    owed = dict(paid)
    sent = dict(paid)
    received = dict(paid)
    for expense in group.expenses:
        paid[expense.payer_id] += expense.amount_cents
        for share in expense.shares:
            owed[share.member_id] += share.share_cents
    for s in group.settlements:
        if s.status != "confirmed":  # pending and rejected payments do not move money
            continue
        sent[s.from_member_id] += s.amount_cents
        received[s.to_member_id] += s.amount_cents
    return [MemberBalance(m.id, m.name, paid[m.id], owed[m.id], sent[m.id], received[m.id]) for m in group.members]


def net_balances(group: Group) -> dict[int, int]:
    return {b.member_id: b.net_cents for b in compute_balances(group)}


@dataclass(frozen=True)
class Summary:
    total_cents: int
    member_count: int
    per_person_cents: int
    expense_count: int
    by_category: dict[str, int]
    biggest_spender_id: int | None
    biggest_spender_name: str | None
    biggest_spender_paid_cents: int


def compute_summary(group: Group) -> Summary:
    total = sum(e.amount_cents for e in group.expenses)
    count = len(group.members)
    # Cost per person, rounded half-up to the cent.
    per_person = (2 * total + count) // (2 * count) if count else 0
    by_category = {c: 0 for c in CATEGORIES}
    for e in group.expenses:
        by_category[e.category] += e.amount_cents

    balances = compute_balances(group)
    spender = None
    if total > 0:
        spender = min(balances, key=lambda b: (-b.paid_cents, b.name.lower()))
    return Summary(
        total_cents=total,
        member_count=count,
        per_person_cents=per_person,
        expense_count=len(group.expenses),
        by_category=by_category,
        biggest_spender_id=spender.member_id if spender else None,
        biggest_spender_name=spender.name if spender else None,
        biggest_spender_paid_cents=spender.paid_cents if spender else 0,
    )
