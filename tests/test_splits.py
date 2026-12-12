"""Unit tests for split computation and money helpers."""

from decimal import Decimal

import pytest

from app.services.money import format_cents, to_basis_points, to_cents
from app.services.splits import SplitError, SplitRequest, compute_shares

NAMES = {1: "A", 2: "B", 3: "C", 4: "D"}


def shares(amount, split_type, requests):
    return [s.share_cents for s in compute_shares(amount, split_type, requests, NAMES)]


def test_equal_split_spreads_remainder_by_member_id():
    assert shares(1000, "equal", [SplitRequest(3), SplitRequest(1), SplitRequest(2)]) == [334, 333, 333]


def test_equal_split_single_member():
    assert shares(999, "equal", [SplitRequest(2)]) == [999]


def test_equal_split_one_cent_among_three():
    assert shares(1, "equal", [SplitRequest(1), SplitRequest(2), SplitRequest(3)]) == [1, 0, 0]


def test_exact_split_matches_total():
    reqs = [SplitRequest(1, amount=Decimal("10.50")), SplitRequest(2, amount=Decimal("4.50"))]
    assert shares(1500, "exact", reqs) == [1050, 450]


def test_exact_split_one_cent_short_is_absorbed_by_largest_share():
    reqs = [SplitRequest(i, amount=Decimal("33.33")) for i in (1, 2, 3)]
    result = shares(10000, "exact", reqs)
    assert result == [3334, 3333, 3333] and sum(result) == 10000


def test_exact_split_one_cent_over_is_absorbed():
    reqs = [SplitRequest(1, amount=Decimal("50.01")), SplitRequest(2, amount=Decimal("50.00"))]
    assert shares(10000, "exact", reqs) == [5000, 5000]


def test_exact_split_two_cents_off_is_rejected():
    reqs = [SplitRequest(1, amount=Decimal("49.99")), SplitRequest(2, amount=Decimal("49.99"))]
    with pytest.raises(SplitError, match="add up to 99.98"):
        shares(10000, "exact", reqs)


def test_exact_split_missing_amount():
    with pytest.raises(SplitError, match="enter an amount for B"):
        shares(1000, "exact", [SplitRequest(1, amount=Decimal("10")), SplitRequest(2)])


@pytest.mark.parametrize("bad", ["-1", "0", "0.00"])
def test_exact_split_amount_must_be_positive(bad):
    with pytest.raises(SplitError, match="must be greater than 0"):
        shares(1000, "exact", [SplitRequest(1, amount=Decimal(bad)), SplitRequest(2, amount=Decimal("10"))])


def test_exact_split_too_many_decimals():
    with pytest.raises(SplitError, match="at most 2 decimals"):
        shares(1000, "exact", [SplitRequest(1, amount=Decimal("10.001"))])


def test_percent_split_largest_remainder():
    reqs = [SplitRequest(i, percent=Decimal("33.33")) for i in (1, 2)] + [SplitRequest(3, percent=Decimal("33.34"))]
    result = shares(10000, "percent", reqs)
    assert result == [3333, 3333, 3334] and sum(result) == 10000


def test_percent_split_uneven_cents():
    reqs = [SplitRequest(1, percent=Decimal("50")), SplitRequest(2, percent=Decimal("50"))]
    assert shares(101, "percent", reqs) == [51, 50]


def test_percent_split_three_thirds_with_rounding_tolerance():
    reqs = [SplitRequest(i, percent=Decimal("33.33")) for i in (1, 2, 3)]  # 99.99 is allowed
    result = shares(10000, "percent", reqs)
    assert sum(result) == 10000 and result == [3334, 3333, 3333]


def test_percent_split_keeps_basis_points():
    out = compute_shares(
        5500, "percent", [SplitRequest(1, percent=Decimal("12.5")), SplitRequest(2, percent=Decimal("87.5"))], NAMES
    )
    assert [(s.share_cents, s.percent_bp) for s in out] == [(688, 1250), (4812, 8750)]


def test_percent_split_not_100_is_rejected():
    with pytest.raises(SplitError, match="add up to 90.00"):
        shares(1000, "percent", [SplitRequest(1, percent=Decimal("50")), SplitRequest(2, percent=Decimal("40"))])


def test_percent_split_missing_or_out_of_range():
    with pytest.raises(SplitError, match="enter a percentage for A"):
        shares(1000, "percent", [SplitRequest(1)])
    with pytest.raises(SplitError, match="more than 0 and at most 100"):
        shares(1000, "percent", [SplitRequest(1, percent=Decimal("120"))])
    with pytest.raises(SplitError, match="more than 0 and at most 100"):
        shares(1000, "percent", [SplitRequest(1, percent=Decimal("0")), SplitRequest(2, percent=Decimal("100"))])
    with pytest.raises(SplitError, match="at most 2 decimals"):
        shares(1000, "percent", [SplitRequest(1, percent=Decimal("99.999")), SplitRequest(2, percent=Decimal("0.001"))])


@pytest.mark.parametrize(
    ("amount", "split_type", "requests", "message"),
    [
        (1000, "equal", [], "at least one member"),
        (1000, "equal", [SplitRequest(1), SplitRequest(1)], "only once"),
        (1000, "equal", [SplitRequest(9)], "not members"),
        (0, "equal", [SplitRequest(1)], "greater than 0"),
        (1000, "weird", [SplitRequest(1)], "Unknown split type"),
    ],
)
def test_split_validation_errors(amount, split_type, requests, message):
    with pytest.raises(SplitError, match=message):
        shares(amount, split_type, requests)


def test_money_helpers():
    assert to_cents(Decimal("12.34")) == 1234
    assert to_cents(Decimal("12")) == 1200
    assert to_basis_points(Decimal("12.5")) == 1250
    assert format_cents(25000) == "250.00"
    assert format_cents(-5) == "-0.05"
    assert format_cents(0) == "0.00"
    with pytest.raises(ValueError):
        to_cents(Decimal("0.001"))
