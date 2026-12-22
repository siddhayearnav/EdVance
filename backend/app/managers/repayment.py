"""Repayment plan calculated from the approved loan terms. Pure functions: nothing is stored and no money moves."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from dateutil.relativedelta import relativedelta

PAISA = Decimal("0.01")


def _round(v: Decimal) -> Decimal:
    return v.quantize(PAISA, rounding=ROUND_HALF_UP)


def first_payment_date(approved_on: date, course_start: date | None, course_months: int | None, grace_months: int) -> date:
    """Payments start once the course and the product's moratorium are over, and never before the month after approval."""
    earliest = approved_on + relativedelta(months=1)
    start = approved_on
    if course_start and course_months:
        start = course_start + relativedelta(months=course_months)
    return max(start + relativedelta(months=grace_months), earliest)


def build_repayment_plan(principal: Decimal, annual_rate: Decimal, months: int, first_payment: date) -> dict:
    """Equal monthly payments on a reducing balance. The last payment absorbs the rounding of the others."""
    rate = annual_rate / 1200
    if rate:
        growth = (1 + rate) ** months
        monthly = _round(principal * rate * growth / (growth - 1))
    else:
        monthly = _round(principal / months)

    balance = principal
    installments = []
    for n in range(1, months + 1):
        interest = _round(balance * rate)
        repaid = balance if n == months else monthly - interest
        balance -= repaid
        # Dates are counted from the first one so that month-ends do not drift (31 Jan, 28 Feb, 31 Mar)
        installments.append({"number": n, "due_date": first_payment + relativedelta(months=n - 1), "payment": repaid + interest,
                             "principal": repaid, "interest": interest, "balance": balance})
    total_interest = sum((i["interest"] for i in installments), Decimal(0))
    return {"principal": principal, "interest_rate": annual_rate, "tenure_months": months, "monthly_payment": monthly,
            "total_interest": total_interest, "total_payment": principal + total_interest,
            "first_payment_date": first_payment, "last_payment_date": installments[-1]["due_date"], "installments": installments}
