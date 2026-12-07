# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Analytics data collectors.

Lazy for the same reason as the ML intelligence packages: the eager block this
replaced imported eight submodules while holding this package's module lock,
and each collector reached back with `from . import BaseCollector`, which
cannot complete until this package finishes initialising. Two concurrent
requests is all it takes:

    _DeadlockError: deadlock detected by
        _ModuleLock('insights.analytics.collectors.customer')

Reproduced by `repro_deadlock.py`. The collectors' own back-imports were also
repointed at `.base` directly, so nothing here waits on a partially initialised
package even while `__getattr__` is resolving.
"""

from typing import Any

_LAZY_MAP = {
    "BaseCollector": "nakhoda.intelligence.analytics.collectors.base",
    "FinancialDataCollector": "nakhoda.intelligence.analytics.collectors.financial",
    "SalesDataCollector": "nakhoda.intelligence.analytics.collectors.sales",
    "CustomerDataCollector": "nakhoda.intelligence.analytics.collectors.customer",
    "InventoryDataCollector": "nakhoda.intelligence.analytics.collectors.inventory",
    "ProcurementDataCollector": "nakhoda.intelligence.analytics.collectors.procurement",
    "ProductionDataCollector": "nakhoda.intelligence.analytics.collectors.production",
    "HRDataCollector": "nakhoda.intelligence.analytics.collectors.hr",
    "get_collector": "nakhoda.intelligence.analytics.collectors.api",
}

__all__ = list(_LAZY_MAP)


def __getattr__(name: str) -> Any:
    if name in _LAZY_MAP:
        import importlib

        value = getattr(importlib.import_module(_LAZY_MAP[name]), name)
        globals()[name] = value  # later lookups skip __getattr__
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
