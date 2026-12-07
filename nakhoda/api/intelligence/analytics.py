# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Analytics endpoints: per-module collector data and the AI dashboard.

Every endpoint asks `authorize_dashboard` (the doctypes that dashboard reads)
before it computes anything; `get_collector` asks again, so a collector reached
any other way is covered too.
"""

from typing import Any, Dict

import frappe

from nakhoda.intelligence.analytics.collectors.api import _COLLECTORS, get_collector
from nakhoda.intelligence.analytics.ml_engine import MLAnalyticsEngine
from nakhoda.intelligence.permissions import authorize_dashboard


def _parse_filters(filters: str | dict | None) -> Dict[str, Any]:
    if not filters:
        return {}
    try:
        return frappe.parse_json(filters)
    except Exception:
        return {}  # Use empty filters rather than failing the request


@frappe.whitelist()
def get_analytics_data(analytics_type: str, filters: str = None) -> Dict[str, Any]:
    """
    Collect and return analytics data for a single ERPNext module.

    Args:
        analytics_type: One of financial, sales, procurement, inventory,
                        production, customer, hr.
        filters: Optional JSON string of date/company filters.
    """
    authorize_dashboard(analytics_type)
    return get_collector(analytics_type, _parse_filters(filters)).collect()


@frappe.whitelist()
def get_all_analytics_data(filters: str = None) -> Dict[str, Any]:
    """
    Collect and return analytics data for every module the caller may read.

    Errors in individual collectors are logged and surfaced per-key without
    failing the entire response. A caller who may read none of them is refused.
    """
    filter_dict = _parse_filters(filters)
    result: Dict[str, Any] = {}
    denied = 0
    for analytics_type in _COLLECTORS:
        try:
            authorize_dashboard(analytics_type)
        except frappe.PermissionError as e:
            denied += 1
            result[analytics_type] = {"error": str(e)}
            continue
        try:
            result[analytics_type] = get_collector(analytics_type, filter_dict).collect()
        except frappe.PermissionError:
            raise  # a company outside the caller's permitted set refuses the whole call
        except Exception as e:
            frappe.log_error(
                f"Error collecting {analytics_type} data: {str(e)}",
                "Analytics Collector",
            )
            result[analytics_type] = {"error": str(e)}

    if denied == len(_COLLECTORS):
        frappe.throw(frappe._("Not permitted to read analytics data"), frappe.PermissionError)
    return result


@frappe.whitelist()
def get_dashboard(dashboard_type: str, filters: str = None) -> Dict[str, Any]:
    """
    Get dashboard data with AI insights.

    Synchronous on purpose: both callers are buttons with a spinner
    ("Refresh with AI", the module tiles), not part of the fan-out a dashboard
    fires on mount. A generated answer is kept for a day per user, dashboard,
    company and date range; uncached it was measured at ~17s on the jkm dataset
    (collector SQL plus the model call).
    """
    authorize_dashboard(dashboard_type)
    return MLAnalyticsEngine(_parse_filters(filters)).get_dashboard_data(dashboard_type)
