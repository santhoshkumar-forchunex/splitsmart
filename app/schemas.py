"""Pydantic request and response models.

Requests take amounts as decimals (string or number, at most 2 decimals). Responses return
both the exact integer cents (`*_cents`) and a formatted string for display.
"""

from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Category = Literal["food", "travel", "stay", "fun", "other"]
SplitType = Literal["equal", "exact", "percent"]

MAX_AMOUNT = Decimal("100000000")  # 100 million per expense is plenty for a trip

PositiveAmount = Annotated[Decimal, Field(gt=0, lt=MAX_AMOUNT, decimal_places=2)]
# Split amounts and percentages must be > 0: leave out members who owe nothing.
ShareAmount = Annotated[Decimal, Field(gt=0, lt=MAX_AMOUNT, decimal_places=2)]
Percent = Annotated[Decimal, Field(gt=0, le=100, decimal_places=2)]


class StrictModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


# ---------- requests ----------


EMAIL_PATTERN = r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$"


class RegisterIn(StrictModel):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class LoginIn(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class JoinIn(StrictModel):
    code: str = Field(min_length=4, max_length=16)

    @field_validator("code")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper().replace("-", "").replace(" ", "")


class GroupCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    currency: str = Field(default="INR", pattern=r"^[A-Za-z]{3}$")
    members: list[Annotated[str, Field(min_length=1, max_length=50)]] = Field(default_factory=list, max_length=50)
    # The creator's own member name: added if missing and linked to the creator's account.
    my_name: str | None = Field(default=None, min_length=1, max_length=50)

    @field_validator("currency")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class MemberCreate(StrictModel):
    name: str = Field(min_length=1, max_length=50)
    is_me: bool = False  # link the new member to the caller's account


class SplitIn(StrictModel):
    member_id: int
    amount: ShareAmount | None = None  # for exact splits
    percent: Percent | None = None  # for percent splits


class ExpenseIn(StrictModel):
    description: str = Field(min_length=1, max_length=200)
    amount: PositiveAmount
    payer_id: int
    date: Date = Field(default_factory=Date.today)
    category: Category = "other"
    split_type: SplitType = "equal"
    splits: list[SplitIn] = Field(min_length=1, max_length=100)


class SettlementIn(StrictModel):
    from_member_id: int
    to_member_id: int
    amount: PositiveAmount
    date: Date = Field(default_factory=Date.today)
    note: str = Field(default="", max_length=200)


# ---------- responses ----------


class UserOut(BaseModel):
    id: int
    email: str
    name: str


class AuthOut(BaseModel):
    user: UserOut
    token: str  # also set as an HttpOnly cookie; use as "Authorization: Bearer <token>"


class MemberOut(BaseModel):
    id: int
    name: str
    linked: bool = False  # has an account linked ("This is me" was used)
    is_me: bool = False  # linked to the caller


class GroupOut(BaseModel):
    id: int
    name: str
    currency: str
    is_demo: bool
    members: list[MemberOut]
    role: Literal["owner", "member"]
    invite_code: str
    me_member_id: int | None  # the member linked to the caller, if any


class GroupListItem(BaseModel):
    id: int
    name: str
    currency: str
    is_demo: bool
    member_count: int
    expense_count: int
    role: Literal["owner", "member"]


class InviteOut(BaseModel):
    invite_code: str


class ShareOut(BaseModel):
    member_id: int
    member_name: str
    share_cents: int
    share: str
    percent: str | None = None


class ExpenseOut(BaseModel):
    id: int
    group_id: int
    description: str
    amount_cents: int
    amount: str
    payer_id: int
    payer_name: str
    date: Date
    category: Category
    split_type: SplitType
    splits: list[ShareOut]
    can_edit: bool = True  # the caller created it or owns the trip


class SettlementOut(BaseModel):
    id: int
    group_id: int
    from_member_id: int
    from_name: str
    to_member_id: int
    to_name: str
    amount_cents: int
    amount: str
    date: Date
    note: str
    status: str  # pending | confirmed | rejected
    recorded_by: str | None  # name of the account that recorded it
    decided_by: str | None  # name of the account that confirmed or rejected it
    can_confirm: bool  # the current user may confirm or reject it (while pending)
    can_delete: bool


class BalanceOut(BaseModel):
    member_id: int
    name: str
    paid_cents: int
    owed_cents: int
    settlements_sent_cents: int
    settlements_received_cents: int
    net_cents: int
    net: str
    status: Literal["gets back", "owes", "settled"]


class BalancesOut(BaseModel):
    group_id: int
    currency: str
    balances: list[BalanceOut]
    sum_cents: int  # always 0; returned so clients can verify


class PaymentOut(BaseModel):
    from_member_id: int
    from_name: str
    to_member_id: int
    to_name: str
    amount_cents: int
    amount: str
    text: str  # "A pays B 250.00"


class SettleUpOut(BaseModel):
    group_id: int
    currency: str
    method: Literal["greedy", "exact"]
    payment_count: int
    greedy_payment_count: int
    exact_payment_count: int | None
    payments: list[PaymentOut]


class CategoryTotal(BaseModel):
    category: Category
    total_cents: int
    total: str


class SummaryOut(BaseModel):
    group_id: int
    currency: str
    total_cents: int
    total: str
    member_count: int
    per_person_cents: int
    per_person: str
    expense_count: int
    by_category: list[CategoryTotal]
    biggest_spender: MemberOut | None
    biggest_spender_paid_cents: int
    biggest_spender_paid: str


class ActivityOut(BaseModel):
    id: int
    at: datetime
    user_name: str
    is_me: bool
    action: str  # e.g. expense_added, payment_confirmed (see app/routes for the full list)
    summary: str  # human-readable, e.g. "added 'Dinner' 1,200.00 INR, paid by Asha"
