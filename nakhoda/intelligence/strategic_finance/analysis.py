from __future__ import annotations
# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Analysis functions for Strategic Finance Intelligence.
Includes variance analysis, payroll pattern detection, capital planning,
working capital analysis, and financial ratio trends.
"""

import frappe
from frappe.utils import add_months, add_years, get_first_day, get_last_day, getdate
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, TYPE_CHECKING

from frappe.query_builder import Case
from frappe.query_builder.functions import Abs, Coalesce, DateFormat, Max, Sum

if TYPE_CHECKING:
    pass


from .data import format_currency, get_cash_total, _gl_daily_cache, _gl_sum_period, _gl_cumulative, _gl_equity, _last_trading_date
from nakhoda.intelligence.finance_days import days_outstanding, open_invoice_balances
from nakhoda.intelligence.shared_metrics import dso as shared_dso
from nakhoda.intelligence.permissions import permitted_companies


def generate_variance_analysis(intelligence, weeks: List[Dict]) -> Dict[str, Any]:
    """
    Generate variance analysis comparing actual vs forecast for historical weeks
    """
    actual_weeks = [w for w in weeks if w.get('is_actual') and w.get('variance')]

    if not actual_weeks:
        return {
            'has_variance_data': False,
            'weeks_analyzed': 0,
            'summary': {},
            'insights': [],
            'weekly_details': []
        }

    total_inflow_variance = sum(w['variance'].get('inflows', 0) for w in actual_weeks)
    total_outflow_variance = sum(w['variance'].get('outflows', 0) for w in actual_weeks)
    total_net_variance = sum(w['variance'].get('net', 0) for w in actual_weeks)

    avg_inflow_variance = total_inflow_variance / len(actual_weeks)
    avg_outflow_variance = total_outflow_variance / len(actual_weeks)
    avg_net_variance = total_net_variance / len(actual_weeks)

    total_forecast_inflows = sum(
        w['inflows']['total'] - w['variance'].get('inflows', 0)
        for w in actual_weeks
    )
    total_actual_inflows = sum(w['inflows']['total'] for w in actual_weeks)

    inflow_accuracy = ((1 - abs(total_inflow_variance) / total_forecast_inflows) * 100) if total_forecast_inflows > 0 else 100

    total_forecast_outflows = sum(
        w['outflows']['total'] - w['variance'].get('outflows', 0)
        for w in actual_weeks
    )
    total_actual_outflows = sum(w['outflows']['total'] for w in actual_weeks)

    outflow_accuracy = ((1 - abs(total_outflow_variance) / total_forecast_outflows) * 100) if total_forecast_outflows > 0 else 100

    insights = []

    if avg_inflow_variance > 0:
        insights.append({
            'type': 'positive',
            'category': 'inflows',
            'title': 'Collections Better Than Expected',
            'description': f'Actual inflows exceeded forecast by avg {format_currency(intelligence, avg_inflow_variance)}/week',
            'recommendation': 'Consider revising forecast model upward'
        })
    elif avg_inflow_variance < 0:
        insights.append({
            'type': 'negative',
            'category': 'inflows',
            'title': 'Collections Below Forecast',
            'description': f'Actual inflows fell short of forecast by avg {format_currency(intelligence, abs(avg_inflow_variance))}/week',
            'recommendation': 'Review AR collection processes and customer payment terms'
        })

    if avg_outflow_variance > 0:
        insights.append({
            'type': 'negative',
            'category': 'outflows',
            'title': 'Spending Higher Than Forecast',
            'description': f'Actual outflows exceeded forecast by avg {format_currency(intelligence, avg_outflow_variance)}/week',
            'recommendation': 'Review expense controls and budget adherence'
        })
    elif avg_outflow_variance < 0:
        insights.append({
            'type': 'positive',
            'category': 'outflows',
            'title': 'Spending Below Forecast',
            'description': f'Actual outflows were below forecast by avg {format_currency(intelligence, abs(avg_outflow_variance))}/week',
            'recommendation': 'Verify if delayed payments or deferred expenses'
        })

    if total_net_variance > 0:
        insights.append({
            'type': 'positive',
            'category': 'net',
            'title': 'Net Cash Position Better',
            'description': f'Cumulative net cash {format_currency(intelligence, total_net_variance)} better than forecast',
            'recommendation': 'Good performance - consider investment opportunities'
        })
    elif total_net_variance < 0:
        insights.append({
            'type': 'negative',
            'category': 'net',
            'title': 'Net Cash Position Worse',
            'description': f'Cumulative net cash {format_currency(intelligence, abs(total_net_variance))} below forecast',
            'recommendation': 'Monitor closely and review upcoming large payments'
        })

    weekly_details = []
    for w in actual_weeks:
        weekly_details.append({
            'week_number': w['week_number'],
            'week_label': w['week_label'],
            'inflow_variance': round(w['variance'].get('inflows', 0), 2),
            'outflow_variance': round(w['variance'].get('outflows', 0), 2),
            'net_variance': round(w['variance'].get('net', 0), 2),
            'inflow_variance_pct': round(
                w['variance'].get('inflows', 0) / (w['inflows']['total'] - w['variance'].get('inflows', 0)) * 100, 1
            ) if (w['inflows']['total'] - w['variance'].get('inflows', 0)) > 0 else 0,
            'outflow_variance_pct': round(
                w['variance'].get('outflows', 0) / (w['outflows']['total'] - w['variance'].get('outflows', 0)) * 100, 1
            ) if (w['outflows']['total'] - w['variance'].get('outflows', 0)) > 0 else 0
        })

    return {
        'has_variance_data': True,
        'weeks_analyzed': len(actual_weeks),
        'summary': {
            'total_inflow_variance': round(total_inflow_variance, 2),
            'total_outflow_variance': round(total_outflow_variance, 2),
            'total_net_variance': round(total_net_variance, 2),
            'avg_inflow_variance': round(avg_inflow_variance, 2),
            'avg_outflow_variance': round(avg_outflow_variance, 2),
            'avg_net_variance': round(avg_net_variance, 2),
            'inflow_forecast_accuracy': round(max(0, min(100, inflow_accuracy)), 1),
            'outflow_forecast_accuracy': round(max(0, min(100, outflow_accuracy)), 1)
        },
        'insights': insights,
        'weekly_details': weekly_details
    }


def _fetch_payroll_entries(intelligence, six_months_ago: str) -> List[Dict[str, Any]]:
    """Fetch payment-entry + journal-entry payroll rows matching the salary /
    payroll / wages keyword set. Returns rows as a list of dicts with at
    least `posting_date` and `paid_amount` populated.

    The legacy SQL used a UNION ALL of two SELECTs plus a correlated subquery
    on `Journal Entry Account`. The query builder does not support UNION ALL
    directly, so we issue two separate `frappe.qb` queries and concatenate
    the result rows (PyPika preserves ORDER BY semantics once we sort the
    merged list ourselves).
    """
    pe = frappe.qb.DocType("Payment Entry")
    jea = frappe.qb.DocType("Journal Entry Account")
    je = frappe.qb.DocType("Journal Entry")

    # Payment Entry rows: salary/payroll/wages in reference_no or remarks.
    keyword_filter_pe = (
        pe.reference_no.like("%salary%")
        | pe.reference_no.like("%payroll%")
        | pe.reference_no.like("%wages%")
        | pe.remarks.like("%salary%")
        | pe.remarks.like("%payroll%")
    )
    pe_rows = (
        frappe.qb.from_(pe)
        .select(
            pe.posting_date,
            pe.paid_amount,
            pe.reference_no,
        )
        .where(pe.company.isin(intelligence.companies))
        .where(pe.docstatus == 1)
        .where(pe.posting_date.between(six_months_ago, datetime.now().strftime('%Y-%m-%d')))
        .where(pe.payment_type == "Pay")
        .where(keyword_filter_pe)
        .run(as_dict=True)
    )
    for row in pe_rows:
        row["doctype"] = "Payment Entry"

    # Journal Entry rows: a correlated subquery computes the paid amount.
    # Subqueries in PyPika are emitted as bound SELECTs by the query builder;
    # we replicate the same shape with a grouped join and a post-filter in
    # Python (semantically identical: same set of rows, same aggregation).
    keyword_filter_je = (
        je.user_remark.like("%salary%")
        | je.user_remark.like("%payroll%")
        | je.user_remark.like("%wages%")
        | je.cheque_no.like("%salary%")
    )
    # Aggregate debit per journal entry (only positive debit rows).
    je_debits = (
        frappe.qb.from_(jea)
        .select(
            jea.parent,
            Coalesce(Sum(Abs(jea.debit_in_account_currency)), 0).as_("paid_amount"),
        )
        .where(jea.debit_in_account_currency > 0)
        .groupby(jea.parent)
    )
    je_rows = (
        frappe.qb.from_(je)
        .join(je_debits)
        .on(je_debits.parent == je.name)
        .select(
            je.posting_date,
            je_debits.paid_amount,
            je.cheque_no.as_("reference_no"),
        )
        .where(je.company.isin(intelligence.companies))
        .where(je.docstatus == 1)
        .where(je.posting_date.between(six_months_ago, datetime.now().strftime('%Y-%m-%d')))
        .where(keyword_filter_je)
        .run(as_dict=True)
    )
    for row in je_rows:
        row["doctype"] = "Journal Entry"

    # Combined result, ordered by posting_date DESC to match the legacy
    # UNION ALL tail ORDER BY.
    combined = pe_rows + je_rows
    combined.sort(key=lambda r: r["posting_date"], reverse=True)
    return combined


def _fetch_gl_payroll_entries(intelligence, six_months_ago: str) -> List[Dict[str, Any]]:
    """Fallback query: GL Entry rows on accounts whose name contains
    Salary / Payroll / Wages, with `paid_amount = ABS(debit - credit)` and
    filtered above 10,000 (currency-units threshold from the legacy SQL)."""
    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    name_filter = (
        acc.name.like("%Salary%")
        | acc.name.like("%Payroll%")
        | acc.name.like("%Wages%")
    )
    return (
        frappe.qb.from_(gle)
        .join(acc)
        .on(gle.account == acc.name)
        .select(
            gle.posting_date,
            Abs(gle.debit - gle.credit).as_("paid_amount"),
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.posting_date.between(six_months_ago, datetime.now().strftime('%Y-%m-%d')))
        .where(gle.is_cancelled == 0)
        .where(name_filter)
        .where(Abs(gle.debit - gle.credit) > 10000)
        .orderby(gle.posting_date, order=frappe.qb.desc)
        .run(as_dict=True)
    )


def _payroll_runs(rows) -> List[Dict[str, Any]]:
    """One payroll run is many same-day entries (a Journal Entry per employee
    here); sum them so the typical amount is the run, not one employee."""
    runs: Dict[Any, float] = {}
    for r in rows or []:
        runs[r["posting_date"]] = runs.get(r["posting_date"], 0.0) + float(r["paid_amount"] or 0)
    return [frappe._dict(posting_date=d, paid_amount=a) for d, a in sorted(runs.items(), reverse=True)]


def detect_payroll_pattern(intelligence) -> Dict[str, Any]:
    """
    Auto-detect payroll schedule from historical Journal Entry and Payment Entry
    containing salary/payroll/wages keywords
    """
    import numpy as np
    six_months_ago = (datetime.now() - timedelta(days=180)).strftime('%Y-%m-%d')

    payroll_entries = _payroll_runs(_fetch_payroll_entries(intelligence, six_months_ago))

    if len(payroll_entries) < 2:
        payroll_entries = _payroll_runs(_fetch_gl_payroll_entries(intelligence, six_months_ago))

    if not payroll_entries or len(payroll_entries) < 2:
        return {
            'detected': False,
            'frequency': 'unknown',
            'typical_amount': 0,
            'next_date': None,
            'confidence': 0,
            'day_of_month': None
        }

    dates = [datetime.strptime(str(e.posting_date), '%Y-%m-%d') if isinstance(e.posting_date, str)
             else e.posting_date for e in payroll_entries]
    amounts = [float(e.paid_amount or 0) for e in payroll_entries]

    intervals = []
    for i in range(1, len(dates)):
        interval = (dates[i-1] - dates[i]).days
        if 5 <= interval <= 35:  # Reasonable payroll interval
            intervals.append(interval)

    if not intervals:
        return {
            'detected': False,
            'frequency': 'unknown',
            'typical_amount': float(np.mean(amounts)) if amounts else 0,
            'next_date': None,
            'confidence': 0,
            'day_of_month': None
        }

    avg_interval = float(np.mean(intervals))
    std_interval = float(np.std(intervals)) if len(intervals) > 1 else 10

    if avg_interval <= 9:
        frequency = 'weekly'
        expected_interval = 7
    elif avg_interval <= 17:
        frequency = 'bi-weekly'
        expected_interval = 14
    elif avg_interval <= 20:
        frequency = 'semi-monthly'
        expected_interval = 15
    else:
        frequency = 'monthly'
        expected_interval = 30

    consistency = 1 - (std_interval / avg_interval) if avg_interval > 0 else 0
    confidence = min(0.95, max(0.3, consistency))

    # Typical amount (median to reduce outlier effect)
    typical_amount = float(np.median(amounts)) if amounts else 0

    day_of_month = None
    if frequency == 'monthly':
        days = [d.day for d in dates]
        day_counts = {}
        for d in days:
            day_counts[d] = day_counts.get(d, 0) + 1
        if day_counts:
            day_of_month = max(day_counts, key=day_counts.get)

    last_payroll = dates[0] if dates else datetime.now()

    def get_date(d):
        if hasattr(d, 'date') and callable(d.date):
            return d.date()
        return d

    # Roll forward to the first date on or after today. Monthly steps by
    # calendar month from the last payroll: a flat 30 days drifts a day early
    # whenever the payroll is posted on the 31st.
    today = datetime.now().date()
    if frequency == 'monthly':
        k = 1
        next_date = add_months(get_date(last_payroll), k)
        while get_date(next_date) < today:
            k += 1
            next_date = add_months(get_date(last_payroll), k)
    else:
        next_date = last_payroll + timedelta(days=expected_interval)
        while get_date(next_date) < today:
            next_date += timedelta(days=expected_interval)

    return {
        'detected': True,
        'frequency': frequency,
        'typical_amount': round(typical_amount, 2),
        'next_date': str(get_date(next_date)),
        'confidence': round(confidence, 2),
        'day_of_month': day_of_month,
        'avg_interval_days': round(avg_interval, 1),
        'entries_analyzed': len(payroll_entries)
    }


def analyze_capital_planning(intelligence) -> Dict[str, Any]:
    """Analyze capital assets and CAPEX planning"""
    Asset = frappe.qb.DocType("Asset")
    DepSchedule = frappe.qb.DocType("Depreciation Schedule")

    # Subquery: accumulated depreciation per asset as of today. The legacy
    # SQL used `WHERE schedule_date <= CURDATE()`; resolve that to a Python
    # date so PyPika emits a literal bound parameter.
    today_str = datetime.now().strftime('%Y-%m-%d')
    ads_subq = (
        frappe.qb.from_(DepSchedule)
        .select(
            DepSchedule.parent,
            Sum(DepSchedule.depreciation_amount).as_("accumulated_depreciation"),
        )
        .where(DepSchedule.schedule_date <= today_str)
        .groupby(DepSchedule.parent)
    )

    assets = (
        frappe.qb.from_(Asset)
        .left_join(ads_subq)
        .on(ads_subq.parent == Asset.name)
        .select(
            Asset.name,
            Asset.asset_name,
            Asset.asset_category,
            Asset.net_purchase_amount,
            Asset.purchase_date,
            Asset.available_for_use_date,
            Asset.status,
            Asset.value_after_depreciation,
            Asset.total_number_of_depreciations,
            Asset.frequency_of_depreciation,
            Coalesce(ads_subq.accumulated_depreciation, 0).as_("accumulated_depreciation"),
        )
        .where(Asset.company.isin(intelligence.companies))
        .where(Asset.docstatus == 1)
        .where(Asset.status.notin(["Sold", "Scrapped"]))
        .orderby(Asset.net_purchase_amount, order=frappe.qb.desc)
        .run(as_dict=True)
    )

    category_summary = {}
    total_gross = 0
    total_net = 0
    total_depreciation = 0

    for asset in assets:
        cat = asset.asset_category or "Uncategorized"
        if cat not in category_summary:
            category_summary[cat] = {
                "category": cat,
                "asset_count": 0,
                "gross_value": 0,
                "net_value": 0,
                "accumulated_depreciation": 0
            }

        gross = float(asset.net_purchase_amount or 0)
        net = float(asset.value_after_depreciation or gross)
        dep = float(asset.accumulated_depreciation or 0)

        category_summary[cat]["asset_count"] += 1
        category_summary[cat]["gross_value"] += gross
        category_summary[cat]["net_value"] += net
        category_summary[cat]["accumulated_depreciation"] += dep

        total_gross += gross
        total_net += net
        total_depreciation += dep

    fy_start = intelligence.fiscal_year["start_date"]
    ytd_capex_rows = (
        frappe.qb.from_(Asset)
        .select(Coalesce(Sum(Asset.net_purchase_amount), 0).as_("amount"))
        .where(Asset.company.isin(intelligence.companies))
        .where(Asset.docstatus == 1)
        .where(Asset.purchase_date.between(fy_start, today_str))
        .run(as_dict=True)
    )
    ytd_capex = float(ytd_capex_rows[0].amount or 0) if ytd_capex_rows else 0.0

    # Prior year CAPEX for comparison: the same stretch of the prior year, up to the
    # last posting (this year's figure is year-to-date: 7 months against 12 read as a
    # -88% drop, and a ledger lagging the calendar made it -81% on jkm).
    prior_fy_start = add_months(fy_start, -12)
    prior_end = add_months(_last_trading_date(_gl_daily_cache(intelligence), today_str), -12)
    prior_capex_rows = (
        frappe.qb.from_(Asset)
        .select(Coalesce(Sum(Asset.net_purchase_amount), 0).as_("amount"))
        .where(Asset.company.isin(intelligence.companies))
        .where(Asset.docstatus == 1)
        .where(Asset.purchase_date >= prior_fy_start)
        .where(Asset.purchase_date <= prior_end)
        .run(as_dict=True)
    )
    prior_capex = float(prior_capex_rows[0].amount or 0) if prior_capex_rows else 0.0

    # Fixed Asset / Accumulated Depreciation accounts are the book of record.
    # The Asset register can lag it (opening balances, assets never registered),
    # so the headline comes from GL when GL has any fixed assets; the register
    # only supplies the category / top-asset detail and its coverage is exposed.
    register_gross = total_gross
    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    fa = acc.account_type == "Fixed Asset"
    ad = acc.account_type == "Accumulated Depreciation"
    net_dr = gle.debit - gle.credit
    row = (
        frappe.qb.from_(gle)
        .join(acc)
        .on(gle.account == acc.name)
        .select(
            Coalesce(Sum(Case().when(fa, net_dr).else_(0)), 0).as_("gross"),
            Coalesce(Sum(Case().when(ad, -net_dr).else_(0)), 0).as_("accdep"),
            Coalesce(Sum(Case().when(fa & (gle.posting_date >= fy_start), gle.debit).else_(0)), 0).as_("ytd"),
            Coalesce(Sum(Case().when(fa & (gle.posting_date >= prior_fy_start) & (gle.posting_date <= prior_end), gle.debit).else_(0)), 0).as_("prior"),
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.is_cancelled == 0)
        .where(gle.posting_date <= today_str)
        .where(acc.account_type.isin(["Fixed Asset", "Accumulated Depreciation"]))
        .run(as_dict=True)
    )[0]
    if float(row.gross) > 0:
        total_gross = float(row.gross)
        total_depreciation = float(row.accdep)
        total_net = total_gross - total_depreciation
        ytd_capex = float(row.ytd)
        prior_capex = float(row.prior)

    # Upcoming depreciation (next 12 months). Legacy SQL bounded with
    # `BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 12 MONTH)`;
    # resolve to literal dates.
    twelve_months_ahead = (datetime.now() + timedelta(days=365)).strftime('%Y-%m-%d')
    period_expr = DateFormat(DepSchedule.schedule_date, "%Y-%m").as_("period")
    upcoming_depreciation = (
        frappe.qb.from_(DepSchedule)
        .join(Asset)
        .on(DepSchedule.parent == Asset.name)
        .select(
            period_expr,
            Sum(DepSchedule.depreciation_amount).as_("amount"),
        )
        .where(Asset.company.isin(intelligence.companies))
        .where(Asset.docstatus == 1)
        .where(Asset.status.notin(["Sold", "Scrapped"]))
        .where(DepSchedule.schedule_date.between(today_str, twelve_months_ahead))
        .groupby(period_expr)
        .orderby(period_expr)
        .run(as_dict=True)
    )

    return {
        "total_gross_assets": total_gross,
        "register_gross_assets": register_gross,
        "total_net_assets": total_net,
        "total_accumulated_depreciation": total_depreciation,
        "asset_count": len(assets),
        "ytd_capex": float(ytd_capex),
        "prior_year_capex": float(prior_capex),
        "capex_change_pct": round(((float(ytd_capex) - float(prior_capex)) / float(prior_capex) * 100), 1) if prior_capex > 0 else None,
        "category_summary": list(category_summary.values()),
        "upcoming_depreciation": [{"period": d.period, "amount": float(d.amount)} for d in upcoming_depreciation],
        "top_assets": [
            {
                "name": a.name,
                "asset_name": a.asset_name,
                "category": a.asset_category,
                "gross_value": float(a.net_purchase_amount or 0),
                "net_value": float(a.value_after_depreciation or a.net_purchase_amount or 0),
                "status": a.status
            }
            for a in assets[:10]
        ]
    }


def analyze_working_capital(intelligence, start: str | None = None, end: str | None = None) -> Dict[str, Any]:
    """Working capital on `end` (default today) and the cycle days over `start`..`end`.

    Without `start` the cycle days use the 90 days to the last posting."""
    today_str = getdate().strftime('%Y-%m-%d')
    as_of = min(end, today_str) if end else today_str
    company = intelligence.company

    gl = _gl_daily_cache(intelligence)
    gl_first = min((r['_pd'] for r in gl), default=as_of)
    # Book balance, same as the Cash Position card: post-dated payments already
    # reduce cash (see data._load_cash_breakdown). Only today has any.
    cash = get_cash_total(intelligence) if as_of == today_str else _gl_cumulative(gl, as_of, "cash")
    # Open invoices, the same balances the Receivables and Payables tabs and DSO / DPO
    # use. The GL control accounts differ by unapplied advances and by payroll
    # accounts typed Payable (a debit balance there netted 2.3M off trade creditors).
    months = [add_months(get_first_day(as_of), -n) for n in range(11, -1, -1)]
    month_ends = [min(str(get_last_day(m)), as_of) for m in months]
    ar_series = open_invoice_balances(company, "Sales Invoice", [as_of, *month_ends])
    ap_series = open_invoice_balances(company, "Purchase Invoice", [as_of, *month_ends])
    receivables = ar_series[0]
    inventory   = _gl_cumulative(gl, as_of, "inventory")
    total_current_assets      = cash + receivables + inventory
    total_current_liabilities = ap_series[0]

    working_capital = total_current_assets - total_current_liabilities
    current_ratio = min(round(total_current_assets / total_current_liabilities, 2), 10.0) if total_current_liabilities > 1000 else None
    quick_ratio   = min(round((cash + receivables) / total_current_liabilities, 2), 10.0) if total_current_liabilities > 1000 else None

    # ── DSO / DPO / DIO ───────────────────────────────────────────────────
    # DSO/DPO come from finance_days, the one definition the Receivables and
    # Payables tabs also use: open invoices / average daily billing.
    def _window(doctype: str):
        # Ends at the LAST posted document on or before `as_of`, not at `as_of`: when
        # the ledger runs behind the calendar, a window ending there counts empty days
        # and inflates DSO/DPO (45 live days / 90 halved the average).
        t = frappe.qb.DocType(doctype)
        last = (
            frappe.qb.from_(t).select(Max(t.posting_date))
            .where((t.company.isin(permitted_companies({"company": company}))) & (t.docstatus == 1) & (t.posting_date <= as_of))
            .run()[0][0]
        )
        if not last:
            return None
        last = getdate(last)
        # BETWEEN is inclusive: 90 days by default. Never before the first posting.
        first = max(getdate(start), getdate(gl_first)) if start else last - timedelta(days=89)
        return (first, last, (last - first).days + 1) if first <= last else None

    def _daily_avg(doctype: str) -> float | None:
        w = _window(doctype)
        if not w:
            return None
        t = frappe.qb.DocType(doctype)
        total = (
            frappe.qb.from_(t).select(Coalesce(Sum(t.grand_total), 0))
            .where((t.company.isin(permitted_companies({"company": company}))) & (t.docstatus == 1) & t.posting_date.between(w[0], w[1]))
            .run()[0][0]
        )
        return float(total or 0) / w[2] or None

    avg_daily_purchases = _daily_avg("Purchase Invoice")
    # DIO is stock held against cost of goods SOLD, taken from the ledger over the
    # sales window. Purchase invoices are tax-inclusive and are not what left stock
    # (₹41.4M vs ₹34.9M here). Without a COGS account (no perpetual inventory) fall
    # back to purchases rather than reporting 0 days.
    sw = _window("Sales Invoice")
    avg_daily_cogs = (_gl_sum_period(gl, str(sw[0]), str(sw[1]), "cogs") / sw[2] if sw else 0) or avg_daily_purchases

    # None, not 0 or a capped 365, when the window has nothing to measure: an
    # empty period has no cycle, and "0 days" would read as a finding.
    # On today's book DSO and DPO are the shared 12-month figures every page prints; a past
    # `as_of` has no shared twin and is measured over its own window.
    on_today = as_of >= min(today_str, date.today().isoformat())
    dso = shared_dso(company)["days"] if on_today else days_outstanding(company, "Sales Invoice", start, as_of)
    dpo = shared_dso(company, "Purchase Invoice")["days"] if on_today else days_outstanding(company, "Purchase Invoice", start, as_of)
    dio = inventory / float(avg_daily_cogs) if (avg_daily_cogs or 0) > 0 else None
    dso, dpo, dio = (None if v is None else min(v, 365) for v in (dso, dpo, dio))
    ccc = max(min(dso + dio - dpo, 365), -365) if None not in (dso, dpo, dio) else None

    # ── Monthly working capital trends, the 12 months to `as_of` ──────────
    # Same bases as the headline: GL cash and stock, open invoices.
    trends = []
    for i, month in enumerate(months):
        month_end = month_ends[i]
        ca = (_gl_cumulative(gl, month_end, "cash")
              + ar_series[i + 1]
              + _gl_cumulative(gl, month_end, "inventory"))
        cl = ap_series[i + 1]
        trends.append({
            "period": month.strftime('%Y-%m'),
            "current_assets": ca,
            "current_liabilities": cl,
            "working_capital": ca - cl,
            "current_ratio": round(ca / cl, 2) if cl > 0 else None,
        })
    if trends:  # latest point is the book position on `as_of`, matching the headline
        trends[-1].update(
            current_assets=total_current_assets,
            working_capital=working_capital,
            current_ratio=round(total_current_assets / total_current_liabilities, 2) if total_current_liabilities > 0 else None,
        )

    return {
        "period": {"start": start, "end": as_of},
        "cash": cash,
        "receivables": receivables,
        "inventory": inventory,
        "total_current_assets": total_current_assets,
        "total_current_liabilities": total_current_liabilities,
        "working_capital": working_capital,
        "current_ratio": current_ratio,
        "quick_ratio": quick_ratio,
        "dso": None if dso is None else round(dso, 1),
        "dpo": None if dpo is None else round(dpo, 1),
        "dio": None if dio is None else round(dio, 1),
        "cash_conversion_cycle": None if ccc is None else round(ccc, 1),
        "trends": trends
    }


def _rolling_90_day_windows(now, count: int = 8) -> list:
    """`count` contiguous 90-day windows, newest ending `now`, as dicts with
    start/end (ISO) and a label.

    Windows are inclusive at both ends, so each starts 89 days before its end
    and a day is never counted in two windows. They are not calendar quarters,
    so each is labelled by the date it ends on (a quarter label put "Q3 2026" on
    May-Jul and could repeat for two windows)."""
    windows = []
    for q in range(count):
        end_date = now - timedelta(days=q * 90)
        start_date = end_date - timedelta(days=89)
        windows.append({
            "start": start_date.strftime('%Y-%m-%d'),
            "end": end_date.strftime('%Y-%m-%d'),
            "label": end_date.strftime('%Y-%m-%d'),
        })
    return windows


def calculate_ratio_trends(intelligence, start: str | None = None, end: str | None = None) -> Dict[str, Any]:
    """Financial ratios over time.

    `trends` are eight contiguous 90-day windows ending at the last posting on or
    before `end` (default today). The cards (`current_ratios`) are the latest
    window, or with `start` the whole `start`..`end` period, annualised by its length."""
    from nakhoda.intelligence.sales_intelligence import gross_margin_totals

    gl = _gl_daily_cache(intelligence)
    today = datetime.now().strftime('%Y-%m-%d')
    end = min(end, today) if end else today
    anchor = _last_trading_date(gl, end)
    quarters = _rolling_90_day_windows(getdate(anchor))
    company = intelligence.company

    # Each window is 90 days of flow over a point-in-time balance; the benchmarks
    # for ROE/ROA/ROCE/turnover are yearly, so scale those by 365/90.
    ann = 365 / 90

    ends = [q["end"] for q in quarters]
    ar_at = dict(zip(ends, open_invoice_balances(company, "Sales Invoice", ends), strict=True))
    ap_at = dict(zip(ends, open_invoice_balances(company, "Purchase Invoice", ends), strict=True))

    # The same windows one year earlier (PY), each carrying the label of the window it lines up with.
    py_windows = [(q["label"], str(add_years(q["start"], -1)), str(add_years(q["end"], -1))) for q in quarters]
    py_ends = [w_end for _, _, w_end in py_windows]
    ar_at.update(zip(py_ends, open_invoice_balances(company, "Sales Invoice", py_ends), strict=True))
    ap_at.update(zip(py_ends, open_invoice_balances(company, "Purchase Invoice", py_ends), strict=True))

    def _row(label, w_start, w_end, ann, prev_loan_balance, book_cash):
        """(ratios for the flow over w_start..w_end on the balances at w_end, loan balance at w_end)."""
        revenue          = abs(_gl_sum_period(gl, w_start, w_end, "income"))
        expenses         = abs(_gl_sum_period(gl, w_start, w_end, "expense"))
        depreciation     = abs(_gl_sum_period(gl, w_start, w_end, "dep"))
        interest_expense = abs(_gl_sum_period(gl, w_start, w_end, "interest"))

        assets      = abs(_gl_cumulative(gl, w_end, "asset"))
        liabilities = abs(_gl_cumulative(gl, w_end, "liability"))
        equity      = _gl_equity(gl, w_end)
        # Latest window uses book cash (post-dated payments already out), like the
        # Working Capital tab and Cash Position card; older windows have no such split.
        cash        = get_cash_total(intelligence) if book_cash else _gl_cumulative(gl, w_end, "cash")
        # Open invoices, as on the Working Capital tab.
        receivables = ar_at[w_end]
        inventory   = _gl_cumulative(gl, w_end, "inventory")
        payables    = ap_at[w_end]
        loan_balance = abs(_gl_cumulative(gl, w_end, "loan"))

        gm = gross_margin_totals(w_start, w_end, company)
        net_income = revenue - expenses

        current_assets      = cash + receivables + inventory
        current_liabilities = payables
        working_capital     = current_assets - current_liabilities

        # ── Derived metrics ───────────────────────────────────────────────
        # Only a *reduction* counts as debt service; a rise in balance is
        # financing inflow (new borrowing), not an outflow DSCR should penalise.
        principal_repaid = max(0.0, prev_loan_balance - loan_balance) if prev_loan_balance is not None else 0.0

        # Capital employed = total assets - current liabilities (trade payables,
        # the same current-liability definition the Current Ratio uses). Taken
        # before the asset floor below so a tiny balance cannot inflate ROCE.
        capital_employed = assets - payables
        # Avoid division issues - use reasonable defaults
        assets = assets if assets > 1000 else 1
        equity = equity if equity > 1000 else 1

        # EBIT/EBITDA add back interest and D&A, both already netted into
        # `expenses` above. No tax add-back: this CoA carries no income-tax /
        # provision-for-tax account distinct from indirect taxes (customs
        # duty, GST) that are real operating costs and must stay expensed.
        ebit = net_income + interest_expense
        ebitda = ebit + depreciation
        total_debt_service = interest_expense + principal_repaid

        return {
            "period": label,
            "gross_margin": gm["overall_margin"] if gm["total_revenue"] > 0 else None,
            "net_margin": round(net_income / revenue * 100, 1) if revenue > 0 else None,
            "roe": round(net_income * ann / equity * 100, 1) if equity > 1000 else None,
            "roa": round(net_income * ann / assets * 100, 1) if assets > 1000 else None,
            "debt_to_equity": round(liabilities / equity, 2) if equity > 1000 else None,
            "asset_turnover": round(revenue * ann / assets, 2) if assets > 1000 else None,
            "ebitda": round(ebitda, 2),
            "ebit": round(ebit, 2),
            "roce": round(ebit * ann / capital_employed * 100, 1) if capital_employed > 1000 else None,
            "ebitda_margin": round(ebitda / revenue * 100, 1) if revenue > 0 else None,
            # Capped like `current_ratio`/`dso`/`ccc` above: a turnover or
            # coverage ratio computed from a denominator just over the 1000
            # epsilon (e.g. working capital of 1,050 against six-figure
            # revenue) explodes into triple digits that are a threshold
            # artifact, not a business signal.
            "working_capital_turnover": max(-20.0, min(20.0, round(revenue * ann / working_capital, 2))) if working_capital > 1000 else None,
            "interest_coverage": max(-20.0, min(20.0, round(ebit / interest_expense, 2))) if interest_expense > 1000 else None,
            "dscr": max(-10.0, min(10.0, round(ebitda / total_debt_service, 2))) if total_debt_service > 1000 else None,
        }, loan_balance

    ratio_trends = []
    # Loan-type liability balance as of the *previous* (older) iteration's
    # quarter-end, which is exactly this quarter's start balance: the 90-day
    # windows above are contiguous (quarter q's start == quarter q+1's end) and
    # this walk runs oldest-to-newest.
    prev_loan_balance = None
    for q in reversed(quarters):
        row, prev_loan_balance = _row(
            q["label"], q["start"], q["end"], ann, prev_loan_balance, q is quarters[0] and anchor == today
        )
        ratio_trends.append(row)

    prior_year = []
    prev_loan_balance = None
    for label, w_start, w_end in reversed(py_windows):
        row, prev_loan_balance = _row(label, w_start, w_end, ann, prev_loan_balance, False)
        row["window"] = {"start": w_start, "end": w_end}
        prior_year.append(row)

    current = ratio_trends[-1] if ratio_trends else {}
    period_start = None
    if start:
        period_start = max(start, min((r['_pd'] for r in gl), default=start))  # not before the books began
        days = (getdate(anchor) - getdate(period_start)).days + 1
        before = abs(_gl_cumulative(gl, str(getdate(period_start) - timedelta(days=1)), "loan"))
        current = _row(f"{period_start} to {anchor}", period_start, anchor, 365 / days, before, anchor == today)[0] if days > 0 else {}

    # Industry benchmarks (Kenya SME averages - indicative)
    benchmarks = {
        "gross_margin": 35.0,
        "net_margin": 10.0,
        "roe": 15.0,
        "roa": 8.0,
        "debt_to_equity": 1.5,
        "asset_turnover": 1.2,
        "ebitda_margin": 15.0,
        "working_capital_turnover": 4.0,
        "interest_coverage": 3.0,
        "dscr": 1.25,
        # Same target the Break-Even tab uses (Nakhoda Intelligence Settings, default 15).
        "roce": float(frappe.db.get_single_value("Nakhoda Intelligence Settings", "roce_target") or 15),
    }

    def _status(value, benchmark, higher_is_better=True):
        """'unavailable' (neutral, not a red flag) when the ratio has no
        meaningful denominator -- e.g. no equity or no debt to service --
        rather than forcing it through the good/warning split with a
        fabricated 0."""
        if value is None:
            return "unavailable"
        ok = value >= benchmark if higher_is_better else value <= benchmark
        return "good" if ok else "warning"

    def _card(name, key, higher_is_better=True):
        value = current.get(key)
        return {
            "name": name,
            "value": value,
            "benchmark": benchmarks[key],
            "status": _status(value, benchmarks[key], higher_is_better),
        }

    return {
        # A window that starts after the last posting has no ratios; report the window asked for.
        "period": {"start": period_start, "end": end if start and not current else anchor},
        "current_ratios": current,
        "trends": ratio_trends,
        "prior_year": prior_year,
        "benchmarks": benchmarks,
        "ratio_cards": [
            _card("Gross Margin", "gross_margin"),
            _card("Net Margin", "net_margin"),
            _card("ROE", "roe"),
            _card("ROA", "roa"),
            _card("Debt/Equity", "debt_to_equity", higher_is_better=False),
            _card("Asset Turnover", "asset_turnover"),
            _card("EBITDA Margin", "ebitda_margin"),
            _card("Working Capital Turnover", "working_capital_turnover"),
            _card("Interest Coverage", "interest_coverage"),
            _card("DSCR", "dscr"),
            _card("ROCE", "roce"),
        ]
    }
