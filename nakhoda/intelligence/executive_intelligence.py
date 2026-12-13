"""
Executive Intelligence — pure-Ibis rewrite.

Aggregates the C-suite rollup from the already-rewritten domain modules
(sales / customer / inventory / procurement / financial / hr / risk /
manufacturing / marketing) instead of re-implementating each KPI in
pandas. Every *individual* domain call returns synchronously in well
under a second because the underlying aggregates compile to one SQL
statement each (see ``nakhoda.intelligence.ibis_source``) -- but fanning out
to all nine of them in one rollup (see :func:`get_executive_summary`)
measured ~60-215s cold on the live jkm DB, well past most gateway/
reverse-proxy timeouts. Request-time callers MUST go through
:func:`get_cached_executive_summary`, which serves a cached payload and
recomputes it in a background job, the same pattern every other
``nakhoda.intelligence.*`` dashboard uses (see ``nakhoda.intelligence.utils.cached_run``).

The module exposes :func:`get_executive_summary` (the pure compute) and
:func:`get_cached_executive_summary` (its cached/backgrounded form), plus
a thin :class:`ExecutiveIntelligence` shim that ``executive_reports.py``
and ``executive_agent.py`` already call. The shim has no instance state
of its own -- every call delegates to the module-level functions.

Frontend contract (see ``ExecutiveDashboard.vue``):

    data.business_health_score.overall_score
    data.business_health_score.department_scores
    data.business_health_score.score_breakdown
    data.alerts                          # [{priority, department, message, rag_status}]
    data.kpis.<domain>.<kpi_name>         # {label, value, format, variance_pct, target, rag_status}
    data.trends.<metric>                 # list[float] for sparklines
    data.narrative                       # str
    data.period, data.generated_at, data.currency

Key names read from ``HRIntelligence`` (corrected contract):
``headcount_metrics.net_growth`` and ``attrition_metrics.attrition_rate_pct``.
The pre-rewrite rollup read ``net_change`` / ``attrition_rate`` which never
existed in the HR payload and therefore always reported zero.
"""

from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Any, Dict, List, Optional

import frappe
from frappe import _
from frappe.utils import add_months

from nakhoda.intelligence.ibis_source import base_currency, plain_money as _plain_money
from nakhoda.intelligence.shared_metrics import cash_runway_severity, revenue_growth, risk_severity


def _now_iso() -> str:
    return datetime.now().isoformat()


def _f(value, default=0.0):
    """Coerce a measured number; preserve missing values when default is None."""
    if value is None:
        return default
    try:
        number = float(value)
        return number if isfinite(number) else default
    except (TypeError, ValueError):
        return default


def _base_currency() -> str:
    return base_currency(_company())


def _company() -> Optional[str]:
    """The company the rollup's own queries are scoped to: the user's default
    when they may see it, the only company they may see, else None (every
    company they may see -- ``company_filter`` treats None as a no-op and the
    ibis tables already carry the caller's row permissions). The site-wide
    Global Defaults company says nothing about who is asking, so it is not used."""
    from nakhoda.intelligence.permissions import permitted_company

    return permitted_company(None)


def _rag(value: float, *, green: float, amber: float, reverse: bool = False) -> str:
    """RAG bucketing. ``reverse=True`` flips the direction (lower = better)."""
    if value is None:
        return "amber"
    if reverse:
        if value <= green:
            return "green"
        if value <= amber:
            return "amber"
        return "red"
    if value >= green:
        return "green"
    if value >= amber:
        return "amber"
    return "red"


def _kpi(value, *, label: str, format: str, target: float = 0.0,
         variance_pct: Optional[float] = None,
         extra: Optional[Dict[str, Any]] = None,
         rag: str = "amber") -> Dict[str, Any]:
    """Build a KPI dict in the shape the dashboard expects.

    ``value`` is passed through as-is, including ``None`` -- the
    dashboard's ``KpiCard``/``formatKpiValue`` already render ``null``
    as "N/A" (a dash), which is the whole point of the three call
    sites (``cash_runway`` sentinel, ``stockout_rate``/
    ``supplier_performance`` no-data) that pass ``None`` on purpose to
    mean "not applicable" rather than a fabricated 0. Coercing to 0
    here would silently render those as a confident "$0"/"0%" instead.
    """
    out: Dict[str, Any] = {
        "label": label,
        "value": value,
        "format": format,
        "target": target,
        "rag_status": rag,
    }
    if variance_pct is not None:
        out["variance_pct"] = round(variance_pct, 2)
    if extra:
        out.update(extra)
    return out


def _unavailable(domain: str) -> Dict[str, Any]:
    """KPI payload for a domain whose data could not be loaded."""
    return {
        "error": _("Unable to load {0} KPIs").format(domain),
        "status": "unavailable",
    }

# ────────────────────────────────────────────────────────────────────────────
# Domain data loaders (each returns the raw domain payload or {status:error})
# ────────────────────────────────────────────────────────────────────────────


def _resolve_date_filter(period: str) -> str:
    """Translate the executive period vocabulary (`MTD`/`QTD`/`YTD`/`TTM`, or
    an already-encoded `custom:<start>:<end>` range) into the `date_filter`
    encoding Financial/Inventory/Sales/Customer intelligence expect
    (`nakhoda.intelligence.utils.parse_date_filter`'s vocabulary), by reusing the
    fiscal-period resolver HR already ships (`nakhoda.intelligence.hr_intelligence.
    _period_start_date`/`_period_end_date`, which itself checks
    `parse_custom_range` first).

    Without this, the four domains below silently stayed on a hardcoded
    `"12m"` window no matter what the dashboard's period selector was set
    to -- the composite health score and HR/Manufacturing KPIs moved with
    the picker, everything else did not.
    """
    from nakhoda.intelligence.hr_intelligence import _period_end_date, _period_start_date

    return f"custom:{_period_start_date(period)}:{_period_end_date(period)}"


def _load_sales(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.sales_intelligence import run_sales_intelligence

        return run_sales_intelligence(date_filter=_resolve_date_filter(period)) or {}
    except Exception as e:
        frappe.log_error(f"Executive: sales load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_customer(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.customer import compute_customer_intelligence

        return compute_customer_intelligence(date_filter=_resolve_date_filter(period)) or {}
    except Exception as e:
        frappe.log_error(f"Executive: customer load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_open_pipeline() -> Optional[float]:
    """Open pipeline value: `base_grand_total` of live Draft quotations, all-time (a Draft quote is
    live money whatever its age). The same definition as the Marketing overview's `open_quote_value`;
    `Opportunity.opportunity_amount` is unpopulated, so quotations are the CRM's money.
    None when the caller cannot read Quotation or there is no quotation to measure."""
    try:
        if not frappe.has_permission("Quotation", "read"):
            return None
        from nakhoda.intelligence.ibis_source import t

        q = t("Quotation")
        q = q.filter(q["docstatus"] < 2)
        row = q.aggregate(
            n=q.count(), draft_value=q["base_grand_total"].sum(where=q["status"] == "Draft")
        ).execute().iloc[0]
        return float(row["draft_value"] or 0.0) if int(row["n"]) else None
    except Exception as e:
        frappe.log_error(f"Executive: pipeline load failed: {e}", "Executive Intelligence")
        return None


def _load_inventory(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.inventory_intelligence import InventoryIntelligence

        return InventoryIntelligence(date_filter=_resolve_date_filter(period)).train() or {}
    except Exception as e:
        frappe.log_error(f"Executive: inventory load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_procurement(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.procurement_intelligence import ProcurementIntelligence

        return ProcurementIntelligence(date_filter=_resolve_date_filter(period)).train() or {}
    except Exception as e:
        frappe.log_error(f"Executive: procurement load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_financial(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.financial_intelligence import FinancialIntelligence

        return FinancialIntelligence(date_filter=_resolve_date_filter(period)).executive_view() or {}
    except Exception as e:
        frappe.log_error(f"Executive: financial load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_risk(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.risk_intelligence import run_risk_headline

        return run_risk_headline() or {}
    except Exception as e:
        frappe.log_error(f"Executive: risk load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_hr(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.hr_intelligence import HRIntelligence

        return HRIntelligence(period=period).train() or {}
    except Exception as e:
        frappe.log_error(f"Executive: hr load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _load_manufacturing(period: str) -> Dict[str, Any]:
    try:
        from nakhoda.intelligence.manufacturing_intelligence import ManufacturingIntelligence

        return ManufacturingIntelligence().get_manufacturing_overview(period) or {}
    except Exception as e:
        frappe.log_error(f"Executive: manufacturing load failed: {e}", "Executive Intelligence")
        return {"error": str(e)}


def _gl_period_pnl(period: str) -> tuple[float, float]:
    """(revenue, profit) summed from the ledger over `period`'s window:
    Income minus Expense, cancelled entries and period-closing vouchers
    excluded -- the same basis as FinancialIntelligence's ytd_* scalars."""
    import ibis

    from nakhoda.intelligence.ibis_source import gl_ledger
    from nakhoda.intelligence.hr_intelligence import _period_end_date, _period_start_date

    gl = gl_ledger(_company())
    j = gl.filter(
        (gl["posting_date"] >= _period_start_date(period))
        & (gl["posting_date"] <= _period_end_date(period))
    )
    row = j.aggregate(
        income=ibis.ifelse(j["root_type"] == "Income", j["credit"] - j["debit"], 0).sum(),
        expense=ibis.ifelse(j["root_type"] == "Expense", j["debit"] - j["credit"], 0).sum(),
    ).execute().iloc[0]
    income, expense = float(row["income"] or 0), float(row["expense"] or 0)
    return income, income - expense


def _financial_kpis(data: Dict[str, Any], period: str = "YTD") -> Dict[str, Any]:
    if not data or data.get("error") or data.get("status") in ("error", "unavailable"):
        return _unavailable("Financial")
    try:
        overview = data.get("overview", {}) or {}
        # The source already computes the selected period, including custom ranges.
        selected = overview.get("period")
        if isinstance(selected, dict):
            rev = _f(selected.get("revenue"), None)
            profit = _f(selected.get("profit"), None)
        elif period in ("MTD", "YTD"):
            prefix = period.lower()
            rev = _f(overview.get(f"{prefix}_revenue"), None)
            profit = _f(overview.get(f"{prefix}_profit"), None)
        else:
            rev, profit = _gl_period_pnl(period)
        suffix = period if period in ("MTD", "QTD", "YTD", "TTM") else _("Range")
        rev_label = _("Revenue ({0})").format(suffix)
        margin_label = _("Net margin ({0})").format(suffix)
        net_margin = (profit / rev * 100) if rev and profit is not None else None

        cash_flow = data.get("cash_flow", {}) or {}
        raw_runway = cash_flow.get("runway_months")
        burn_positive = raw_runway is not None  # None = no net burn; 0 = overdrawn (ranks red)
        # Same severity as the Finance and Risk pages: judged on liquid cash.
        runway_severity = cash_runway_severity(cash_flow.get("liquid_cash"), raw_runway)
        raw_runway = _f(raw_runway)
        if burn_positive:
            runway_weeks = round(raw_runway * 4.33, 1)
            runway_kpi = _kpi(
                runway_weeks, label=_("Cash runway (weeks)"), format="decimal",
                target=13, variance_pct=runway_weeks - 13,
                rag=_rag(runway_weeks, green=13, amber=8),
                extra={
                    "variance_weeks": round(runway_weeks - 13, 1),
                    "severity": runway_severity,
                    "basis": cash_flow.get("runway_basis"),
                },
            )
        else:
            runway_kpi = _kpi(
                None, label=_("Cash runway (weeks)"), format="decimal",
                target=13, variance_pct=None,
                extra={
                    "rag_status": "amber",
                    "note": _("Cash flow is positive; runway not applicable") if cash_flow.get("liquid_cash") is not None else _("No cash flow data"),
                    "severity": runway_severity,
                    "basis": cash_flow.get("runway_basis"),
                },
            )
        return {
            "revenue": _kpi(
                rev, label=rev_label, format="currency",
                target=0, variance_pct=None,
                extra={"rag_status": _rag(rev, green=1, amber=0)},
            ),
            "net_margin": _kpi(
                None if net_margin is None else round(net_margin, 2),
                label=margin_label, format="percentage",
                target=10.0,
                variance_pct=None if net_margin is None else net_margin - 10.0,
                rag=_rag(net_margin, green=10, amber=5),
            ),
            "cash_runway": runway_kpi,
        }
    except Exception as e:
        frappe.log_error(f"Executive: financial KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("Financial")


def _sales_kpis(data: Dict[str, Any], pipeline_value: Optional[float] = None) -> Dict[str, Any]:
    if data.get("error"):
        return _unavailable("Sales")
    try:
        summary = data.get("summary", {}) or {}
        comparisons = data.get("comparisons", {}) or {}
        margins = data.get("margins", {}) or {}
        fulfillment = data.get("fulfillment", {}) or {}

        # The one revenue growth figure every page shows: trailing 12 months vs the 12
        # before (`shared_metrics.revenue_growth`). The partial-month MoM stays on the
        # Revenue page with its own basis; it said +7.9% beside a falling revenue chart.
        growth = revenue_growth(data)
        overall_margin = _f(margins.get("overall_margin"), None)
        if _f(margins.get("total_revenue", summary.get("total_revenue"))) <= 0:
            overall_margin = None
        growth_rate = _f(growth["value"])
        fulfillment_rate = _f(fulfillment.get("fulfillment_rate"))

        return {
            "growth_rate": _kpi(
                None if growth["value"] is None else round(growth_rate, 2),
                label=_("Revenue growth (12 months)"), format="percentage",
                target=15.0, variance_pct=None if growth["value"] is None else growth_rate - 15.0,
                rag=_rag(None if growth["value"] is None else growth_rate, green=15, amber=5),
                extra={"basis": growth["basis"]},
            ),
            "profit_margin": _kpi(
                None if overall_margin is None else round(overall_margin, 2),
                label=_("Gross margin %"), format="percentage",
                target=25.0, variance_pct=None if overall_margin is None else overall_margin - 25.0,
                rag=_rag(overall_margin, green=25, amber=15),
            ),
            "pipeline_value": _kpi(
                pipeline_value, label=_("Open pipeline"), format="currency",
                target=0, variance_pct=None,
                extra={"rag_status": _rag(pipeline_value, green=1, amber=0)},
            ),
            "fulfillment_rate": _kpi(
                round(fulfillment_rate, 1), label=_("Order fulfillment %"),
                format="percentage", target=95.0, variance_pct=fulfillment_rate - 95.0,
                rag=_rag(fulfillment_rate, green=95, amber=85),
            ),
        }
    except Exception as e:
        frappe.log_error(f"Executive: sales KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("Sales")


def _customer_kpis(data: Dict[str, Any]) -> Dict[str, Any]:
    if not data or data.get("error") or data.get("status") in ("error", "unavailable"):
        return _unavailable("Customer")
    try:
        summary = data.get("summary", {}) or {}
        if not summary:
            return _unavailable("Customer")
        avg_churn_risk = _f(summary.get("avg_churn_risk"), None)
        avg_health = _f(summary.get("avg_health_score"), None)
        total_clv = _f(summary.get("total_clv"), None)
        total_customers = _f(summary.get("total_customers"))
        avg_clv = _f(summary.get("avg_clv"), None)
        if avg_clv is None and total_clv is not None and total_customers:
            avg_clv = total_clv / total_customers
        quote_conversion = _f(summary.get("quote_conversion_rate"), None)
        if summary.get("total_quotes") == 0:
            quote_conversion = None

        return {
            "churn_risk": _kpi(
                None if avg_churn_risk is None else round(avg_churn_risk, 1),
                label=_("Avg churn risk"), format="percentage",
                target=5.0, variance_pct=None if avg_churn_risk is None else avg_churn_risk - 5.0,
                rag=_rag(avg_churn_risk, green=5, amber=15, reverse=True),
            ),
            "health_score": _kpi(
                None if avg_health is None else round(avg_health, 1),
                label=_("Avg customer health"), format="decimal",
                target=75, variance_pct=None if avg_health is None else avg_health - 75,
                rag=_rag(avg_health, green=75, amber=50),
            ),
            "avg_clv": _kpi(
                None if avg_clv is None else round(avg_clv, 2),
                label=_("Avg customer lifetime value"), format="currency",
                target=None,
            ),
            "quote_conversion": _kpi(
                None if quote_conversion is None else round(quote_conversion, 1),
                label=_("Quote conversion %"), format="percentage",
                target=30.0, variance_pct=None if quote_conversion is None else quote_conversion - 30.0,
                rag=_rag(quote_conversion, green=30, amber=20),
            ),
        }
    except Exception as e:
        frappe.log_error(f"Executive: customer KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("Customer")


def _trailing_12m_turns(turnover: Dict[str, Any]) -> Optional[float]:
    """The inventory payload's turns when it already covers 12 months, else the shared 12-month figure."""
    from nakhoda.intelligence.inventory_intelligence import resolve_window
    from nakhoda.intelligence.shared_metrics import inventory_turnover

    win = turnover.get("window") or {}
    if win.get("days") in (365, 366):
        return _f(turnover.get("overall_turnover_ratio"), None)
    start, end, days = resolve_window("12m")
    ratio = inventory_turnover(start, end, days)["turnover_ratio"]
    return round(ratio, 2) if ratio is not None else None


def _operations_kpis(inv: Dict[str, Any], proc: Dict[str, Any]) -> Dict[str, Any]:
    """Operations = inventory + procurement, no per-domain load failure."""
    out: Dict[str, Any] = {}
    try:
        stock = inv.get("stock_overview", {}) or {}
        turnover = inv.get("turnover_analysis", {}) or {}
        # Turns are always the trailing 12 months, whatever the period picker says: a short
        # window annualises to a different number than the Inventory page's default.
        turnover_ratio = _trailing_12m_turns(turnover)
        total_items = _f(stock.get("total_skus"))
        total_value = _f(stock.get("total_value"))
        # Stockout rate: InventoryIntelligence exposes
        # `stock_overview.out_of_stock_count` (and `total_skus`) -- use them
        # rather than the previous hardcoded 0.0. The prior placeholder
        # silently reported "0% stockout, green RAG" on sites with 36 of 62
        # SKUs out of stock, which is the opposite of what the data says.
        out_of_stock = _f(stock.get("out_of_stock_count"))
        if total_items > 0 and out_of_stock > 0:
            stockout_pct = round((out_of_stock / total_items) * 100 + 1e-9, 1)  # half up: 36/64 = 56.3, as the other pages show
            out["stockout_rate"] = _kpi(
                stockout_pct, label=_("Stockout rate %"), format="percentage",
                target=2.0, variance_pct=stockout_pct - 2.0,
                rag=_rag(stockout_pct, green=2, amber=10, reverse=True),
                extra={"skus_out": int(out_of_stock), "skus_total": int(total_items)},
            )
        elif total_items > 0:
            out["stockout_rate"] = _kpi(
                0.0, label=_("Stockout rate %"), format="percentage",
                target=2.0, variance_pct=-2.0, rag="green",
                extra={"skus_out": 0, "skus_total": int(total_items)},
            )
        else:
            out["stockout_rate"] = _kpi(
                None, label=_("Stockout rate %"), format="percentage",
                target=2.0, variance_pct=None,
                extra={"rag_status": "amber", "note": _("No inventory data")},
            )
        # Above 24 turns a year (stock sold and replaced every 15 days) is rarely real:
        # it usually means the stock on hand is understated, as beside a 56% stockout rate.
        # Such a figure is shown but rated "none", so it is neither a strength nor an alert.
        implausible = turnover_ratio is not None and turnover_ratio > _MAX_PLAUSIBLE_TURNS
        out["inventory_turns"] = _kpi(
            None if turnover_ratio is None else round(turnover_ratio, 2), label=_("Inventory turns (annual)"),
            format="decimal", target=6.0, variance_pct=None if turnover_ratio is None else turnover_ratio - 6.0,
            rag="none" if implausible else _rag(turnover_ratio, green=6, amber=4),
            extra={
                **({"note": _("Unusually high: check stock on hand and cost of goods sold")} if implausible else {}),
                "basis": _("Trailing 12 months of cost of goods sold / period-average inventory value"),
            },
        )
        out["inventory_value"] = _kpi(
            total_value, label=_("Inventory value"), format="currency",
            target=0, variance_pct=None,
            extra={"rag_status": "green" if total_value > 0 else "amber"},
        )


        # `supplier_performance: null` (not a dict) when it has no supplier
        # score data. Guard against the dict.get raising and against the
        # resulting `_f(None)` silently reporting "0% supplier performance,
        # red RAG" when the truth is "we don't track this yet".
        supplier_perf = proc.get("supplier_performance") or {}
        if supplier_perf.get("avg_score") is None or proc.get("status") in ("error", "unavailable"):
            out["supplier_performance"] = _kpi(
                None, label=_("Supplier performance %"), format="percentage",
                target=85.0, variance_pct=None,
                extra={"rag_status": "amber", "note": _("No supplier performance data")},
            )
        else:
            supplier_score = _f(supplier_perf.get("avg_score"))
            out["supplier_performance"] = _kpi(
                round(supplier_score, 1), label=_("Supplier performance %"),
                format="percentage", target=85.0, variance_pct=supplier_score - 85.0,
                rag=_rag(supplier_score, green=85, amber=70),
            )
    except Exception as e:
        frappe.log_error(f"Executive: operations KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("Operations")
    return out


def _risk_kpis(data: Dict[str, Any]) -> Dict[str, Any]:
    if data.get("error"):
        return _unavailable("Risk")
    try:
        overview = data.get("overview", {}) or {}
        components = overview.get("risk_components", {}) or {}
        aggregate = _f(overview.get("aggregate_risk_score"))

        def _score(key: str) -> float:
            comp = components.get(key, {}) or {}
            return _f(comp.get("score"))

        credit = _score("credit_risk")
        operational = _f((components.get("operational_risk") or {}).get("score"), None)
        compliance = _score("compliance_risk")

        return {
            "aggregate_risk": _kpi(
                round(aggregate, 1), label=_("Aggregate risk score"), format="risk_score",
                target=25.0, variance_pct=aggregate - 25.0,
                rag=_rag(aggregate, green=25, amber=50, reverse=True),
            ),
            "credit_risk": _kpi(
                round(credit, 1), label=_("Credit risk"), format="risk_score",
                target=25.0, variance_pct=credit - 25.0,
                rag=_rag(credit, green=25, amber=50, reverse=True),
            ),
            # No active stock items to rate: not measured, not a green 0.
            "operational_risk": _kpi(
                None, label=_("Operational risk"), format="risk_score", target=25.0,
                extra={"note": _("No inventory data")},
            ) if operational is None else _kpi(
                round(operational, 1), label=_("Operational risk"), format="risk_score",
                target=25.0, variance_pct=operational - 25.0,
                rag=_rag(operational, green=25, amber=50, reverse=True),
            ),
            "compliance_risk": _kpi(
                round(compliance, 1), label=_("Compliance risk"), format="risk_score",
                target=15.0, variance_pct=compliance - 15.0,
                rag=_rag(compliance, green=15, amber=30, reverse=True),
            ),
        }
    except Exception as e:
        frappe.log_error(f"Executive: risk KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("Risk")


def _hr_kpis(data: Dict[str, Any]) -> Dict[str, Any]:
    if not data or data.get("error") or data.get("status") in ("error", "unavailable"):
        return _unavailable("HR")
    try:
        headcount = data.get("headcount_metrics", {}) or {}
        attrition = data.get("attrition_metrics", {}) or {}
        engagement = data.get("engagement_indicators", {}) or {}

        total_employees = _f(headcount.get("total_employees"), None)
        net_growth = _f(headcount.get("net_growth"), None)
        attrition_rate_pct = _f(attrition.get("attrition_rate_pct"), None)
        engagement_score = _f(engagement.get("engagement_score"), None)

        return {
            "headcount": _kpi(
                None if total_employees is None else int(total_employees), label=_("Headcount"), format="decimal",
                target=1, variance_pct=None,
                extra={
                    "net_change": None if net_growth is None else int(net_growth),
                    "rag_status": "green" if total_employees and total_employees > 0 else "amber",
                },
            ),
            "attrition_rate": _kpi(
                None if attrition_rate_pct is None else round(attrition_rate_pct, 2), label=_("Attrition rate %"),
                format="percentage", target=10.0, variance_pct=None if attrition_rate_pct is None else attrition_rate_pct - 10.0,
                rag=_rag(attrition_rate_pct, green=10, amber=15, reverse=True),
            ),
            "engagement_score": _kpi(
                None if engagement_score is None else round(engagement_score, 1), label=_("Engagement score"),
                format="decimal", target=75, variance_pct=None if engagement_score is None else engagement_score - 75,
                rag=_rag(engagement_score, green=75, amber=50),
            ),
        }
    except Exception as e:
        frappe.log_error(f"Executive: hr KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("HR")

def _manufacturing_kpis(data: Dict[str, Any]) -> Dict[str, Any]:

    if not data or data.get("error") or data.get("status") in ("error", "unavailable"):
        return _unavailable("Manufacturing")
    try:
        oee = data.get("oee_analysis", {}) or {}
        production = data.get("production_metrics", {}) or {}
        capacity = data.get("capacity_utilization", {}) or {}

        # Missing equipment denominators do not invalidate measured work-order completion.
        if _f(production.get("total_work_orders")) <= 0:
            return _unavailable("Manufacturing")

        oee_score = _f(oee.get("oee_score_pct"), None)
        completion_rate = _f(production.get("completion_rate_pct"), None)
        capacity_util = _f(capacity.get("overall_utilization_pct"), None)

        return {
            "oee": _kpi(
                None if oee_score is None else round(oee_score, 1), label=_("OEE %"), format="percentage",
                target=85.0, variance_pct=None if oee_score is None else oee_score - 85.0,
                rag=_rag(oee_score, green=85, amber=60),
            ),
            "on_time_completion": _kpi(
                None if completion_rate is None else round(completion_rate, 1), label=_("Work Order completion %"),
                format="percentage", target=90.0, variance_pct=None if completion_rate is None else completion_rate - 90.0,
                rag=_rag(completion_rate, green=90, amber=80),
            ),
            "capacity_utilization": _kpi(
                None if capacity_util is None else round(capacity_util, 1), label=_("Capacity utilization %"),
                format="percentage", target=80.0, variance_pct=None if capacity_util is None else capacity_util - 80.0,
                rag=_rag(capacity_util, green=80, amber=60),
            ),
        }
    except Exception as e:
        frappe.log_error(f"Executive: manufacturing KPI build failed: {e}", "Executive Intelligence")
        return _unavailable("Manufacturing")


# Overall score at or above this is green; the dashboard marks it on the department bars.
HEALTH_SCORE_TARGET = 80

_HEALTH_WEIGHTS = {
    "financial": 0.25,
    "sales": 0.20,
    "customer": 0.15,
    "operations": 0.12,
    "risk": 0.08,
    "hr": 0.10,
    "manufacturing": 0.10,
}


def _business_health_score(kpis: Dict[str, Any]) -> Dict[str, Any]:
    """Weighted RAG-mean across the seven domain KPI blocks."""
    total_score = 0.0
    total_weight = 0.0
    department_scores: Dict[str, float] = {}

    for domain, weight in _HEALTH_WEIGHTS.items():
        block = kpis.get(domain, {}) or {}
        if block.get("error") or block.get("status") == "unavailable":
            continue
        rag_values: List[float] = []
        for kpi_data in block.values():
            if isinstance(kpi_data, dict) and _f(kpi_data.get("value"), None) is not None:
                rag = kpi_data.get("rag_status")
                if rag == "green":
                    rag_values.append(100.0)
                elif rag == "amber":
                    rag_values.append(70.0)
                elif rag == "red":
                    rag_values.append(30.0)
        if not rag_values:
            continue
        avg = sum(rag_values) / len(rag_values)
        department_scores[domain] = round(avg, 1)
        total_score += avg * weight
        total_weight += weight

    overall = (total_score / total_weight) if total_weight else None
    if overall is None:
        overall_rag = "none"
    elif overall >= HEALTH_SCORE_TARGET:
        overall_rag = "green"
    elif overall >= 60:
        overall_rag = "amber"
    else:
        overall_rag = "red"

    return {
        "overall_score": round(overall, 1) if overall is not None else None,
        "overall_rag": overall_rag,
        "department_scores": department_scores,
        "coverage": {
            "scored_departments": list(department_scores),
            "unavailable_departments": [domain for domain in _HEALTH_WEIGHTS if domain not in department_scores],
            "scored_count": len(department_scores),
            "total_count": len(_HEALTH_WEIGHTS),
            "weight_pct": round(total_weight * 100, 1),
            "summary": _("Health coverage: {0} of {1} departments").format(
                len(department_scores), len(_HEALTH_WEIGHTS),
            ),
        },
        "score_breakdown": {
            "excellent": sum(1 for s in department_scores.values() if s >= 80),
            "good": sum(1 for s in department_scores.values() if 60 <= s < 80),
            "needs_attention": sum(1 for s in department_scores.values() if s < 60),
        },
    }


_MAX_PLAUSIBLE_TURNS = 24

# KPIs where a lower value is better (everything else: higher is better).
_LOWER_IS_BETTER = {
    "churn_risk", "stockout_rate", "attrition_rate",
    "aggregate_risk", "credit_risk", "operational_risk", "compliance_risk",
}
# KPIs whose RAG only says "there is a value" (an amount or a count, no target to
# beat). They are shown, but they are neither a strength nor a concern.
_NEUTRAL = {"revenue", "pipeline_value", "inventory_value", "headcount"}


def _tag_direction(kpis: Dict[str, Any]) -> None:
    """Stamp each KPI with `direction`: higher_is_better | lower_is_better | neutral."""
    for block in kpis.values():
        if not isinstance(block, dict) or block.get("error") or block.get("status") == "unavailable":
            continue
        for key, kpi in block.items():
            if isinstance(kpi, dict) and "rag_status" in kpi:
                kpi["direction"] = (
                    "neutral" if key in _NEUTRAL
                    else "lower_is_better" if key in _LOWER_IS_BETTER
                    else "higher_is_better"
                )


def _vs_target_pct(kpi: Dict[str, Any]) -> float | None:
    """How far a KPI sits past its target as a % of the target: positive is better, negative worse, direction-aware.

    None without a value or a target: there is nothing to rank by.
    """
    value, target = kpi.get("value"), kpi.get("target")
    if value is None or not target:
        return None
    gap = (value - target) / abs(target) * 100
    return round(-gap if kpi.get("direction") == "lower_is_better" else gap, 1)


def _strengths(kpis: Dict[str, Any]) -> List[Dict[str, Any]]:
    """KPIs that are on target (green) and have a target to beat: never a neutral amount, never a missing value."""
    out: List[Dict[str, Any]] = []
    for domain, block in kpis.items():
        if not isinstance(block, dict) or block.get("error") or block.get("status") == "unavailable":
            continue
        for key, kpi in block.items():
            if (
                isinstance(kpi, dict)
                and kpi.get("rag_status") == "green"
                and kpi.get("value") is not None
                and kpi.get("direction") != "neutral"
                and kpi.get("target")
            ):
                label = kpi.get("label", key)
                if kpi.get("direction") == "lower_is_better":
                    label = _("{0} (lower is better)").format(label)
                out.append({"key": f"{domain}-{key}", "domain": domain, "label": label,
                            "value": kpi["value"], "format": kpi.get("format"), "vs_target_pct": _vs_target_pct(kpi)})
    # Best first: the widest lead over target.
    out.sort(key=lambda s: -(s["vs_target_pct"] or 0))
    return out


def _alert_severity(domain: str, kpi: Dict[str, Any]) -> str:
    """Severity of a red / amber KPI, in the vocabulary the owning page uses."""
    if kpi.get("severity"):
        return kpi["severity"]
    if kpi.get("format") == "risk_score":
        return risk_severity(kpi.get("value"))
    if kpi["rag_status"] == "red":
        return "critical" if domain in ("financial", "risk") else "high"
    return "medium"


# Alerts shown per RAG colour. Capped per colour, not overall: a shared cap of
# five lets five red items push every amber one out, so the Watch list was empty.
_ALERTS_PER_RAG = 5


def _executive_alerts(kpis: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Red and amber KPIs as alerts, worst first: up to five of each colour."""
    alerts: List[Dict[str, Any]] = []

    for domain in ("financial", "sales", "customer", "operations", "risk", "hr", "manufacturing"):
        block = kpis.get(domain, {}) or {}
        if block.get("error") or block.get("status") == "unavailable":
            continue
        for kpi_name, kpi in block.items():
            if not isinstance(kpi, dict):
                continue
            rag = kpi.get("rag_status")
            if rag not in ("red", "amber"):
                continue
            # No figure, or an amount with no target to miss, is not a concern.
            if kpi.get("value") is None or kpi.get("direction") == "neutral":
                continue
            severity = _alert_severity(domain, kpi)
            alerts.append(
                {
                    "priority": severity,
                    "severity": severity,
                    "domain": domain,
                    "department": _(_DOMAIN_LABELS.get(domain, domain.capitalize())),
                    "message": _("{0} at {1}").format(kpi.get("label", kpi_name), _spoken_value(kpi)),
                    "rag_status": rag,
                    "vs_target_pct": _vs_target_pct(kpi),
                }
            )

    priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    # Worst first: severity, then the widest miss against target (no target sorts last within its severity).
    alerts.sort(key=lambda a: (priority_order.get(a["priority"], 4), a["vs_target_pct"] is None, a["vs_target_pct"] or 0))
    return [a for rag in ("red", "amber") for a in [x for x in alerts if x["rag_status"] == rag][:_ALERTS_PER_RAG]]


def _monthly_revenue(start, end=None) -> List[tuple]:
    """`[(YYYY-MM, revenue)]` oldest first: submitted Sales Invoices, base net total, `start`..`end` inclusive."""
    from nakhoda.intelligence.ibis_source import company_filter, t

    si = company_filter(t("Sales Invoice"), _company())
    si = si.filter(si.docstatus == 1)
    if start:
        si = si.filter(si.posting_date >= start)
    if end:
        si = si.filter(si.posting_date <= end)
    rev = (
        si.mutate(month=si.posting_date.truncate("month"))
        .group_by("month")
        .aggregate(total=si.base_net_total.sum())
        .order_by("month")
        .execute()
    )
    # strftime on date/Timestamp/str: whatever ibis materialises for a truncated date.
    return [
        (m.strftime("%Y-%m") if hasattr(m, "strftime") else str(m)[:7], float(v or 0))
        for m, v in zip(rev["month"].tolist(), rev["total"].tolist())
    ]


def _revenue_plan(months: List[str], lo, hi) -> List[Optional[float]]:
    """Monthly revenue plan for `months` (`YYYY-MM`), clipped to the days `lo`..`hi` the actuals cover.

    The plan is what the app already holds: submitted Budgets on Income accounts (the same
    rows `BudgetVarianceIntelligence` treats as the revenue budget), spread by each Budget's
    own distribution rows, else evenly by day. null = no Income Budget covers that month."""
    from calendar import monthrange
    from datetime import date

    from nakhoda.intelligence.budget_variance_intelligence import BudgetVarianceIntelligence
    from nakhoda.intelligence.permissions import permitted_companies

    spans = []
    for m in months:
        y, mo = int(m[:4]), int(m[5:7])
        spans.append((max(date(y, mo, 1), lo), min(date(y, mo, monthrange(y, mo)[1]), hi)))
    if not spans:
        return []

    company = _company()
    Budget, Account, Dist = (frappe.qb.DocType(n) for n in ("Budget", "Account", "Budget Distribution"))
    budgets = (
        frappe.qb.from_(Budget)
        .join(Account)
        .on(Account.name == Budget.account)
        .select(Budget.name, Budget.budget_amount, Budget.budget_start_date.as_("start"), Budget.budget_end_date.as_("end"))
        .where(Budget.company.isin(permitted_companies({"company": company} if company else None)))
        .where(Budget.docstatus == 1)
        .where(Budget.budget_against == "Cost Center")
        .where(Account.root_type == "Income")
        .where(Budget.budget_start_date <= spans[-1][1])
        .where(Budget.budget_end_date >= spans[0][0])
        .run(as_dict=True)
    )
    if not budgets:
        return [None] * len(spans)

    dist: Dict[str, list] = {}
    for d in (
        frappe.qb.from_(Dist)
        .select(Dist.parent, Dist.start_date, Dist.end_date, Dist.amount)
        .where(Dist.parent.isin([b.name for b in budgets]))
        .run(as_dict=True)
    ):
        dist.setdefault(d.parent, []).append(d)
    for b in budgets:
        b["distribution"] = dist.get(b.name, [])

    plan: List[Optional[float]] = []
    for s, e in spans:
        hit = [b for b in budgets if b["start"] <= e and b["end"] >= s]
        plan.append(round(sum(BudgetVarianceIntelligence._period_budget(b, s, e) for b in hit), 2) if hit and s <= e else None)
    return plan

def _months_between(lo, hi) -> List[str]:
    """`YYYY-MM` of every calendar month touched by `lo`..`hi`."""
    out, y, m = [], lo.year, lo.month
    while (y, m) <= (hi.year, hi.month):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def revenue_for_window(lo, hi) -> Optional[float]:
    """Revenue (the dashboard's basis) over `lo`..`hi`; None when no invoice falls in it, so a window before the books began is not read as zero."""
    rows = _monthly_revenue(lo, hi)
    return round(sum(v for _m, v in rows), 2) if rows else None


def revenue_plan_for_window(lo, hi) -> Optional[float]:
    """Revenue plan over `lo`..`hi` (submitted Income Budgets); None when no Budget covers any of it."""
    parts = [p for p in _revenue_plan(_months_between(lo, hi), lo, hi) if p is not None]
    return round(sum(parts), 2) if parts else None



def _trend_sparklines(period: str) -> Dict[str, List[float]]:
    """Twelve monthly series for the dashboard sparklines. One Ibis query
    per series; each query materialises a small list of floats, so a pandas
    DataFrame is not warranted. If a series has no rows (e.g. no Work Orders)
    we return an empty list so the dashboard renders the placeholder."""
    trends: Dict[str, List[float]] = {}

    # Revenue trend (12 months): tax-exclusive and net of credit notes -- the
    # same basis as the Sales dashboard headline the sparkline sits beside, so
    # `revenue_12m` equals that headline.
    start = now = None
    try:
        from nakhoda.intelligence.utils import parse_date_filter

        start, now = parse_date_filter("12m")
        rows = _monthly_revenue(start.date() if start else None)
        trends["revenue"] = [v for _m, v in rows]
        trends["revenue_12m"] = round(sum(trends["revenue"]), 2)
        trends["revenue_months"] = [m for m, _v in rows]
    except Exception as e:
        frappe.log_error(f"Executive: revenue trend failed: {e}", "Executive Intelligence")
        trends["revenue"] = []

    # Same days one year earlier, bucketed by the month they fall in one year later, so each
    # `revenue_py[i]` lines up with `revenue_months[i]`. null = no invoices that month a year ago.
    try:
        if trends.get("revenue") and start and now:
            py = dict(_monthly_revenue(add_months(start.date(), -12), add_months(now.date(), -12)))
            by_month = [py.get(f"{int(m[:4]) - 1}-{m[5:7]}") for m in trends["revenue_months"]]
            trends["revenue_py"] = by_month if any(v is not None for v in by_month) else []
    except Exception as e:
        frappe.log_error(f"Executive: prior-year revenue failed: {e}", "Executive Intelligence")

    # Plan: submitted Budgets on Income accounts, spread over the same days the actuals cover.
    try:
        if trends.get("revenue") and start and now:
            plan = _revenue_plan(trends["revenue_months"], start.date(), now.date())
            if any(v is not None for v in plan):
                trends["revenue_plan"] = plan
    except Exception as e:
        frappe.log_error(f"Executive: revenue plan failed: {e}", "Executive Intelligence")

    # Sales growth MoM (derived from revenue series above)
    try:
        rev_list = trends.get("revenue", [])
        growth: List[float] = []
        for i, v in enumerate(rev_list):
            if i == 0 or not rev_list[i - 1]:
                growth.append(0.0)
            else:
                growth.append(round(((v - rev_list[i - 1]) / rev_list[i - 1]) * 100, 2))
        trends["sales_growth"] = growth
    except Exception:
        trends["sales_growth"] = []

    # Headcount trend -- previous implementation labelled this trend key
    # `headcount` but actually computed `new_hires per month` (employees
    # grouped by date_of_joining) and then padded with zeros. The HR
    # department's "Headcount" KPI card and the sparkline were showing
    # two unrelated metrics under the same name: the card showed the
    # current `total_employees`, the sparkline showed a new-hires-per-
    # month series with zero-padded historical months. Rename to the
    # truthful `new_hires_per_month` and update the Vue
    # `departmentTrendKeys.hr` to match.
    try:
        from nakhoda.intelligence.ibis_source import t

        emp = t("Employee")
        months_df = (
            emp.mutate(month_end=emp.date_of_joining.truncate("month"))
            .group_by("month_end")
            .aggregate(headcount=emp.name.count())
            .order_by("month_end")
            .execute()
        )
        new_hires = [int(v or 0) for v in months_df["headcount"].tolist()] if len(months_df) else []
        while len(new_hires) < 12:
            new_hires.insert(0, 0)
        trends["new_hires_per_month"] = new_hires[-12:]
    except Exception as e:
        frappe.log_error(f"Executive: new_hires trend failed: {e}", "Executive Intelligence")
        trends["new_hires_per_month"] = [0] * 12
    # OEE trend: monthly Work Order completion ratio
    try:
        from nakhoda.intelligence.ibis_source import t

        wo = t("Work Order")
        oee = (
            wo.mutate(month=wo.planned_start_date.truncate("month"))
            .filter(wo.docstatus == 1)
            .group_by("month")
            .aggregate(
                total=wo.name.count(),
                done=(wo.status == "Completed").ifelse(1, 0).sum(),
            )
            .order_by("month")
            .execute()
        )
        ratios = []
        for _, row in oee.iterrows():
            total = float(row.get("total") or 0)
            done = float(row.get("done") or 0)
            ratios.append(round((done / total) * 100, 2) if total else 0.0)
        trends["oee"] = ratios
    except Exception as e:
        frappe.log_error(f"Executive: oee trend failed: {e}", "Executive Intelligence")
        trends["oee"] = []

    # Customer activity trend -- previous implementation labelled this
    # trend key `churn_rate` but computed `max(0, (1 - v/max) * 100)`:
    # a self-referential index that scales every site's value against
    # its own max-active month, which guarantees a ceiling of 100 in the
    # most-recent (always partial) month and a floor of 0 in the
    # highest-active month regardless of real customer retention. The
    # customer block's `churn_risk` KPI already reports a real model
    # score (avg_churn_risk from `customer.summary`), so the trend and
    # the KPI were using different formulas under the same name.
    # Replace with a real per-month change in distinct active customers:
    # the % drop in active customers from one month to the next. Positive
    # value = customer base shrank (real activity loss). Negative value
    # = customer base grew. Zero-pad the first month. Renamed to
    # `customer_activity_change` to match the Vue's `departmentTrendKeys
    # .customer` after the rename.
    try:
        from nakhoda.intelligence.ibis_source import company_filter, t

        si = company_filter(t("Sales Invoice"), _company())
        si = si.filter(si.docstatus == 1)
        cust_series = (
            si.mutate(month=si.posting_date.truncate("month"))
            .group_by("month")
            .aggregate(active_customers=si.customer.nunique())
            .order_by("month")
            .execute()
        )
        active = [int(v or 0) for v in cust_series["active_customers"].tolist()]
        change: List[float] = []
        for i, v in enumerate(active):
            if i == 0 or not active[i - 1]:
                change.append(0.0)
            else:
                change.append(round(((v - active[i - 1]) / active[i - 1]) * 100, 1))
        while len(change) < 12:
            change.insert(0, 0.0)
        trends["customer_activity_change"] = change[-12:]
    except Exception as e:
        frappe.log_error(f"Executive: customer activity trend failed: {e}", "Executive Intelligence")
        trends["customer_activity_change"] = [0.0] * 12
    # Stock-outflow trend -- previous implementation labelled this trend
    # key `inventory_turns` but computed a normalised relative index of
    # outgoing-stock qty (`(q / mean) * 6`) and explicitly admitted in
    # a comment that this was "without fabricating a real turnover
    # figure". The Operations department's "Inventory Turns" KPI card
    # uses the real formula (COGS / avg_inventory = 72.61 on jkm) and
    # the sparkline uses a different formula under the same name --
    # two unrelated metrics. Rename to `stock_outflow_index` (truthful)
    # and update the Vue's `departmentTrendKeys.operations` to match.
    try:
        from nakhoda.intelligence.ibis_source import t

        sle = t("Stock Ledger Entry")
        inv = (
            sle.mutate(month=sle.posting_date.truncate("month"))
            .filter(sle.is_cancelled == 0)
            .group_by("month")
            .aggregate(qty=-(sle.actual_qty).sum())
            .order_by("month")
            .execute()
        )
        # Normalised relative index of outgoing stock (positive qty only,
        # scaled around its own 12-month mean). NOT a real inventory
        # turns figure -- see the real KPI in `_operations_kpis`.
        qtys = [float(v or 0) for v in inv["qty"].tolist()]
        mean = (sum(qtys) / len(qtys)) if qtys else 1
        trends["stock_outflow_index"] = [
            round((q / mean) * 6, 2) if mean else 0.0 for q in qtys
        ]
    except Exception as e:
        frappe.log_error(f"Executive: stock outflow trend failed: {e}", "Executive Intelligence")
        trends["stock_outflow_index"] = []

    return trends

def _period_window(period: str) -> Dict[str, Optional[str]]:
    """The period the rollup actually covers, as ISO dates, so pages print the window rather than the preset code."""
    try:
        from nakhoda.intelligence.hr_intelligence import _period_end_date, _period_start_date

        return {
            "period_start": _period_start_date(period).isoformat(),
            "period_end": _period_end_date(period).isoformat(),
        }
    except Exception:
        return {"period_start": None, "period_end": None}


def _friendly_period_label(period: str) -> str:
    """Human-readable period name for the narrative sentence. The acronyms
    (MTD/QTD/YTD/TTM) read fine verbatim; the raw `custom:<start>:<end>`
    encoding (see `_resolve_date_filter`) does not -- format it as a date
    range instead. `data.period` itself is left untouched by this: the
    frontend round-trips that raw value into the filter control."""
    if period.startswith("custom:"):
        try:
            start, end = period[len("custom:"):].split(":")
            start_label = datetime.strptime(start, "%Y-%m-%d").strftime("%Y-%m-%d")
            end_label = datetime.strptime(end, "%Y-%m-%d").strftime("%Y-%m-%d")
            return f"{start_label} - {end_label}"
        except ValueError:
            return period
    return period

# The dashboard renders `_narrative` and `_executive_alerts` as prose, so a raw
# repr leaks straight onto the CEO's first screen: the audit caught
# "Revenue (MTD) = 6964241.25 (green)" and "Gross Margin % at 8.7 (RAG: red)".
# Every KPI already declares its own `format` (see `_kpi`), so use it, and speak
# the RAG bucket as words -- "RAG: red" is internal vocabulary.
_RAG_WORDS = {"green": "on track", "amber": "watch", "red": "needs attention"}

# `domain.capitalize()` rendered the `hr` block as "Hr". These are the labels
# the navigation already uses for the same domains.
_DOMAIN_LABELS = {"hr": "People", "manufacturing": "Manufacturing", "operations": "Operations"}


def _spoken_value(kpi: Dict[str, Any]) -> str:
    """A KPI's value as a reader sees it on the card, not as Python prints it."""
    value = kpi.get("value")
    if value is None:
        return _("not available")
    fmt = kpi.get("format")
    if fmt == "currency":
        return _plain_money(value, _base_currency())
    if fmt == "percentage":
        return f"{value:,.1f}%"
    if fmt == "decimal":
        # Headcount is a `decimal` KPI but "11.0 people" reads like a rounding error.
        return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"
    if isinstance(value, (int, float)):
        return f"{value:,.0f}"
    return str(value)


def _spoken_rag(rag: str | None) -> str:
    return _(_RAG_WORDS.get((rag or "amber").lower(), "watch"))


def _narrative(kpis: Dict[str, Any], health: Dict[str, Any], period: str) -> str:
    """Template narrative. AI narrative is not wired here (no LLM client
    confirmed for executive); the dashboard reads the string verbatim."""
    parts: List[str] = []
    score = health.get("overall_score", 0)
    rag = health.get("overall_rag", "amber")
    if score is None:
        parts.append(_("Business health for the {0} period is not available.").format(_friendly_period_label(period)))
    else:
        parts.append(
            _("Business health for the {0} period is {1}/100 ({2}).").format(
                _friendly_period_label(period), f"{_f(score):,.1f}", _spoken_rag(rag)
            )
        )
    coverage = health.get("coverage") or {}
    if coverage:
        parts.append(_("Coverage: {0} of {1} departments.").format(
            coverage["scored_count"], coverage["total_count"],
        ))

    for domain, label in (
        ("financial", _("Financially")),
        ("sales", _("On the sales side")),
        ("customer", _("From a customer perspective")),
        ("operations", _("Operations")),
        ("risk", _("On the risk front")),
        ("hr", _("On the people side")),
        ("manufacturing", _("Manufacturing")),
    ):
        block = kpis.get(domain, {}) or {}
        if block.get("error") or block.get("status") == "unavailable":
            continue
        # First available KPI per domain gives a single anchor figure
        for kpi in block.values():
            if isinstance(kpi, dict) and kpi.get("value") is not None:
                parts.append(
                    _("{0}: {1} is {2} ({3}).").format(
                        label,
                        kpi.get("label", domain),
                        _spoken_value(kpi),
                        _spoken_rag(kpi.get("rag_status")),
                    )
                )
                break

    return " ".join(parts)


def get_executive_summary(period: str = "YTD") -> Dict[str, Any]:
    """Compute the executive summary rollup.

    Every other domain module in ``insights/ml/`` computes fresh on every
    call by design (see their own docstrings). This function is the one
    exception in shape, not in caching policy: it fans out to *nine* of
    those pipelines in one call (sales, customer, inventory, procurement,
    financial, risk, hr, manufacturing, marketing), and each one runs its
    own full computation -- there is no lighter-weight "KPIs only" path
    into any of them. Measured cold on the live jkm DB: 9 loaders sum to
    ~57s, the full rollup ~62-215s -- past most gateway/reverse-proxy
    timeouts, so nothing that can be reached from a web request may call
    this directly. Use :func:`get_cached_executive_summary` instead, which
    serves this from cache and recomputes it in a background job.

    This function itself is a pure, uncached compute like every other
    domain module: it raises on failure instead of swallowing the error,
    so ``nakhoda.intelligence.utils.run`` (the caller inside
    :func:`get_cached_executive_summary`) decides whether to cache or
    surface it -- an error dict returned from here instead of raised
    would look like a valid payload to ``cached_run`` and get cached for
    a full day.
    """
    from nakhoda.intelligence.utils import fork_map

    # Every child would resolve the same fiscal year, default company and readable-company list
    # for itself (about 0.8 s each, nine times, while competing for the CPU). Resolving them
    # here puts them in the per-request memos the forked children inherit. Best effort only:
    # a failure resurfaces, with its usual handling, inside the loader that needs the value.
    try:
        _resolve_date_filter(period)
    except Exception:
        pass

    # The sparklines read only `period`, so they run beside the nine domains instead of
    # serially after the slowest of them.
    sales, customer, inventory, procurement, financial, risk, hr, manufacturing, open_pipeline, trends = fork_map(
        [
            lambda: _load_sales(period),
            lambda: _load_customer(period),
            lambda: _load_inventory(period),
            lambda: _load_procurement(period),
            lambda: _load_financial(period),
            lambda: _load_risk(period),
            lambda: _load_hr(period),
            lambda: _load_manufacturing(period),
            _load_open_pipeline,
            lambda: _trend_sparklines(period),
        ]
    )

    kpis: Dict[str, Any] = {
        "financial": _financial_kpis(financial, period),
        "sales": _sales_kpis(sales, open_pipeline),
        "customer": _customer_kpis(customer),
        "operations": _operations_kpis(inventory, procurement),
        "risk": _risk_kpis(risk),
        "hr": _hr_kpis(hr),
        "manufacturing": _manufacturing_kpis(manufacturing),
    }
    _tag_direction(kpis)
    health = _business_health_score(kpis)
    alerts = _executive_alerts(kpis)
    narrative = _narrative(kpis, health, period)

    return {
        "period": period,
        "generated_at": _now_iso(),
        "currency": _base_currency(),
        "company": _company(),
        **_period_window(period),
        "revenue_growth": revenue_growth(sales),
        "kpis": kpis,
        "alerts": alerts,
        "strengths": _strengths(kpis),
        "trends": trends,
        "narrative": narrative,
        "business_health_score": health,
    }


def get_cached_executive_summary(period: str = "YTD") -> Dict[str, Any]:
    """The full, unfiltered rollup for ``period``: served from cache and
    recomputed in a background job on a miss (see
    ``nakhoda.intelligence.utils.cached_run``), instead of blocking the request
    for the ~60-215s cold compute in :func:`get_executive_summary`.

    Returns the standard envelope (``{"status": "success", "data": ...}``,
    ``"error"``, or ``"warming"``) -- callers unwrap ``envelope["data"]``
    themselves. This has no permission gate of its own: callers must check
    permission *before* calling this (see
    ``nakhoda.api.intelligence.executive._permitted_departments``), same as every
    other ``cached_run``-backed endpoint.
    """
    from nakhoda.intelligence.utils import cached_run, run

    return cached_run(
        lambda: run(lambda: get_executive_summary(period), "executive_summary"),
        cache_key=f"insights_ml_executive_summary:v2:{period}",
    )


# ────────────────────────────────────────────────────────────────────────────
# Backwards-compatible class shim
# ────────────────────────────────────────────────────────────────────────────


class ExecutiveIntelligence:
    """Thin compatibility shim. ``nakhoda.intelligence.reports.executive_reports`` and
    ``nakhoda.intelligence.agents.executive_agent`` instantiate this class and call
    ``.get_executive_summary``. The class has no instance state; every
    method delegates to the module-level functions."""

    def get_executive_summary(self, period: str = "YTD") -> Dict[str, Any]:
        """Cached/backgrounded rollup, unwrapped back to the plain dict
        shape this shim's callers were built against (pre-cache)."""
        envelope = get_cached_executive_summary(period)
        if envelope.get("status") == "success":
            return envelope["data"]
        return {
            "error": envelope.get("message") or _("Executive summary is still being prepared."),
            "period": period,
            "generated_at": _now_iso(),
        }
