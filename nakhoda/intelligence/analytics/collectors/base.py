# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Base Data Collector
Abstract base class for ERPNext module-specific data collectors.
"""

from typing import Dict, Any, Optional

from frappe.utils import add_months, getdate, nowdate

from nakhoda.intelligence.permissions import permitted_companies


class BaseCollector:
    """Base class for data collectors"""

    def __init__(self, filters: Optional[Dict] = None):
        self.filters = filters or {}
        # `company` used to arrive as client-supplied JSON and go straight into
        # the query, falling back to a site-wide default when absent. Both are
        # resolved here now, against the companies this user may actually see,
        # so every collector is covered by construction rather than by each
        # entry point remembering to check. Collectors filter on `companies`
        # (never empty, never "no filter"); `company` is the single chosen one
        # or None for a consolidated multi-company view.
        self.companies = permitted_companies(self.filters)
        self.company = self.companies[0] if len(self.companies) == 1 else None
        # A filter dict that names only a company must not null the window. getdate
        # rejects anything that is not a date, so client text never reaches the query.
        self.from_date = getdate(self.filters.get("from_date") or add_months(nowdate(), -12))
        self.to_date = getdate(self.filters.get("to_date") or nowdate())

    def collect(self) -> Dict[str, Any]:
        """Override in subclass to return collected data."""
        raise NotImplementedError
