from __future__ import annotations
# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Data collection helpers for Strategic Finance Intelligence.
All _get_*() methods, _format_currency(), and sanitize_for_json().
"""

import frappe
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, Any, List, Optional, TYPE_CHECKING
from frappe.query_builder import Case
from frappe.query_builder.functions import Abs, Coalesce, Min, Sum
from frappe.utils import add_months, get_first_day

from nakhoda.intelligence.tab_briefs import money
from nakhoda.intelligence.permissions import permitted_companies
from nakhoda.intelligence.shared_metrics import FD_PREFIX

if TYPE_CHECKING:
    pass



def sanitize_for_json(obj):
    """Convert numpy types to native Python types for JSON serialization"""
    import numpy as np
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(item) for item in obj]
    elif isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, np.bool_):
        return bool(obj)
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return sanitize_for_json(obj.tolist())
    else:
        return obj


def format_currency(intelligence, value: float) -> str:
    """Helper to format currency for insights (same text as every other narrative figure)."""
    return money(value, getattr(intelligence, "base_currency", None))


def get_current_fiscal_year(intelligence) -> Dict[str, Any]:
    """Get current fiscal year for the company"""
    today = datetime.now().date()
    FiscalYear = frappe.qb.DocType("Fiscal Year")
    rows = (
        frappe.qb.from_(FiscalYear)
        .select(FiscalYear.name, FiscalYear.year_start_date, FiscalYear.year_end_date)
        .where((today >= FiscalYear.year_start_date) & (today <= FiscalYear.year_end_date))
        .orderby(FiscalYear.year_start_date, order=frappe.qb.desc)
        .limit(1)
        .run(as_dict=True)
    )

    if rows:
        fy = rows[0]
        return {
            "name": fy.name,
            "start_date": str(fy.year_start_date),
            "end_date": str(fy.year_end_date)
        }

    return {
        "name": str(today.year),
        "start_date": f"{today.year}-01-01",
        "end_date": f"{today.year}-12-31"
    }


def _load_cash_breakdown(intelligence) -> None:
    """Compute liquid_cash / fd_balance / total_cash once and cache on the intelligence object.

    Book balance: post-dated entries count, so cheques already written reduce
    cash before they clear. Open payables do not include them (they are
    unallocated payments), so dating the balance at today would overstate the
    forecast's opening cash.

    Mirrors financial_intelligence._cash_accounts(): Bank + Cash by account_type
    plus any account whose name starts with "fixed deposit" (case-insensitive in
    MySQL's default utf8mb4_unicode_ci collation).  Using the name-match for FDs
    is the same heuristic used by the cash-flow tab — one definition everywhere.
    """
    if hasattr(intelligence, '_cash_liquid'):
        return
    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    rows = (
        frappe.qb.from_(gle)
        .join(acc).on(gle.account == acc.name)
        .select(
            acc.account_type,
            acc.account_name,
            Coalesce(Sum(gle.debit - gle.credit), 0).as_("balance"),
        )
        .where(
            acc.account_type.isin(["Cash", "Bank"])
            | acc.account_name.like("Fixed Deposit%")
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.is_cancelled == 0)
        .groupby(acc.account_type, acc.account_name)
        .run(as_dict=True)
    )
    total, fd = 0.0, 0.0
    for r in rows:
        bal = float(r.balance or 0)
        total += bal
        if (r.account_name or "").lower().startswith(FD_PREFIX):
            fd += bal
    intelligence._cash_total = round(total, 2)
    intelligence._cash_fd = round(fd, 2)
    intelligence._cash_liquid = round(total - fd, 2)
    intelligence._cash_balance = intelligence._cash_liquid  # backward-compat alias


def get_cash_balance(intelligence) -> float:
    """Liquid cash (Bank + Cash accounts, excluding Fixed Deposits).
    Cached on the intelligence object to avoid repeat DB scans."""
    _load_cash_breakdown(intelligence)
    return intelligence._cash_liquid


def get_cash_fd_balance(intelligence) -> float:
    """Fixed deposit balance. Cached."""
    _load_cash_breakdown(intelligence)
    return intelligence._cash_fd


def get_cash_total(intelligence) -> float:
    """Total cash including fixed deposits. Cached."""
    _load_cash_breakdown(intelligence)
    return intelligence._cash_total


# Groups that hold owners' capital. A Tally-style chart files them under
# Liabilities ("Capital Account"), so `root_type == "Equity"` alone reports
# zero equity and counts the partners' capital as debt.
EQUITY_GROUPS = ("Capital Account", "Reserves and Surplus", "Reserves & Surplus")


def _equity_accounts(company: str) -> list:
    acc, grp = frappe.qb.DocType("Account"), frappe.qb.DocType("Account").as_("grp")
    return [r[0] for r in (
        frappe.qb.from_(acc)
        .join(grp).on((grp.company == acc.company) & (grp.lft <= acc.lft) & (grp.rgt >= acc.rgt))
        .select(acc.name).distinct()
        .where((acc.company.isin(permitted_companies({"company": company}))) & (grp.is_group == 1) & grp.account_name.isin(EQUITY_GROUPS))
        .run()
    )]


def _gl_daily_cache(intelligence) -> list:
    """One GL Entry × Account scan grouped by posting_date — all history up to today.

    Returns a list of dicts (oldest-first) with 16 CASE-SUM columns covering
    every aggregate shape needed by calculate_ratio_trends (8 × 2 queries),
    calculate_executive_summary (9 GL queries), compare_periods (6 queries),
    analyze_working_capital (3 GL queries), and generate_scenario_analysis.
    All those functions slice this in-memory list in Python; the DB pays for
    a single full GL scan per train() call instead of 34+ individual queries.

    Security: scoped to `intelligence.company`, identical to every other
    frappe.qb query in this module.  Cached on `intelligence._gl_daily` so
    the result is reused without re-computing within one train() invocation.
    """
    if hasattr(intelligence, '_gl_daily'):
        return intelligence._gl_daily

    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    equity_names = _equity_accounts(intelligence.company)
    is_equity = acc.root_type == "Equity"
    is_liability = acc.root_type == "Liability"
    if equity_names:
        is_equity = is_equity | acc.name.isin(equity_names)
        is_liability = is_liability & ~acc.name.isin(equity_names)
    today = datetime.now().strftime('%Y-%m-%d')
    # Period Closing Vouchers shift P&L into equity on a year's last day: not trading,
    # so kept out of the P&L columns (they still count in the cumulative balance columns).
    trading = gle.voucher_type != "Period Closing Voucher"

    rows = (
        frappe.qb.from_(gle)
        .join(acc)
        .on(gle.account == acc.name)
        .select(
            gle.posting_date,
            # ── P&L (period sums) ──────────────────────────────────────────
            Sum(Case().when((acc.root_type == "Income") & trading,
                            gle.credit - gle.debit).else_(0)).as_("income"),
            Sum(Case().when((acc.root_type == "Expense") & trading,
                            gle.debit - gle.credit).else_(0)).as_("expense"),
            Sum(Case().when((acc.account_type == "Depreciation") & trading,
                            gle.debit - gle.credit).else_(0)).as_("dep"),
            Sum(Case().when(
                (acc.root_type == "Expense") & acc.name.like("%Interest%") & trading,
                gle.debit - gle.credit,
            ).else_(0)).as_("interest"),
            # ── Balance sheet (cumulative) ─────────────────────────────────
            Sum(Case().when(acc.root_type == "Asset",
                            gle.debit - gle.credit).else_(0)).as_("asset"),
            Sum(Case().when(
                (acc.root_type == "Asset") & (acc.is_group == 0),
                gle.debit - gle.credit,
            ).else_(0)).as_("asset_leaf"),
            Sum(Case().when(is_liability, gle.credit - gle.debit).else_(0)).as_("liability"),
            Sum(Case().when(is_liability & (acc.is_group == 0), gle.credit - gle.debit).else_(0)).as_("liability_leaf"),
            Sum(Case().when(is_equity, gle.credit - gle.debit).else_(0)).as_("equity"),
            # Profit not yet closed into equity (incl. closing entries, which net
            # earlier years to zero here and move them into the closing account).
            Sum(Case().when(acc.root_type.isin(["Income", "Expense"]),
                            gle.credit - gle.debit).else_(0)).as_("retained"),
            Sum(Case().when(
                acc.account_type.isin(["Cash", "Bank"]) | acc.account_name.like("Fixed Deposit%"),
                gle.debit - gle.credit,
            ).else_(0)).as_("cash"),
            Sum(Case().when(acc.account_type == "Receivable",
                            gle.debit - gle.credit).else_(0)).as_("receivable"),
            Sum(Case().when(acc.account_type == "Stock",
                            gle.debit - gle.credit).else_(0)).as_("inventory"),
            Sum(Case().when((acc.account_type == "Cost of Goods Sold") & trading,
                            gle.debit - gle.credit).else_(0)).as_("cogs"),
            Sum(Case().when(acc.account_type == "Payable",
                            gle.credit - gle.debit).else_(0)).as_("payable"),
            Sum(Case().when(
                (acc.root_type == "Liability")
                & (acc.name.like("%Loan%") | acc.name.like("%Overdraft%")),
                gle.credit - gle.debit,
            ).else_(0)).as_("loan"),
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.is_cancelled == 0)
        .where(gle.posting_date <= today)
        .groupby(gle.posting_date)
        .orderby(gle.posting_date)
        .run(as_dict=True)
    )

    # Pre-stringify posting_date once; all callers compare against ISO strings.
    for r in rows:
        r['_pd'] = str(r.posting_date)

    intelligence._gl_daily = rows
    return rows


def _gl_sum_period(gl: list, start: str, end: str, col: str) -> float:
    """Sum `col` for all rows where posting_date ∈ [start, end] (ISO strings, inclusive)."""
    return sum(float(r.get(col) or 0) for r in gl if start <= r['_pd'] <= end)


def _gl_cumulative(gl: list, up_to: str, col: str) -> float:
    """Cumulative sum of `col` for all rows where posting_date ≤ up_to."""
    return sum(float(r.get(col) or 0) for r in gl if r['_pd'] <= up_to)


def _gl_equity(gl: list, up_to: str) -> float:
    """Owners' equity: capital and reserves plus profit not yet closed into them."""
    return _gl_cumulative(gl, up_to, "equity") + _gl_cumulative(gl, up_to, "retained")


def _last_trading_date(gl: list, today: str) -> str:
    """Last day with income or expense posted. Ratio windows end here, not at
    `today`: when the ledger lags the calendar, a window ending today counts
    empty days and understates every flow ratio (turnover, ROA, ROCE)."""
    return max((r['_pd'] for r in gl if (r.get("income") or r.get("expense")) and r['_pd'] <= today), default=today)



def get_monthly_financial_trends(intelligence) -> List[Dict]:
    """Monthly revenue/expense trends for last 12 months — reads _gl_daily_cache."""
    today = datetime.now().strftime('%Y-%m-%d')
    twelve_months_ago = str(add_months(get_first_day(today), -11))

    gl = _gl_daily_cache(intelligence)
    month_income: dict = defaultdict(float)
    month_expense: dict = defaultdict(float)
    for r in gl:
        pd = r['_pd']
        if pd < twelve_months_ago or pd > today:
            continue
        month = pd[:7]
        if inc := float(r.income or 0):
            month_income[month] += inc
        if exp := float(r.expense or 0):
            month_expense[month] += exp

    result = []
    for period in sorted(set(month_income) | set(month_expense)):
        revenue  = abs(month_income.get(period, 0.0))
        expenses = abs(month_expense.get(period, 0.0))
        result.append({
            "period": period,
            "revenue": revenue,
            "expenses": expenses,
            "net_income": revenue - expenses,
            "margin": round((revenue - expenses) / revenue * 100, 1) if revenue > 0 else None,
        })
    return result



def get_expense_breakdown(intelligence) -> List[Dict[str, Any]]:
    """Get expense breakdown by category for current fiscal year"""
    fy_start = intelligence.fiscal_year["start_date"]
    today = datetime.now().strftime('%Y-%m-%d')

    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")

    # Get expense accounts with their totals. The legacy SQL used a LEFT JOIN
    # with the period filter inside the JOIN clause (so accounts without
    # postings still show). With PyPika the equivalent is a subquery
    # over filtered GLE joined to Account.
    gle_period = (
        frappe.qb.from_(gle)
        .select(
            gle.account.as_("account"),
            Coalesce(Sum(gle.debit - gle.credit), 0).as_("amount"),
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.is_cancelled == 0)
        .where(gle.posting_date.between(fy_start, today))
        .groupby(gle.account)
    )

    raw_expenses = (
        frappe.qb.from_(acc)
        .left_join(gle_period)
        .on(gle_period.account == acc.name)
        .select(
            acc.account_name.as_("category"),
            acc.parent_account,
            Coalesce(gle_period.amount, 0).as_("amount"),
        )
        .where(acc.root_type == "Expense")
        .where(acc.is_group == 0)
        .where(acc.company.isin(intelligence.companies))
        .orderby(Coalesce(gle_period.amount, 0), order=frappe.qb.desc)
        .run(as_dict=True)
    )

    # Zero-balance accounts are dropped in Python (HAVING is brittle in MariaDB).
    # Everything past the top 10 folds into "Other", so the total and every
    # share are against all expenses, not just the ten largest.
    expenses = [e for e in raw_expenses if (e.get("amount") or 0) > 0][:10]

    # Calculate total and percentages. The total is the signed sum over every
    # expense account (equals the P&L); a net-credit account reduces "Other".
    total = sum(float(e.get('amount') or 0) for e in raw_expenses)
    rest = total - sum(float(e.get('amount') or 0) for e in expenses)
    if rest > 0:
        expenses.append({"category": "Other", "amount": rest})

    result = []
    for exp in expenses:
        amount = float(exp.get('amount') or 0)
        pct = round((amount / total * 100), 1) if total > 0 else None
        result.append({
            "category": exp.get('category') or 'Unknown',
            "amount": amount,
            "percentage": pct
        })

    return result


def get_historical_cash_transactions(intelligence, start_date: datetime, end_date: datetime) -> Dict[str, Dict]:
    """Get categorized historical cash transactions by week"""
    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")

    transactions = (
        frappe.qb.from_(gle)
        .join(acc)
        .on(gle.account == acc.name)
        .select(
            gle.posting_date,
            gle.account,
            acc.account_type,
            acc.root_type,
            acc.parent_account,
            (gle.debit - gle.credit).as_("amount"),
            gle.voucher_type,
            gle.voucher_no,
            gle.against,
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.posting_date.between(start_date, end_date))
        .where(acc.account_type.isin(["Cash", "Bank"]))
        .where(gle.is_cancelled == 0)
        .orderby(gle.posting_date)
        .run(as_dict=True)
    )

    weeks_data = {}

    for txn in transactions:
        posting_date = txn.posting_date
        if isinstance(posting_date, str):
            posting_date = datetime.strptime(posting_date, '%Y-%m-%d').date()

        # Find week start (Monday)
        days_since_monday = posting_date.weekday()
        week_start = posting_date - timedelta(days=days_since_monday)
        week_key = str(week_start)

        if week_key not in weeks_data:
            weeks_data[week_key] = {
                'inflows': {'ar_collections': 0, 'other_receipts': 0, 'total': 0},
                'outflows': {'ap_payments': 0, 'payroll': 0, 'operating_expenses': 0, 'taxes': 0, 'total': 0},
                'net_flow': 0
            }

        amount = float(txn.amount or 0)
        voucher_type = txn.voucher_type or ''
        against = txn.against or ''

        if amount > 0:  # Inflow (debit to cash)
            if voucher_type == 'Sales Invoice' or 'receivable' in against.lower():
                weeks_data[week_key]['inflows']['ar_collections'] += amount
            else:
                weeks_data[week_key]['inflows']['other_receipts'] += amount
            weeks_data[week_key]['inflows']['total'] += amount
        else:  # Outflow (credit from cash)
            abs_amount = abs(amount)
            if voucher_type == 'Purchase Invoice' or 'payable' in against.lower():
                weeks_data[week_key]['outflows']['ap_payments'] += abs_amount
            elif 'salary' in against.lower() or 'payroll' in against.lower() or 'wages' in against.lower():
                weeks_data[week_key]['outflows']['payroll'] += abs_amount
            elif 'tax' in against.lower() or 'vat' in against.lower() or 'paye' in against.lower():
                weeks_data[week_key]['outflows']['taxes'] += abs_amount
            else:
                weeks_data[week_key]['outflows']['operating_expenses'] += abs_amount
            weeks_data[week_key]['outflows']['total'] += abs_amount

        weeks_data[week_key]['net_flow'] = (
            weeks_data[week_key]['inflows']['total'] -
            weeks_data[week_key]['outflows']['total']
        )

    return weeks_data


def get_ar_collections_by_week(intelligence, start_date: datetime, end_date: datetime) -> Dict[str, Dict]:
    """Get expected AR collections by week based on due dates"""
    si = frappe.qb.DocType("Sales Invoice")
    receivables = (
        frappe.qb.from_(si)
        .select(si.name, si.due_date, si.outstanding_amount, si.customer)
        .where(si.company.isin(intelligence.companies))
        .where(si.docstatus == 1)
        .where(si.outstanding_amount > 0)
        .where(si.due_date.between(start_date, end_date))
        .orderby(si.due_date)
        .run(as_dict=True)
    )

    weeks = {}

    for inv in receivables:
        due_date = inv.due_date
        if isinstance(due_date, str):
            due_date = datetime.strptime(due_date, '%Y-%m-%d').date()

        days_since_monday = due_date.weekday()
        week_start = due_date - timedelta(days=days_since_monday)
        week_key = str(week_start)

        if week_key not in weeks:
            weeks[week_key] = {'amount': 0, 'count': 0, 'invoices': []}

        weeks[week_key]['amount'] += float(inv.outstanding_amount or 0)
        weeks[week_key]['count'] += 1
        weeks[week_key]['invoices'].append(inv.name)

    # Also add overdue receivables to week 0 (current week)
    overdue_rows = (
        frappe.qb.from_(si)
        .select(Coalesce(Sum(si.outstanding_amount), 0).as_("total"))
        .where(si.company.isin(intelligence.companies))
        .where(si.docstatus == 1)
        .where(si.outstanding_amount > 0)
        .where(si.due_date < start_date)
        .run(as_dict=True)
    )
    overdue = float(overdue_rows[0].total or 0) if overdue_rows else 0.0

    # Distribute overdue across first 4 weeks (assume gradual collection)
    if overdue > 0:
        weekly_overdue = overdue / 4
        for week_offset in range(4):
            week_date = start_date + timedelta(weeks=week_offset)
            if hasattr(week_date, 'date') and callable(week_date.date):
                week_date = week_date.date()
            days_since_monday = week_date.weekday()
            week_start = week_date - timedelta(days=days_since_monday)
            week_key = str(week_start)

            if week_key not in weeks:
                weeks[week_key] = {'amount': 0, 'count': 0, 'invoices': []}
            weeks[week_key]['amount'] += weekly_overdue

    return weeks


def get_ap_payments_by_week(intelligence, start_date: datetime, end_date: datetime) -> Dict[str, Dict]:
    """Get expected AP payments by week based on due dates"""
    pi = frappe.qb.DocType("Purchase Invoice")
    payables = (
        frappe.qb.from_(pi)
        .select(pi.name, pi.due_date, pi.outstanding_amount, pi.supplier)
        .where(pi.company.isin(intelligence.companies))
        .where(pi.docstatus == 1)
        .where(pi.outstanding_amount > 0)
        .where(pi.due_date.between(start_date, end_date))
        .orderby(pi.due_date)
        .run(as_dict=True)
    )

    weeks = {}

    for inv in payables:
        due_date = inv.due_date
        if isinstance(due_date, str):
            due_date = datetime.strptime(due_date, '%Y-%m-%d').date()

        days_since_monday = due_date.weekday()
        week_start = due_date - timedelta(days=days_since_monday)
        week_key = str(week_start)

        if week_key not in weeks:
            weeks[week_key] = {'amount': 0, 'count': 0, 'invoices': []}

        weeks[week_key]['amount'] += float(inv.outstanding_amount or 0)
        weeks[week_key]['count'] += 1
        weeks[week_key]['invoices'].append(inv.name)
    # Overdue payables (due before the window) are still owed: spread them over
    # the first 4 weeks, the same assumption get_ar_collections_by_week makes for
    # overdue receivables. Dropping them left the forecast paying only the bills
    # due inside the window.
    overdue_rows = (
        frappe.qb.from_(pi)
        .select(Coalesce(Sum(pi.outstanding_amount), 0).as_("total"))
        .where(pi.company.isin(intelligence.companies))
        .where(pi.docstatus == 1)
        .where(pi.outstanding_amount > 0)
        .where(pi.due_date < start_date)
        .run(as_dict=True)
    )
    overdue = float(overdue_rows[0].total or 0) if overdue_rows else 0.0
    if overdue > 0:
        for week_offset in range(4):
            week_date = start_date + timedelta(weeks=week_offset)
            if hasattr(week_date, 'date') and callable(week_date.date):
                week_date = week_date.date()
            week_key = str(week_date - timedelta(days=week_date.weekday()))
            weeks.setdefault(week_key, {'amount': 0, 'count': 0, 'invoices': []})
            weeks[week_key]['amount'] += overdue / 4

    return weeks


def get_payroll_for_week(intelligence, week_start, payroll_pattern: Dict) -> float:
    """Get expected payroll amount for a specific week"""
    if not payroll_pattern.get('detected'):
        return 0

    if isinstance(week_start, str):
        week_start = datetime.strptime(week_start, '%Y-%m-%d').date()
    elif hasattr(week_start, 'date') and callable(week_start.date):
        week_start = week_start.date()

    week_end = week_start + timedelta(days=6)
    next_payroll = payroll_pattern.get('next_date')

    if not next_payroll:
        return 0

    next_payroll_date = datetime.strptime(next_payroll, '%Y-%m-%d').date()
    frequency = payroll_pattern.get('frequency', 'monthly')
    typical_amount = payroll_pattern.get('typical_amount', 0)

    payroll_in_week = week_start <= next_payroll_date <= week_end

    if payroll_in_week:
        return typical_amount

    if frequency == 'weekly':
        interval = 7
    elif frequency == 'bi-weekly':
        interval = 14
    elif frequency == 'semi-monthly':
        interval = 15
    else:
        interval = None

    # Check if any subsequent payroll dates fall in this week. Monthly steps by
    # calendar month from next_date (a flat 30 days drifts off a month-end payroll).
    iteration = 0
    check_date = next_payroll_date
    max_iterations = 20  # Safety limit

    while check_date <= week_end and iteration < max_iterations:
        if week_start <= check_date <= week_end:
            return typical_amount
        iteration += 1
        check_date = (
            add_months(next_payroll_date, iteration)
            if interval is None
            else check_date + timedelta(days=interval)
        )

    return 0


def _weeks_of_history(intelligence, today: str) -> int:
    """Weeks (1..12) of Cash/Bank GL history available up to `today`, so a
    young ledger is not averaged over 12 mostly-empty weeks.
    Cached on intelligence — result is constant within a single train() call."""
    if hasattr(intelligence, '_woh'):
        return intelligence._woh
    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    rows = (
        frappe.qb.from_(gle)
        .join(acc)
        .on(gle.account == acc.name)
        .select(Min(gle.posting_date).as_("first_date"))
        .where(gle.company.isin(intelligence.companies))
        .where(gle.posting_date <= today)
        .where(acc.account_type.isin(["Cash", "Bank"]))
        .where(gle.is_cancelled == 0)
        .run(as_dict=True)
    )
    first = rows[0].first_date if rows else None
    if not first:
        result = 12
    else:
        days = (frappe.utils.getdate(today) - frappe.utils.getdate(first)).days
        result = max(1, min(12, -(-days // 7)))
    intelligence._woh = result
    return result


def _combined_weekly_estimates(intelligence) -> tuple:
    """One Cash/Bank GL scan for the 12-week window → (other_receipts_per_week, opex_per_week).

    Merges `estimate_other_receipts` and `estimate_operating_expenses` into a single
    aggregating SELECT with two CASE expressions and caches the result on `intelligence`
    so the 13-week forecast loop pays for one query, not one per non-actual week.
    """
    if hasattr(intelligence, '_weekly_estimates'):
        return intelligence._weekly_estimates

    today = datetime.now().strftime('%Y-%m-%d')
    twelve_weeks_ago = (datetime.now() - timedelta(weeks=12)).strftime('%Y-%m-%d')
    woh = _weeks_of_history(intelligence, today)

    gle = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    net = gle.debit - gle.credit

    # Bank <-> Fixed Deposit / contra moves are transfers, not receipts or spending.
    liquid = [r[0] for r in (
        frappe.qb.from_(acc).select(acc.name)
        .where(acc.company.isin(intelligence.companies))
        .where(acc.account_type.isin(["Cash", "Bank"]) | acc.account_name.like("Fixed Deposit%"))
        .run()
    )]
    against = Coalesce(gle.against, "")
    transfer = None
    for name in liquid:
        c = against.like(f"%{name}%")
        transfer = c if transfer is None else transfer | c
    not_transfer = ~transfer if transfer is not None else (net != 0)

    # Inflows: Cash/Bank debits that are not AR payments or PE receipts.
    receipts_crit = (
        (net > 0)
        & gle.voucher_type.notin(["Sales Invoice", "Payment Entry"])
        & not_transfer
    )
    # Outflows: Cash/Bank credits that are not AP, payroll or tax-related.
    opex_crit = (
        (net < 0)
        & gle.voucher_type.notin(["Purchase Invoice", "Payment Entry"])
        & ~gle.against.like("%Salary%")
        & ~gle.against.like("%Payroll%")
        & ~gle.against.like("%Tax%")
        & ~gle.against.like("%VAT%")
        & not_transfer
    )

    rows = (
        frappe.qb.from_(gle)
        .join(acc)
        .on(gle.account == acc.name)
        .select(
            Coalesce(Sum(Case().when(receipts_crit, net).else_(0)), 0).as_("receipts"),
            Abs(Coalesce(Sum(Case().when(opex_crit, net).else_(0)), 0)).as_("opex"),
        )
        .where(gle.company.isin(intelligence.companies))
        .where(gle.posting_date.between(twelve_weeks_ago, today))
        .where(acc.account_type.isin(["Cash", "Bank"]))
        .where(gle.is_cancelled == 0)
        .run(as_dict=True)
    )
    r = rows[0] if rows else None
    result = (
        float(r.receipts or 0) / woh if r else 0.0,
        float(r.opex or 0) / woh if r else 0.0,
    )
    intelligence._weekly_estimates = result
    return result


def estimate_other_receipts(intelligence, week_start: datetime) -> float:
    """Estimate other receipts (non-AR): average weekly total over the last
    12 weeks, divided by the weeks of history that actually exist."""
    return _combined_weekly_estimates(intelligence)[0]


def estimate_operating_expenses(intelligence, week_start: datetime) -> float:
    """Estimate operating expenses based on historical average"""
    return _combined_weekly_estimates(intelligence)[1]


def get_scheduled_taxes(intelligence, week_start, week_end) -> float:
    """Get scheduled tax payments for a specific week: GST (GSTR-3B) and TDS.

    Due dates and amounts are the same real ones
    nakhoda.intelligence.india_tax_intelligence uses, not a flat percentage guess:

    - GST: GSTR-3B monthly due date (20th) — the actual payment date, since
      GSTR-1 (11th) carries no tax payment. QRMP (quarterly) filers are due
      the 22nd/24th depending on state group; that split is not applied here
      because this codebase has no verified state-to-group source, and on
      this site GST Return Log shows the company filing GSTR-3B monthly
      (consecutive month-over-month periods), the more common case above the
      QRMP turnover threshold. Amount is net GST (output tax − input tax
      credit) actually posted for the prior calendar month, floored at 0 —
      a negative position is ITC carried forward, not a cash inflow.
    - TDS: due the 7th of the following month (Sec 200(1), Income Tax Act,
      non-government deductors). The March-deducted-TDS exception (due 30
      April, not 7 April) is not modelled — a single month a year in a
      rolling forecast. Amount is the real TDS payable-by-section total for
      the prior calendar month.

    Returns 0 if india_compliance is not installed, rather than falling back
    to an estimate with no real filing/ledger data behind it.
    """
    if isinstance(week_start, str):
        week_start = datetime.strptime(week_start, '%Y-%m-%d').date()
    elif hasattr(week_start, 'date') and callable(week_start.date):
        week_start = week_start.date()
    if isinstance(week_end, str):
        week_end = datetime.strptime(week_end, '%Y-%m-%d').date()
    elif hasattr(week_end, 'date') and callable(week_end.date):
        week_end = week_end.date()

    from nakhoda.intelligence.india_tax_intelligence.data import (
        check_india_compliance_installed,
        GST_DUE_DATES,
    )

    if not check_india_compliance_installed():
        return 0.0

    gst_due_day = GST_DUE_DATES.get("gstr3b_monthly_day", 20)
    tds_due_day = 7

    tax_amount = 0.0
    memo = _scheduled_tax_memo(intelligence)

    for day in range((week_end - week_start).days + 1):
        check_date = week_start + timedelta(days=day)
        if check_date.day not in (gst_due_day, tds_due_day):
            continue
        prev_month_start, prev_month_end = _prev_month_bounds(check_date)
        month = prev_month_start.strftime("%Y-%m")
        if month not in memo["gst"]:
            _load_scheduled_tax_months(intelligence, [(prev_month_start, prev_month_end)])

        if check_date.day == gst_due_day:
            tax_amount += memo["gst"][month]
        if check_date.day == tds_due_day:
            tax_amount += memo["tds"][month]

    return round(tax_amount, 2)


def _prev_month_bounds(day):
    end = day.replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end


def _scheduled_tax_memo(intelligence) -> dict:
    """Per-compute memo of the prior month's net GST and TDS payable, keyed by 'YYYY-MM'."""
    if not hasattr(intelligence, "_scheduled_tax_memo"):
        intelligence._scheduled_tax_memo = {"gst": {}, "tds": {}}
    return intelligence._scheduled_tax_memo


def prefetch_scheduled_taxes(intelligence, first_day, last_day) -> None:
    """Load every month `get_scheduled_taxes` will need for `first_day..last_day` in one
    GST-output, one GST-input and one TDS query, instead of three-plus per due date."""
    from nakhoda.intelligence.india_tax_intelligence.data import GST_DUE_DATES, check_india_compliance_installed

    if not check_india_compliance_installed():
        return
    due_days = (GST_DUE_DATES.get("gstr3b_monthly_day", 20), 7)
    memo = _scheduled_tax_memo(intelligence)
    months = {}
    for offset in range((last_day - first_day).days + 1):
        d = first_day + timedelta(days=offset)
        if d.day in due_days:
            start, end = _prev_month_bounds(d)
            if start.strftime("%Y-%m") not in memo["gst"]:
                months[start] = end
    if months:
        _load_scheduled_tax_months(intelligence, sorted(months.items()))


def _load_scheduled_tax_months(intelligence, bounds: list) -> None:
    """Fill the memo for each (month_start, month_end) with one ranged query per source.

    Each source groups by month, so a wide window returns the same per-month rows a
    one-month window would."""
    from nakhoda.intelligence.india_tax_intelligence.data import (
        _company_filter,
        _date_filter,
        _docstatus_filter,
        _tds_account_sections,
        get_gst_input_tax,
        get_gst_output_tax,
        t,
    )

    lo = str(min(s for s, _ in bounds))
    hi = str(max(e for _, e in bounds))
    gst_by_month = {}
    for rows, slot in ((get_gst_output_tax(intelligence, lo, hi), 0), (get_gst_input_tax(intelligence, lo, hi), 1)):
        for r in rows:
            gst_by_month.setdefault(r["month"], [0.0, 0.0])[slot] = sum(
                float(r.get(c, 0) or 0) for c in ("cgst", "sgst", "igst", "cess")
            )

    pi = _date_filter(_docstatus_filter(_company_filter(t("Purchase Invoice"), intelligence.company)), lo, hi)
    ptc = t("Purchase Taxes and Charges")
    joined = pi.join(ptc, pi["name"] == ptc["parent"], how="inner")
    head = ptc["account_head"].lower()
    section_map = _tds_account_sections(intelligence.company)
    filtered = joined.filter(head.like("%tds%") | head.like("%tax deducted%") | ptc["account_head"].isin(list(section_map)))
    agg = filtered.group_by(
        [pi["posting_date"].strftime("%Y-%m").name("month"), filtered["account_head"].name("section")]
    ).aggregate(amount=filtered["base_tax_amount"].sum())
    tds_by_month = {}
    for _, r in agg.execute().iterrows():
        tds_by_month[r["month"]] = tds_by_month.get(r["month"], 0.0) + abs(float(r["amount"] or 0))

    memo = _scheduled_tax_memo(intelligence)
    for start, _ in bounds:
        month = start.strftime("%Y-%m")
        output_total, input_total = gst_by_month.get(month, (0.0, 0.0))
        memo["gst"][month] = max(0.0, output_total - input_total)
        memo["tds"][month] = float(round(tds_by_month.get(month, 0.0), 2))


def get_original_forecast_for_week(intelligence, week_key: str) -> Optional[Dict]:
    """Get the original forecast for a week (for variance calculation)"""
    # This would typically come from a stored forecast
    # For now, return None as we don't have historical forecasts stored
    # Nothing ever stored a forecast under the old Redis key, so this was always
    # None; the cache read had no per-user key and is gone with it.
    return None


def get_week_label(intelligence, week_start: datetime, week_num: int) -> str:
    """Generate a readable label for the week"""
    if isinstance(week_start, str):
        week_start = datetime.strptime(week_start, '%Y-%m-%d')
    elif isinstance(week_start, datetime):
        pass
    else:
        week_start = datetime.combine(week_start, datetime.min.time())

    if week_num == -1:
        return "Last Week"
    elif week_num == 0:
        return "This Week"
    elif week_num == 1:
        return "Next Week"
    else:
        return week_start.strftime('%b %d')
