"""
Financial Intelligence Model

Comprehensive financial analytics for the Financial Intelligence dashboard:
- P&L analysis and profitability
- Cash flow management and runway
- Accounts receivable and payable
- Forex exposure analysis

All aggregates are computed via Ibis against the site's own MariaDB; the
Python process only ever materialises the final, already-aggregated result
(normally a few hundred rows). No pandas/sklearn, no training, no caching.

Financial ratios and budget variance have their own modules under
`nakhoda.intelligence.strategic_finance` and `nakhoda.intelligence.budget_variance_intelligence`
to keep one canonical computation per metric; see FinancialRatiosTab.vue /
BudgetVarianceTab.vue.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import frappe

from nakhoda.intelligence.ibis_source import (
    base_currency as _base_currency,
    company_filter,
    default_company,
    gl_ledger,
    t,
)
from nakhoda.intelligence.utils import date_filter_bounds, parse_date_filter
from nakhoda.intelligence.finance_days import open_invoice_balances
from nakhoda.intelligence.shared_metrics import (
    AVG_OVERDUE_BASIS,
    FD_PREFIX,
    LIQUID_CASH_BASIS,
    TOTAL_CASH_BASIS,
    cash_runway_severity,
    dso as shared_dso,
    open_balance_stats,
    revenue_growth,
)

# Balances (cash, receivables, payables) are compared with this many days ago, whatever the date filter.
PRIOR_DAYS = 30


def _now_iso() -> str:
    return datetime.now().isoformat()


def _today() -> str:
    return datetime.now().date().isoformat()


def _fiscal_year_for(company: str) -> dict[str, str]:
    """Return {name, start_date, end_date} for the fiscal year that contains
    today (calendar fallback if the company has no Fiscal Year record)."""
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
        row = rows[0]
        return {
            "name": row.name,
            "start_date": str(row.year_start_date),
            "end_date": str(row.year_end_date),
        }
    return {
        "name": str(today.year),
        "start_date": f"{today.year}-01-01",
        "end_date": f"{today.year}-12-31",
    }


class FinancialIntelligence:
    """Pure-Ibis financial analytics. No training, no caching."""

    def __init__(self, date_filter: str = "12m"):
        self.model_name = "FinancialIntelligence"
        self.date_filter = date_filter
        self.company = default_company()
        self.base_currency = _base_currency(self.company)
        self.fiscal_year = _fiscal_year_for(self.company) if self.company else None

    def train(self) -> dict[str, Any]:
        """Generate comprehensive financial intelligence."""
        result = {
            "status": "success",
            "generated_at": _now_iso(),
            "company": self.company,
            "base_currency": self.base_currency,
            "revenue_growth": revenue_growth(company=self.company),
            "overview": self._calculate_financial_overview(),
            "cash_flow": self._calculate_cash_flow(),
            "receivables": self._analyze_receivables(),
            "payables": self._analyze_payables(),
            "forex": self._analyze_forex_exposure(),
        }
        result["payables"]["cash_adequacy_7d"] = _cash_adequacy_7d(result["payables"], result["cash_flow"])
        result["date_filter"] = self.date_filter
        return result

    def executive_view(self) -> dict[str, Any]:
        """What the Executive rollup reads of `train()`: the selected window's revenue and profit
        (`overview.period`) and the runway figures (`cash_flow`), computed by the same code.
        The rest of `train()` -- breakdowns, prior periods, gross margin, cash movement,
        receivables, payables, forex -- is most of its cost and nothing in the rollup reads it."""
        return {
            "status": "success",
            "generated_at": _now_iso(),
            "company": self.company,
            "base_currency": self.base_currency,
            "overview": self._calculate_financial_overview(light=True),
            "cash_flow": self._calculate_cash_flow(light=True),
            "date_filter": self.date_filter,
        }

    def predict(self) -> dict[str, Any]:
        """Same as train: every call is computed fresh, no stale cache."""
        return self.train()

    def _gl_with_account(self, company: str | None = None, wide: bool = False):
        """Live (not cancelled, not Period Closing) GL rows joined to Account.

        Period Closing Vouchers move P&L into equity on the last day of a year; they are
        bookkeeping, not trading, and would show as negative revenue in that month.
        ``wide`` reads the raw tables for the few callers that need voucher_no,
        remarks or against; everything else reads the narrow per-compute ledger.
        """
        if not wide:
            return gl_ledger(company or self.company)
        gle = t("GL Entry")
        acc = t("Account")
        joined = gle.join(acc, gle["account"] == acc["name"])
        joined = company_filter(joined, company or self.company)
        return joined.filter(
            (joined["is_cancelled"] == 0) & (joined["voucher_type"] != "Period Closing Voucher")
        )

    def _scalar(self, expr, default: float = 0.0) -> float:
        """Execute an Ibis expression and return its single scalar value.

        Accepts a Table (1×1), a Column (Series of length 1), or a Scalar
        (numpy/pandas 0-d). Returns `default` if the result is empty/null.
        """
        result = expr.execute()
        if result is None:
            return default
        try:
            if hasattr(result, "iloc"):
                if result.ndim == 0:
                    v = result.item()
                else:
                    v = result.iloc[0]
                    if hasattr(v, "iloc"):
                        v = v.iloc[0]
            else:
                v = result
        except Exception:
            return default
        if v is None:
            return default
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    def _rows(self, expr) -> list[dict[str, Any]]:
        """Materialise an Ibis table; DECIMAL columns come back as `Decimal`,
        which frappe serialises as a string -- the UI gets floats instead."""
        df = expr.execute()
        if df is None or len(df) == 0:
            return []
        return [
            {k: (float(v) if isinstance(v, Decimal) else v) for k, v in row.items()}
            for row in df.to_dict(orient="records")
        ]

    def _window(self) -> tuple[str, str]:
        """(first-of-month start, end <= today) of the `date_filter` window,
        for time-series sections only. YTD/MTD/aging/balances stay as-of today."""
        start, end = parse_date_filter(self.date_filter)
        first = start.replace(day=1).date().isoformat() if start else "1900-01-01"
        last = min(end.date().isoformat(), _today()) if end else _today()
        return first, last

    def _control_balance(self, account_type: str, sign: int) -> float:
        """GL balance of the Receivable (sign=1: debit-credit) or Payable
        (sign=-1) control accounts as of today."""
        joined = self._gl_with_account()
        return self._scalar(
            joined.filter(
                (joined["account_type"] == account_type) & (joined["posting_date"] <= _today())
            ).aggregate(v=(sign * (joined["debit"] - joined["credit"])).sum())["v"]
        )

    def _calculate_financial_overview(self, light: bool = False) -> dict[str, Any]:
        fy_start = (self.fiscal_year or _fiscal_year_for(self.company or ""))["start_date"]
        mtd_start = datetime.now().replace(day=1).strftime("%Y-%m-%d")
        today = _today()

        joined = self._gl_with_account()
        if light:
            return {"period": self._period_pnl(joined, str(fy_start), light=True)}

        # Single aggregate for all 6 P&L scalars. Replaces 6 separate GL scans
        # with one conditional-SUM pass over the joined GL+Account table.
        import ibis as _ibis
        # The tightest lower bound across all 6 conditions is fy_start
        # (the YTD conditions); use it to bound the GL scan the same way
        # each individual query was bounded, rather than scanning all history.
        _date_filter = (joined["posting_date"] >= fy_start) & (joined["posting_date"] <= today)
        _mtd_cond     = joined["posting_date"] >= mtd_start  # subset of _date_filter
        _mtd_inc_cond = (joined["root_type"] == "Income")  & _mtd_cond
        _mtd_exp_cond = (joined["root_type"] == "Expense") & _mtd_cond
        _ytd_inc_cond = (joined["root_type"] == "Income")
        _ytd_exp_cond = (joined["root_type"] == "Expense")
        _ytd_int_cond = _ytd_exp_cond & joined["account"].like("%Interest%")
        _ytd_dep_cond = (joined["account_type"] == "Depreciation")
        _scalars = (
            joined.filter(_date_filter)
            .aggregate(
                mtd_income=_ibis.ifelse(_mtd_inc_cond, joined["credit"] - joined["debit"], 0).sum(),
                mtd_expenses=_ibis.ifelse(_mtd_exp_cond, joined["debit"] - joined["credit"], 0).sum(),
                ytd_income=_ibis.ifelse(_ytd_inc_cond, joined["credit"] - joined["debit"], 0).sum(),
                ytd_expenses=_ibis.ifelse(_ytd_exp_cond, joined["debit"] - joined["credit"], 0).sum(),
                ytd_interest=_ibis.ifelse(_ytd_int_cond, joined["debit"] - joined["credit"], 0).sum(),
                ytd_depreciation=_ibis.ifelse(_ytd_dep_cond, joined["debit"] - joined["credit"], 0).sum(),
            )
            .execute()
            .iloc[0]
        )
        mtd_income           = abs(float(_scalars["mtd_income"] or 0))
        mtd_expenses         = abs(float(_scalars["mtd_expenses"] or 0))
        ytd_income           = abs(float(_scalars["ytd_income"] or 0))
        ytd_expenses         = abs(float(_scalars["ytd_expenses"] or 0))
        ytd_interest_expense = abs(float(_scalars["ytd_interest"] or 0))
        ytd_depreciation     = abs(float(_scalars["ytd_depreciation"] or 0))
        mtd_revenue  = mtd_income
        mtd_profit   = mtd_revenue - mtd_expenses
        ytd_revenue  = ytd_income
        ytd_profit   = ytd_revenue - ytd_expenses

        ytd_ebit = ytd_profit + ytd_interest_expense
        ytd_ebitda = ytd_ebit + ytd_depreciation
        ebitda_margin = round((ytd_ebitda / ytd_revenue * 100), 1) if ytd_revenue > 0 else None

        # Monthly P&L trend: aggregate by YYYY-MM over the `date_filter` window, and the
        # same window one year earlier (prior year, PY) keyed to the month it lines up with.
        trend_start, trend_end = self._window()
        import ibis
        monthly_trend = self._monthly_pnl(joined, trend_start, trend_end)
        monthly_trend_prior_year = (
            [
                {**r, "period": f"{int(r['period'][:4]) + 1}{r['period'][4:]}"}
                for r in self._monthly_pnl(joined, _year_back(trend_start), _year_back(trend_end))
            ]
            if self.date_filter != "all" else []
        )

        _rev_diff = joined["credit"] - joined["debit"]
        rev_break = (
            joined
            .filter(
                (joined["root_type"] == "Income")
                & (joined["posting_date"] >= fy_start)
                & (joined["posting_date"] <= today)
            )
            .group_by(
                joined["parent_account"].coalesce(joined["account"]).name("category")
            )
            .aggregate(amount=_rev_diff.sum())
            .order_by([ibis.desc("amount"), "category"])
            .limit(10)
        )
        rev_rows = self._rows(rev_break)
        for r in rev_rows:
            amt = float(r.get("amount") or 0)
            r["amount"] = amt
            r["pct"] = round((amt / ytd_revenue * 100), 1) if ytd_revenue > 0 else 0

        _exp_diff = joined["debit"] - joined["credit"]
        exp_break = (
            joined
            .filter(
                (joined["root_type"] == "Expense")
                & (joined["posting_date"] >= fy_start)
                & (joined["posting_date"] <= today)
            )
            .group_by(
                joined["parent_account"].coalesce(joined["account"]).name("category")
            )
            .aggregate(amount=_exp_diff.sum())
            .order_by([ibis.desc("amount"), "category"])
            .limit(10)
        )
        exp_rows = self._rows(exp_break)
        for r in exp_rows:
            amt = float(r.get("amount") or 0)
            r["amount"] = amt
            r["pct"] = round((amt / ytd_expenses * 100), 1) if ytd_expenses > 0 else 0

        net_margin = round((ytd_profit / ytd_revenue * 100), 1) if ytd_revenue > 0 else None
        period_pnl = self._period_pnl(joined, str(fy_start))

        return {
            "mtd_revenue": mtd_revenue,
            "mtd_expenses": mtd_expenses,
            "mtd_profit": mtd_profit,
            "ytd_revenue": ytd_revenue,
            "ytd_expenses": ytd_expenses,
            "ytd_profit": ytd_profit,
            "gross_margin": period_pnl["gross_margin"],
            "ytd_ebitda": round(ytd_ebitda, 2),
            "ebitda_margin": ebitda_margin,
            "ebitda_addbacks": {"interest": ytd_interest_expense, "depreciation": ytd_depreciation},
            "net_margin": net_margin,
            "monthly_trend": monthly_trend,
            "monthly_trend_prior_year": monthly_trend_prior_year,
            "revenue_breakdown": rev_rows,
            "expense_breakdown": exp_rows,
            "period": period_pnl,
        }

    def _monthly_pnl(self, joined, start: str, end: str) -> list[dict[str, Any]]:
        """Revenue, expenses, profit and margin by YYYY-MM over start..end."""
        import ibis

        period_expr = joined["posting_date"].strftime("%Y-%m").name("period")
        is_income = joined["root_type"] == "Income"
        is_expense = joined["root_type"] == "Expense"
        monthly_agg = (
            joined
            .filter((joined["posting_date"] >= start) & (joined["posting_date"] <= end))
            .filter(joined["root_type"].isin(["Income", "Expense"]))
            .group_by(period_expr)
            .aggregate(
                revenue=ibis.ifelse(is_income, joined["credit"] - joined["debit"], 0).sum(),
                expenses=ibis.ifelse(is_expense, joined["debit"] - joined["credit"], 0).sum(),
            )
            .order_by("period")
        )
        trend = []
        for r in self._rows(monthly_agg):
            rev = float(r.get("revenue") or 0)
            exp = float(r.get("expenses") or 0)
            trend.append({
                "period": r["period"],
                "revenue": rev,
                "expenses": exp,
                "profit": rev - exp,
                "margin": round((rev - exp) / rev * 100, 1) if rev > 0 else 0,
            })
        return trend

    def _expense_sections(self) -> dict[str, str]:
        """Expense account -> "direct" / "indirect" / "other", by the level-2 branch of
        the chart it sits under (Direct Expenses / Indirect Expenses / Purchase A/c)."""
        rows = frappe.get_list(
            "Account",
            filters={"company": self.company, "root_type": "Expense"} if self.company else {"root_type": "Expense"},
            fields=["name", "parent_account", "account_type", "lft", "rgt"],
            limit_page_length=0,
        )
        roots = {r.name for r in rows if not r.parent_account}
        sections = {}
        for top in (r for r in rows if r.parent_account in roots):
            label = (
                "indirect" if "indirect" in top.name.lower() or top.account_type == "Indirect Expense"
                else "direct" if "direct" in top.name.lower() or top.account_type == "Direct Expense"
                else "other"
            )
            sections.update({r.name: label for r in rows if top.lft <= r.lft and r.rgt <= top.rgt})
        return sections

    def _period_pnl(self, joined, fy_start: str, light: bool = False) -> dict[str, Any]:
        """P&L over exactly the `date_filter` window (the YTD figures above are fiscal-year
        to date whatever the filter): profit, EBITDA, gross profit and margin, direct vs
        indirect expenses, and the top income / expense categories. `light` stops at revenue,
        expenses and profit."""
        from nakhoda.intelligence.sales_intelligence import gross_margin_totals

        start, end = date_filter_bounds(self.date_filter)
        rows = self._rows(
            joined
            .filter(
                (joined["posting_date"] >= start)
                & (joined["posting_date"] <= end)
                & joined["root_type"].isin(["Income", "Expense"])
            )
            .group_by(
                joined["root_type"],
                joined["account_type"],
                joined["account"],
                joined["parent_account"].coalesce(joined["account"]).name("category"),
            )
            .aggregate(amount=(joined["debit"] - joined["credit"]).sum())
        )
        sections = self._expense_sections()
        income: dict[str, float] = {}
        expense: dict[str, float] = {}
        split = {"direct": 0.0, "indirect": 0.0, "other": 0.0}
        interest = depreciation = 0.0
        for r in rows:
            amt = float(r.get("amount") or 0)
            if r["root_type"] == "Income":
                income[r["category"]] = income.get(r["category"], 0.0) - amt
                continue
            expense[r["category"]] = expense.get(r["category"], 0.0) + amt
            split[sections.get(r["account"], "other")] += amt
            if "interest" in (r["account"] or "").lower():
                interest += amt
            if r.get("account_type") == "Depreciation":
                depreciation += amt

        revenue = sum(income.values())
        expenses = sum(expense.values())
        profit = revenue - expenses
        if light:
            return {"start": start, "end": end, "revenue": revenue, "expenses": expenses, "profit": profit}
        ebitda = profit + interest + depreciation
        gm = gross_margin_totals(start, end, self.company)

        def top(totals: dict[str, float], total: float) -> list[dict[str, Any]]:
            ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
            return [{"category": k, "amount": v, "pct": round(v / total * 100, 1) if total > 0 else 0} for k, v in ranked]

        return {
            "start": start,
            "fiscal_ytd": start == fy_start,
            "end": end,
            "revenue": revenue,
            "expenses": expenses,
            "profit": profit,
            "net_margin": round(profit / revenue * 100, 1) if revenue > 0 else None,
            "ebitda": round(ebitda, 2),
            "ebitda_margin": round(ebitda / revenue * 100, 1) if revenue > 0 else None,
            "ebitda_addbacks": {"interest": interest, "depreciation": depreciation},
            "gross_profit": gm["total_profit"] if gm["total_revenue"] > 0 else None,
            "gross_margin": gm["overall_margin"] if gm["total_revenue"] > 0 else None,
            "direct_expenses": split["direct"],
            "indirect_expenses": split["indirect"],
            "other_expenses": split["other"],
            "revenue_breakdown": top(income, revenue),
            "expense_breakdown": top(expense, expenses),
            "prior": self._prior_window_pnl(joined, start, end),
            # The same window one year earlier (PY); None for "all", which has no year before it.
            "prior_year": (
                self._pnl_between(joined, _year_back(start), _year_back(end)) if self.date_filter != "all" else None
            ),
        }

    def _prior_window_pnl(self, joined, start: str, end: str) -> dict[str, Any] | None:
        """Revenue, expenses and profit of the window of the same length that ends the day before
        `start`: what the KPI deltas are measured against. None for "all", which has nothing before it."""
        if self.date_filter == "all":
            return None
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        prior_end = first - timedelta(days=1)
        prior_start = prior_end - (last - first)
        return self._pnl_between(joined, prior_start.isoformat(), prior_end.isoformat())

    def _pnl_between(self, joined, start: str, end: str) -> dict[str, Any]:
        """Revenue, expenses and profit over start..end."""
        rows = self._rows(
            joined
            .filter(
                (joined["posting_date"] >= start)
                & (joined["posting_date"] <= end)
                & joined["root_type"].isin(["Income", "Expense"])
            )
            .group_by(joined["root_type"])
            .aggregate(amount=(joined["debit"] - joined["credit"]).sum())
        )
        net = {r["root_type"]: float(r.get("amount") or 0) for r in rows}
        revenue, expenses = -net.get("Income", 0.0), net.get("Expense", 0.0)
        return {
            "start": start,
            "end": end,
            "revenue": revenue,
            "expenses": expenses,
            "profit": revenue - expenses,
        }

    def _runway(self, joined, total_cash: float, fd_balance: float, six_months_ago: str, this_month: str):
        """(monthly net burn, liquid cash, runway in months) from the ledger's cash movement over
        the last six complete months."""
        # Burn is the ledger's net movement of the cash accounts over the same
        # months, so it ties to the balances. Payment Entries miss every
        # journal-posted payment, and their in-minus-out read +408K/month here
        # while the cash accounts moved +87K.
        gl_net = self._rows(
            self._cash_accounts(joined)
            .filter((joined["posting_date"] >= six_months_ago) & (joined["posting_date"] < this_month + "-01"))
            .aggregate(net=(joined["debit"] - joined["credit"]).sum())
        )
        net_burn = -float((gl_net[0]["net"] if gl_net else 0) or 0) / 6
        # Runway uses liquid_cash (spendable without breaking FDs). No net burn
        # -> None (cash positive, matches the Cash Flow tab). Burning with a
        # negative liquid balance means overdrawn: 0 months.
        liquid_cash = total_cash - fd_balance
        if net_burn <= 0:
            runway_months: float | None = None
        elif liquid_cash <= 0:
            runway_months = 0.0
        else:
            runway_months = round(liquid_cash / net_burn, 1)
        return net_burn, liquid_cash, runway_months

    def _calculate_cash_flow(self, light: bool = False) -> dict[str, Any]:
        """`light` stops after the runway figures (liquid cash, runway months and their basis)."""
        import ibis

        joined = self._gl_with_account()

        # Cash-equivalent accounts: Bank + Cash by account_type, plus
        # name-matched Fixed Deposit accounts. ERPNext models no term deposit:
        # `Account.account_type`'s Select options stop at Indirect Income, and
        # the schema's only native mention of a fixed deposit is
        # `Bank Guarantee.fixed_deposit_number` -- a margin-money field on an
        # unrelated document. An FD therefore lives in a plain Asset account
        # and is identifiable only by name, the same convention as the TDS/TCS
        # GL lookup in india_tax_intelligence/data.py.
        cash_agg = (
            self._cash_accounts(joined)
            .group_by(
                joined["account"].name("account"),
                joined["account_name"].name("account_name"),
                joined["account_type"].name("account_type"),
            )
            .aggregate(balance=(joined["debit"] - joined["credit"]).sum())
        )
        cash_rows: list[dict[str, Any]] = []
        for r in self._rows(cash_agg):
            balance = round(float(r.get("balance") or 0), 2)
            if balance == 0:
                continue
            # `account_class` is what the dashboard labels the row with. The
            # frontend used to re-derive it and fell back to printing
            # "Fixed Deposit" for any account with a blank account_type, so a
            # plain bank account with no type set was labelled a deposit.
            is_fd = (r.get("account_name") or "").lower().startswith(FD_PREFIX)
            r["balance"] = balance
            r["is_fd"] = is_fd
            r["account_class"] = "Fixed Deposit" if is_fd else (r.get("account_type") or "Other")
            cash_rows.append(r)
        cash_rows.sort(key=lambda r: (-r["balance"], r["account"]))
        total_cash = sum(r["balance"] for r in cash_rows)
        for r in cash_rows:
            r["share_pct"] = round(r["balance"] / total_cash * 100, 1) if total_cash else None
        fd_rows = [r for r in cash_rows if r["is_fd"]]
        fd_balance = sum(r["balance"] for r in fd_rows)
        bank_balance = sum(
            r["balance"] for r in cash_rows if not r["is_fd"] and r.get("account_type") == "Bank"
        )
        cash_on_hand = sum(
            r["balance"] for r in cash_rows if not r["is_fd"] and r.get("account_type") == "Cash"
        )

        # Monthly inflows (Payment Entry Receive) for last 6 complete months
        pe = company_filter(t("Payment Entry"), self.company).filter(
            t("Payment Entry")["docstatus"] == 1
        )
        today = _today()
        # last-6-months window is computed once and shared by both directions below
        six_months_ago = _months_ago(6)
        if light:
            _, liquid_cash, runway_months = self._runway(joined, total_cash, fd_balance, six_months_ago, today[:7])
            return {
                "as_of": today,
                "total_cash": total_cash,
                "liquid_cash": round(liquid_cash, 2),
                "runway_months": runway_months,
                "runway_severity": cash_runway_severity(liquid_cash, runway_months),
                "runway_basis": LIQUID_CASH_BASIS,
            }

        # Monthly inflows + outflows: one query grouped by (period, payment_type).
        # Replaces 2 separate PE scans with one conditional group-by.
        pe_monthly_rows = self._rows(
            pe
            .filter(
                pe["payment_type"].isin(["Receive", "Pay"])
                & (pe["posting_date"] >= six_months_ago)
                & (pe["posting_date"] <= today)
            )
            .group_by([
                pe["posting_date"].truncate("month").name("period"),
                pe["payment_type"],
            ])
            .aggregate(amount=pe["paid_amount"].sum())
            .order_by(["payment_type", "period"])
        )
        for r in pe_monthly_rows:
            r["period"] = str(r["period"])[:7] if r.get("period") else ""
        cash_inflows = [{k: v for k, v in r.items() if k != "payment_type"} for r in pe_monthly_rows if r["payment_type"] == "Receive"]
        cash_outflows = [{k: v for k, v in r.items() if k != "payment_type"} for r in pe_monthly_rows if r["payment_type"] == "Pay"]

        # Average over the 6 *complete* months (fixed denominator so zero-payment months count).
        this_month = today[:7]

        def _avg6(rows: list[dict[str, Any]]) -> float:
            return sum(r["amount"] or 0 for r in rows if r["period"] < this_month) / 6

        avg_outflow = _avg6(cash_outflows)
        avg_inflow = _avg6(cash_inflows)
        net_burn, liquid_cash, runway_months = self._runway(joined, total_cash, fd_balance, six_months_ago, this_month)
        prior_day = _add_days(datetime.now(), -PRIOR_DAYS).isoformat()
        prior_liquid_cash = sum(
            float(r.get("balance") or 0)
            for r in self._rows(
                self._cash_accounts(joined)
                .filter(joined["posting_date"] <= prior_day)
                .group_by(joined["account_name"].name("account_name"))
                .aggregate(balance=(joined["debit"] - joined["credit"]).sum())
            )
            if not (r.get("account_name") or "").lower().startswith(FD_PREFIX)
        )

        # Inflow/outflow by source (party_type) for the last 90 days — one query.
        # (`_months_ago(3)` is the 1st of the month: on 29 Oct that is 1 Jul, 120 days,
        # under a "last 3 months" title.)
        three_months_ago = _add_days(datetime.now(), -90).isoformat()
        pe_src_rows = self._rows(
            pe
            .filter(
                pe["payment_type"].isin(["Receive", "Pay"])
                & (pe["posting_date"] >= three_months_ago)
                & (pe["posting_date"] <= today)
            )
            .group_by([pe["payment_type"], pe["party_type"].name("party_type")])
            .aggregate(amount=pe["paid_amount"].sum())
            .order_by([ibis.desc("amount"), "payment_type", "party_type"])
        )
        inflow_by_source = [
            {"source": r.get("party_type") or "Other", "amount": r["amount"]}
            for r in pe_src_rows if r.get("payment_type") == "Receive"
        ]
        outflow_by_use = [
            {"category": r.get("party_type") or "Other", "amount": r["amount"]}
            for r in pe_src_rows if r.get("payment_type") == "Pay"
        ]

        # Large transactions in the last 30 days (`_months_ago(1)` reached back 59).
        one_month_ago = _add_days(datetime.now(), -30).isoformat()
        large_tx = (
            pe
            .filter((pe["posting_date"] >= one_month_ago) & (pe["posting_date"] <= today))
            .select(
                pe["name"],
                pe["posting_date"],
                pe["payment_type"],
                pe["party_type"],
                pe["party"],
                pe["party_name"],
                pe["paid_amount"],
                pe["reference_no"],
            )
            .order_by([pe["paid_amount"].desc(), pe["name"]])
            .limit(15)
        )
        large_transactions = self._rows(large_tx)
        # Older Payment Entries carry the party id (SR00260) but no party_name.
        for party_type, name_field in (("Supplier", "supplier_name"), ("Customer", "customer_name")):
            missing = {r["party"] for r in large_transactions if r.get("party_type") == party_type and not r.get("party_name")}
            if missing:
                party = frappe.qb.DocType(party_type)
                names = {
                    d["name"]: d[name_field]
                    for d in frappe.qb.from_(party)
                    .select(party.name, party[name_field])
                    .where(party.name.isin(list(missing)))
                    .run(as_dict=True)
                }
                for r in large_transactions:
                    if r.get("party_type") == party_type and not r.get("party_name"):
                        r["party_name"] = names.get(r["party"])

        return {
            "as_of": _today(),
            "total_cash": total_cash,
            "bank_balance": round(bank_balance, 2),
            "cash_on_hand": round(cash_on_hand, 2),
            "fd_balance": round(fd_balance, 2),
            # Spendable today without breaking a deposit.
            "liquid_cash": round(total_cash - fd_balance, 2),
            "prior": {"days": PRIOR_DAYS, "liquid_cash": round(prior_liquid_cash, 2)},
            "cash_accounts": cash_rows,
            "post_dated": self._post_dated_cash(joined),
            # GL-based, so it reconciles to the balances above. The Payment
            # Entry series below cannot: it misses every journal-posted
            # movement (deposit sweeps, contra entries, bank charges).
            "monthly_cash_movement": self._monthly_cash_movement(joined, total_cash),
            # The same months one year earlier (PY), keyed to the month they line up with.
            "monthly_cash_movement_prior_year": self._monthly_cash_movement_prior_year(joined),
            "fixed_deposits": self._fixed_deposit_analysis(joined, fd_rows, total_cash),
            "avg_monthly_inflow": round(avg_inflow, 2),
            "avg_monthly_outflow": round(avg_outflow, 2),
            "net_burn_rate": round(net_burn, 2),
            "runway_months": runway_months,
            # Runway is judged on liquid cash (FDs excluded); `total_cash` above includes them.
            "runway_severity": cash_runway_severity(liquid_cash, runway_months),
            "runway_basis": LIQUID_CASH_BASIS,
            "total_cash_basis": TOTAL_CASH_BASIS,
            "monthly_inflows": cash_inflows,
            "monthly_outflows": cash_outflows,
            "inflow_by_source": inflow_by_source,
            "outflow_by_use": outflow_by_use,
            "large_transactions": large_transactions,
        }

    def _cash_accounts(self, joined):
        """Narrow a GL+Account join to the cash-equivalent accounts."""
        return joined.filter(
            joined["account_type"].isin(["Bank", "Cash"])
            | joined["account_name"].lower().startswith(FD_PREFIX)
        )

    def _post_dated_cash(self, joined) -> dict[str, Any] | None:
        """Cash movement that is posted but dated in the future.

        A post-dated cheque hits the ledger the day it is written, so a bank
        account can show a negative book balance for money that has not left
        yet. Separating the two is the difference between "we are overdrawn"
        and "we are not, yet" -- which is not a distinction a balance column
        can make on its own.
        """
        rows = self._rows(
            self._cash_accounts(joined)
            .filter(joined["posting_date"] > _today())
            .aggregate(
                net=(joined["debit"] - joined["credit"]).sum(),
                entries=joined["account"].count(),
                last_date=joined["posting_date"].max(),
            )
        )
        entries = int(rows[0].get("entries") or 0) if rows else 0
        if not entries:
            return None
        return {
            "entries": entries,
            "net": round(float(rows[0].get("net") or 0), 2),
            "last_date": str(rows[0].get("last_date") or "")[:10] or None,
        }

    def _cash_movement_rows(self, start: str, end: str | None = None) -> list[dict[str, Any]]:
        """Monthly cash in/out from the GL over start..end, oldest first.

        Each voucher counts once, by its net effect on cash: a bank-to-deposit
        or contra transfer touches two cash accounts and would otherwise show
        as an inflow and an outflow of the same money (~1.8x receipts here)."""
        import ibis

        wide = self._gl_with_account(wide=True)
        in_range = wide["posting_date"] >= start
        if end:
            in_range &= wide["posting_date"] <= end
        per_voucher = (
            self._cash_accounts(wide)
            .filter(in_range)
            .group_by([
                wide["voucher_type"].name("voucher_type"),
                wide["voucher_no"].name("voucher_no"),
                wide["posting_date"].truncate("month").name("period"),
            ])
            .aggregate(net=(wide["debit"] - wide["credit"]).sum())
        )
        agg = (
            per_voucher.group_by("period")
            .aggregate(
                inflow=ibis.ifelse(per_voucher["net"] > 0, per_voucher["net"], 0).sum(),
                outflow=ibis.ifelse(per_voucher["net"] < 0, -per_voucher["net"], 0).sum(),
            )
            .order_by("period")
        )
        rows: list[dict[str, Any]] = []
        for r in self._rows(agg):
            inflow = float(r.get("inflow") or 0)
            outflow = float(r.get("outflow") or 0)
            rows.append(
                {
                    "period": str(r["period"])[:7] if r.get("period") else "",
                    "inflow": round(inflow, 2),
                    "outflow": round(outflow, 2),
                    "net": round(inflow - outflow, 2),
                }
            )
        return rows

    def _monthly_cash_movement(self, joined, total_cash: float) -> list[dict[str, Any]]:
        """Monthly cash in/out from the GL, with each month's closing balance
        walked backwards from today's total so the series ties to the account
        balances instead of to an independently computed opening figure."""
        rows = self._cash_movement_rows(self._window()[0])
        # Future-dated months are walked through (so the current month's
        # closing excludes them) but not reported: `post_dated` covers them.
        balance = total_cash
        for r in reversed(rows):
            r["closing"] = round(balance, 2)
            balance -= r["net"]
        end_month = self._window()[1][:7]
        return [r for r in rows if r["period"] <= end_month]

    def _monthly_cash_movement_prior_year(self, joined) -> list[dict[str, Any]]:
        """Cash movement over the `date_filter` window shifted back one year. The closing balance
        is the ledger balance the day before that window plus the movement so far."""
        if self.date_filter == "all":
            return []
        start, end = self._window()
        py_start, py_end = _year_back(start), _year_back(end)
        rows = self._cash_movement_rows(py_start, py_end)
        balance = self._scalar(
            self._cash_accounts(joined)
            .filter(joined["posting_date"] < py_start)
            .aggregate(v=(joined["debit"] - joined["credit"]).sum())["v"]
        )
        for r in rows:
            balance += r["net"]
            r["closing"] = round(balance, 2)
            r["period"] = f"{int(r['period'][:4]) + 1}{r['period'][4:]}"
        return rows

    def _fixed_deposit_analysis(
        self, joined, fd_rows: list[dict[str, Any]], total_cash: float, months: int = 12
    ) -> dict[str, Any] | None:
        """What the ledger can actually say about fixed deposits.

        Maturity date, tenor and contracted rate are not in the database at
        all (see `_cash_accounts` on ERPNext's missing deposit model), so this
        reports what is recoverable and nothing more: principal on deposit,
        how it moved, the bank reference each movement quotes, the interest
        booked against it, and which account it is swept to and from.
        """
        if not fd_rows:
            return None
        import re

        joined = self._gl_with_account(wide=True)
        fd = joined.filter(joined["account"].isin([r["account"] for r in fd_rows]))
        balance = sum(r["balance"] for r in fd_rows)
        entries = self._rows(
            fd
            .filter(joined["posting_date"] >= _months_ago(months - 1))
            .select(
                joined["posting_date"],
                joined["voucher_no"],
                joined["debit"],
                joined["credit"],
                joined["remarks"],
                joined["against"],
            )
            .order_by(
                [
                    joined["posting_date"].desc(),
                    joined["voucher_no"].desc(),
                    joined["debit"].desc(),
                    joined["credit"].desc(),
                    joined["remarks"],
                    joined["against"],
                ]
            )
        )

        # Bank deposit receipt numbers are quoted in the journal remarks
        # ("FD BKD FOR ... 50301417445901", "SWEEP-IN CREDIT - 50301417445901").
        # They are the only per-deposit identifier that exists, so they are
        # surfaced verbatim on the activity rows rather than aggregated into a
        # deposit register the ledger cannot actually support.
        ref_pat = re.compile(r"\d{10,}")
        monthly: dict[str, dict[str, float]] = {}
        placed = released = 0.0
        placements = releases = 0
        last_placement = last_release = None
        counterparties: dict[str, float] = {}
        activity: list[dict[str, Any]] = []
        for e in entries:
            date = str(e.get("posting_date") or "")[:10]
            debit = float(e.get("debit") or 0)
            credit = float(e.get("credit") or 0)
            bucket = monthly.setdefault(date[:7], {"placed": 0.0, "released": 0.0})
            bucket["placed"] += debit
            bucket["released"] += credit
            if debit:
                placed += debit
                placements += 1
                last_placement = last_placement or date
            if credit:
                released += credit
                releases += 1
                last_release = last_release or date
            against = e.get("against") or ""
            if against:
                counterparties[against] = counterparties.get(against, 0.0) + debit + credit
            if len(activity) < 12:
                ref = ref_pat.search(e.get("remarks") or "")
                activity.append(
                    {
                        "posting_date": date,
                        "voucher_no": e.get("voucher_no"),
                        "amount": round(debit or credit, 2),
                        "direction": "placement" if debit else "release",
                        "reference": ref.group(0) if ref else None,
                    }
                )

        series: list[dict[str, Any]] = []
        for period in sorted(monthly):
            bucket = monthly[period]
            series.append(
                {
                    "period": period,
                    "placed": round(bucket["placed"], 2),
                    "released": round(bucket["released"], 2),
                    "net": round(bucket["placed"] - bucket["released"], 2),
                }
            )
        running = balance
        for r in reversed(series):
            r["closing"] = round(running, 2)
            running -= r["net"]

        interest = self._deposit_interest(months)
        avg_balance = (
            sum(r["closing"] for r in series) / len(series) if series else balance
        )
        # Interest and balance cover the same window: this ledger books most
        # interest in one lump at year end, so a fiscal-year-to-date figure
        # annualised over the average balance reads ~0.3% instead of ~3%.
        yield_pct = (
            round(interest["booked_window"] / avg_balance * 100, 2) if avg_balance > 0 else None
        )
        return {
            "balance": round(balance, 2),
            "pct_of_cash": round(balance / total_cash * 100, 1) if total_cash else None,
            "accounts": [
                {"account": r["account"], "account_name": r["account_name"], "balance": r["balance"]}
                for r in fd_rows
            ],
            "monthly": series,
            "window_months": months,
            "placed": round(placed, 2),
            "released": round(released, 2),
            "placement_count": placements,
            "release_count": releases,
            "avg_ticket": round(placed / placements, 2) if placements else None,
            "last_placement": last_placement,
            "last_release": last_release,
            # Where the principal comes from and returns to: on a sweep
            # facility this is the operating current account, which is what
            # makes the deposit callable rather than locked.
            "swept_with": [
                a for a, _ in sorted(counterparties.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            ],
            "recent_activity": activity,
            "interest_booked_fy": interest["booked_fy"],
            "interest_accrued": interest["accrued"],
            "fiscal_year": interest["fiscal_year"],
            "yield_pct": yield_pct,
        }

    def _deposit_interest(self, months: int = 12) -> dict[str, Any]:
        """Deposit interest booked this fiscal year, and the accrual balance.

        Matched on account name (interest + deposit/FD) because the chart of
        accounts is the only place that link exists: nothing joins an interest
        account to the deposit that earned it.
        """
        joined = self._gl_with_account()
        name = joined["account_name"].lower()
        interest = joined.filter(
            name.contains("interest") & (name.contains("deposit") | name.contains("fd"))
        )
        fy = self.fiscal_year or _fiscal_year_for(self.company or "")
        booked = self._scalar(
            interest
            .filter(
                (joined["root_type"] == "Income")
                & (joined["posting_date"] >= fy["start_date"])
            )
            .aggregate(v=(joined["credit"] - joined["debit"]).sum())
        )
        accrued = self._scalar(
            interest
            .filter(joined["root_type"] == "Asset")
            .aggregate(v=(joined["debit"] - joined["credit"]).sum())
        )
        booked_window = self._scalar(
            interest
            .filter(
                (joined["root_type"] == "Income")
                & (joined["posting_date"] >= _months_ago(months - 1))
            )
            .aggregate(v=(joined["credit"] - joined["debit"]).sum())
        )
        return {
            "booked_fy": round(booked, 2),
            "booked_window": round(booked_window, 2),
            "accrued": round(accrued, 2),
            "fiscal_year": fy["name"],
        }

    def _prior_open(self, doctype: str) -> dict[str, Any]:
        """Open Sales / Purchase Invoice balance `PRIOR_DAYS` ago, the basis for the receivables and payables deltas."""
        day = _add_days(datetime.now(), -PRIOR_DAYS)
        return {"days": PRIOR_DAYS, "total": round(open_invoice_balances(self.company, doctype, [day])[0], 2)}

    def _analyze_receivables(self) -> dict[str, Any]:
        import ibis

        si = company_filter(t("Sales Invoice"), self.company).filter(
            (t("Sales Invoice")["docstatus"] == 1)
            & (t("Sales Invoice")["outstanding_amount"] > 0)
        )

        # Total, count and average days overdue come from `shared_metrics`, the
        # one definition Revenue and Risk read too.
        ar = open_balance_stats(self.company, "Sales Invoice")

        # Aging buckets via a CASE expression on days-overdue (today minus
        # due date). Positive = overdue by that many days; <= 0 = not yet
        # due. (Was previously `due_date - today`, which put invoices
        # overdue by up to 354 days into "Current" and not-yet-due invoices
        # into the aged buckets -- exactly backwards. Fixed 2026-08-17.)
        days_overdue_expr = (datetime.now().date() - si["due_date"]).cast("int32")

        bucket_expr = ibis.cases(
            (days_overdue_expr <= 0, "Current"),
            ((days_overdue_expr >= 1) & (days_overdue_expr <= 30), "1-30 Days"),
            ((days_overdue_expr >= 31) & (days_overdue_expr <= 60), "31-60 Days"),
            ((days_overdue_expr >= 61) & (days_overdue_expr <= 90), "61-90 Days"),
            else_="90+ Days",
        ).name("bucket")

        aging_agg = (
            si.group_by(bucket_expr)
            .aggregate(
                count=si.count(),
                amount=si["outstanding_amount"].sum(),
            )
        )
        # Order buckets explicitly: collect rows, then sort in Python.
        bucket_order = {"Current": 0, "1-30 Days": 1, "31-60 Days": 2, "61-90 Days": 3, "90+ Days": 4}
        aging_rows = sorted(
            self._rows(aging_agg),
            key=lambda r: bucket_order.get(r.get("bucket", ""), 99),
        )

        current_dso = shared_dso(self.company)["days"]

        # Average calendar age of open AR (days since the invoice was issued)
        avg_age_agg = si.aggregate(
            avg_age=((datetime.now().date() - si["posting_date"]).cast("int32")).mean()
        )
        avg_open_age = self._scalar(avg_age_agg["avg_age"])

        si_overdue = si.filter(si["due_date"] < datetime.now().date())
        # Positive days-overdue (today minus due date); si_overdue is already
        # filtered to due_date < today so this is always > 0. Previously
        # `due_date - today` (negative) with `.max()` picked each customer's
        # LEAST overdue invoice and reported it as a negative number, which
        # the frontend's severity badge (lower=better) always painted green
        # regardless of actual severity. Fixed 2026-08-17.
        overdue_diff = (datetime.now().date() - si_overdue["due_date"]).cast("int32")
        overdue_agg = (
            si_overdue
            .group_by(si_overdue["customer"], si_overdue["customer_name"])
            .aggregate(
                invoice_count=si_overdue.count(),
                total_outstanding=si_overdue["outstanding_amount"].sum(),
                oldest_due_date=si_overdue["due_date"].min(),
                max_overdue_days=overdue_diff.max(),
            )
            .order_by([ibis.desc("total_outstanding"), "customer"])
            .limit(15)
        )
        overdue_customers = self._rows(overdue_agg)

        trend_start, trend_end = self._window()
        collections = self._collections(trend_start, trend_end)
        collections_prior_year = (
            [
                {**r, "period": f"{int(r['period'][:4]) + 1}{r['period'][4:]}"}
                for r in self._collections(_year_back(trend_start), _year_back(trend_end))
            ]
            if self.date_filter != "all" else []
        )

        return {
            "total_outstanding": ar["total"],
            # GL Receivable control-account balance: differs from the invoice
            # outstanding above by unallocated advances / credit notes.
            "gl_balance": round(self._control_balance("Receivable", 1), 2),
            "invoice_count": ar["invoice_count"],
            "prior": self._prior_open("Sales Invoice"),
            "aging_buckets": aging_rows,
            "current_dso": current_dso,
            "avg_open_receivable_age_days": round(avg_open_age or 0.0, 1),
            "avg_overdue_days": ar["avg_days_overdue"] or 0.0,
            "avg_overdue_basis": AVG_OVERDUE_BASIS,
            "overdue_customers": overdue_customers,
            "collection_trend": collections,
            "collection_trend_prior_year": collections_prior_year,
        }

    def _collections(self, start: str, end: str) -> list[dict[str, Any]]:
        """Receipts allocated to Sales Invoices by month over start..end."""
        per = t("Payment Entry Reference")
        pe_with_company = company_filter(t("Payment Entry"), self.company).filter(
            (t("Payment Entry")["docstatus"] == 1)
            & (t("Payment Entry")["payment_type"] == "Receive")
            & (t("Payment Entry")["posting_date"] >= start)
            & (t("Payment Entry")["posting_date"] <= end)
        )
        coll = (
            pe_with_company
            .join(per, per["parent"] == pe_with_company["name"])
            .filter(per["reference_doctype"] == "Sales Invoice")
            .group_by(pe_with_company["posting_date"].truncate("month").name("period"))
            .aggregate(collected=per["allocated_amount"].sum())
            .order_by("period")
        )
        rows = self._rows(coll)
        for r in rows:
            r["period"] = str(r["period"])[:7] if r.get("period") else ""
        return rows

    def _analyze_payables(self) -> dict[str, Any]:
        import ibis

        pi = company_filter(t("Purchase Invoice"), self.company).filter(
            (t("Purchase Invoice")["docstatus"] == 1)
            & (t("Purchase Invoice")["outstanding_amount"] > 0)
        )

        ap = open_balance_stats(self.company, "Purchase Invoice")

        diff_expr = (pi["due_date"] - datetime.now().date()).cast("int32")
        # Aging buckets use days-overdue (today minus due date) -- the
        # mirror image of `diff_expr` above, which the Payment Schedule
        # section below correctly uses as "days until due" (negative =
        # overdue). Reusing diff_expr's sign directly here previously put
        # invoices overdue by months into "Current" and not-yet-due
        # invoices into the aged buckets -- exactly backwards, and directly
        # contradicted by Payment Schedule's own "Overdue" bucket a few
        # lines down using the opposite polarity. Fixed 2026-08-17.
        days_overdue_expr = (datetime.now().date() - pi["due_date"]).cast("int32")
        bucket_expr = ibis.cases(
            (days_overdue_expr <= 0, "Current"),
            ((days_overdue_expr >= 1) & (days_overdue_expr <= 30), "1-30 Days"),
            ((days_overdue_expr >= 31) & (days_overdue_expr <= 60), "31-60 Days"),
            ((days_overdue_expr >= 61) & (days_overdue_expr <= 90), "61-90 Days"),
            else_="90+ Days",
        ).name("bucket")
        aging_agg = (
            pi.group_by(bucket_expr)
            .aggregate(
                count=pi.count(),
                amount=pi["outstanding_amount"].sum(),
            )
        )
        bucket_order = {"Current": 0, "1-30 Days": 1, "31-60 Days": 2, "61-90 Days": 3, "90+ Days": 4}
        aging_rows = sorted(
            self._rows(aging_agg),
            key=lambda r: bucket_order.get(r.get("bucket", ""), 99),
        )

        # Same trailing-12-month figure as DSO and the Working capital tab, not the page's date filter.
        dpo = shared_dso(self.company, "Purchase Invoice")["days"]
        current_dpo = round(dpo, 1) if dpo is not None else None

        avg_age_agg = pi.aggregate(
            avg_age=((datetime.now().date() - pi["posting_date"]).cast("int32")).mean()
        )
        avg_open_age = self._scalar(avg_age_agg["avg_age"])
        today = datetime.now().date()

        upcoming = (
            pi
            .filter(pi["due_date"].between(today, _add_days(today, 30)))
            .select(
                name=pi["name"],
                supplier=pi["supplier"],
                supplier_name=pi["supplier_name"],
                posting_date=pi["posting_date"],
                due_date=pi["due_date"],
                outstanding_amount=pi["outstanding_amount"],
                days_until_due=(pi["due_date"] - today).cast("int32").name("days_until_due"),
            )
            .order_by(["due_date", "name"])
            .limit(20)
        )
        upcoming_payments = self._rows(upcoming)

        top_sup = (
            pi
            .group_by(pi["supplier"], pi["supplier_name"])
            .aggregate(
                invoice_count=pi.count(),
                total_outstanding=pi["outstanding_amount"].sum(),
            )
            .order_by([ibis.desc("total_outstanding"), "supplier"])
            .limit(10)
        )
        top_suppliers = self._rows(top_sup)

        period_expr = ibis.cases(
            (diff_expr < 0, "Overdue"),
            ((diff_expr >= 0) & (diff_expr <= 7), "This Week"),
            ((diff_expr >= 8) & (diff_expr <= 14), "Next Week"),
            ((diff_expr >= 15) & (diff_expr <= 30), "This Month"),
            else_="Later",
        ).name("period")
        sched_agg = (
            pi.group_by(period_expr)
            .aggregate(
                count=pi.count(),
                amount=pi["outstanding_amount"].sum(),
            )
        )
        period_order = {"Overdue": 0, "This Week": 1, "Next Week": 2, "This Month": 3, "Later": 4}
        payment_schedule = sorted(
            self._rows(sched_agg),
            key=lambda r: period_order.get(r.get("period", ""), 99),
        )

        return {
            "total_outstanding": ap["total"],
            "gl_balance": round(self._control_balance("Payable", -1), 2),
            "invoice_count": ap["invoice_count"],
            "prior": self._prior_open("Purchase Invoice"),
            "aging_buckets": aging_rows,
            "current_dpo": current_dpo,
            "avg_open_payable_age_days": round(avg_open_age or 0.0, 1),
            "avg_overdue_days": ap["avg_days_overdue"] or 0.0,
            "avg_overdue_basis": AVG_OVERDUE_BASIS,
            "upcoming_payments": upcoming_payments,
            "top_suppliers": top_suppliers,
            "payment_schedule": payment_schedule,
        }

    def _analyze_forex_exposure(self) -> dict[str, Any]:
        import ibis

        base = self.base_currency
        si = company_filter(t("Sales Invoice"), self.company).filter(
            (t("Sales Invoice")["docstatus"] == 1)
            & (t("Sales Invoice")["outstanding_amount"] > 0)
            & (t("Sales Invoice")["currency"] != base)
        )
        fx_rec_agg = (
            si
            .group_by(si["currency"])
            .aggregate(
                invoice_count=si.count(),
                outstanding_foreign=si["outstanding_amount"].sum(),
                outstanding_base=(si["outstanding_amount"] * si["conversion_rate"]).sum(),
                avg_rate=si["conversion_rate"].mean(),
            )
        )
        fx_receivables = self._rows(fx_rec_agg)

        pi = company_filter(t("Purchase Invoice"), self.company).filter(
            (t("Purchase Invoice")["docstatus"] == 1)
            & (t("Purchase Invoice")["outstanding_amount"] > 0)
            & (t("Purchase Invoice")["currency"] != base)
        )
        fx_pay_agg = (
            pi
            .group_by(pi["currency"])
            .aggregate(
                invoice_count=pi.count(),
                outstanding_foreign=pi["outstanding_amount"].sum(),
                outstanding_base=(pi["outstanding_amount"] * pi["conversion_rate"]).sum(),
                avg_rate=pi["conversion_rate"].mean(),
            )
        )
        fx_payables = self._rows(fx_pay_agg)

        # Current exchange rates from Currency Exchange (latest <= today); the row's date is kept and shown.
        currencies = {r["currency"] for r in fx_receivables} | {p["currency"] for p in fx_payables}
        current_rates: dict[str, float] = {}
        rate_dates: dict[str, str] = {}
        for cur in currencies:
            CurrencyExchange = frappe.qb.DocType("Currency Exchange")
            rows = (
                frappe.qb.from_(CurrencyExchange)
                .select(CurrencyExchange.exchange_rate, CurrencyExchange.date)
                .where(
                    (CurrencyExchange.from_currency == cur)
                    & (CurrencyExchange.to_currency == base)
                    & (CurrencyExchange.date <= datetime.now().date())
                )
                .orderby(CurrencyExchange.date, order=frappe.qb.desc)
                .limit(1)
                .run(as_dict=True)
            )
            if rows and rows[0].exchange_rate is not None:
                current_rates[cur] = float(rows[0].exchange_rate)
                rate_dates[cur] = str(rows[0].date)

        _, total_unrealized_ar = _revalue(fx_receivables, current_rates, rate_dates)
        _, total_unrealized_ap = _revalue(fx_payables, current_rates, rate_dates)
        # One basis for every exposure figure: the open foreign balance at the current rate.
        total_rec_base = _current_base_total(fx_receivables)
        total_pay_base = _current_base_total(fx_payables)

        net_exposure: dict[str, dict[str, Any]] = {}
        for r in fx_receivables:
            net_exposure.setdefault(
                r["currency"],
                {"receivable": 0.0, "payable": 0.0, "current_rate": r["current_rate"], "rate_date": r["rate_date"]},
            )
            net_exposure[r["currency"]]["receivable"] = r["outstanding_foreign"]
        for p in fx_payables:
            net_exposure.setdefault(
                p["currency"],
                {"receivable": 0.0, "payable": 0.0, "current_rate": p["current_rate"], "rate_date": p["rate_date"]},
            )
            net_exposure[p["currency"]]["payable"] = p["outstanding_foreign"]

        exposure_summary = []
        for currency, data in net_exposure.items():
            net = data["receivable"] - data["payable"]
            rate = data["current_rate"]
            exposure_summary.append({
                "currency": currency,
                "receivable": data["receivable"],
                "payable": data["payable"],
                "net_exposure": net,
                "current_rate": rate,
                "rate_date": data["rate_date"],
                "net_exposure_base": net * rate if rate is not None else None,
                "position": "Long" if net > 0 else "Short",
            })
        # A currency with no Currency Exchange rate is unmeasured, not a zero gain.
        unrated = sorted(currencies - set(current_rates))
        measured = not currencies or bool(current_rates)

        # At-risk invoices: large forex exposure nearing due date, top 20 by amount
        at_risk_si = (
            si
            .select(
                doctype=ibis_literal("Sales Invoice").name("doctype"),
                name=si["name"],
                party=si["customer"].name("party"),
                currency=si["currency"],
                outstanding_amount=si["outstanding_amount"],
                conversion_rate=si["conversion_rate"],
                due_date=si["due_date"],
                days_to_due=(si["due_date"] - datetime.now().date()).cast("int32").name("days_to_due"),
            )
            .order_by([si["outstanding_amount"].desc(), si["name"]])
            .limit(20)
        )
        at_risk_pi = (
            pi
            .select(
                doctype=ibis_literal("Purchase Invoice").name("doctype"),
                name=pi["name"],
                party=pi["supplier"].name("party"),
                currency=pi["currency"],
                outstanding_amount=pi["outstanding_amount"],
                conversion_rate=pi["conversion_rate"],
                due_date=pi["due_date"],
                days_to_due=(pi["due_date"] - datetime.now().date()).cast("int32").name("days_to_due"),
            )
            .order_by([pi["outstanding_amount"].desc(), pi["name"]])
            .limit(20)
        )
        ar_risks = self._rows(at_risk_si)
        ap_risks = self._rows(at_risk_pi)
        at_risk_invoices = (ar_risks + ap_risks)
        at_risk_invoices.sort(key=lambda r: (-float(r.get("outstanding_amount") or 0), r["doctype"], r["name"]))
        at_risk_invoices = at_risk_invoices[:20]

        # Realized forex gains/losses from Journal Entry (account name LIKE 'Exchange Gain/Loss/Forex')
        je = company_filter(t("Journal Entry"), self.company).filter(
            (t("Journal Entry")["docstatus"] == 1)
            & (t("Journal Entry")["posting_date"] >= _months_ago(12))
        )
        jea = t("Journal Entry Account").select("parent", "account", "credit", "debit")
        acc = t("Account").select(account_id="name", account_name="account_name")
        realized = (
            je
            .join(jea, jea["parent"] == je["name"])
            .join(acc, acc["account_id"] == jea["account"])
            .filter(
                acc["account_name"].like("%Exchange Gain%")
                | acc["account_name"].like("%Exchange Loss%")
                | acc["account_name"].like("%Forex%")
            )
            .group_by(je["posting_date"].truncate("month").name("period"))
            .aggregate(
                forex_gain=ibis.cases(
                    (jea["credit"] > jea["debit"], jea["credit"] - jea["debit"]),
                    else_=0,
                ).sum(),
                forex_loss=ibis.cases(
                    (jea["debit"] > jea["credit"], jea["debit"] - jea["credit"]),
                    else_=0,
                ).sum(),
            )
            .order_by("period")
        )
        realized_rows = self._rows(realized)
        for r in realized_rows:
            r["period"] = str(r["period"])[:7] if r.get("period") else ""
            r["forex_gain"] = float(r.get("forex_gain") or 0)
            r["forex_loss"] = float(r.get("forex_loss") or 0)

        return {
            "base_currency": base,
            "receivables_by_currency": fx_receivables,
            "payables_by_currency": fx_payables,
            "exposure_summary": exposure_summary,
            "total_receivable_base": total_rec_base,
            "total_payable_base": total_pay_base,
            "net_exposure_base": None if total_rec_base is None or total_pay_base is None else total_rec_base - total_pay_base,
            "total_unrealized_ar": round(total_unrealized_ar, 2) if measured else None,
            "total_unrealized_ap": round(total_unrealized_ap, 2) if measured else None,
            "net_unrealized": round(total_unrealized_ar - total_unrealized_ap, 2) if measured else None,
            "rate_basis": (
                "Latest Currency Exchange rate on or before today, per currency (rate_date on each row). "
                "total_receivable_base, total_payable_base and net_exposure_base are open foreign balances valued at "
                "that current rate, not at the invoice-date rates; currencies without a rate are left out "
                "(see unrated_currencies)"
            ),
            "rates_as_of": min(rate_dates.values()) if rate_dates else None,
            "unrated_currencies": unrated,
            "at_risk_invoices": at_risk_invoices,
            "realized_forex_trend": realized_rows,
        }


def _current_base_total(rows: list[dict[str, Any]]) -> float | None:
    """Sum of `current_value` (set by `_revalue`) over the rated currencies; 0.0 with no rows, None when none has a rate."""
    if not rows:
        return 0.0
    values = [r["current_value"] for r in rows if r["current_value"] is not None]
    return sum(values) if values else None


def _revalue(rows: list[dict[str, Any]], rates: dict[str, float], rate_dates: dict[str, str]) -> tuple[float, float]:
    """Revalue open foreign balances at `rates` (in place). Returns (base total at the invoice rates, unrealised gain or loss).

    A currency with no rate keeps `current_rate`, `current_value` and `unrealized_gain_loss` at None and adds nothing to the gain.
    """
    base_total = gain = 0.0
    for r in rows:
        r["outstanding_foreign"] = float(r.get("outstanding_foreign") or 0)
        r["outstanding_base"] = float(r.get("outstanding_base") or 0)
        r["avg_rate"] = float(r.get("avg_rate") or 0)
        rate = rates.get(r["currency"])
        r["current_rate"] = rate
        r["rate_date"] = rate_dates.get(r["currency"])
        r["current_value"] = r["outstanding_foreign"] * rate if rate is not None else None
        r["unrealized_gain_loss"] = r["current_value"] - r["outstanding_base"] if rate is not None else None
        base_total += r["outstanding_base"]
        gain += r["unrealized_gain_loss"] or 0.0
    return base_total, gain


def _year_back(iso: str) -> str:
    """The same calendar date one year earlier (29 Feb becomes 28 Feb)."""
    d = date.fromisoformat(iso[:10])
    return d.replace(year=d.year - 1, day=28 if (d.month, d.day) == (2, 29) else d.day).isoformat()


# ─── Local helpers (no dateutil / pandas / numpy at module scope) ──────────
def _months_ago(n: int) -> str:
    """Return YYYY-MM-DD for the first day of the month `n` months ago."""
    from datetime import date
    today = date.today()
    month_index = today.year * 12 + (today.month - 1) - n
    y, m = divmod(month_index, 12)
    return f"{y:04d}-{m + 1:02d}-01"


def _cash_adequacy_7d(payables: dict, cash_flow: dict) -> dict:
    """Payables due in 7 days against liquid cash. ``shortfall`` and ``warning`` are None unless something is actually due and exceeds liquid cash.

    shortcut: reads `upcoming_payments`, capped at the 20 earliest due invoices, so a week with more than 20 invoices undercounts.
    """
    due = sum(float(u.get("outstanding_amount") or 0) for u in payables.get("upcoming_payments") or [] if 0 <= (u.get("days_until_due") or 0) <= 7)
    liquid = cash_flow.get("liquid_cash")
    shortfall = round(due - float(liquid), 2) if due > 0 and liquid is not None and due > float(liquid) else None
    return {
        "due_amount": round(due, 2),
        "liquid_cash": liquid,
        "shortfall": shortfall,
        "warning": f"Payments due within 7 days exceed liquid cash by {abs(shortfall):,.0f}" if shortfall else None,
        "basis": "Open Purchase Invoices due in the next 7 days against liquid cash (bank + cash, fixed deposits excluded)",
    }


def _add_days(base_date, days: int):
    from datetime import timedelta
    if hasattr(base_date, "date"):
        base_date = base_date.date()
    return base_date + timedelta(days=days)


def ibis_literal(value):
    """Lazy-import ibis.literal so the module loads even if ibis is missing
    at import time (e.g. for IDE/lint)."""
    import ibis
    return ibis.literal(value)
