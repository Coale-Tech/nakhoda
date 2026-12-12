"""Open invoice balances and DSO / DPO: one definition for every Finance Intelligence tab."""

from datetime import timedelta

import frappe
from frappe.query_builder.functions import Coalesce, Max, Min, Sum
from frappe.utils import getdate
from pypika import Case

from nakhoda.intelligence.permissions import permitted_companies


def open_invoice_balances(company: str, doctype: str, dates: list) -> list[float]:
    """Open Sales Invoice (receivable) or Purchase Invoice (payable) balance on each of `dates`
    (None means today; later dates clamp to today), in the order given.

    Today it is the invoices' own `outstanding_amount`, which is what the aging
    buckets add up to. A past date is rebuilt from the Payment Ledger (invoice
    entries less payments posted up to that date), per invoice and only where
    still owed -- the same figure, because the two agree to the paisa today. All
    past dates share one ledger scan: a series of month-ends costs one query, not
    one per month. Open invoices rather than the GL control accounts: a payroll or
    advance account typed Payable, or an unapplied advance, would otherwise net
    against the trade balance and disagree with the aging tabs.
    """
    today = getdate()
    days = [min(getdate(d), today) if d else today for d in dates]
    past = sorted({d for d in days if d < today})
    balance = {}
    # Raises PermissionError for a company the caller may not report on.
    companies = permitted_companies({"company": company})
    if today in days:
        t = frappe.qb.DocType(doctype)
        balance[today] = float(
            frappe.qb.from_(t)
            .select(Coalesce(Sum(t.outstanding_amount * t.conversion_rate), 0))
            .where(
                (t.company.isin(companies))
                & (t.docstatus == 1)
                & (t.posting_date <= today)
                & (t.outstanding_amount > 0)
            )
            .run()[0][0]
        )
    if past:
        ple = frappe.qb.DocType("Payment Ledger Entry")
        rows = (
            frappe.qb.from_(ple)
            .select(*[Sum(Case().when(ple.posting_date <= d, ple.amount).else_(0)) for d in past])
            .where(
                (ple.company.isin(companies))
                & (ple.delinked == 0)
                & (ple.against_voucher_type == doctype)
                & (ple.posting_date <= past[-1])
            )
            .groupby(ple.against_voucher_no)
            .run()
        )
        # Invoice entries are positive and payments / returns negative for both doctypes.
        for i, d in enumerate(past):
            balance[d] = sum(owed for row in rows if (owed := float(row[i] or 0)) > 0.005)
    return [balance[d] for d in days]


def days_outstanding(company: str, doctype: str, start=None, end=None) -> float | None:
    """DSO / DPO in days, or None when there is no billing to divide by. See `days_outstanding_detail`."""
    detail = days_outstanding_detail(company, doctype, start, end)
    return detail["days"] if detail else None


def days_outstanding_detail(company: str, doctype: str, start=None, end=None) -> dict | None:
    """``{days, balance, avg_daily_billing, window_start, window_end}`` for Sales
    Invoice (DSO) or Purchase Invoice (DPO): open invoice balance on `end` /
    average daily billing. Every dashboard that shows DSO / DPO reads this one
    function, so two pages given the same window cannot disagree.

    Billing runs from `start` (default: the 90 days) to the last posted invoice
    on or before `end` (default: today), not to `end` itself: when the ledger lags
    the calendar, a window ending on `end` counts empty days. The window never
    starts before the first invoice, so "all time" is not diluted by the years
    before the books began.
    """
    end = min(getdate(end), getdate()) if end else getdate()
    companies = permitted_companies({"company": company})
    t = frappe.qb.DocType(doctype)
    base = frappe.qb.from_(t).where((t.company.isin(companies)) & (t.docstatus == 1) & (t.posting_date <= end))
    last, earliest = base.select(Max(t.posting_date), Min(t.posting_date)).run()[0]
    if not last:
        return None
    last = getdate(last)
    first = max(getdate(start), getdate(earliest)) if start else last - timedelta(days=89)
    if first > last:
        return None
    billed = base.select(Coalesce(Sum(t.base_grand_total), 0)).where(t.posting_date.between(first, last)).run()[0][0]
    if not billed or billed <= 0:
        return None
    avg_daily = float(billed) / ((last - first).days + 1)
    balance = open_invoice_balances(company, doctype, [end])[0]
    return {
        "days": balance / avg_daily,
        "balance": balance,
        "avg_daily_billing": avg_daily,
        "window_start": str(first),
        "window_end": str(last),
    }
