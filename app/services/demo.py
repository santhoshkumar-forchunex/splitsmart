"""Demo data: the "Goa 2026" trip with 5 friends and 12 expenses (all three split types)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Expense, ExpenseShare, Group, GroupAccess, Member, User
from app.services.activity import record
from app.services.money import to_cents
from app.services.splits import SplitRequest, compute_shares

DEMO_NAME = "Goa 2026"
DEMO_CURRENCY = "INR"
DEMO_MEMBERS = ["Aarav", "Diya", "Kabir", "Meera", "Rohan"]
DEMO_ME = "Diya"  # the person loading the demo plays the organiser
ALL = DEMO_MEMBERS

# (description, amount, payer, date, category, split_type, participants)
# participants: list of names (equal) or {name: amount} (exact) or {name: percent} (percent)
DEMO_EXPENSES = [
    ("Flights Mumbai to Goa", "25000.00", "Aarav", "2026-01-09", "travel", "equal", ALL),
    ("Beach villa, 4 nights", "40000.00", "Diya", "2026-01-09", "stay", "equal", ALL),
    ("Welcome dinner at the shack", "6250.00", "Kabir", "2026-01-09", "food", "equal", ALL),
    (
        "Scooter rentals",
        "3000.00",
        "Rohan",
        "2026-01-10",
        "travel",
        "exact",
        {"Aarav": "750.00", "Diya": "750.00", "Kabir": "500.00", "Meera": "500.00", "Rohan": "500.00"},
    ),
    ("Parasailing", "7500.00", "Meera", "2026-01-10", "fun", "equal", ["Aarav", "Kabir", "Meera"]),
    ("Breakfast at the cafe", "1000.00", "Aarav", "2026-01-10", "food", "equal", ["Aarav", "Diya", "Rohan"]),
    (
        "Spice plantation tour",
        "4000.00",
        "Kabir",
        "2026-01-11",
        "fun",
        "percent",
        {"Aarav": "30", "Diya": "25", "Kabir": "15", "Meera": "15", "Rohan": "15"},
    ),
    (
        "Club night entry and drinks",
        "9000.00",
        "Rohan",
        "2026-01-11",
        "fun",
        "exact",
        {"Aarav": "2000.00", "Diya": "1500.00", "Kabir": "2500.00", "Meera": "1000.00", "Rohan": "2000.00"},
    ),
    ("Seafood lunch", "4500.00", "Diya", "2026-01-12", "food", "equal", ALL),
    (
        "Taxi to Dudhsagar falls",
        "5500.00",
        "Meera",
        "2026-01-12",
        "travel",
        "percent",
        {"Aarav": "25", "Diya": "25", "Kabir": "25", "Meera": "12.5", "Rohan": "12.5"},
    ),
    ("Groceries and snacks for the villa", "2345.00", "Aarav", "2026-01-12", "other", "equal", ALL),
    (
        "Farewell dinner",
        "8000.00",
        "Kabir",
        "2026-01-13",
        "food",
        "percent",
        {"Kabir": "33.33", "Meera": "33.33", "Rohan": "33.34"},
    ),
]


def load_demo(db: Session, user: User) -> Group:
    """Replace this user's previous demo trip with a fresh "Goa 2026" trip they own (as Diya)."""
    owned_demos = (
        select(Group)
        .join(GroupAccess, GroupAccess.group_id == Group.id)
        .where(Group.is_demo.is_(True), GroupAccess.user_id == user.id, GroupAccess.role == "owner")
    )
    for old in db.scalars(owned_demos).all():
        db.delete(old)
    db.flush()

    group = Group(name=DEMO_NAME, currency=DEMO_CURRENCY, is_demo=True)
    group.members = [Member(name=n, user_id=user.id if n == DEMO_ME else None) for n in DEMO_MEMBERS]
    group.access = [GroupAccess(user_id=user.id, role="owner")]
    db.add(group)
    db.flush()
    by_name = {m.name: m.id for m in group.members}
    names = {m.id: m.name for m in group.members}

    for desc, amount, payer, day, category, split_type, parts in DEMO_EXPENSES:
        if split_type == "equal":
            requests = [SplitRequest(by_name[n]) for n in parts]
        elif split_type == "exact":
            requests = [SplitRequest(by_name[n], amount=Decimal(v)) for n, v in parts.items()]
        else:
            requests = [SplitRequest(by_name[n], percent=Decimal(v)) for n, v in parts.items()]
        amount_cents = to_cents(Decimal(amount))
        shares = compute_shares(amount_cents, split_type, requests, names)
        group.expenses.append(
            Expense(
                description=desc,
                amount_cents=amount_cents,
                payer_id=by_name[payer],
                date=date.fromisoformat(day),
                category=category,
                split_type=split_type,
                created_by_user_id=user.id,
                shares=[
                    ExpenseShare(member_id=s.member_id, share_cents=s.share_cents, percent_bp=s.percent_bp)
                    for s in shares
                ],
            )
        )
    record(
        db, group, user, "demo_loaded", f"loaded the demo trip with {len(DEMO_EXPENSES)} expenses (you are {DEMO_ME})"
    )
    db.commit()
    db.refresh(group)
    return group
