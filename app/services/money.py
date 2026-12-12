"""Conversions between decimal amounts and integer cents / basis points."""

from decimal import Decimal


def to_cents(value: Decimal) -> int:
    """Convert a decimal amount with at most 2 decimals to integer cents."""
    scaled = Decimal(value) * 100
    if scaled != scaled.to_integral_value():
        raise ValueError(f"{value} has more than 2 decimal places")
    return int(scaled)


def to_basis_points(percent: Decimal) -> int:
    """Convert a percentage with at most 2 decimals to basis points (1% = 100 bp)."""
    return to_cents(percent)


def format_cents(cents: int) -> str:
    """Format integer cents for display: 25000 -> '250.00', -5 -> '-0.05'."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


def format_basis_points(bp: int) -> str:
    """Format basis points as a percentage string: 3333 -> '33.33'."""
    return format_cents(bp)
