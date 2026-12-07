# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Strategic Finance Intelligence Model
Houses the StrategicFinanceIntelligence class (formerly in __init__.py).
"""

from datetime import datetime
from typing import Any

import frappe
from frappe.utils import flt

from nakhoda.intelligence.ibis_source import base_currency
from nakhoda.intelligence.permissions import permitted_companies, permitted_company
from nakhoda.intelligence.strategic_finance.analysis import (
    analyze_capital_planning,
    analyze_working_capital,
    calculate_ratio_trends,
)
from nakhoda.intelligence.strategic_finance.cost_ratios import (
    calculate_cost_structure_ratios,
    forecast_expenses,
)
from nakhoda.intelligence.strategic_finance.data import (
    get_current_fiscal_year,
    get_expense_breakdown,
    sanitize_for_json,
)
from nakhoda.intelligence.strategic_finance.forecast import (
    forecast_cash_flow,
    generate_thirteen_week_forecast,
)
from nakhoda.intelligence.strategic_finance.scenarios import (
    compare_periods,
    generate_scenario_analysis,
)
from nakhoda.intelligence.strategic_finance.summary import calculate_executive_summary


class StrategicFinanceIntelligence:
    """
    Strategic Finance Intelligence Model

    Differentiates from Financial Intelligence by focusing on:
    - FORWARD-LOOKING analytics (forecasts, projections, scenarios)
    - STRATEGIC planning (capital allocation, runway, what-if)
    - DECISION SUPPORT (scenario modeling, sensitivity analysis)

    While Financial Intelligence focuses on:
    - HISTORICAL reporting (P&L, cash flow, ratios)
    - COMPLIANCE (tax, receivables, payables)
    - OPERATIONAL metrics (DSO, DPO, aging)

    Computed fresh on every call - no training, no caching (matches every
    other intelligence domain in this app).
    """

    CORPORATE_TAX_RATE = 25.0  # percent; overridden per instance from Nakhoda Intelligence Settings

    def __init__(self):
        self.model_name = "StrategicFinanceIntelligence"
        # `permitted_companies` (not `get_user_default`/`Global Defaults`
        # directly): every query below is raw `frappe.qb`, which -- unlike
        # `frappe.get_list` -- applies NO row-level permission check at all.
        # A user default or site-wide Global Default is a preference, not a
        # permission boundary; a user restricted via User Permission to
        # Company B but whose default/global company is A would otherwise
        # get company A's GL Entries, Sales Invoices, and Journal Entries
        # back even without read access to company A. Both helpers route
        # through `frappe.get_list("Company")`, which does apply User
        # Permissions. `company` (None for a reader of several with no single
        # default) only labels the payload and picks the currency; every read
        # filters on `companies`, never on a possibly-None company.
        self.company = permitted_company(None)
        self.companies = permitted_companies(None)
        self.base_currency = base_currency(self.company)
        self.fiscal_year = get_current_fiscal_year(self)
        # Nakhoda Intelligence Settings stores a percent (25 = 25%); 25 when unset/zero.
        self.CORPORATE_TAX_RATE = (
            flt(frappe.db.get_single_value("Nakhoda Intelligence Settings", "corporate_tax_rate")) or 25.0
        )

    def train(self) -> dict[str, Any]:
        """Generate comprehensive strategic finance intelligence"""
        executive_summary = calculate_executive_summary(self)
        cash_forecast = forecast_cash_flow(self)
        thirteen_week_forecast = generate_thirteen_week_forecast(self)
        capital_planning = analyze_capital_planning(self)
        scenario_analysis = generate_scenario_analysis(self)
        period_comparison = compare_periods(self)
        expense_breakdown = get_expense_breakdown(self)
        expense_forecast = forecast_expenses(self)

        return {
            "status": "success",
            "generated_at": datetime.now().isoformat(),
            "company": self.company,
            "base_currency": self.base_currency,
            "fiscal_year": self.fiscal_year,
            "executive_summary": executive_summary,
            "cash_forecast": cash_forecast,
            "thirteen_week_forecast": thirteen_week_forecast,
            "capital_planning": capital_planning,
            "scenario_analysis": scenario_analysis,
            "period_comparison": period_comparison,
            "expense_breakdown": expense_breakdown,
            "expense_forecast": expense_forecast,
        }

    def predict(self) -> dict[str, Any]:
        """Same as train: every call is computed fresh, no stale cache."""
        return self.train()


def run_strategic_finance_intelligence(refresh: bool = False) -> dict[str, Any]:
    """Run strategic finance intelligence analysis (computed fresh, no cache).

    `refresh` is accepted for API backward-compatibility; every call already
    computes fresh, so there is nothing to force-refresh.
    """
    return sanitize_for_json(StrategicFinanceIntelligence().train())


def run_strategic_finance_period(date_filter: str = "12m") -> dict[str, Any]:
    """Working capital, ratios and cost structure for the dashboard's date filter.

    Everything else in `run_strategic_finance_intelligence` is planning on fixed
    windows; these three describe a past period, so they follow the filter and
    are cached per filter value instead of recomputing the whole planning payload."""
    from nakhoda.intelligence.utils import date_filter_bounds

    start, end = date_filter_bounds(date_filter)
    model = StrategicFinanceIntelligence()
    return sanitize_for_json({
        "status": "success",
        "generated_at": datetime.now().isoformat(),
        "company": model.company,
        "base_currency": model.base_currency,
        "date_filter": date_filter,
        "period": {"start": start, "end": end},
        "working_capital": analyze_working_capital(model, start, end),
        "ratio_trends": calculate_ratio_trends(model, start, end),
        "cost_structure": calculate_cost_structure_ratios(model, start, end),
    })
