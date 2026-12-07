# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
AI Analytics Module for Frappe Insights
Provides OpenRouter integration for ML-powered analytics
"""

import frappe


def safe_log_error(message: str, title: str):
    """Log to Error Log; never raise from an error handler if logging itself fails."""
    try:
        frappe.log_error(title=str(title)[:100], message=str(message)[:5000])
    except Exception:
        print(f"[{title}] {str(message)[:200]}")
