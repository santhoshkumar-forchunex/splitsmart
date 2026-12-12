"""Read-only views: balances, settle-up plan, summary and CSV exports."""

import csv
import io
import re

from fastapi import APIRouter, Response

from app.core.auth import CurrentUser
from app.core.database import DbSession
from app.models import Group
from app.routes.common import group_access, member_names
from app.schemas import (
    BalanceOut,
    BalancesOut,
    CategoryTotal,
    MemberOut,
    PaymentOut,
    SettleUpOut,
    SummaryOut,
)
from app.services.balances import compute_balances, compute_summary, net_balances
from app.services.money import format_cents
from app.services.settlement import settle_up

router = APIRouter(prefix="/api/groups/{group_id}", tags=["reports"])


def _status(net_cents: int) -> str:
    if net_cents > 0:
        return "gets back"
    if net_cents < 0:
        return "owes"
    return "settled"


def _balances(group: Group) -> BalancesOut:
    rows = [
        BalanceOut(
            member_id=b.member_id,
            name=b.name,
            paid_cents=b.paid_cents,
            owed_cents=b.owed_cents,
            settlements_sent_cents=b.sent_cents,
            settlements_received_cents=b.received_cents,
            net_cents=b.net_cents,
            net=format_cents(b.net_cents),
            status=_status(b.net_cents),
        )
        for b in compute_balances(group)
    ]
    return BalancesOut(
        group_id=group.id,
        currency=group.currency,
        balances=rows,
        sum_cents=sum(r.net_cents for r in rows),
    )


def _settle_up(group: Group) -> SettleUpOut:
    names = member_names(group)
    plan = settle_up(net_balances(group))
    payments = [
        PaymentOut(
            from_member_id=p.from_id,
            from_name=names[p.from_id],
            to_member_id=p.to_id,
            to_name=names[p.to_id],
            amount_cents=p.amount_cents,
            amount=format_cents(p.amount_cents),
            text=f"{names[p.from_id]} pays {names[p.to_id]} {format_cents(p.amount_cents)}",
        )
        for p in plan.payments
    ]
    return SettleUpOut(
        group_id=group.id,
        currency=group.currency,
        method=plan.method,
        payment_count=len(payments),
        greedy_payment_count=plan.greedy_count,
        exact_payment_count=plan.exact_count,
        payments=payments,
    )


@router.get("/balances", response_model=BalancesOut)
def get_balances(group_id: int, user: CurrentUser, db: DbSession):
    return _balances(group_access(db, group_id, user).group)


@router.get("/settle-up", response_model=SettleUpOut)
def get_settle_up(group_id: int, user: CurrentUser, db: DbSession):
    return _settle_up(group_access(db, group_id, user).group)


@router.get("/summary", response_model=SummaryOut)
def get_summary(group_id: int, user: CurrentUser, db: DbSession):
    group = group_access(db, group_id, user).group
    s = compute_summary(group)
    spender = (
        MemberOut(id=s.biggest_spender_id, name=s.biggest_spender_name) if s.biggest_spender_id is not None else None
    )
    return SummaryOut(
        group_id=group.id,
        currency=group.currency,
        total_cents=s.total_cents,
        total=format_cents(s.total_cents),
        member_count=s.member_count,
        per_person_cents=s.per_person_cents,
        per_person=format_cents(s.per_person_cents),
        expense_count=s.expense_count,
        by_category=[CategoryTotal(category=c, total_cents=v, total=format_cents(v)) for c, v in s.by_category.items()],
        biggest_spender=spender,
        biggest_spender_paid_cents=s.biggest_spender_paid_cents,
        biggest_spender_paid=format_cents(s.biggest_spender_paid_cents),
    )


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "group"


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_text(value: str) -> str:
    """Neutralise spreadsheet formulas in user text (CSV injection): a cell starting with
    = + - @ or a control character is prefixed with a single quote."""
    return "'" + value if value[:1] in FORMULA_PREFIXES else value


def _csv_response(rows: list[list[str]], filename: str) -> Response:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/balances.csv")
def export_balances(group_id: int, user: CurrentUser, db: DbSession):
    group = group_access(db, group_id, user).group
    data = _balances(group)
    rows = [
        [
            "member",
            "paid",
            "share_of_expenses",
            "settlements_sent",
            "settlements_received",
            "net_balance",
            "status",
            "currency",
        ]
    ]
    for b in data.balances:
        rows.append(
            [
                _csv_text(b.name),
                format_cents(b.paid_cents),
                format_cents(b.owed_cents),
                format_cents(b.settlements_sent_cents),
                format_cents(b.settlements_received_cents),
                b.net,
                b.status,
                group.currency,
            ]
        )
    return _csv_response(rows, f"{_slug(group.name)}-balances.csv")


@router.get("/export/settle-up.csv")
def export_settle_up(group_id: int, user: CurrentUser, db: DbSession):
    group = group_access(db, group_id, user).group
    plan = _settle_up(group)
    rows = [["from", "to", "amount", "currency", "instruction"]]
    for p in plan.payments:
        rows.append([_csv_text(p.from_name), _csv_text(p.to_name), p.amount, group.currency, _csv_text(p.text)])
    return _csv_response(rows, f"{_slug(group.name)}-settle-up.csv")
