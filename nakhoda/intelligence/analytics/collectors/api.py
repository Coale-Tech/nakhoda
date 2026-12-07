# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Analytics collector registry.
The whitelisted endpoints that used to live here (`get_analytics_data`,
`get_all_analytics_data`) are in `nakhoda.api.intelligence.analytics`.
"""

from typing import Dict, Optional

from nakhoda.intelligence.analytics.collectors.base import BaseCollector
from nakhoda.intelligence.analytics.collectors.financial import FinancialDataCollector
from nakhoda.intelligence.analytics.collectors.sales import SalesDataCollector
from nakhoda.intelligence.analytics.collectors.procurement import ProcurementDataCollector
from nakhoda.intelligence.analytics.collectors.inventory import InventoryDataCollector
from nakhoda.intelligence.analytics.collectors.production import ProductionDataCollector
from nakhoda.intelligence.analytics.collectors.customer import CustomerDataCollector
from nakhoda.intelligence.analytics.collectors.hr import HRDataCollector
from nakhoda.intelligence.permissions import authorize_dashboard

_COLLECTORS: Dict[str, type] = {
    "financial": FinancialDataCollector,
    "sales": SalesDataCollector,
    "procurement": ProcurementDataCollector,
    "inventory": InventoryDataCollector,
    "production": ProductionDataCollector,
    "customer": CustomerDataCollector,
    "hr": HRDataCollector,
}


def get_collector(collector_type: str, filters: Optional[Dict] = None) -> BaseCollector:
    """Return an instantiated collector for the given type.

    Every dashboard path reaches its data through here -- `get_analytics_data`
    and `get_all_analytics_data` (nakhoda.api.intelligence.analytics) and
    `MLAnalyticsEngine.get_dashboard_data` -- so this is where the caller is
    asked whether they may read what the collector is about to read. Asking in
    the endpoints instead would mean six copies of the same question, and six
    copies can disagree.
    """
    collector_class = _COLLECTORS.get(collector_type)
    if not collector_class:
        raise ValueError(f"Unknown collector type: {collector_type}")
    authorize_dashboard(collector_type)
    return collector_class(filters)

