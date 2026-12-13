# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Strategic Finance Intelligence API Endpoints
"""

import frappe
from typing import Dict, Any
from nakhoda.api.response import success, error
from nakhoda.intelligence.permissions import authorize_dashboard
from nakhoda.intelligence.utils import cached_run, canonical_date_filter
from nakhoda.intelligence.tab_briefs import attach_lazy
from nakhoda.intelligence.tab_briefs.finance_planning import lazy_budget


@frappe.whitelist()
def strategic_finance_intelligence(refresh: bool = False) -> Dict[str, Any]:
    """Strategic finance intelligence: served from cache, recomputed in the background.

    Fixed windows only (fiscal YTD, current/prior month and quarter, trailing
    12 months): the payload does not take a `date_filter`, so the cache key is static.
    """
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        authorize_dashboard("strategic_finance")
        from nakhoda.intelligence.strategic_finance_intelligence import run_strategic_finance_intelligence
        return cached_run(
            lambda: run_strategic_finance_intelligence(refresh=refresh),
            cache_key="insights_ml_strategic_finance_intelligence",
        )
    except (frappe.PermissionError, frappe.ServiceUnavailableError):
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def strategic_finance_period(refresh: bool = False, date_filter: str = "fy") -> Dict[str, Any]:
    """Working capital, ratios and cost structure for `date_filter`: served from
    cache, recomputed in the background per filter value."""
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        authorize_dashboard("strategic_finance")
        from nakhoda.intelligence.strategic_finance import run_strategic_finance_period
        date_filter = canonical_date_filter(date_filter)
        return cached_run(
            lambda: run_strategic_finance_period(date_filter),
            cache_key=f"insights_ml_strategic_finance_period:v2:{date_filter}",
        )
    except (frappe.PermissionError, frappe.ServiceUnavailableError):
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_budget_variance_overview(company: str = None, fiscal_year: str = None) -> Dict[str, Any]:
    """Get budget variance overview"""
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        authorize_dashboard("budget_variance")
        from nakhoda.intelligence.budget_variance_intelligence import BudgetVarianceIntelligence
    
        model = BudgetVarianceIntelligence(company=company, fiscal_year=fiscal_year)
        result = model.get_budget_variance_overview()
        return attach_lazy(success(result), lazy_budget, "budget")
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))
