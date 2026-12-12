"""One definition for every figure that more than one dashboard shows.

Each dashboard used to compute its own receivables total, overdue days, cash
position and severity words, so the same business fact read differently from
page to page. A metric that two pages show lives here (or in `finance_days`,
which owns DSO / DPO and the open invoice balance) and both pages call it.
"""

from __future__ import annotations

from datetime import date, timedelta

import frappe
from frappe.query_builder.functions import Coalesce, Sum
from frappe.utils import getdate
from pypika import Case

from nakhoda.intelligence.permissions import permitted_companies

# ERPNext has no term-deposit `account_type`, so a fixed deposit is an account
# whose name starts with this (case-insensitive). Cash "incl. FDs" is every
# Bank + Cash + FD account; liquid cash is the same minus the FDs.
FD_PREFIX = "fixed deposit"

# Label beside every "average days overdue" figure (Finance AR / AP, Risk).
AVG_OVERDUE_BASIS = "Average days past due on open overdue invoices, weighted by amount owed"

# Label for a runway figure: the same wording wherever runway is shown.
LIQUID_CASH_BASIS = "Liquid cash: bank + cash accounts, fixed deposits excluded"
TOTAL_CASH_BASIS = "Total cash: bank + cash accounts + fixed deposits"

# Beside every customer count that is not "all of them": the two populations differ by design.
CUSTOMERS_TOTAL_LABEL = "Enabled customers on file, whether or not they were invoiced"


def customers_active_label(start, end) -> str:
    """Label for customers who bought in a window: distinct customers on a (non-return) invoice."""
    return f"Customers invoiced {getdate(start):%Y-%m-%d} to {getdate(end):%Y-%m-%d}, credit notes excluded"


# The wire vocabulary is the one the dashboards render (`utils/status.ts`):
# critical > high > medium > low, and "none" for nothing to flag.
SEVERITIES = ("critical", "high", "medium", "low", "none")

_SEVERITY_ALIASES = {
    "severe": "critical", "urgent": "critical", "red": "critical",
    "orange": "high", "error": "high", "bad": "high",
    "warn": "medium", "warning": "medium", "watch": "medium", "amber": "medium",
    "moderate": "medium", "yellow": "medium",
    "info": "low", "minor": "low",
    "ok": "none", "good": "none", "green": "none", "normal": "none", "healthy": "none",
}


def label_items(rows: list[dict]) -> list[dict]:
    """Add `item_label` to rows: the item name, with the code appended when two different
    items in the list share a name (Glycerine, Liquid Glucose), so no two rows read alike."""
    from collections import Counter

    seen = Counter(r.get("item_name") for r in rows)
    for r in rows:
        name = r.get("item_name") or r.get("item_code")
        r["item_label"] = f"{name} ({r['item_code']})" if seen[r.get("item_name")] > 1 and r.get("item_code") else name
    return rows


def fmt_count(n) -> str:
    """A whole number with thousands separators ("3,763"), for any count inside sentence text."""
    return f"{round(float(n or 0)):,}"


def normalize_severity(value) -> str:
    """Any server spelling (case-insensitive, RAG colours, warn/watch) to one of `SEVERITIES`."""
    s = str(value or "").strip().lower()
    if s in SEVERITIES:
        return s
    return _SEVERITY_ALIASES.get(s, "none")


def risk_severity(score) -> str:
    """Severity of a 0-100 risk score (higher is worse): the bands behind the Risk page's Low/Medium/High/Critical."""
    score = float(score or 0)
    if score <= 25:
        return "low"
    if score <= 50:
        return "medium"
    if score <= 75:
        return "high"
    return "critical"


def health_severity(score) -> str:
    """Severity of a 0-100 health score (higher is better): 80+ needs no flag, below 20 is critical."""
    score = float(score or 0)
    if score >= 80:
        return "none"
    if score >= 60:
        return "low"
    if score >= 40:
        return "medium"
    if score >= 20:
        return "high"
    return "critical"


def cash_runway_severity(liquid_cash, runway_months) -> str:
    """Severity of cash runway, judged on liquid cash (bank + cash, FDs excluded).

    Overdrawn is critical whatever the burn. `runway_months` None means no net
    burn (cash positive), which raises nothing. The 3 / 6 / 12 month cuts are the
    ones the Planning health score uses for liquidity.
    """
    if float(liquid_cash or 0) <= 0:
        return "critical"
    if runway_months is None:
        return "none"
    runway_months = float(runway_months)
    if runway_months < 3:
        return "critical"
    if runway_months < 6:
        return "high"
    if runway_months < 12:
        return "medium"
    return "none"


def open_balance_stats(company: str | None, doctype: str) -> dict:
    """Open Sales Invoice (receivable) or Purchase Invoice (payable) book, today, in base currency.

    ``{total, invoice_count, overdue_total, avg_days_overdue}``. Open means
    submitted with a positive `outstanding_amount`, so a credit note's negative
    balance never nets against it (the same population `finance_days`
    uses). `avg_days_overdue` is the outstanding-weighted mean of days past due
    over the open invoices that are actually past due (None when none are): a
    large late invoice counts for more than a small one, and settled or
    not-yet-due invoices do not dilute it. Receivables, payables and Risk all
    read this, so they cannot disagree.
    """
    companies = permitted_companies({"company": company})
    inv = frappe.qb.DocType(doctype)
    rows = (
        frappe.qb.from_(inv)
        .select(inv.outstanding_amount * inv.conversion_rate, inv.due_date)
        .where((inv.company.isin(companies)) & (inv.docstatus == 1) & (inv.outstanding_amount > 0))
        .run()
    )
    today = getdate()
    total = overdue_total = weighted = 0.0
    for amount, due in rows:
        amount = float(amount or 0)
        total += amount
        days = (today - getdate(due)).days if due else 0
        if days > 0:
            overdue_total += amount
            weighted += amount * days
    return {
        "total": total,
        "invoice_count": len(rows),
        "overdue_total": overdue_total,
        "avg_days_overdue": round(weighted / overdue_total, 1) if overdue_total else None,
    }


def dso(company: str | None, doctype: str = "Sales Invoice") -> dict:
    """THE DSO every dashboard shows: ``{days, balance, avg_daily_billing, window_start, window_end, basis}``.

    Open invoice balance today over average daily billing across the trailing 12
    months (not the page's date filter, so Revenue, Finance, Risk and Planning
    print the same figure). `days` is rounded to one decimal here, once; callers
    show it as is. ``days`` is None when there is no billing to divide by.
    """
    from nakhoda.intelligence.finance_days import days_outstanding_detail
    from nakhoda.intelligence.utils import date_filter_bounds

    start, end = date_filter_bounds("12m")
    d = days_outstanding_detail(company, doctype, start, end)
    if not d:
        return {"days": None, "balance": 0.0, "avg_daily_billing": 0.0, "window_start": None, "window_end": None,
                "basis": "No billing in the trailing 12 months"}
    d["days"] = round(d["days"], 1)
    d["basis"] = (
        f"Open invoices today / average daily billing, {d['window_start']} to {d['window_end']} (trailing 12 months)"
    )
    return d


def revenue_growth(sales: dict | None = None, company: str | None = None) -> dict:
    """THE revenue growth every page leads with: ``{value, basis}``.

    Trailing 12 months against the 12 before, so it does not move with a page's date
    filter. Read from a Revenue payload when given one, else computed on the same
    footing (submitted Sales Invoices, credit notes netted, tax excluded, base currency).
    The partial-month MoM / YoY figures stay in the Revenue payload under their own
    `*_basis` labels; they compare a part-month and must not stand beside this one
    without it.
    """
    if sales:
        t12 = (sales.get("summary") or {}).get("trailing_12m") or (sales.get("comparisons") or {}).get("trailing_12m") or {}
        return {"value": t12.get("growth_pct"), "basis": t12.get("basis")}

    today = date.today()  # the Revenue payload's own clock, so the two never straddle midnight differently
    start, prior_start = today - timedelta(days=364), today - timedelta(days=729)
    inv = frappe.qb.DocType("Sales Invoice")
    in_current = inv.posting_date >= start
    current, prior = (
        frappe.qb.from_(inv)
        .select(
            Coalesce(Sum(Case().when(in_current, inv.base_net_total).else_(0)), 0),
            Coalesce(Sum(Case().when(in_current, 0).else_(inv.base_net_total)), 0),
        )
        .where(
            (inv.company.isin(permitted_companies({"company": company})))
            & (inv.docstatus == 1)
            & inv.posting_date.between(prior_start, today)
        )
        .run()[0]
    )
    return {
        "value": round((current - prior) / prior * 100, 1) if prior and prior > 0 else None,
        "basis": f"{start:%Y-%m-%d} to {today:%Y-%m-%d} vs {prior_start:%Y-%m-%d} to {start - timedelta(days=1):%Y-%m-%d}",
    }


def _period_inventory_valuation(start, end) -> tuple[list[dict], int]:
    """Daily closing valuation, time-weighted over the same inclusive window as COGS."""
    import ibis

    from nakhoda.intelligence.ibis_source import company_filter, default_company, t

    sle = company_filter(t("Stock Ledger Entry"), default_company())
    sle = sle.filter((sle.is_cancelled == 0) & (sle.posting_date <= end))
    end = getdate(end)
    if start is None:
        first = sle.aggregate(first=sle.posting_date.min()).execute().iloc[0]["first"]
        start = getdate(first) if first is not None and first == first else end
    else:
        start = getdate(start)
    days = max((end - start).days + 1, 1)
    # An opening balance contributes every day; later changes contribute from their posting day.
    weight = ibis.ifelse(
        sle.posting_date < start, days,
        ibis.literal(end).cast("date").delta(sle.posting_date.cast("date"), unit="day") + 1,
    )
    sold = (
        (sle.posting_date >= start)
        & sle.voucher_type.isin(["Delivery Note", "Sales Invoice"])
        & (sle.stock_value_difference < 0)
    )
    item = t("Item")
    rows = (
        sle.left_join(item, sle.item_code == item.name)
        .group_by(item_group=item.item_group.fill_null("Uncategorized"))
        .aggregate(
            cogs=ibis.ifelse(sold, -sle.stock_value_difference, 0).sum(),
            average_inventory=(sle.stock_value_difference * weight).sum() / days,
            current_inventory=sle.stock_value_difference.sum(),
        )
        .execute()
        .to_dict("records")
    )
    return rows, days


def inventory_turnover(start, end, days: int) -> dict:
    """Annualised COGS / daily-average period valuation, shared by Inventory and Executive.

    SLE value changes reconstruct closing valuation on every calendar day, including
    days without movements. Zero/negative/missing average valuation has no defined turns.
    ``current_inventory`` remains the display key for closing stock at the period end.
    """
    rows, window_days = _period_inventory_valuation(start, end)
    cogs = sum(float(r["cogs"] or 0) for r in rows)
    average_inventory = sum(float(r["average_inventory"] or 0) for r in rows)
    current_inventory = sum(float(r["current_inventory"] or 0) for r in rows)
    ratio = cogs / average_inventory * (365 / window_days) if average_inventory > 0 else None
    return {
        "cogs": cogs,
        "average_inventory": average_inventory,
        "current_inventory": current_inventory,
        "turnover_ratio": ratio,
        "days_sales_inventory": window_days * average_inventory / cogs if average_inventory > 0 and cogs > 0 else None,
        "window_days": window_days,
        "by_item_group": rows,
        "window_label": f"{getdate(start):%Y-%m-%d} to {getdate(end):%Y-%m-%d}" if start else f"all time to {getdate(end):%Y-%m-%d}",
        "basis": "Annualised: period COGS / average daily closing stock valuation in the same window; DSI = 365 / turns",
    }
