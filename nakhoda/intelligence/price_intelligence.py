from __future__ import annotations

# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Price Intelligence -- Ibis-native selling-price analytics and forecast.

Two jobs, both answered by SQL aggregates executed inside MariaDB:

1. ``price_forecast`` -- a per-item selling-price band, consumed by
   ``jkm_finance.pricing.forecast.get_price_forecast`` on every recompute of a
   pricing request. It reuses ``sales_forecasting._linear_trend_forecast``
   rather than fitting a second model: the same closed-form least-squares
   trend, the same +/-2 sigma band, the same sMAPE. A price series is a daily
   scalar series like any other, so a second forecaster would only be a second
   thing to keep honest.

2. ``get_price_intelligence`` -- the dashboard payload: where margin actually
   comes from, where discounting is heaviest, and which quotations breach an
   approved floor.

The series is the qty-weighted realised unit price,
``sum(base_net_amount) / sum(stock_qty)``, in company currency and stock UOM.
Not ``avg(rate)``: ``rate`` is per transaction UOM, so a drum line and a tonne
line of the same item would be averaged into a meaningless number, and an
unweighted mean lets a single 5-kg sample outvote a 20-tonne one.
``base_net_amount`` is used because it is net of discount and converted to
company currency, so a price series is never distorted by FX or by a line
discount the seller did not intend to hide.

No pandas modelling, no scikit-learn, no fork: same posture as
``sales_forecasting`` and ``procurement_intelligence``.
"""

from datetime import datetime, timedelta
from math import isfinite
from typing import Any

import frappe
import ibis
from frappe.query_builder import Order
from frappe.query_builder.functions import Count, Sum

from nakhoda.intelligence.ibis_source import company_filter, default_company, t
from nakhoda.intelligence.sales_forecasting import _linear_trend_forecast
from nakhoda.intelligence.permissions import permitted_companies

# A price series shorter than this cannot support a trend anybody should quote
# against: two invoices a year apart would produce a confident-looking slope.
_MIN_POINTS = 4

# How far back the price series looks. One year covers a full seasonal cycle
# without letting a price regime from two years ago drag the trend.
_LOOKBACK_DAYS = 365

# Confidence is reported as a word, not a number, because it gates how much of
# the forecast the pricing engine is allowed to apply
# (``jkm_finance.pricing.engine._CONFIDENCE_GATE``). Thresholds: enough points
# to see a trend, and a symmetric error small enough that the trend means
# something.
_HIGH_POINTS, _HIGH_SMAPE = 24, 15.0
_MEDIUM_POINTS, _MEDIUM_SMAPE = 12, 30.0

# A quotation can still be repriced only while it is in one of these states; Lost, Expired, Ordered and Cancelled are done.
_OPEN_QUOTATION_STATUSES = ["Draft", "Open", "Replied", "Partially Ordered"]


def _to_records(df) -> list[dict[str, Any]]:
    """``execute().pipe(_to_records)`` with Decimal coerced and NaN nulled.

    Two coercions, both required before the payload reaches JSON:

    - MariaDB DECIMAL aggregates arrive as ``decimal.Decimal``, which the JSON
      layer either stringifies or rejects (same reason as
      ``procurement_intelligence._to_records``).
    - A left join with no match yields ``NaN``, not ``None``. ``NaN`` is not
      valid JSON, and it is not ``null`` to the frontend either, so a missing
      valuation would render as "NaN" instead of a dash. Every non-finite float
      becomes ``None`` here so "no data" has exactly one representation.
    """
    rows = df.to_dict("records")
    for row in rows:
        for key, value in list(row.items()):
            if value is None or isinstance(value, (int, str, bool)):
                continue
            if isinstance(value, float):
                if not isfinite(value):
                    row[key] = None
                continue
            try:
                coerced = float(value)
            except (TypeError, ValueError):
                row[key] = str(value)
            else:
                row[key] = coerced if isfinite(coerced) else None
    return rows


def _sold_lines(company: str | None):
    """Submitted, non-return Sales Invoice Items with a real unit price.

    The parent is filtered *before* the semi-join, because after a semi-join
    the right relation is out of scope (see
    ``procurement_intelligence:168-172``).
    """
    SI = company_filter(t("Sales Invoice"), company)
    SII = t("Sales Invoice Item")
    parents = SI.filter((SI.docstatus == 1) & (SI.is_return == 0))
    return SII, parents


def _recent_parents(parents, prior: bool = False):
    """Invoice names in the lookback window, or in the equal window just before it."""
    today = datetime.now().date()
    start = today - timedelta(days=_LOOKBACK_DAYS * (2 if prior else 1))
    window = parents.filter(parents.posting_date >= start)
    if prior:
        window = window.filter(window.posting_date < today - timedelta(days=_LOOKBACK_DAYS))
    return window.select(window.name)


def _price_series(item_code: str, company: str | None):
    """Daily qty-weighted realised unit price for one item."""
    SI = company_filter(t("Sales Invoice"), company)
    SII = t("Sales Invoice Item")
    cutoff = datetime.now().date() - timedelta(days=_LOOKBACK_DAYS)

    parents = SI.filter(
        (SI.docstatus == 1) & (SI.is_return == 0) & (SI.posting_date >= cutoff)
    ).select(SI.name, SI.posting_date)

    lines = SII.filter((SII.item_code == item_code) & (SII.stock_qty > 0)).select(
        SII.parent, SII.stock_qty, SII.base_net_amount
    )

    return (
        lines.inner_join(parents, lines.parent == parents.name)
        .group_by(parents.posting_date)
        .aggregate(amount=lines.base_net_amount.sum(), qty=lines.stock_qty.sum())
        .order_by("posting_date")
    )


def _confidence(n_points: int, smape: float | None) -> str:
    """Word, not a number: it gates how much of the forecast is applied."""
    error = 999.0 if smape is None else float(smape)
    if n_points >= _HIGH_POINTS and error <= _HIGH_SMAPE:
        return "high"
    if n_points >= _MEDIUM_POINTS and error <= _MEDIUM_SMAPE:
        return "medium"
    return "low"


def price_forecast(item_code: str, horizon_days: int = 30) -> dict[str, Any]:
    """Selling-price band for one item ``horizon_days`` out.

    Returns ``status: "available"`` with ``mid``/``low``/``high``/``confidence``,
    or a status naming why there is no forecast. Never raises for want of data:
    "no history" is an answer, not a failure, and the caller shows it as such.
    """
    horizon = max(1, int(horizon_days or 30))
    company = default_company()
    df = _price_series(item_code, company).execute()

    if df.empty or len(df) < _MIN_POINTS:
        return {
            "status": "insufficient_history",
            "message": frappe._(
                "Only {0} day(s) of sales history for {1} in the last {2} days. "
                "At least {3} are needed to project a price."
            ).format(len(df), item_code, _LOOKBACK_DAYS, _MIN_POINTS),
            "n_points": len(df),
            "drivers": [],
        }

    # Weighted unit price per day, then hand the plain ds/y frame to the shared
    # forecaster. `_linear_trend_forecast` wants exactly these two columns.
    df["y"] = df["amount"].astype(float) / df["qty"].astype(float)
    df = df.rename(columns={"posting_date": "ds"})[["ds", "y"]]

    result = _linear_trend_forecast(df, horizon)
    rows = result.get("forecast") or []
    if not rows:
        return {
            "status": "insufficient_history",
            "message": frappe._("The price series for {0} is too short to project.").format(
                item_code
            ),
            "n_points": len(df),
            "drivers": [],
        }

    # The band at the far end of the horizon: that is the date being quoted
    # for, and it carries the widest honest interval.
    target = rows[-1]
    metrics = result.get("metrics") or {}
    n_points = int(metrics.get("n_points") or len(df))
    smape = metrics.get("smape")
    trend = (result.get("forecast_summary") or {}).get("trend") or "stable"

    observed_last = float(df["y"].iloc[-1])
    drivers = [
        frappe._("Trend over the last {0} days is {1}.").format(_LOOKBACK_DAYS, trend),
        frappe._("Built from {0} days of invoiced prices; last realised {1:.2f}.").format(
            n_points, observed_last
        ),
    ]
    if smape is not None:
        drivers.append(frappe._("Fit error (sMAPE) {0:.1f}%.").format(float(smape)))

    return {
        "status": "available",
        "message": None,
        "mid": target["yhat"],
        "low": target["yhat_lower"],
        "high": target["yhat_upper"],
        "confidence": _confidence(n_points, smape),
        "drivers": drivers,
        "method": result.get("method"),
        "n_points": n_points,
        "smape": smape,
        "horizon_days": horizon,
        "as_of": target["ds"],
        "observed_last": round(observed_last, 2),
        "series": [
            {"ds": str(row["ds"]), "y": round(float(row["y"]), 2)}
            for row in df.to_dict("records")
        ],
        "forecast": rows,
    }


def _realised_margin(
    company: str | None, limit: int | None = 25, prior: bool = False, item_codes: list[str] | None = None
) -> list[dict[str, Any]]:
    """Per-item realised price against the cost booked on the invoice lines.

    ``Sales Invoice Item.incoming_rate`` is the unit cost (company currency, per
    stock UOM) ERPNext stamped when the stock left, so the margin compares what
    was charged with what that stock cost at the time of sale, not with today's
    stock valuation. Margin is taken over the costed lines only (``incoming_rate
    > 0``): a line with no booked cost has an unknown margin, never a 100% one.
    An item with no costed line reports a null margin.
    """
    SII, parents = _sold_lines(company)
    Item = t("Item")
    recent = _recent_parents(parents, prior)

    sold = (
        SII.filter(SII.stock_qty > 0)
        .join(recent, SII.parent == recent.name, how="semi")
        .select(SII.item_code, SII.stock_qty, SII.base_net_amount, SII.incoming_rate)
    )
    if item_codes is not None:
        sold = sold.filter(sold.item_code.isin(item_codes))
    costed = sold.incoming_rate > 0

    rows = (
        sold.group_by(sold.item_code)
        .aggregate(
            revenue=sold.base_net_amount.sum(),
            qty=sold.stock_qty.sum(),
            costed_revenue=sold.base_net_amount.sum(where=costed),
            costed_qty=sold.stock_qty.sum(where=costed),
            cost=(sold.incoming_rate * sold.stock_qty).sum(where=costed),
        )
        .left_join(Item, sold.item_code == Item.name)
        .select(
            item_code=sold.item_code,
            item_name=Item.item_name,
            item_group=Item.item_group,
            revenue=ibis._.revenue,
            qty=ibis._.qty,
            costed_revenue=ibis._.costed_revenue,
            costed_qty=ibis._.costed_qty,
            cost=ibis._.cost,
        )
        .order_by([ibis.desc("revenue"), "item_code"])
        .limit(limit)
        .execute()
        .pipe(_to_records)
    )

    for row in rows:
        _margin_columns(row)
    return rows


def _margin_columns(row: dict[str, Any]) -> None:
    """Stamp ``avg_rate``, ``unit_cost``, ``margin_per_unit`` and ``margin_pct`` on one row.

    The margin is measured on the costed lines (``costed_qty``, ``costed_revenue``,
    ``cost``). With none, ``unit_cost`` and the margin are None: coercing an
    unknown cost to 0 would report a 100% margin, indistinguishable on screen
    from a genuinely costless sale. The frontend renders null as a dash.
    """
    qty = float(row.get("qty") or 0)
    revenue = float(row.get("revenue") or 0)
    row["avg_rate"] = round(revenue / qty, 2) if qty else 0.0

    costed_qty = float(row.get("costed_qty") or 0)
    costed_revenue = float(row.get("costed_revenue") or 0)
    if not costed_qty or costed_revenue <= 0:
        row["unit_cost"] = None
        row["margin_per_unit"] = None
        row["margin_pct"] = None
        return
    unit_cost = float(row.get("cost") or 0) / costed_qty
    costed_rate = costed_revenue / costed_qty
    row["unit_cost"] = round(unit_cost, 2)
    row["margin_per_unit"] = round(costed_rate - unit_cost, 2)
    row["margin_pct"] = round((costed_rate - unit_cost) / costed_rate * 100, 1)


def _discount_pressure(company: str | None, limit: int | None = 15, prior: bool = False) -> list[dict[str, Any]]:
    """Where the list price is not holding.

    ``price_list_rate`` is the pre-discount reference ERPNext itself stamped on
    the line, so this measures realised discount without needing a second
    source of truth for "what we meant to charge".
    """
    SII, parents = _sold_lines(company)
    recent = _recent_parents(parents, prior)

    lines = (
        SII.filter((SII.stock_qty > 0) & (SII.price_list_rate > 0))
        .join(recent, SII.parent == recent.name, how="semi")
        .select(SII.item_code, SII.stock_qty, SII.base_net_amount, SII.price_list_rate)
    )
    # `item_name` is joined here, not left to the frontend: the margin table one
    # section above names its items, and the same item appearing as a code in one
    # table and a name in the other reads as two different things.
    Item = t("Item")
    return (
        lines.group_by(lines.item_code)
        .aggregate(
            revenue=lines.base_net_amount.sum(),
            qty=lines.stock_qty.sum(),
            list_value=(lines.price_list_rate * lines.stock_qty).sum(),
            line_count=lines.item_code.count(),
        )
        .mutate(discount_value=ibis._.list_value - ibis._.revenue)
        .filter(ibis._.discount_value > 0)
        .left_join(Item, ibis._.item_code == Item.name)
        .select(
            "item_code",
            "revenue",
            "qty",
            "list_value",
            "line_count",
            "discount_value",
            item_name=Item.item_name,
        )
        .order_by([ibis.desc("discount_value"), "item_code"])
        .limit(limit)
        .execute()
        .pipe(_to_records)
    )


def _floor_breaches(limit: int = 25) -> dict[str, Any]:
    """Open quotations priced under a floor jkm_finance approved.

    Guarded on the Custom Field: without ``jkm_finance`` installed the column
    does not exist, and this section reports that rather than failing the whole
    dashboard.
    """
    if not frappe.get_meta("Quotation Item").get_field("jkm_floor_price"):
        return {
            "status": "unavailable",
            "message": frappe._("Approved floor prices are not tracked on this site."),
            "rows": [],
        }

    QI = t("Quotation Item")
    Q = t("Quotation")
    open_quotes = Q.filter(Q.docstatus < 2).filter(Q.status.isin(_OPEN_QUOTATION_STATUSES)).select(Q.name, Q.customer_name)
    breaches = (
        QI.filter((QI.jkm_floor_price > 0) & (QI.rate < QI.jkm_floor_price))
        .select(QI.parent, QI.item_code, QI.rate, QI.jkm_floor_price, QI.qty)
        .inner_join(open_quotes, ibis._.parent == open_quotes.name)
        .select(
            quotation=ibis._.parent,
            customer_name=open_quotes.customer_name,
            item_code=ibis._.item_code,
            rate=ibis._.rate,
            floor_price=ibis._.jkm_floor_price,
            qty=ibis._.qty,
        )
        .order_by(["quotation", "item_code", "rate"])
        .limit(limit)
        .execute()
        .pipe(_to_records)
    )
    for row in breaches:
        row["shortfall"] = round(
            (float(row.get("floor_price") or 0) - float(row.get("rate") or 0))
            * float(row.get("qty") or 0),
            2,
        )
    return {"status": "available", "message": None, "rows": breaches}


def _approval_queue(company: str | None) -> dict[str, Any]:
    """Pricing requests by workflow state, when jkm_finance is installed.

    Unlike ``_realised_margin``/``_discount_pressure``/``_floor_breaches``,
    this section queries ``JKM Sales Pricing Request`` with a raw
    ``frappe.qb`` statement instead of going through ``ibis_source.t()`` --
    that doctype isn't wired into the ibis source registry, so it gets none
    of ``permissions.permitted()``'s row/column filtering for free. The
    explicit ``has_permission`` check below and the ``company`` filter
    (limited to the companies the caller may see) replace what ``t()`` gives
    every other section here.
    """
    if not frappe.db.exists("DocType", "JKM Sales Pricing Request"):
        return {
            "status": "unavailable",
            "message": frappe._("The JKM Finance pricing app is not installed on this site."),
            "rows": [],
        }
    if not frappe.has_permission("JKM Sales Pricing Request", "read"):
        return {
            "status": "unavailable",
            "message": frappe._("You do not have permission to view the pricing approval queue."),
            "rows": [],
        }
    if not frappe.db.has_column("JKM Sales Pricing Request", "workflow_state"):
        # The DocType is installed but `create_pricing_workflow()` (which owns
        # this Custom Field via `Workflow.save()`) never completed -- an
        # `after_install` that aborted partway through an older install, or
        # `after_migrate` not having run yet. `bench migrate` self-heals this
        # (`create_pricing_workflow` is idempotent), so point at that instead
        # of a raw "Unknown column" SQL error.
        return {
            "status": "unavailable",
            "message": frappe._(
                "The pricing approval workflow has not finished setting up on this site."
                " Run `bench migrate` to complete it."
            ),
            "rows": [],
        }
    # `frappe.qb`, not `get_all(fields=["count(name) as count"])`: v16's query
    # builder rejects SQL functions written as strings in `fields`.
    SPR = frappe.qb.DocType("JKM Sales Pricing Request")
    query = (
        frappe.qb.from_(SPR)
        .select(
            SPR.workflow_state.as_("state"),
            Count(SPR.name).as_("count"),
            Sum(SPR.total_offer).as_("value"),
        )
        .where(SPR.docstatus < 2)
        .groupby(SPR.workflow_state)
        .orderby("count", order=Order.desc)
    )
    # Never an unfiltered read: the requested company when the caller may see
    # it, else every company they may see.
    allowed = permitted_companies(None)
    query = query.where(SPR.company.isin([company] if company in allowed else allowed))
    rows = query.run(as_dict=True)
    # DECIMAL sums arrive as `decimal.Decimal`, which the JSON layer stringifies.
    for row in rows:
        row["count"] = int(row["count"] or 0)
        row["value"] = float(row["value"] or 0)
    return {"status": "available", "message": None, "rows": rows}


# Items drawn in the price-index chart: the biggest by invoiced value, as in the margin table.
_SERIES_ITEMS = 8


def _monthly_price_series(company: str | None, item_codes: list[str]) -> list[dict[str, Any]]:
    """Qty-weighted average realised unit price per item and month over the lookback window.

    One grouped query over the same invoice lines as ``_realised_margin``
    (submitted, non-return, ``stock_qty > 0``), so the series and the margin
    table describe the same sales. The current month is returned too: the page
    decides whether to drop a partial month.
    """
    if not item_codes:
        return []
    SII, parents = _sold_lines(company)
    cutoff = datetime.now().date() - timedelta(days=_LOOKBACK_DAYS)
    window = parents.filter(parents.posting_date >= cutoff).select(parents.name, parents.posting_date)
    lines = SII.filter((SII.stock_qty > 0) & SII.item_code.isin(item_codes)).select(
        SII.parent, SII.item_code, SII.stock_qty, SII.base_net_amount
    )
    rows = (
        lines.inner_join(window, lines.parent == window.name)
        .group_by([lines.item_code, window.posting_date.strftime("%Y-%m").name("month")])
        .aggregate(amount=lines.base_net_amount.sum(), qty=lines.stock_qty.sum())
        .order_by(["item_code", "month"])
        .execute()
        .pipe(_to_records)
    )
    return [
        {"item_code": r["item_code"], "month": r["month"], "avg_rate": round(r["amount"] / r["qty"], 2)}
        for r in rows
        if r.get("qty") and r.get("amount") is not None
    ]


def _weighted_margin_pct(rows: list[dict[str, Any]]) -> float | None:
    """Margin over the costed lines of the rows that have an invoiced cost.

    ``None`` when no row does: an unknown cost is an unknown margin, never 100%.
    """
    measured = [r for r in rows if r.get("unit_cost") is not None]
    revenue = sum(float(r.get("costed_revenue") or 0) for r in measured)
    if not revenue:
        return None
    cost = sum(float(r.get("cost") or 0) for r in measured)
    return round((revenue - cost) / revenue * 100, 1)


def _window_revenue(company: str | None, prior: bool = False) -> float:
    """Net invoiced revenue over the lookback window, or the equal window before it."""
    SII, parents = _sold_lines(company)
    recent = _recent_parents(parents, prior)
    lines = (
        SII.filter(SII.stock_qty > 0)
        .join(recent, SII.parent == recent.name, how="semi")
        .select(SII.base_net_amount)
    )
    total = lines.aggregate(total=lines.base_net_amount.sum()).execute()["total"].iloc[0]
    return float(total) if total is not None and isfinite(float(total)) else 0.0


def get_selling_price_intelligence() -> dict[str, Any]:
    """The whole Price Intelligence dashboard payload."""
    company = default_company()
    discounts = _discount_pressure(company, limit=None)
    # Headline margin covers every item sold; the table and chart show the biggest 25 by revenue.
    all_margin_rows = _realised_margin(company, limit=None)
    margin_rows = all_margin_rows[:25]
    # The same items one window earlier, so the margin change is not an item-mix change.
    costed = [r["item_code"] for r in all_margin_rows if r["unit_cost"] is not None]
    prior_margin_rows = _realised_margin(company, limit=None, prior=True, item_codes=costed) if costed else []
    return {
        "status": "success",
        "company": company,
        "currency": frappe.get_cached_value("Company", company, "default_currency")
        if company
        else None,
        "lookback_days": _LOOKBACK_DAYS,
        # The window as ISO dates, so the page can state its period (`_recent_parents` uses the same bounds).
        "period": {
            "start": (datetime.now().date() - timedelta(days=_LOOKBACK_DAYS)).isoformat(),
            "end": datetime.now().date().isoformat(),
        },
        "margin_by_item": margin_rows,
        # Items sold in the window: the table and chart show the biggest 25 of these.
        "margin_by_item_total": len(all_margin_rows),
        # Monthly average selling rate of the largest items by invoiced value (additive key).
        "price_series": _monthly_price_series(company, [r["item_code"] for r in margin_rows[:_SERIES_ITEMS]]),
        "discount_pressure": discounts[:15],
        "discount_pressure_total": len(discounts),
        # Every discounted item, not just the 15 listed: the card must not
        # understate the discount given by dropping the long tail.
        "discount_total": sum(r["discount_value"] for r in discounts),
        # Headline figures and the same figures one window earlier (None when
        # there is nothing to compare against).
        "summary": {
            "revenue": _window_revenue(company),
            "margin_pct": _weighted_margin_pct(all_margin_rows),
            "items_costed": len(costed),
            "prior": {
                "revenue": _window_revenue(company, prior=True),
                "margin_pct": _weighted_margin_pct(prior_margin_rows),
                "discount_total": sum(r["discount_value"] for r in _discount_pressure(company, limit=None, prior=True)),
            },
        },
        "floor_breaches": _floor_breaches(),
        "approval_queue": _approval_queue(company),
    }
