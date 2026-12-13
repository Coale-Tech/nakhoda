# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
ESG Intelligence API Endpoints
"""

import frappe
from typing import Dict, Any
from nakhoda.api.response import success


@frappe.whitelist()
def get_esg_overview(period: str = "YTD") -> Dict[str, Any]:
    """Get ESG intelligence overview.

    Removed 2026-08-04: esg_intelligence.py's ESGIntelligence.get_esg_overview
    returned fabricated data (hardcoded board/ethics/risk/transparency/audit
    scores weighted into a fake overall score; synthetic trend lines; fake
    targets and board composition). Returns an explicit not_implemented status
    until the module computes real metrics from source doctypes. See
    plan-eng-review D3.1.
    """
    frappe.has_permission("Employee", "read", throw=True)
    return success({"status": "not_implemented", "message": "ESG intelligence is not yet backed by real data"})


@frappe.whitelist()
def export_esg_report(format: str = "pdf") -> Dict[str, Any]:
    """Export ESG report. Removed 2026-08-04 alongside get_esg_overview — see above."""
    frappe.has_permission("Employee", "read", throw=True)
    return success({"status": "not_implemented", "message": "ESG intelligence is not yet backed by real data"})

