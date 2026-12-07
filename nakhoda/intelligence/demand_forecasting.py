"""Item-level demand forecasting -- re-export shim.

The canonical implementation lives at
``nakhoda.intelligence.inventory_intelligence.DemandForecasting`` (per-item
monthly-quantity-bucket forecast, reorder points, current stock vs.
weighted recent demand). It is owned by the Inventory / Procurement
domain; the Sales / Forecasting domain is only responsible for the
*revenue* forecast at ``nakhoda.intelligence.sales_forecasting``.

This module exists so the existing call sites -- ``nakhoda.api.intelligence``
(`demand_forecast`, `get_reorder_alerts`) and
``nakhoda.intelligence.sales_intelligence``'s refresh path (the auto-train block
that re-resolves `DemandForecasting` lazily) -- keep working without
re-implementing the per-item forecast here. Every name in the public
surface below is re-exported from the canonical home so callers do not
need to change.

No training, no cache, no background job: the canonical implementation
computes its payload in one Ibis round trip per query and returns
synchronously. ``BaseMLModel`` is not used (it is being deleted centrally
after every domain lands).
"""

from __future__ import annotations

from typing import Any, Dict

from nakhoda.intelligence.inventory_intelligence import DemandForecasting


def run_demand_forecast(periods: int = 4, top_items: int = 100) -> Dict[str, Any]:
    """Run item-level demand forecasting.

    The canonical implementation does not take a `periods` or
    `top_items` parameter -- it forecasts a fixed 3-month forward
    window for every item with sales history and reports the top 10
    reorder alerts. The parameters are accepted for backward
    compatibility with the previous implementation and are ignored.
    """
    return DemandForecasting().train()


get_demand_forecast = run_demand_forecast


def get_reorder_alerts() -> Dict[str, Any]:
    """Get the items that need to be reordered.

    Reads the canonical `train()` payload and reshapes it to the
    shape callers historically expected: a list of alert dicts under
    `alerts` plus a count under `alert_count`. The canonical
    `reorder_alerts` key is preserved for callers that read it
    directly.
    """
    payload = DemandForecasting().train()
    alerts = payload.get("reorder_alerts", [])
    return {
        "status": payload.get("status", "success"),
        "alert_count": len(alerts),
        "reorder_alerts": alerts,
        "alerts": alerts,
        "reorder_now_count": payload.get("reorder_now_count", 0),
        "monitor_count": payload.get("monitor_count", 0),
        "adequate_count": payload.get("adequate_count", 0),
        "total_items_analyzed": payload.get("total_items_analyzed", 0),
    }
