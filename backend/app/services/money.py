"""Pure money helpers for packages: payment status and FIFO coverage of used classes.

- unit price = price / quota_total (per hour or per session, by the course's unit)
- money available for classes = payments - refunds; paid units = that / unit price
- used classes are walked oldest first (FIFO): each is covered by payment until the paid units run
  out; a class can be partly covered, and the rest is carried ("ทบ") by the next payment.
Amounts are kept as Decimal and rounded to 2 dp only for display.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
CENT = Decimal("0.01")


def r2(d: Decimal) -> float:
    return float(d.quantize(CENT, ROUND_HALF_UP))


def unit_price(price: Decimal, quota_total: Decimal) -> Decimal:
    return Decimal(price) / Decimal(quota_total) if Decimal(quota_total) > 0 else ZERO


@dataclass
class PaymentSummary:
    unit_price: Decimal
    paid_total: Decimal
    refunded: Decimal
    outstanding: Decimal
    status: str  # paid | partial | unpaid
    paid_units: Decimal
    used_units: Decimal
    uncovered_units: Decimal
    uncovered_value: Decimal


def summarize(price: Decimal, quota_total: Decimal, paid: Decimal, refunded: Decimal, used: Decimal) -> PaymentSummary:
    price, paid, refunded, used = Decimal(price), Decimal(paid), Decimal(refunded), Decimal(used)
    up = unit_price(price, quota_total)
    outstanding = max(price - paid, ZERO)
    status = "paid" if paid >= price else ("partial" if paid > 0 else "unpaid")
    available = max(paid - refunded, ZERO)
    paid_units = available / up if up > 0 else Decimal(quota_total)  # free package: everything covered
    uncovered = max(used - paid_units, ZERO)
    return PaymentSummary(up, paid, refunded, outstanding, status, paid_units, used, uncovered, uncovered * up)


def fifo(usage: list[tuple[int, object, Decimal]], paid_units: Decimal, up: Decimal) -> list[dict]:
    """usage: (attendance_id, date, units) oldest first -> rows with covered units and state."""
    out, cum = [], ZERO
    for aid, day, units in usage:
        before = cum
        cum += units
        covered = min(max(paid_units - before, ZERO), units)
        state = "paid" if covered >= units else ("partial" if covered > 0 else "unpaid")
        out.append({"attendance_id": aid, "attend_date": day, "units": float(units), "cumulative": float(cum),
                    "value": r2(units * up), "covered_units": float(covered), "state": state})
    return out
