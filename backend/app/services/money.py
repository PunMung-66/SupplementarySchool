"""Pure money helpers for packages: payment status and FIFO coverage of used classes.

- unit price = price / quota_total (per hour or per session, by the course's unit), shown only:
  money is always price x units / quota_total (multiply first, round to satang at the very end),
  so a package used in full is worth exactly its price (7,000 / 24 hrs x 24 = 7,000.00, never 7,000.08)
- per check-in amounts are cut from the running total (value at units so far - value before), so the
  check-ins of one package add up to the package's value to the satang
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


def value_of(price, quota_total, units) -> Decimal:
    """What `units` of a package are worth, to the satang: price x units / quota (full use = the price)."""
    q = Decimal(quota_total)
    if q <= 0:
        return ZERO
    return (Decimal(price) * Decimal(units) / q).quantize(CENT, ROUND_HALF_UP)


def units_for(price, quota_total, amount) -> Decimal:
    """How many units `amount` pays for (paying the full price covers the whole quota exactly)."""
    p = Decimal(price)
    return Decimal(amount) * Decimal(quota_total) / p if p > 0 else Decimal(quota_total)


def allocate(price, quota_total, usage) -> dict:
    """usage: (key, units) oldest first -> key: amount, cut from the running total so they add up exactly."""
    out, cum, before = {}, ZERO, ZERO
    for key, units in usage:
        cum += Decimal(units)
        now = value_of(price, quota_total, cum)
        out[key] = out.get(key, ZERO) + now - before
        before = now
    return out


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
    paid_units = units_for(price, quota_total, available)  # free package: everything covered
    uncovered = max(used - paid_units, ZERO)
    # what was used but not paid: value of everything used - value of what was paid for
    uncovered_value = max(value_of(price, quota_total, used) - value_of(price, quota_total, min(paid_units, used)), ZERO) \
        if uncovered > 0 else ZERO
    return PaymentSummary(up, paid, refunded, outstanding, status, paid_units, used, uncovered, uncovered_value)


def fifo(usage: list[tuple[int, object, Decimal]], paid_units: Decimal, price, quota_total) -> list[dict]:
    """usage: (attendance_id, date, units) oldest first -> rows with covered units and state."""
    out, cum = [], ZERO
    values = allocate(price, quota_total, [(aid, units) for aid, _, units in usage])
    for aid, day, units in usage:
        before = cum
        cum += units
        covered = min(max(paid_units - before, ZERO), units)
        state = "paid" if covered >= units else ("partial" if covered > 0 else "unpaid")
        out.append({"attendance_id": aid, "attend_date": day, "units": float(units), "cumulative": float(cum),
                    "value": r2(values[aid]), "covered_units": float(covered), "state": state})
    return out
