from __future__ import annotations

# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Sales Intelligence -- Ibis-native rewrite.

Was a `BaseMLModel` subclass that ran ~10 pandas-heavy sub-analyses on
~50,000-row DataFrames materialised in the web worker (24 months of
Sales Invoices), then cached the result in Redis and pre-warmed it via
the scheduler. On Frappe Cloud the work-horse's ``fork()`` segfaulted
(see ``nakhoda.intelligence.ibis_source`` for the long version).

Every sub-analysis is now a small Ibis expression that compiles to one
SQL statement and runs inside MariaDB. Each returns at most a few
hundred rows, which the Python side reshapes into the dict the Revenue
dashboard already consumes. No cache, no background job, no fork.

`BaseMLModel` is not used (it is being deleted centrally after every
domain lands). The class wrapper is gone too -- the public surface is a
small set of module-level functions returning the same shapes the
frontend already destructures. The aggregate ``train()`` / ``predict()``
shape the old class returned is still produced by ``run_sales_intelligence``
and ``get_sales_intelligence`` for backward compatibility.
"""

from datetime import date, datetime, timedelta
from typing import Any

import ibis

from nakhoda.intelligence.ibis_source import base_currency, cached_gp_lines, company_filter, default_company, t
from nakhoda.intelligence.tab_briefs import money
from nakhoda.intelligence.finance_days import open_invoice_balances
from nakhoda.intelligence.shared_metrics import customers_active_label, dso as shared_dso, revenue_growth
from nakhoda.intelligence.utils import date_filter_bounds, parse_date_filter
from nakhoda.intelligence.inventory_intelligence import DemandForecasting
from nakhoda.intelligence.sales_forecasting import _is_partial, get_sales_forecast

# Every revenue figure in this payload is tax-exclusive (base_net_total /
# base_net_amount), in the company base currency. Revenue and gross margin are
# net of Sales Return credit notes (like ERPNext's Gross Profit report); order
# and customer counts cover non-return invoices only. Receivables / DSO are the
# one deliberate exception.
REVENUE_BASIS = "net_of_tax"


def _base_currency(company: str | None) -> str:
    return base_currency(company or default_company())


def iso_week_label(day: ibis.Value) -> ibis.Value:
    """`YYYY-Www` ISO-8601 week, identical text on MariaDB and DuckDB."""
    thursday = day + (3 - day.day_of_week.index()).as_interval("D")
    week = ((thursday.day_of_year() - 1) // 7 + 1).cast("string").lpad(2, "0")
    return thursday.year().cast("string") + "-W" + week


def calculate_revenue_metrics(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Total revenue, AOV, customer frequency, daily/weekly/monthly series.

    All three series are aggregated inside MariaDB; the post-aggregate
    size is at most ~365 rows for daily, ~52 for weekly, ~24 for monthly.
    """
    si = company_filter(t("Sales Invoice"), company or default_company()).filter(
        t("Sales Invoice").docstatus == 1
    )
    start, end = parse_date_filter(date_filter)
    if start is not None:
        si = si.filter(si.posting_date >= start.date())
    # Respect the window end too. Dropping it (the old `start, _ =` form)
    # counted every invoice from `start` through today, so for any window
    # ending before today (custom ranges, past presets) the revenue-side
    # headline — total_revenue, transactions, AOV and unique_customers —
    # was inflated and diverged from the customer-side counts, which use
    # `between(start, end)`. Presets return end=today, so this is a no-op there.
    if end is not None:
        si = si.filter(si.posting_date <= end.date())

    overall_df = si.aggregate(
        total_revenue=si.base_net_total.sum(),
        total_transactions=si.count(where=si.is_return == 0),
        unique_customers=si.customer.nunique(where=si.is_return == 0),
        last_posting=si.posting_date.max(),
    ).execute()
    overall = overall_df.iloc[0]
    total_revenue = float(overall["total_revenue"] or 0)
    total_transactions = int(overall["total_transactions"] or 0)
    unique_customers = int(overall["unique_customers"] or 0)
    avg_order_value = round(total_revenue / total_transactions, 2) if total_transactions else 0

    # Daily series (last 30 days of the actual data, not the filter window end).
    # Using `end` (which equals today for the 12m preset) makes the daily window
    # start at today-30, which is past the last invoice when data has a lag
    # (e.g. max invoice date Sep 14 → daily_cutoff Sep 22 → zero rows).
    # `calculate_comparisons` already solves this with the same pattern.
    import pandas as _pd
    _max_row = overall["last_posting"]
    if _max_row is not None and not _pd.isna(_max_row):
        anchor = _pd.Timestamp(_max_row).to_pydatetime()
    else:
        anchor = end or datetime.now()
    daily_cutoff = (anchor - timedelta(days=30)).date()
    si_daily = si.filter(si.posting_date >= daily_cutoff)
    daily_df = (
        si_daily.group_by(si_daily.posting_date)
        .aggregate(
            revenue=si_daily.base_net_total.sum(),
            transactions=si_daily.count(where=si_daily.is_return == 0),
        )
        .order_by("posting_date")
        .execute()
    )
    daily_sales: list[dict[str, Any]] = [
        {
            "date": str(r["posting_date"]),
            "revenue": float(r["revenue"] or 0),
            "transactions": int(r["transactions"] or 0),
        }
        for _, r in daily_df.iterrows()
    ]

    # Weekly series (ISO week, last 12 weeks of the window).
    # Same text as MariaDB's `%x-W%v`; DuckDB's `%x` is a locale date, so the ISO
    # year/week are built from the week's Thursday instead of a format string.
    si_weekly = si.mutate(year_week=iso_week_label(si.posting_date)).filter(
        si.posting_date >= (anchor - timedelta(weeks=12)).date()
    )
    weekly_df = (
        si_weekly.group_by(["year_week"])
        .aggregate(
            revenue=si_weekly.base_net_total.sum(),
            transactions=si_weekly.count(where=si_weekly.is_return == 0),
        )
        .order_by("year_week")
        .execute()
    )
    weekly_sales: list[dict[str, Any]] = [
        {
            "year_week": r["year_week"],
            "revenue": float(r["revenue"] or 0),
            "transactions": int(r["transactions"] or 0),
        }
        for _, r in weekly_df.iterrows()
    ]

    # Monthly series (last 24 months).
    si_monthly = si.mutate(period=si.posting_date.strftime("%Y-%m"))
    monthly_df = (
        si_monthly.group_by("period")
        .aggregate(
            revenue=si_monthly.base_net_total.sum(),
            transactions=si_monthly.count(where=si_monthly.is_return == 0),
            unique_customers=si_monthly.customer.nunique(where=si_monthly.is_return == 0),
        )
        .order_by("period")
        .execute()
    )
    monthly_sales: list[dict[str, Any]] = [
        {
            "period": r["period"],
            "revenue": float(r["revenue"] or 0),
            "transactions": int(r["transactions"] or 0),
            "unique_customers": int(r["unique_customers"] or 0),
            "is_partial": _is_partial(r["period"], start, end),
        }
        for _, r in monthly_df.iterrows()
    ]

    # Line-level GP: fetch once via cached_gp_lines; group in pandas for
    # daily / weekly / monthly windows. Replaces 3 separate SI×SII×DN×SLE
    # join executions with one shared materialisation per compute call.
    gp_frame = cached_gp_lines(start, end, company or default_company(), include_returns=True)

    def _merge_gp(series: list[dict[str, Any]], gp_map: dict[str, tuple[float, float]], key: str) -> None:
        for row in series:
            cost, gp = gp_map.get(row[key], (0.0, 0.0))
            row["cost_of_sales"] = round(cost, 2)
            row["gross_profit"] = round(gp, 2)

    # Daily GP (last 30 days of window).
    _gp_daily = gp_frame[gp_frame["posting_date"] >= daily_cutoff].groupby("posting_date")[
        ["line_cogs", "gross_profit"]
    ].sum()
    gp_daily = {
        str(d): (float(row["line_cogs"]), float(row["gross_profit"]))
        for d, row in _gp_daily.iterrows()
    }
    _merge_gp(daily_sales, gp_daily, "date")

    # Weekly GP (last 12 weeks of window).
    _weekly_cutoff = (anchor - timedelta(weeks=12)).date()
    _gp_weekly = gp_frame[gp_frame["posting_date"] >= _weekly_cutoff].groupby("year_week")[
        ["line_cogs", "gross_profit"]
    ].sum()
    gp_weekly = {
        yw: (float(row["line_cogs"]), float(row["gross_profit"]))
        for yw, row in _gp_weekly.iterrows()
    }
    _merge_gp(weekly_sales, gp_weekly, "year_week")

    # Monthly GP (full window).
    _gp_monthly = gp_frame.groupby("period")[["line_cogs", "gross_profit"]].sum()
    gp_monthly = {
        p: (float(row["line_cogs"]), float(row["gross_profit"]))
        for p, row in _gp_monthly.iterrows()
    }
    _merge_gp(monthly_sales, gp_monthly, "period")

    # Mean gap between consecutive order *days* per customer. Telescoping, the
    # sum of a customer's gaps is last - first, so mean gap =
    # sum(span) / sum(order_days - 1). Order days are distinct posting dates:
    # several invoices on one day are one order occasion, not a 0-day gap that
    # drags the average down.
    per_customer_df = (
        si.filter(si.is_return == 0).group_by(si.customer)
        .aggregate(
            first_sale=si.posting_date.min(),
            last_sale=si.posting_date.max(),
            order_count=si.posting_date.nunique(),
        )
        .execute()
    )
    repeat = per_customer_df[per_customer_df["order_count"] > 1]
    if len(repeat) > 0:
        repeat = repeat.copy()
        # With the PyArrow execute path these are object-dtype date/datetime
        # objects, not datetime64, so .dt.days is unavailable.
        repeat["days_span"] = (repeat["last_sale"] - repeat["first_sale"]).apply(lambda x: x.days)
        total_days = float(repeat["days_span"].sum())
        total_orders_minus_1 = float((repeat["order_count"] - 1).sum())
        avg_days_between_orders = round(
            total_days / total_orders_minus_1, 1
        ) if total_orders_minus_1 > 0 else 0
    else:
        avg_days_between_orders = 0

    return {
        "total_revenue": total_revenue,
        "total_transactions": total_transactions,
        "avg_order_value": avg_order_value,
        "avg_days_between_orders": avg_days_between_orders,
        "unique_customers": unique_customers,
        "daily_sales": daily_sales,
        "weekly_sales": weekly_sales,
        "monthly_sales": monthly_sales,
    }


def calculate_payment_mix(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Cash (settled, due on the posting date) vs Credit (credit terms, or still open).

    `outstanding_amount` and `grand_total` are computed via two
    conditional aggregate measures in one query; the bucket split is
    built in SQL, not in Python.
    """
    si = company_filter(t("Sales Invoice"), company or default_company()).filter(
        t("Sales Invoice").docstatus == 1
    ).filter(t("Sales Invoice").is_return == 0)
    start, end = parse_date_filter(date_filter)
    if start is not None:
        si = si.filter(si.posting_date >= start.date())
    if end is not None:
        si = si.filter(si.posting_date <= end.date())

    # Split on the net-of-tax base. An invoice due after its posting date is a
    # credit sale even once paid. Credit notes net against the bucket of the
    # invoice they return (below), so cash_total + credit_total equals
    # summary.total_revenue (net sales).
    is_cash = (si.outstanding_amount == 0) & (si.due_date <= si.posting_date)
    overall_df = si.aggregate(
        total=si.base_net_total.sum(),
        cash_total=ibis.ifelse(is_cash, si.base_net_total, 0).sum(),
        credit_total=ibis.ifelse(is_cash, 0, si.base_net_total).sum(),
        last_posting=si.posting_date.max(),
    ).execute().iloc[0]
    total = float(overall_df["total"] or 0)
    cash_total = float(overall_df["cash_total"] or 0)
    credit_total = float(overall_df["credit_total"] or 0)

    ret = company_filter(t("Sales Invoice"), company or default_company()).filter(
        t("Sales Invoice").docstatus == 1
    ).filter(t("Sales Invoice").is_return == 1)
    if start is not None:
        ret = ret.filter(ret.posting_date >= start.date())
    if end is not None:
        ret = ret.filter(ret.posting_date <= end.date())
    ret_df = ret.select(against=ret.return_against, amount=ret.base_net_total).execute()
    returns_total = float(ret_df["amount"].fillna(0).sum()) if not ret_df.empty else 0.0
    if not ret_df.empty:
        orig = t("Sales Invoice")
        orig_df = orig.filter(orig.name.isin(list(ret_df["against"].dropna().unique()))).select(
            name=orig.name, cash=(orig.outstanding_amount == 0) & (orig.due_date <= orig.posting_date)
        ).execute()
        cash_of = dict(zip(orig_df["name"], orig_df["cash"], strict=True))
        for against, amount in zip(ret_df["against"], ret_df["amount"], strict=True):
            # A return whose original invoice is outside the data counts as credit.
            if cash_of.get(against):
                cash_total += float(amount or 0)
            else:
                credit_total += float(amount or 0)
    total = cash_total + credit_total

    cash_ratio = round(cash_total / total * 100, 1) if total > 0 else 0
    credit_ratio = round(credit_total / total * 100, 1) if total > 0 else 0

    # Daily mix: anchor to the latest invoice, not to `end` (which equals today
    # for the 12m preset). When the ledger has a posting lag (e.g. last invoice
    # 2026-09-14, today 2026-10-26), using `end` shifts the 30-day window past
    # the last invoice and returns zero rows. Same pattern as calculate_revenue_metrics.
    import pandas as _pd
    _max_row = overall_df["last_posting"]
    if _max_row is not None and not _pd.isna(_max_row):
        _anchor = _pd.Timestamp(_max_row).to_pydatetime()
    else:
        _anchor = end or datetime.now()
    daily_cutoff = (_anchor - timedelta(days=30)).date()
    si_daily = si.filter(si.posting_date >= daily_cutoff)
    is_cash_daily = (si_daily.outstanding_amount == 0) & (si_daily.due_date <= si_daily.posting_date)
    daily_df = (
        si_daily.group_by(si_daily.posting_date)
        .aggregate(
            Cash=ibis.ifelse(is_cash_daily, si_daily.base_net_total, 0).sum(),
            Credit=ibis.ifelse(is_cash_daily, 0, si_daily.base_net_total).sum(),
        )
        .order_by("posting_date")
        .execute()
    )
    daily_mix: list[dict[str, Any]] = []
    for _, r in daily_df.iterrows():
        cash = float(r["Cash"] or 0)
        credit = float(r["Credit"] or 0)
        total_d = cash + credit
        pd = r["posting_date"]
        sale_date = pd.date().isoformat() if hasattr(pd, "date") else str(pd)[:10]
        daily_mix.append(
            {
                "sale_date": sale_date,
                "Cash": cash,
                "Credit": credit,
                "total": total_d,
                "cash_pct": round(cash / total_d * 100, 1) if total_d > 0 else 0,
            }
        )

    today = datetime.now().date().isoformat()
    today_total = next((d["total"] for d in daily_mix if d["sale_date"] == today), 0)
    today_cash = next((d["Cash"] for d in daily_mix if d["sale_date"] == today), 0)
    today_cash_pct = round(today_cash / today_total * 100, 1) if today_total > 0 else 0

    return {
        "cash_ratio": cash_ratio,
        "credit_ratio": credit_ratio,
        "cash_total": cash_total,
        "credit_total": credit_total,
        "returns_total": returns_total,
        "today_cash_pct": today_cash_pct,
        "today_total": today_total,
        "daily_mix": daily_mix,
    }


def analyze_sales_reps(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Per-sales-person performance via the `Sales Team` child table.

    ERPNext attributes a Sales Invoice to whoever actually sold it through
    the `Sales Team` child table: `allocated_amount` is that rep's share of
    the invoice (a sale can be split across reps), `incentives` is a real
    per-rep figure. The previous version grouped by `Sales Invoice.owner`
    -- the Frappe document *creator*, e.g. an accounts/billing mailbox that
    keys invoices into the system -- a different person from whoever sold
    the order. On this site that made "billing@jkmchemtrade.com" (1,452
    invoices) the #1 "sales rep" and never surfaced any of the 6 real
    Sales Person records (Milan Mavani, Khushboo, Roja, ...) at all.
    On this site the `Sales Team` child table itself is unreliable at the
    row level: 2,220 of 2,229 invoices in a trailing-12m sample have an
    `allocated_amount` sum that does not reconcile to the invoice's
    `grand_total` (stale carry-over amounts on credit notes, partial/
    rounded splits, zeroed rows) -- so summing it, while still the best
    available per-rep signal, understates true revenue by ~14%
    (₹157.4M allocated vs ₹182.1M invoiced in that sample). Rather than
    guess a reallocation, `unattributed_revenue` reports the shortfall
    directly, mirroring the `uncosted_revenue` transparency pattern in
    `analyze_margins` below.
    """
    # Credit notes stay in: they carry a negative Sales Team allocation, and the
    # Revenue total is net of them, so the reps only add up to that total when
    # both sides are net. Orders and customers below count sales, not returns.
    si = company_filter(t("Sales Invoice"), company or default_company()).filter(
        t("Sales Invoice").docstatus == 1
    )
    start, end = parse_date_filter(date_filter)
    if start is not None:
        si = si.filter(si.posting_date >= start.date())
    if end is not None:
        si = si.filter(si.posting_date <= end.date())

    total_invoice_revenue = float(si.base_net_total.sum().execute() or 0)

    si_p = si.select(
        invoice=si["name"], customer=si.customer, is_return=si.is_return,
        period=si.posting_date.strftime("%Y-%m"),
    )

    team = t("Sales Team")
    team_p = team.filter(team.parenttype == "Sales Invoice").select(
        parent=team.parent,
        sales_person=team.sales_person,
        allocated_amount=team.allocated_amount.fill_null(0),
        incentives=team.incentives.fill_null(0),
    )

    expr = (
        si_p.inner_join(team_p, team_p.parent == si_p.invoice)
        .group_by(team_p.sales_person)
        .aggregate(
            total_revenue=team_p.allocated_amount.sum(),
            total_incentives=team_p.incentives.sum(),
            total_orders=si_p.invoice.nunique(where=si_p.is_return == 0),
            unique_customers=si_p.customer.nunique(where=si_p.is_return == 0),
        )
        .order_by(ibis.desc("total_revenue"), "sales_person")
    )
    df = expr.execute()

    # Per-invoice GP from the cached SI×SII×DN×SLE frame.
    _gp_frame = cached_gp_lines(start, end, company or default_company())
    inv_gp_df = (
        _gp_frame.groupby("parent")
        .agg(
            invoice_gp=("gross_profit", "sum"),
            net_total=("base_net_total", "max"),
        )
        .reset_index()
        .rename(columns={"parent": "invoice"})
    )
    total_gp = float(inv_gp_df["invoice_gp"].astype(float).sum()) if not inv_gp_df.empty else 0.0
    if df.empty:
        return {
            "reps": [],
            "top_performer": None,
            "total_reps": 0,
            "total_team_revenue": 0,
            "total_revenue": round(total_invoice_revenue, 2),
            "revenue_basis": "Net of credit notes: reps + unattributed = the Revenue total",
            "unattributed_revenue": round(total_invoice_revenue, 2),
            "unattributed_revenue_pct": 100.0 if total_invoice_revenue > 0 else 0,
            "unattributed_gross_profit": round(total_gp, 2),
        }
    team_df = team_p.execute()
    gp_by_rep: dict[str, float] = {}
    if not inv_gp_df.empty and not team_df.empty:
        m = team_df.merge(inv_gp_df, left_on="parent", right_on="invoice", how="inner")
        nt = m["net_total"].astype(float)
        frac = (m["allocated_amount"].astype(float) / nt).where(nt != 0, 0.0)
        m["rep_gp"] = m["invoice_gp"].astype(float).fillna(0.0) * frac
        gp_by_rep = m.groupby("sales_person")["rep_gp"].sum().to_dict()

    monthly = (
        si_p.inner_join(team_p, team_p.parent == si_p.invoice)
        .group_by(team_p.sales_person, si_p.period)
        .aggregate(revenue=team_p.allocated_amount.sum())
        .execute()
    )
    import pandas as pd

    first_month = start.strftime("%Y-%m") if start else monthly["period"].min()
    last_month = end.strftime("%Y-%m") if end else monthly["period"].max()
    months = [str(month) for month in pd.period_range(first_month, last_month, freq="M")]
    trends = {
        str(name): dict(zip(group["period"], group["revenue"]))
        for name, group in monthly.groupby("sales_person")
    }

    reps: list[dict[str, Any]] = []
    for idx, (_, r) in enumerate(df.iterrows(), start=1):
        name = str(r["sales_person"])
        total_rev = float(r["total_revenue"] or 0)
        total_orders = int(r["total_orders"] or 0)
        unique = int(r["unique_customers"] or 0)
        aov = round(total_rev / total_orders, 2) if total_orders else 0
        gp = float(gp_by_rep.get(name, 0.0))
        margin = round(gp / total_rev * 100, 1) if total_rev else 0
        reps.append(
            {
                "sales_person": name,
                "sales_person_name": name,
                "rank": idx,
                "total_revenue": total_rev,
                "total_orders": total_orders,
                "unique_customers": unique,
                "avg_order_value": aov,
                "total_incentives": float(r["total_incentives"] or 0),
                "gross_profit": round(gp, 2),
                "margin_pct": margin,
                "trend": [
                    {"period": month, "revenue": float(trends.get(name, {}).get(month, 0) or 0)}
                    for month in months
                ],
            }
        )

    total_team_revenue = sum(r["total_revenue"] for r in reps)
    unattributed = max(0.0, total_invoice_revenue - total_team_revenue)
    return {
        "reps": reps,
        "top_performer": reps[0] if reps else None,
        "total_reps": len(reps),
        "total_team_revenue": round(total_team_revenue, 2),
        "total_revenue": round(total_invoice_revenue, 2),
        "revenue_basis": "Net of credit notes: reps + unattributed = the Revenue total",
        "unattributed_revenue": round(unattributed, 2),
        "unattributed_revenue_pct": (
            round(unattributed / total_invoice_revenue * 100, 1) if total_invoice_revenue > 0 else 0
        ),
        "unattributed_gross_profit": round(total_gp - sum(gp_by_rep.values()), 2),
    }


def _years_back(d: date) -> date:
    """`d` one calendar year earlier (29 Feb falls back to 28 Feb)."""
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        return d.replace(year=d.year - 1, day=28)


def _prior_year_period(period: str) -> str:
    """`YYYY-MM` -> the same month one year earlier."""
    return f"{int(period[:4]) - 1}{period[4:]}"


def _top_drivers(rows: list[dict[str, Any]], totals: dict[str, float]) -> dict[str, dict[str, Any]]:
    """Per period, the row with the largest positive revenue and its share of the
    period total (`totals`). `rows`: {period, name, revenue}."""
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        rev = float(r["revenue"] or 0)
        cur = best.get(r["period"])
        if rev > 0 and (cur is None or rev > cur["revenue"]):
            best[r["period"]] = {"name": r["name"], "revenue": round(rev, 2)}
    for period, d in best.items():
        total = totals.get(period, 0)
        d["share_pct"] = round(d["revenue"] / total * 100, 1) if total > 0 else None
    return best


def calculate_comparisons(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Month-over-month and year-over-year revenue and AOV comparison.
    The current month is compared against:
      * the same day-of-month slice of the previous month (avoids
        reporting -98% growth on day 6 against a 31-day prior month)
      * the same day-of-month slice of the same month last year

    The YoY slice is by definition outside the user's date filter
    window (e.g. a 12m filter ends ~today-360d, but the same month
    last year starts ~today-1y). Applying the filter to it forces
    `last_year_revenue = 0` and `yoy_growth = 0` even when there is
    real data -- previously the dashboard silently reported "0% YoY
    growth" whenever the 12m date filter was selected. The MoM slice
    is inside the window and the filter is still applied to it.
    """
    # Base set (submitted, company-scoped, returns included so revenue is net
    # of credit notes) reused for both slices below and for anchoring the
    # "current" period; transaction counts exclude return invoices.
    base = company_filter(t("Sales Invoice"), company or default_company()).filter(
        t("Sales Invoice").docstatus == 1
    )

    # MoM slice: subject to the user's date filter (both endpoints
    # live inside the window).
    si = base
    start, end = parse_date_filter(date_filter)
    if start is not None:
        si = si.filter(si.posting_date >= start.date())
    if end is not None:
        si = si.filter(si.posting_date <= end.date())

    # Anchor "current" to the latest month that actually has sales inside the
    # window, not the calendar month. A no-op when the ledger is current; when
    # data lags or the window ends before the latest sale, it stops the empty
    # month from reporting -100% MoM/YoY growth against a populated one.
    import pandas as pd
    today = datetime.now().date()
    window_end = min(today, end.date()) if end is not None else today
    max_posting = si.aggregate(m=si.posting_date.max()).execute().iloc[0]["m"]
    if max_posting is not None and not pd.isna(max_posting):
        anchor = pd.Timestamp(max_posting).date()
        if anchor < today:
            today = anchor

    current_month_start = today.replace(day=1)
    last_month_final_day = current_month_start - timedelta(days=1)
    last_month_start = last_month_final_day.replace(day=1)
    last_month_end = min(
        last_month_start + timedelta(days=today.day - 1),
        last_month_final_day,
    )
    last_year_month_start = current_month_start.replace(year=current_month_start.year - 1)


    # YoY slice: skips the user's `date_filter` (which would push the cutoff
    # past the YoY window's start). Date filter is still respected for the
    # day-of-month comparison to stay apples-to-apples.
    si_yoy = base

    def _slice(si_base, start_d, end_d, full_end=None):
        """Revenue/txns for [start_d, end_d]; with `full_end`, also the full
        [start_d, full_end] month (`full_*`) from the same scan."""
        if full_end is None:
            si_period = si_base.filter(si_base.posting_date.between(start_d, end_d))
            return si_period.aggregate(
                revenue=si_period.base_net_total.sum(),
                transactions=si_period.count(where=si_period.is_return == 0),
            ).execute().iloc[0].fillna(0)
        si_period = si_base.filter(si_base.posting_date.between(start_d, full_end))
        lfl = si_period.posting_date <= end_d
        return si_period.aggregate(
            revenue=si_period.base_net_total.sum(where=lfl),
            transactions=si_period.count(where=lfl & (si_period.is_return == 0)),
            full_revenue=si_period.base_net_total.sum(),
            full_transactions=si_period.count(where=si_period.is_return == 0),
        ).execute().iloc[0].fillna(0)

    import calendar as _cal
    ly_days = _cal.monthrange(last_year_month_start.year, last_year_month_start.month)[1]
    last_year_month_end = last_year_month_start.replace(day=min(today.day, ly_days))
    cur = _slice(si, current_month_start, today)
    last = _slice(si, last_month_start, last_month_end, last_month_final_day)
    last_year = _slice(
        si_yoy, last_year_month_start, last_year_month_end,
        last_year_month_start.replace(day=ly_days),
    )

    current_revenue = float(cur["revenue"] or 0)
    last_month_revenue = float(last["revenue"] or 0)
    last_year_revenue = float(last_year["revenue"] or 0)
    current_txns = int(cur["transactions"] or 0)
    last_txns = int(last["transactions"] or 0)
    last_year_txns = int(last_year["transactions"] or 0)
    current_aov = round(current_revenue / current_txns, 2) if current_txns else 0
    last_aov = round(last_month_revenue / last_txns, 2) if last_txns else 0
    last_year_aov = round(last_year_revenue / last_year_txns, 2) if last_year_txns else 0

    mom_growth = round((current_revenue - last_month_revenue) / last_month_revenue * 100, 1) if last_month_revenue > 0 else 0
    yoy_growth = round((current_revenue - last_year_revenue) / last_year_revenue * 100, 1) if last_year_revenue > 0 else 0
    mom_txn_growth = round((current_txns - last_txns) / last_txns * 100, 1) if last_txns > 0 else 0
    yoy_txn_growth = round((current_txns - last_year_txns) / last_year_txns * 100, 1) if last_year_txns > 0 else 0

    # Full-calendar-month comparisons: no day-of-month cap so the reader sees
    # the actual prior-month total, not a same-duration slice.
    # `mom_growth` (like-for-like) is kept for backward compat; `mom_growth_full`
    # is the headline figure — last complete calendar month vs prior.
    last_full_revenue = float(last["full_revenue"] or 0)
    last_full_txns = int(last["full_transactions"] or 0)
    mom_growth_full = (
        round((current_revenue - last_full_revenue) / last_full_revenue * 100, 1)
        if last_full_revenue > 0 else None
    )
    last_year_full_revenue = float(last_year["full_revenue"] or 0)
    yoy_growth_full = (
        round((current_revenue - last_year_full_revenue) / last_year_full_revenue * 100, 1)
        if last_year_full_revenue > 0 else None
    )

    # Trailing 12 months vs the 12 before, ending at the same anchor: the
    # window-level growth figure, so a reader is not left with only a
    # latest-(partial)-month YoY beside the 12-month revenue total.
    # Ends with the dashboard's own window (calendar today), not the lagging
    # anchor, so it covers the same 12 months as the Revenue headline.
    t12_start = window_end - timedelta(days=364)
    t12_prior_start = window_end - timedelta(days=729)
    t12_window = base.filter(base.posting_date.between(t12_prior_start, window_end))
    in_current = t12_window.posting_date >= t12_start
    t12 = t12_window.aggregate(
        current=t12_window.base_net_total.sum(where=in_current),
        prior=t12_window.base_net_total.sum(where=~in_current),
    ).execute().iloc[0].fillna(0)
    t12_current, t12_prior = float(t12["current"] or 0), float(t12["prior"] or 0)

    # Monthly trend (last 13 months for MoM).
    si_monthly = si.mutate(period=si.posting_date.strftime("%Y-%m"))
    monthly_df = (
        si_monthly.group_by("period")
        .aggregate(revenue=si_monthly.base_net_total.sum())
        .order_by("period")
        .execute()
    )
    monthly_trend: list[dict[str, Any]] = []
    prev: dict[str, Any] | None = None
    for r in monthly_df.to_dict(orient="records"):
        curr = float(r["revenue"] or 0)
        # No MoM against nothing, an empty month or a partial baseline.
        base_rev = prev["revenue"] if prev and not prev["is_partial"] else 0
        prev = {
            "period": r["period"],
            "revenue": round(curr, 2),
            "mom_pct": round((curr - base_rev) / base_rev * 100, 1) if base_rev > 0 else None,
            "is_partial": _is_partial(r["period"], start, end),
        }
        monthly_trend.append(prev)
    monthly_trend = monthly_trend[-12:]

    # PY series: the same months a year earlier over the same window shifted back one
    # year, so a partial month is compared with the same days (not a whole PY month).
    # A PY month with no invoices is None (no prior-year sales), never a fabricated 0.
    py_si = base.filter(base.posting_date <= _years_back(window_end))
    if start is not None:
        py_si = py_si.filter(py_si.posting_date >= _years_back(start.date()))
    py_si = py_si.mutate(period=py_si.posting_date.strftime("%Y-%m"))
    py_df = py_si.group_by("period").aggregate(revenue=py_si.base_net_total.sum()).execute()
    py_by_period = {r["period"]: float(r["revenue"] or 0) for r in py_df.to_dict(orient="records")}

    # Top driver: the customer with the largest share of each month's net sales.
    trend_periods = [m["period"] for m in monthly_trend]
    cust = si_monthly.filter(si_monthly.period.isin(trend_periods))
    cust_df = (
        cust.group_by(["period", "customer"])
        .aggregate(revenue=cust.base_net_total.sum(), name=cust.customer_name.max())
        .execute()
    )
    cust_rows = [
        {"period": r["period"], "name": r["name"] or r["customer"], "revenue": r["revenue"]}
        for r in cust_df.to_dict(orient="records")
    ]
    drivers = _top_drivers(cust_rows, {m["period"]: m["revenue"] for m in monthly_trend})
    for m in monthly_trend:
        py = py_by_period.get(_prior_year_period(m["period"]))
        m["py_revenue"] = round(py, 2) if py is not None else None
        m["top_driver"] = drivers.get(m["period"])

    return {
        "current_month": {
            "revenue": current_revenue,
            "transactions": current_txns,
            "aov": current_aov,
            "period": current_month_start.strftime("%Y-%m"),
        },
        # last_month: same-duration like-for-like slice (day-of-month cap applied)
        "last_month": {
            "revenue": last_month_revenue,
            "transactions": last_txns,
            "aov": last_aov,
            "period": last_month_start.strftime("%Y-%m"),
        },
        # last_month_full: entire prior calendar month (no day cap)
        "last_month_full": {
            "revenue": round(last_full_revenue, 2),
            "transactions": last_full_txns,
            "period": last_month_start.strftime("%Y-%m"),
        },
        "last_year_same_month": {
            "revenue": last_year_revenue,
            "transactions": last_year_txns,
            "aov": last_year_aov,
            "period": last_year_month_start.strftime("%Y-%m"),
        },
        # last_year_full: entire same calendar month of prior year (no day cap)
        "last_year_full": {
            "revenue": round(last_year_full_revenue, 2),
            "period": last_year_month_start.strftime("%Y-%m"),
        },
        # mom_growth: like-for-like (same-duration slice; backward compatible)
        "mom_growth": mom_growth,
        # mom_growth_full: headline MoM — current period vs full prior calendar month
        "mom_growth_full": mom_growth_full,
        "yoy_growth": yoy_growth,
        # yoy_growth_full: current period vs full prior-year same calendar month
        "yoy_growth_full": yoy_growth_full,
        "mom_txn_growth": mom_txn_growth,
        "yoy_txn_growth": yoy_txn_growth,
        # What each growth figure compares, for the label beside it. The month
        # figures cover the latest (often partial) month, not the 12-month total.
        "mom_basis": f"{current_month_start:%Y-%m-01} to {today:%Y-%m-%d} vs {last_month_start:%Y-%m-01} to {last_month_start.replace(day=last_month_end.day):%Y-%m-%d}",
        "mom_full_basis": f"{current_month_start:%Y-%m-01} to {today:%Y-%m-%d} vs all of {last_month_start:%Y-%m}",
        "yoy_basis": f"{current_month_start:%Y-%m-01} to {today:%Y-%m-%d} vs {last_year_month_start:%Y-%m-01} to {last_year_month_start.replace(day=last_year_month_end.day):%Y-%m-%d}",
        "yoy_full_basis": f"{current_month_start:%Y-%m-01} to {today:%Y-%m-%d} vs all of {last_year_month_start:%Y-%m}",
        "trailing_12m": {
            "revenue": round(t12_current, 2),
            "prior_revenue": round(t12_prior, 2),
            "growth_pct": round((t12_current - t12_prior) / t12_prior * 100, 1) if t12_prior > 0 else None,
            "basis": (
                f"{t12_start:%Y-%m-%d} to {window_end:%Y-%m-%d} vs "
                f"{t12_prior_start:%Y-%m-%d} to {(t12_start - timedelta(days=1)):%Y-%m-%d}"
            ),
            # True when the selected window is (within 2 days of) this same trailing 12 months, so
            # the window's net sales and this growth figure cover the same period.
            "same_window": start is not None and abs((start.date() - t12_start).days) <= 2,
        },
        "monthly_trend": monthly_trend,
    }


def analyze_by_dimensions(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Revenue (net of Sales Return credit notes) by customer_group, territory, and product_group."""
    si = company_filter(t("Sales Invoice"), company or default_company()).filter(
        t("Sales Invoice").docstatus == 1
    )
    start, end = parse_date_filter(date_filter)
    if start is not None:
        si = si.filter(si.posting_date >= start.date())
    if end is not None:
        si = si.filter(si.posting_date <= end.date())

    # By customer_group / territory -- header fields, no fan-out.
    #
    # We previously did ONE group-by on (customer_group, territory) and
    # combined rows in Python via `customers = max(per-combo count)`.
    # That was wrong: a segment that has 100 customers in Surat and 50
    # in Vadodara was reported as 100 (max), and a customer who buys in
    # both territories would have been double-counted in either count.
    # Two separate group-bys (one per dimension) give the true unique
    # customer count for each.
    seg_df = (
        si.group_by(si.customer_group.fill_null("Uncategorized").name("customer_group"))
        .aggregate(
            revenue=si.base_net_total.sum(),
            transactions=si.count(where=si.is_return == 0),
            unique_customers=si.customer.nunique(where=si.is_return == 0),
        )
        .order_by(ibis.desc("revenue"), "customer_group")
        .execute()
    )
    terr_df = (
        si.group_by(si.territory.fill_null("Unassigned").name("territory"))
        .aggregate(
            revenue=si.base_net_total.sum(),
            transactions=si.count(where=si.is_return == 0),
            unique_customers=si.customer.nunique(where=si.is_return == 0),
        )
        .order_by(ibis.desc("revenue"), "territory")
        .execute()
    )
    if seg_df.empty:
        return {
            "by_product_group": [],
            "by_customer_segment": [],
            "by_territory": [],
            "total_revenue": 0,
        }

    total_revenue = float(seg_df["revenue"].sum())
    by_segment = [
        {
            "customer_group": str(r["customer_group"]),
            "revenue": round(float(r["revenue"] or 0), 2),
            "transactions": int(r["transactions"] or 0),
            "customers": int(r["unique_customers"] or 0),
            "pct": round(float(r["revenue"] or 0) / total_revenue * 100, 1) if total_revenue > 0 else 0,
        }
        for _, r in seg_df.iterrows()
    ]
    by_segment.sort(key=lambda x: (-x["revenue"], x["customer_group"]))

    by_territory = [
        {
            "territory": str(r["territory"]),
            "revenue": round(float(r["revenue"] or 0), 2),
            "transactions": int(r["transactions"] or 0),
            "customers": int(r["unique_customers"] or 0),
            "pct": round(float(r["revenue"] or 0) / total_revenue * 100, 1) if total_revenue > 0 else 0,
        }
        for _, r in terr_df.iterrows()
    ]
    by_territory.sort(key=lambda x: (-x["revenue"], x["territory"]))

    # By product_group -- line base_net_amount sums to the invoice
    # base_net_total, so the groups tie out to total_revenue. A line with no
    # item_group is "Uncategorized" rather than silently dropped.
    sii = t("Sales Invoice Item")
    base = si.inner_join(sii, sii.parent == si.name)
    pg_df = (
        base.group_by(sii.item_group.nullif("").fill_null("Uncategorized").name("item_group"))
        .aggregate(
            revenue=sii.base_net_amount.sum(),
            qty_sold=sii.qty.sum(),
            transactions=si.name.nunique(where=si.is_return == 0),
        )
        .order_by(ibis.desc("revenue"), "item_group")
        .execute()
    )
    by_product_group = [
        {
            "item_group": str(r["item_group"]),
            "revenue": round(float(r["revenue"] or 0), 2),
            "qty_sold": float(r["qty_sold"] or 0),
            "transactions": int(r["transactions"] or 0),
            "pct": round(float(r["revenue"] or 0) / total_revenue * 100, 1) if total_revenue > 0 else 0,
        }
        for _, r in pg_df.iterrows()
    ]

    return {
        "by_product_group": by_product_group,
        "by_customer_segment": by_segment,
        "by_territory": by_territory,
        "total_revenue": total_revenue,
    }


def gross_margin_totals(start, end, company: str | None = None) -> dict[str, float]:
    """Net sales, gross profit and margin % of submitted, non-return Sales
    Invoices posted in [start, end] (date / datetime / ISO string; None = unbounded).

    Gross profit = line ``base_net_amount`` less booked COGS (``line_cogs``,
    Stock Ledger first) -- the ONE gross-margin definition shared across every
    dashboard. Uses ``cached_gp_lines`` so the join runs at most once per
    compute call.
    """
    # Normalise to date objects for the cache key.
    _start, _end = (None if d is None else date.fromisoformat(str(d)[:10]) for d in (start, end))
    df = cached_gp_lines(_start, _end, company or default_company(), include_returns=True)
    revenue = float(df["base_net_amount"].sum())
    profit = float(df["gross_profit"].sum())
    return {
        "total_revenue": revenue,
        "total_profit": profit,
        "overall_margin": round(profit / revenue * 100, 1) if revenue > 0 else 0,
    }


def analyze_margins(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Per-product-group and per-item gross margin analysis.

    Gross profit per line = ``base_net_amount - line_cogs(...)``, where cost is the
    linked Delivery Note Item rate when the invoice ran with update_stock=0,
    else the reposted SII incoming_rate (see ``line_cogs``). A line whose cost
    still resolves to zero is treated as uncosted, not a genuine full margin.
    Uses ``cached_gp_lines`` to avoid 3 separate SI×SII×DN×SLE join queries.
    """
    start, end = parse_date_filter(date_filter)
    # Use cached GP frame — avoids 3 separate SI×SII×DN×SLE join executions.
    df = cached_gp_lines(start, end, company or default_company(), include_returns=True)

    totals = gross_margin_totals(start, end, company)
    total_revenue = totals["total_revenue"]
    total_profit = totals["total_profit"]
    overall_margin = totals["overall_margin"]

    _uncosted = (
        (df["svd"].fillna(0) == 0)
        & (df["incoming_rate"].fillna(0) == 0)
        & (df["dn_rate"].fillna(0) == 0)
    )
    df_pg = df[df["item_group"] != ""].copy()
    df_pg["_uncosted_rev"] = df_pg["base_net_amount"].where(_uncosted[df_pg.index], 0.0)
    pg_df = (
        df_pg.groupby("item_group")
        .agg(
            revenue=("base_net_amount", "sum"),
            gross_profit=("gross_profit", "sum"),
            qty_sold=("qty", "sum"),
            unique_items=("item_code", "nunique"),
            uncosted_revenue=("_uncosted_rev", "sum"),
        )
        .sort_values("revenue", ascending=False, kind="stable")
        .reset_index()
    )
    by_product_group: list[dict[str, Any]] = []
    for _, r in pg_df.iterrows():
        rev = float(r["revenue"] or 0)
        profit = float(r["gross_profit"] or 0)
        uncosted_rev = float(r.get("uncosted_revenue") or 0)
        by_product_group.append(
            {
                "item_group": str(r["item_group"]),
                "revenue": round(rev, 2),
                "gross_profit": round(profit, 2),
                "qty_sold": float(r["qty_sold"] or 0),
                "unique_items": int(r["unique_items"] or 0),
                "margin_pct": round(profit / rev * 100, 1) if rev > 0 else 0,
                "uncosted_revenue": round(uncosted_rev, 2),
                "uncosted_revenue_pct": (
                    round(uncosted_rev / rev * 100, 1) if rev > 0 else 0
                ),
            }
        )

    # Per-item — top 500 by revenue, same selection logic as before.
    item_df = (
        df[df["item_code"].notna() & (df["item_code"] != "")]
        .groupby(["item_code", "item_name", "item_group"])
        .agg(
            revenue=("base_net_amount", "sum"),
            gross_profit=("gross_profit", "sum"),
            qty_sold=("qty", "sum"),
        )
        .sort_values("revenue", ascending=False, kind="stable")
        .head(500)
        .reset_index()
    )
    if not item_df.empty:
        item_df["revenue"] = item_df["revenue"].astype(float)
        item_df["gross_profit"] = item_df["gross_profit"].astype(float)
        threshold = float(item_df["revenue"].quantile(0.5))
        significant = item_df[item_df["revenue"] >= threshold].copy()
        significant["margin_pct"] = (significant["gross_profit"] / significant["revenue"] * 100).fillna(0).round(1)
        uncosted_mask = significant["gross_profit"] >= significant["revenue"]
        uncosted_items_excluded = int(uncosted_mask.sum())
        uncosted_revenue = round(float(significant.loc[uncosted_mask, "revenue"].sum()), 2)
        costed = significant[~uncosted_mask]
        # Margin ties are common (round(.., 1)); the item keys make top/low 10 engine-independent.
        keys = ["item_code", "item_name", "item_group"]
        top_margin = costed.sort_values(["margin_pct", *keys], ascending=[False, True, True, True]).head(10)
        low_margin = significant[significant["revenue"] > 0].sort_values(["margin_pct", *keys]).head(10)
        top_margin_items = [
            {
                "item_code": str(r["item_code"]),
                "item_name": str(r["item_name"]),
                "item_group": str(r["item_group"]),
                "revenue": round(float(r["revenue"] or 0), 2),
                "gross_profit": round(float(r["gross_profit"] or 0), 2),
                "qty_sold": float(r["qty_sold"] or 0),
                "margin_pct": float(r["margin_pct"]),
            }
            for _, r in top_margin.iterrows()
        ]
        low_margin_items = [
            {
                "item_code": str(r["item_code"]),
                "item_name": str(r["item_name"]),
                "item_group": str(r["item_group"]),
                "revenue": round(float(r["revenue"] or 0), 2),
                "gross_profit": round(float(r["gross_profit"] or 0), 2),
                "qty_sold": float(r["qty_sold"] or 0),
                "margin_pct": float(r["margin_pct"]),
            }
            for _, r in low_margin.iterrows()
        ]
    else:
        top_margin_items = []
        low_margin_items = []
        uncosted_items_excluded = 0
        uncosted_revenue = 0.0

    # Margin trend (last 12 months) — group by period from cached frame.
    trend_df = (
        df.groupby("period")
        .agg(revenue=("base_net_amount", "sum"), gross_profit=("gross_profit", "sum"))
        .sort_index()
        .reset_index()
    )
    margin_trend: list[dict[str, Any]] = []
    for _, r in trend_df.iterrows():
        rev = float(r["revenue"] or 0)
        profit = float(r["gross_profit"] or 0)
        margin_trend.append(
            {
                "period": r["period"],
                "revenue": round(rev, 2),
                "gross_profit": round(profit, 2),
                "margin_pct": round(profit / rev * 100, 1) if rev > 0 else 0,
                "is_partial": _is_partial(r["period"], start, end),
            }
        )
    margin_trend = margin_trend[-12:]

    return {
        "overall_margin": overall_margin,
        "total_revenue": round(total_revenue, 2),
        "total_profit": round(total_profit, 2),
        "by_product_group": by_product_group,
        "top_margin_items": top_margin_items,
        "low_margin_items": low_margin_items,
        "margin_trend": margin_trend,
        "uncosted_items_excluded": uncosted_items_excluded,
        "uncosted_revenue": uncosted_revenue,
    }


def analyze_fulfillment(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Order fulfillment rate and Days Sales Outstanding.

    The previous version used a raw `tabSales Order` query. Same here,
    in Ibis terms.
    """
    so = company_filter(t("Sales Order"), company or default_company()).filter(
        t("Sales Order").docstatus == 1
    )
    start, end = parse_date_filter(date_filter)
    if start is not None:
        so = so.filter(so.transaction_date >= start.date())
    if end is not None:
        so = so.filter(so.transaction_date <= end.date())

    by_status_df = (
        so.mutate(
            fulfillment_status=ibis.ifelse(
                so.per_delivered >= 100,
                ibis.literal("Fulfilled"),
                ibis.ifelse(
                    so.per_delivered > 0,
                    ibis.literal("Partial"),
                    ibis.literal("Pending"),
                ),
            )
        )
        .group_by("fulfillment_status")
        .aggregate(
            count=so.name.count(),
            value=so.base_net_total.sum(),
        )
        .execute()
    )
    total_orders = int(by_status_df["count"].sum()) if not by_status_df.empty else 0
    fulfilled = 0
    partial = 0
    pending = 0
    by_status: list[dict[str, Any]] = []
    for _, r in by_status_df.iterrows():
        cnt = int(r["count"] or 0)
        by_status.append(
            {
                "status": str(r["fulfillment_status"]),
                "count": cnt,
                "value": float(r["value"] or 0),
            }
        )
        if r["fulfillment_status"] == "Fulfilled":
            fulfilled = cnt
        elif r["fulfillment_status"] == "Partial":
            partial = cnt
        elif r["fulfillment_status"] == "Pending":
            pending = cnt
    fulfillment_rate = round(fulfilled / total_orders * 100, 1) if total_orders > 0 else 0

    # Backlog value: outstanding partial/pending grand_total * (1 - per_delivered/100)
    backlog_df = (
        so.filter(so.per_delivered < 100)
        .select(
            grand_total=so.base_net_total,
            per_delivered=so.per_delivered.fill_null(0),
        )
        .execute()
    )
    if len(backlog_df) > 0:
        backlog_value = float(
            (backlog_df["grand_total"] * (1 - backlog_df["per_delivered"] / 100)).sum()
        )
    else:
        backlog_value = 0.0

    # Receivables, DSO and the daily-billing divisor come from `finance_days`,
    # the one definition Finance and Planning also read (open invoices only, base
    # currency, billing over the selected window), so the pages cannot disagree.
    dso_detail = shared_dso(company or default_company())
    if dso_detail["days"] is not None:
        total_receivables = dso_detail["balance"]
        avg_daily_sales = dso_detail["avg_daily_billing"]
        dso = dso_detail["days"]
        dso_basis = dso_detail["basis"]
    else:
        total_receivables = open_invoice_balances(company or default_company(), "Sales Invoice", [None])[0]
        avg_daily_sales = 0
        dso = no_billing_dso(total_receivables)
        dso_basis = "No billing in the selected window"

    return {
        "fulfillment_rate": fulfillment_rate,
        "backlog_value": backlog_value,
        "dso": dso,
        "by_status": by_status,
        "total_orders": total_orders,
        "fulfilled": fulfilled,
        "partial": partial,
        "pending": pending,
        "total_receivables": round(total_receivables, 2),
        "avg_daily_sales": round(avg_daily_sales, 2),
        "dso_basis": dso_basis,
        "receivables_basis": "Open invoices today, base currency, credit notes excluded",
    }


def no_billing_dso(total_receivables: float) -> float | None:
    """DSO when there is no billing to divide by: unmeasured (None) while receivables are
    open, 0 only when there is nothing owed. Zero days with money outstanding would read as
    "customers pay instantly"."""
    return None if total_receivables and total_receivables > 0 else 0


def aggregate_forecasts(date_filter: str = "12m", company: str | None = None) -> dict[str, Any]:
    """Sales forecast + demand forecast / reorder alerts, computed fresh.

    No cache. Every call rebuilds the sales forecast (a single SQL
    aggregate + a small Python trend fit) and the demand forecast (the
    canonical `DemandForecasting.train()` from inventory_intelligence).
    Both are cheap enough to run inline; the dashboard already shows a
    "Refresh" button if the user wants fresher numbers.
    """
    sales = get_sales_forecast(periods=30, company=company)
    demand_payload = DemandForecasting(date_filter=date_filter).train()
    demand_alerts = demand_payload.get("reorder_alerts", [])

    return {
        "sales_forecast": {
            "forecast": sales.get("forecast", []),
            "forecast_summary": sales.get("forecast_summary", {}),
            "method": sales.get("method", "linear_trend"),
            "metrics": sales.get("metrics", {}),
            "data_range": sales.get("data_range", {}),
        },
        "demand_forecast": {
            "summary": {
                "total_items_analyzed": demand_payload.get("total_items_analyzed", 0),
                "reorder_now_count": demand_payload.get("reorder_now_count", 0),
                "monitor_count": demand_payload.get("monitor_count", 0),
                "adequate_count": demand_payload.get("adequate_count", 0),
            },
            "reorder_alerts": demand_alerts[:20],
            "total_items": len(demand_alerts),
        },
    }


def _compute_verdict_headline(
    summary: dict[str, Any],
    comparisons: dict[str, Any],
    fulfillment: dict[str, Any],
    forecasts: dict[str, Any],
    base_currency: str,
) -> str:
    """One-sentence revenue overview verdict, computed server-side (Rule 7).
    Combines total revenue, YoY classification, softest month, DSO alert, and
    forecast projection into a single readable headline for the Overview tab card.
    """
    def _fmt(v: float) -> str:
        return money(v, base_currency)

    total_rev = float(summary.get("total_revenue") or 0)
    yoy = summary.get("yoy_growth")
    yoy_full = summary.get("yoy_growth_full")
    cur = _fmt(total_rev)

    # The YoY figures compare only the latest (often partial) month, not the
    # 12-month total, so say so and show both bases instead of a bare adjective.
    if yoy is None:
        yoy_phrase = ""
    else:
        yoy_phrase = f"latest month {yoy:+.1f}% YoY like-for-like"
        if yoy_full is not None:
            yoy_phrase += f" ({yoy_full:+.1f}% vs the full month last year)"

    trend = comparisons.get("monthly_trend") or []
    complete = [m for m in trend if not m.get("is_partial")]
    softest = min(complete, key=lambda m: m.get("revenue", 0), default=None) if complete else None

    parts = [f"Revenue {cur}"]
    if yoy_phrase:
        parts[0] += f": {yoy_phrase}"

    if softest:
        mon = datetime.strptime(softest["period"], "%Y-%m").strftime("%B")
        parts.append(f"{mon} at {_fmt(softest['revenue'])} is the softest month in the window")

    dso = float(fulfillment.get("dso") or 0)
    if dso > 30:
        parts.append(f"DSO {dso:.1f} days is {dso - 30:.1f} days above the 30-day target")

    fs = (forecasts.get("sales_forecast") or {}).get("forecast_summary") or {}
    fc_total = fs.get("total_forecast")
    fc_days = fs.get("days")
    stale = int(fs.get("stale_days") or 0)
    if fc_total and fc_days and stale < 90:
        parts.append(f"The {fc_days}-day forecast projects {_fmt(float(fc_total))}")

    return ". ".join(parts) + "."


def run_sales_intelligence(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Run the full sales intelligence payload synchronously."""
    revenue_metrics = calculate_revenue_metrics(date_filter, company)
    payment_mix = calculate_payment_mix(date_filter, company)
    sales_reps = analyze_sales_reps(date_filter, company)
    comparisons = calculate_comparisons(date_filter, company)
    dimensions = analyze_by_dimensions(date_filter, company)
    margins = analyze_margins(date_filter, company)
    fulfillment = analyze_fulfillment(date_filter, company)
    forecasts = aggregate_forecasts(date_filter, company)
    currency = _base_currency(company)

    summary = {
        "total_revenue": revenue_metrics["total_revenue"],
        "total_transactions": revenue_metrics["total_transactions"],
        "avg_order_value": revenue_metrics["avg_order_value"],
        "unique_customers": revenue_metrics["unique_customers"],
        "customers_active_label": customers_active_label(*date_filter_bounds(date_filter)),
        "cash_ratio": payment_mix["cash_ratio"],
        "credit_ratio": payment_mix["credit_ratio"],
        "mom_growth": comparisons["mom_growth"],
        "mom_growth_full": comparisons["mom_growth_full"],
        "yoy_growth": comparisons["yoy_growth"],
        "yoy_growth_full": comparisons["yoy_growth_full"],
        "mom_basis": comparisons["mom_basis"],
        "yoy_basis": comparisons["yoy_basis"],
        "trailing_12m": comparisons["trailing_12m"],
        "revenue_growth": revenue_growth({"comparisons": comparisons}),
        "overall_margin": margins["overall_margin"],
        "fulfillment_rate": fulfillment["fulfillment_rate"],
        "dso": fulfillment["dso"],
        "total_sales_reps": sales_reps["total_reps"],
    }

    verdict_headline = _compute_verdict_headline(summary, comparisons, fulfillment, forecasts, currency)

    result: dict[str, Any] = {
        "status": "success",
        "analysis_date": datetime.now().isoformat(),
        "base_currency": currency,
        "revenue_basis": REVENUE_BASIS,
        "date_filter": date_filter,
        "summary": summary,
        "revenue_growth": summary["revenue_growth"],
        "verdict_headline": verdict_headline,
        "revenue_metrics": revenue_metrics,
        "payment_mix": payment_mix,
        "sales_reps": sales_reps,
        "comparisons": comparisons,
        "dimensions": dimensions,
        "margins": margins,
        "fulfillment": fulfillment,
        "forecasts": forecasts,
    }
    from nakhoda.intelligence.tab_briefs.revenue import briefs as _rev_briefs
    result["tab_briefs"] = _rev_briefs(result)
    return result


def get_sales_intelligence(
    date_filter: str = "12m",
    company: str | None = None,
) -> dict[str, Any]:
    """Backward-compatible: every call computes fresh (no cache)."""
    return run_sales_intelligence(date_filter=date_filter, company=company)
