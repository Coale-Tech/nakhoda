from __future__ import annotations
# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Risk Intelligence & Analytics -- Ibis-native rewrite.

Was a Frankenstein's monster: a 1000-line ``BaseMLModel`` subclass that
combined pandas, numpy, scikit-learn, statsmodels, ``india_tax_intelligence``,
and an embedded Prophet forecast for cash flow. It cached every output
to Redis and shipped a "warming" placeholder when the cache was cold,
which crashed in the RQ work-horse on Frappe Cloud.

The whole thing now compiles to a dozen Ibis aggregates -- per-customer
credit metrics, aging buckets, GL-derived cash/working-capital, top-N
risk lists, a few hand-rolled forecasts computed in Python on ~24-row
monthly series -- and assembles a single JSON dict that the Vue dashboard
consumes. The compliance sub-section still calls into
``nakhoda.intelligence.india_tax_intelligence`` for GSTR-1/GSTR-3B filing status
(unchanged), because the ``india_compliance`` app's GST Return Log is the
only honest source of that data on this site.

The response shape is byte-compatible with the previous one: every key
the Vue dashboard reads is preserved. Internal ``*_score`` weights are
documented inline so a finance team can audit the numbers.
"""

from bisect import bisect_right
from datetime import datetime, timedelta

import frappe
import ibis
from frappe import _
from frappe.query_builder.functions import Avg, Coalesce, CurDate, Min, Sum
from pypika.terms import Case, CustomFunction

from frappe.utils import getdate

from nakhoda.intelligence.utils import date_filter_bounds
from nakhoda.intelligence.drilldown import permitted_count
from nakhoda.intelligence.shared_metrics import (
    AVG_OVERDUE_BASIS,
    CUSTOMERS_TOTAL_LABEL,
    FD_PREFIX,
    LIQUID_CASH_BASIS,
    TOTAL_CASH_BASIS,
    cash_runway_severity,
    customers_active_label,
    dso as shared_dso,
    normalize_severity,
    open_balance_stats,
    risk_severity,
)
from nakhoda.intelligence.ibis_source import (
    base_currency as _base_currency,
    company_filter,
    default_company,
    gl_ledger,
    plain_money as _plain_money,
    t,
    with_paid_date,
)

# Risk-score thresholds (0-100). Same as the original class.
RISK_THRESHOLDS = {
    "low": (0, 25),
    "medium": (26, 50),
    "high": (51, 75),
    "critical": (76, 100),
}

# Weighting for the aggregate risk score. Same as the original.
WEIGHTS = {"credit": 0.30, "cashflow": 0.30, "operational": 0.25, "compliance": 0.15}

# A customer above this share of 12-month revenue is a concentration risk.
CONCENTRATION_LIMIT_PCT = 30

# Time window for the analysis (months back). 12 = "last year" of data.
HISTORY_MONTHS = 12

# Receivables/payables aging buckets: (label, min days overdue, max days overdue).
# `None` means unbounded on that side -- "Current" is everything not yet overdue,
# "90+ Days" everything past 90.
#
# Single source of the ranges. Both `_aging_buckets*` build their SQL CASE from
# this list, and `nakhoda.api.intelligence.risk.get_risk_detail` turns a label back into a
# `due_date` window so a drill from a bucket opens exactly the invoices counted
# in it. Previously the labels were spelled out in four places and the drill
# applied no bucket filter at all: clicking "90+ Days" listed every overdue
# invoice, so the dialog contradicted the figure that opened it.
AGING_BUCKETS: list[tuple[str, int | None, int | None]] = [
    ("Current", None, 0),
    ("1-30 Days", 1, 30),
    ("31-60 Days", 31, 60),
    ("61-90 Days", 61, 90),
    ("90+ Days", 91, None),
]


def _risk_category(score: float) -> str:
    return risk_severity(score).capitalize()


def _risk_color(category: str) -> str:
    return {"Low": "green", "Medium": "yellow", "High": "orange", "Critical": "red"}.get(
        category, "gray"
    )


def _risk_verdict(
    credit_score: float,
    cashflow_score: float,
    operational_score: float | None,
    compliance_score: float,
    aggregate_score: float,
    alerts: list[dict],
) -> str:
    """Server-computed verdict string for the dashboard hero title.

    Deterministic: names the component with the largest weighted contribution,
    the overall risk category, and any critical alerts needing immediate action.
    Was a client-side computed string (``riskDriver``); moved here so the logic
    lives in one place, can be tested, and can't drift from the payload data.
    """
    components = [
        ("Credit", credit_score, WEIGHTS["credit"]),
        ("Cash flow", cashflow_score, WEIGHTS["cashflow"]),
        ("Operational", operational_score, WEIGHTS["operational"]),
        ("Compliance", compliance_score, WEIGHTS["compliance"]),
    ]
    top_name, top_score, _ = max((c for c in components if c[1] is not None), key=lambda c: c[1] * c[2])
    category = _risk_category(aggregate_score)
    critical = sum(1 for a in alerts if a.get("severity") == "critical")
    verdict = (
        f"{top_name} is the primary driver"
        f" ({top_score:.0f}/100, {_risk_category(top_score)})"
        f" · {category} overall"
    )
    if critical:
        suffix = "alerts" if critical > 1 else "alert"
        verdict += f" · {critical} critical {suffix}"
    return verdict


def _months_ago(months: int):
    # Calendar months, the window every other page calls "12m": a flat 30-day month
    # started five days later and scored 523 customers where Revenue counted 531.
    return getdate(date_filter_bounds(f"{months}m")[0])


def _weighted_components(credit_score, cashflow_score, operational_score, compliance_score):
    """The four component scores with the weight each carries, and the overall score.

    A component that could not be measured (None) is left out and the others carry its weight, so the
    overall score is the weighted average of what was measured, not a total pulled down by a zero."""
    components = (
        ("credit_risk", credit_score, "credit"),
        ("cashflow_risk", cashflow_score, "cashflow"),
        ("operational_risk", operational_score, "operational"),
        ("compliance_risk", compliance_score, "compliance"),
    )
    measured_weight = sum(WEIGHTS[w] for _, score, w in components if score is not None)
    share = 1.0 if all(score is not None for _, score, _ in components) else measured_weight
    aggregate_score = sum(score * WEIGHTS[w] for _, score, w in components if score is not None) / share
    return components, share, aggregate_score


def run_risk_headline() -> dict:
    """The four component scores and the overall score, nothing else: the part of
    `run_risk_intelligence()` the Executive rollup reads (`overview.aggregate_risk_score` and
    each `overview.risk_components[...].score`), without the customer scoring, the per-tab
    analyses and the predictive section that make up most of its cost. Same scores, same
    weighting (`_weighted_components`), same error envelope."""
    try:
        company = default_company()
        scores = (
            _aggregate_credit_risk(company),
            _aggregate_cashflow_risk(company),
            _aggregate_operational_risk(),
            _aggregate_compliance_risk(company),
        )
        components, _, aggregate_score = _weighted_components(*scores)
        return {
            "status": "success",
            "overview": {
                "aggregate_risk_score": round(float(aggregate_score), 1),
                "risk_components": {key: {"score": score} for key, score, _ in components},
            },
        }
    except frappe.PermissionError:
        raise
    except Exception as e:
        frappe.log_error(f"Risk Intelligence failed: {e}", "ML Risk")
        return {"status": "error", "message": str(e)}


def run_risk_intelligence(refresh: bool = False) -> dict:
    """Main entry point for the Risk Intelligence dashboard.

    ``refresh`` is accepted for API back-compat; every call recomputes
    from live SQL (the cache + background-job machinery is gone) so the
    flag is a no-op. Returns the same shape as the previous sklearn
    implementation, computed via Ibis aggregates.
    """
    try:
        company = default_company()
        base_currency = _base_currency(company)

        # Hoist the four component scores so _overview and _analyze_cashflow_risk
        # can share them without re-running the same queries.
        credit_score = _aggregate_credit_risk(company)
        cashflow_score = _aggregate_cashflow_risk(company)
        operational_score = _aggregate_operational_risk()
        compliance_score = _aggregate_compliance_risk(company)

        # Score every customer once: the Overview alerts and the Credit tab rate
        # customers from the same scores, so the two cannot disagree.
        customer_scores = _score_customers(company)
        overview = _overview(
            company, credit_score, cashflow_score, operational_score, compliance_score, customer_scores
        )
        credit_risk = _analyze_credit_risk(company, customer_scores)
        payables_risk = _analyze_payables_risk(company)
        cashflow_risk = _analyze_cashflow_risk(
            company,
            cashflow_score=cashflow_score,
            total_receivables=credit_risk["total_outstanding"],
            total_payables=payables_risk["total_outstanding"],
        )
        operational_risk = _analyze_operational_risk(company)
        compliance_risk = _analyze_compliance_risk(company)
        predictive_analytics = _generate_predictive_analytics(company)

        return {
            "status": "success",
            "generated_at": datetime.now().isoformat(),
            "company": company,
            "base_currency": base_currency,
            "overview": overview,
            "credit_risk": credit_risk,
            "payables_risk": payables_risk,
            "cashflow_risk": cashflow_risk,
            "operational_risk": operational_risk,
            "compliance_risk": compliance_risk,
            "predictive_analytics": predictive_analytics,
        }
    except frappe.PermissionError:
        raise
    except Exception as e:
        frappe.log_error(f"Risk Intelligence failed: {e}", "ML Risk")
        return {"status": "error", "message": str(e)}


def _overview(
    company: str | None,
    credit_score: float,
    cashflow_score: float,
    operational_score: float | None,
    compliance_score: float,
    customer_scores: list[dict],
) -> dict:
    # Enabled customers only, the count Revenue and Customer Intelligence use.
    total_customers = _scalar_count("Customer", {"disabled": 0})
    window_start, window_end = date_filter_bounds(f"{HISTORY_MONTHS}m")
    total_suppliers = _scalar_count("Supplier")
    total_items = _active_sku_count()

    components, share, aggregate_score = _weighted_components(
        credit_score, cashflow_score, operational_score, compliance_score
    )

    alerts = _top_alerts(company, customer_scores)
    risk_matrix = _risk_matrix(credit_score, cashflow_score, operational_score, compliance_score)

    return {
        "aggregate_risk_score": round(float(aggregate_score), 1),
        "aggregate_risk_category": _risk_category(aggregate_score),
        "risk_verdict": _risk_verdict(
            credit_score, cashflow_score, operational_score,
            compliance_score, aggregate_score, alerts,
        ),
        "risk_components": {
            key: {
                "score": score,
                "category": None if score is None else _risk_category(score),
                "weight_pct": None if score is None else round(WEIGHTS[weight_key] / share * 100),
                "contribution": None if score is None else round(float(score) * WEIGHTS[weight_key] / share, 1),
                # Why a component has no score: only operational can be unmeasured (no active stock items).
                "unmeasured_reason": "No active stock items" if score is None else None,
            }
            for key, score, weight_key in components
        },
        # Score bands (0-100): the page draws the same limits the verdict uses.
        "risk_bands": {k: {"min": lo, "max": hi} for k, (lo, hi) in RISK_THRESHOLDS.items()},
        "alerts": alerts[:10],
        "risk_matrix": risk_matrix,
        "total_customers": int(total_customers),
        "total_customers_label": CUSTOMERS_TOTAL_LABEL,
        # Customers rated in the Credit tab: invoiced in the last 12 months.
        "customers_active": len(customer_scores),
        "customers_active_label": customers_active_label(window_start, window_end),
        "total_suppliers": int(total_suppliers),
        "total_items": int(total_items),
    }


def _scalar_count(doctype: str, filters: dict | None = None) -> int:
    """Rows of `doctype` the caller may read (0 when they may not read it at all)."""
    if not frappe.has_permission(doctype, "read"):
        return 0
    return permitted_count(doctype, filters or {})


def _display_names(doctype: str, name_field: str, codes: list[str]) -> dict[str, str]:
    """`{name: label}` for the given masters, limited to those the caller may read."""
    if not codes or not frappe.has_permission(doctype, "read"):
        return {}
    return dict(
        frappe.get_list(
            doctype,
            filters={"name": ("in", codes)},
            fields=["name", name_field],
            as_list=True,
            page_length=0,
        )
    )


def _top_alerts(company: str | None, customer_scores: list[dict]) -> list[dict]:
    alerts: list[dict] = []
    # Resolve currency once so the per-customer loop doesn't re-query Company.
    base_cur = _base_currency(company)

    si = t("Sales Invoice")
    q = si.filter(si.docstatus == 1, si.outstanding_amount > 0)
    q = company_filter(q, company)
    overdue_threshold = (datetime.now() - timedelta(days=60)).date()
    q = q.filter(si.due_date < overdue_threshold)
    by_customer = (
        q.group_by(si.customer)
        .aggregate(outstanding=si.outstanding_amount.sum())
        .order_by([ibis.desc("outstanding"), "customer"])
        .limit(5)
        .execute()
    )
    top = by_customer.to_dict(orient="records")
    # The group-by returns primary keys ("CS00178"), which is not a thing a
    # reader recognises -- the alert has to name the customer. One extra query
    # for at most five codes, not one per row.
    codes = [r["customer"] for r in top if r.get("customer")]
    names = _display_names("Customer", "customer_name", codes)
    categories = {c["customer"]: c["risk_category"] for c in customer_scores}
    for r in top:
        cust = r.get("customer")
        if not cust:
            continue
        out = float(r.get("outstanding") or 0)
        alerts.append(
            {
                "type": "credit_risk",
                # The customer's own Credit-tab category, not a flat "high".
                "severity": normalize_severity(categories.get(cust, "high")),
                # ``customer`` is the drill key: the dashboard passes it back to
                # ``get_risk_detail`` with the same 60-day cut-off used above, so
                # the rows it opens reconcile with ``outstanding`` here.
                "customer": cust,
                "overdue_days": 60,
                "title": f"Overdue Customer: {names.get(cust) or cust}",
                "description": f"Overdue more than 60 days: {_plain_money(out, base_cur)}",
                "action": "Review credit limit and payment terms",
                # The same figure as a number. ``description`` is a formatted
                # string, so a table could only right-align these by parsing
                # its own prose back into a float; ``amount`` exists so the
                # queue can rank and align money without doing that. ``None``
                # where an item has no money dimension at all -- an absent
                # amount must not print as a confident zero.
                "amount": out,
            }
        )

    cash = _liquid_cash_position(company)
    if cash < 1_000_000:
        alerts.append(
            {
                "type": "cashflow_risk",
                "severity": "critical" if cash < 500_000 else "high",
                "title": "Low Liquid Cash",
                "description": f"Liquid cash (fixed deposits excluded): {_plain_money(cash, base_cur)}",
                "action": "Monitor cash flow and accelerate collections",
                "amount": cash,
            }
        )

    stockouts = _stockout_count()
    if stockouts > 50:
        alerts.append(
            {
                "type": "operational_risk",
                "severity": "medium",
                "title": f"{stockouts} items have no projected stock",
                "description": "Active stock items with projected quantity at or below zero",
                "action": "Review inventory reorder levels",
                # A stock-out count is not money. No amount rather than 0.
                "amount": None,
            }
        )

    return alerts


def _risk_matrix(
    credit_score: float, cashflow_score: float, operational_score: float | None, compliance_score: float
) -> list[dict]:
    """Risk register for the heatmap.

    ``probability`` is this business's real, currently-computed risk score
    for that category (the same 0-100 aggregates behind ``risk_components``)
    -- not a generic constant. ``impact`` is a static severity weight (how
    bad the event would be *if* it happened); that axis is legitimately a
    domain judgment call independent of this period's transactions, the same
    way a GRC risk register assigns severity by category. Before 2026-08-16
    both axes were hardcoded per-row constants with no query behind them;
    the two categories with no real ERPNext-derived signal for either axis
    (currency fluctuation, security breach) were dropped rather than left
    fabricated -- see TODOS.md.
    """
    total_items = _active_sku_count()
    # No active stock items: the stockout likelihood is unmeasured, not zero.
    stockout_ratio = _stockout_count() / total_items * 100.0 if total_items else None
    supplier_share = _top_supplier_share()

    risks = [
        {"name": "Major customer default", "probability": credit_score, "impact": 90, "category": "Credit"},
        {"name": "Cash flow shortage", "probability": cashflow_score, "impact": 70, "category": "Financial"},
        {"name": "Key supplier failure", "probability": round(supplier_share, 1), "impact": 80, "category": "Operational"},
        {"name": "GST compliance issue", "probability": compliance_score, "impact": 60, "category": "Compliance"},
        {"name": "Inventory stockout", "probability": None if stockout_ratio is None else round(stockout_ratio, 1), "impact": 40, "category": "Operational"},
        {"name": "Payment delays", "probability": credit_score, "impact": 60, "category": "Credit"},
    ]
    for r in risks:
        measured = r["probability"] is not None
        r["risk_score"] = round((r["probability"] * r["impact"]) / 100.0, 1) if measured else None
        r["risk_category"] = _risk_category(r["risk_score"]) if measured else None
    # Unmeasured entries sort last.
    return sorted(risks, key=lambda x: -1 if x["risk_score"] is None else x["risk_score"], reverse=True)


def _aggregate_credit_risk(company: str | None) -> float:
    si = t("Sales Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    today = datetime.now().date()

    total_sales = si.filter(si.docstatus == 1, si.posting_date >= cutoff)
    total_sales = company_filter(total_sales, company)
    total_sales = total_sales.aggregate(v=si.grand_total.sum()).execute().iloc[0]["v"] or 0

    outstanding = si.filter(si.docstatus == 1, si.outstanding_amount > 0)
    outstanding = company_filter(outstanding, company)
    total_outstanding = outstanding.aggregate(v=si.outstanding_amount.sum()).execute().iloc[0]["v"] or 0

    overdue = outstanding.filter(si.due_date < today)
    overdue_total = overdue.aggregate(v=si.outstanding_amount.sum()).execute().iloc[0]["v"] or 0

    outstanding_ratio = (float(total_outstanding) / float(total_sales) * 100.0) if total_sales else 0.0
    overdue_ratio = (float(overdue_total) / float(total_outstanding) * 100.0) if total_outstanding else 0.0
    return round(min(100.0, outstanding_ratio * 0.6 + overdue_ratio * 0.4), 1)


def _cash_runway_months(company: str | None, liquid_cash: float) -> float:
    """Months of average purchase-bill spend (last 6 months) the liquid cash covers;
    0 when overdrawn, 12 when there is no spend to divide by."""
    if liquid_cash <= 0:
        return 0.0
    pi = t("Purchase Invoice")
    q = company_filter(pi.filter(pi.docstatus == 1, pi.posting_date >= _months_ago(6)), company)
    df = q.mutate(month=q.posting_date.truncate("M")).group_by("month").aggregate(
        monthly_expenses=pi.grand_total.sum()
    ).execute()
    monthly_expenses = 0.0 if df.empty else float(df["monthly_expenses"].mean())
    return (liquid_cash / monthly_expenses) if monthly_expenses > 0 else 12.0


def _aggregate_cashflow_risk(company: str | None) -> float:
    # Runway is judged on liquid cash (fixed deposits excluded), the basis Finance
    # and Planning use, and DSO is the shared `finance_days` figure (12 months of
    # billing), so this score and those pages describe the same business.
    cash_runway = _cash_runway_months(company, _liquid_cash_position(company))
    dso = shared_dso(company)["days"]
    dso = 30.0 if dso is None else dso

    runway_risk = max(0.0, 100.0 - (cash_runway * 10.0))
    dso_risk = min(100.0, dso * 1.5)
    return round(runway_risk * 0.7 + dso_risk * 0.3, 1)


def _aggregate_operational_risk() -> float | None:
    """Operational risk score; None (not measured) when there are no active stock items to rate."""
    total_items = _active_sku_count()
    if not total_items:
        return None
    stockout_items = _stockout_count()
    stockout_ratio = stockout_items / total_items * 100.0

    # Supplier concentration: top supplier's share of last-12-month spend.
    top_share = _top_supplier_share()
    error_rate = _invoice_error_rate()

    return round(min(100.0, stockout_ratio * 0.4 + top_share * 0.4 + error_rate * 0.2), 1)


def _aggregate_compliance_risk(company: str | None) -> float:
    risk_factors: list[float] = []

    si = t("Sales Invoice")
    si_q = si.filter(
        si.docstatus == 1,
        (si.customer_name.isnull()) | (si.customer_name == ""),
    )
    si_q = company_filter(si_q, company)
    incomplete = int(si_q.count().execute())

    si_total_q = company_filter(
        si.filter(si.docstatus == 1), company
    )
    total_sales = int(si_total_q.count().execute())
    if total_sales:
        incomplete_ratio = incomplete / total_sales * 100.0
        risk_factors.append(incomplete_ratio)

    # GST filing: delegate to the india_tax_intelligence module's
    # data, the same way the original class did. A status the underlying
    # log does not record (no india_compliance app, or filing_status
    # never populated on this site, or the current FY has no logged
    # returns yet) is reported as moderate/unknown rather than
    # fabricated as compliant -- the previous code added nothing to
    # `risk_factors` whenever the status was "No Data" / "Not Tracked",
    # which silently scored 0 for any site whose current FY started
    # recently and had no return rows yet, contradicting the documented
    # intent. (See TODOS.md, 2026-08-17 risk_intelligence audit, bug 2.)
    try:
        from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence
        import nakhoda.intelligence.india_tax_intelligence.data as india_tax_data

        tax_intel = IndiaTaxIntelligence(period="fy")
        if tax_intel.india_compliance_installed:
            fy_start = str(tax_intel.fiscal_year["year_start_date"])
            today = datetime.now().strftime("%Y-%m-%d")
            filing = india_tax_data.get_filing_compliance(tax_intel, fy_start, today)
            statuses = [filing.get("gstr1", {}).get("status"), filing.get("gstr3b", {}).get("status")]
            unknown_count = statuses.count("No Data") + statuses.count("Not Tracked")
            pending_count = statuses.count("Pending")
            overdue_count = statuses.count("Overdue")
            # "Overdue" (filed returns are past-due) is higher-risk than
            # "Pending" (due but not yet filed): 60 vs 40 per return.
            # "Unknown" (no logged returns) is its own signal: 25 per return.
            risk_factors.append(overdue_count * 60.0 + pending_count * 40.0 + unknown_count * 25.0)
        else:
            risk_factors.append(30.0)
    except Exception:
        risk_factors.append(30.0)

    if not risk_factors:
        return 0.0
    return round(sum(risk_factors) / len(risk_factors), 1)


def _open_overdue_days(invoice, today):
    """Lateness exists only for positive, still-open invoices already past due."""
    today_d = ibis.literal(today).cast("date")
    return ibis.ifelse(
        (invoice.outstanding_amount > 0) & (invoice.due_date.cast("date") < today_d),
        today_d.delta(invoice.due_date.cast("date"), unit="day"),
        ibis.null(),
    )


def _score_customers(company: str | None) -> list[dict]:
    """Credit risk score for EVERY customer invoiced in the history window,
    largest outstanding first. Counts and alert severities read this whole
    population; the Credit tab table shows only its top 50 rows."""
    si = t("Sales Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    today = datetime.now().date()
    base = company_filter(
        si.filter(si.docstatus == 1, si.posting_date >= cutoff, si.posting_date <= today), company
    )
    overdue_days = _open_overdue_days(si, today)
    per_customer = (
        base.group_by(si.customer)
        .aggregate(
            total_invoices=base.count(),
            total_sales=si.grand_total.sum(),
            outstanding=si.outstanding_amount.clip(lower=0).sum(),
            avg_overdue_days=overdue_days.mean().fill_null(0),
            max_overdue_days=overdue_days.max().fill_null(0),
        )
        .order_by([ibis.desc("outstanding"), "customer"])
        .execute()
    )

    scores: list[dict] = []
    for r in per_customer.to_dict(orient="records"):
        cust = r.get("customer")
        if not cust:
            continue
        total_sales = float(r.get("total_sales") or 0)
        outstanding = float(r.get("outstanding") or 0)
        avg_overdue = float(r.get("avg_overdue_days") or 0)
        max_overdue = r.get("max_overdue_days") or 0
        outstanding_ratio = (outstanding / total_sales) if total_sales > 0 else 0.0
        overdue_factor = max(0.0, avg_overdue) / 90.0
        risk_score = min(100.0, outstanding_ratio * 60.0 + overdue_factor * 40.0)
        scores.append(
            {
                "customer": cust,
                "total_invoices": int(r.get("total_invoices") or 0),
                "total_sales": total_sales,
                "outstanding": outstanding,
                "avg_overdue_days": round(avg_overdue, 1),
                "max_overdue_days": int(max_overdue or 0),
                "risk_score": round(risk_score, 1),
                "risk_category": _risk_category(risk_score),
                "risk_color": _risk_color(_risk_category(risk_score)),
            }
        )
    return scores


def _analyze_credit_risk(company: str | None, scores: list[dict]) -> dict:
    si = t("Sales Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    today = datetime.now().date()
    base = company_filter(
        si.filter(si.docstatus == 1, si.posting_date >= cutoff, si.posting_date <= today), company
    )

    # Names are resolved for the 50 rows the table shows, not the whole population.
    customer_scores = [dict(c) for c in scores[:50]]
    customer_names = _display_names("Customer", "customer_name", [c["customer"] for c in customer_scores])
    for c in customer_scores:
        c["customer_name"] = customer_names.get(c["customer"], c["customer"])
    category_counts = {cat: 0 for cat in ("Low", "Medium", "High", "Critical")}
    for c in scores:
        category_counts[c["risk_category"]] += 1

    monthly_base = base.mutate(month=si.posting_date.truncate("M"))
    monthly = (
        monthly_base
        .group_by("month")
        .aggregate(
            total_invoices=monthly_base.count(),
            total_amount=si.grand_total.sum(),
            outstanding_amount=si.outstanding_amount.clip(lower=0).sum(),
            avg_days_overdue=_open_overdue_days(si, today).mean(),
        )
        .order_by("month")
        .execute()
    )
    payment_patterns: list[dict] = []
    for r in monthly.to_dict(orient="records"):
        m = r.get("month")
        ado = r.get("avg_days_overdue")
        payment_patterns.append(
            {
                "period": str(m)[:7] if m else None,
                "total_invoices": int(r.get("total_invoices") or 0),
                "total_amount": float(r.get("total_amount") or 0),
                "outstanding_amount": float(r.get("outstanding_amount") or 0),
                "avg_days_overdue": round(float(ado), 1) if ado is not None and ado == ado else None,
            }
        )

    aging = _aging_buckets(company)
    ar = open_balance_stats(company, "Sales Invoice")

    return {
        "customer_risk_scores": customer_scores,
        "customer_risk_scores_basis": f"Top 50 of {len(scores)} scored customers, by amount owed",
        "payment_patterns": payment_patterns,
        "aging_analysis": aging,
        "total_outstanding": ar["total"],
        # Whole population, not the 50 table rows. "High risk" = rated High or Critical.
        "scored_customers": len(scores),
        "risk_category_counts": category_counts,
        "critical_customers": category_counts["Critical"],
        "high_risk_customers": category_counts["High"] + category_counts["Critical"],
        "avg_days_overdue": ar["avg_days_overdue"],
        "avg_days_overdue_basis": AVG_OVERDUE_BASIS,
    }


def _aging_buckets(company: str | None) -> list[dict]:
    """5 aging buckets, computed by Ibis. Bucketing in SQL keeps the
    result to a handful of rows; the ordering is done in Python so the
    chart reads 'Current -> 90+ Days' left-to-right."""
    si = t("Sales Invoice")
    today = datetime.now().date()
    q = si.filter(si.docstatus == 1, si.outstanding_amount > 0)
    q = company_filter(q, company)
    # `today_d`: see _analyze_credit_risk above for why `.delta()` needs an
    # Ibis date literal (not a raw Python date) and why the operand order
    # must be `today - due_date`, not `due_date - today`, to get a
    # positive "days overdue". This sibling helper had the reversed
    # order: every genuinely overdue invoice produced a *negative* delta
    # that `ibis.greatest(..., 0)` clamped to zero, landing it in the
    # "Current" bucket, while not-yet-due invoices (due_date > today,
    # legitimately positive under the old order) wrongly aged into the
    # 30/60/90+ buckets instead. Live-verified against SI25261036 (354
    # days overdue, KES 23,361 outstanding): before this fix it bucketed
    # as "Current"; after, "90+ Days". Fixed 2026-08-17.
    today_d = ibis.literal(today).cast("date")
    days_overdue = ibis.ifelse(
        si.due_date.isnull(),
        ibis.literal(0),
        ibis.greatest(today_d.delta(si.due_date.cast("date"), unit="day"), 0),
    )
    bucket = ibis.cases(
        *[(days_overdue <= hi, name) for name, _lo, hi in AGING_BUCKETS if hi is not None],
        else_=AGING_BUCKETS[-1][0],
    )
    bucketed = q.mutate(b=bucket)
    df = bucketed.group_by("b").aggregate(
        invoice_count=bucketed.count(), outstanding_amount=si.outstanding_amount.sum()
    ).execute()
    by_bucket = {r["b"]: r for r in df.to_dict(orient="records")}
    order = [name for name, _lo, _hi in AGING_BUCKETS]
    out = []
    for name in order:
        r = by_bucket.get(name, {})
        out.append(
            {
                "aging_bucket": name,
                "invoice_count": int(r.get("invoice_count") or 0),
                "outstanding_amount": float(r.get("outstanding_amount") or 0),
            }
        )
    return out


def _analyze_payables_risk(company: str | None) -> dict:
    """Payables-side mirror of `_analyze_credit_risk`: per-supplier risk
    scores, aging buckets, and an aggregate overdue-days figure for
    outstanding Purchase Invoices. Same weighting (`outstanding_ratio *
    60 + overdue_factor * 40`, capped at 100) as the receivables side, so
    the two "Risk Score" numbers stay comparable.
    """
    pi = t("Purchase Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    today = datetime.now().date()

    base = pi.filter(pi.docstatus == 1, pi.posting_date >= cutoff, pi.posting_date <= today)
    base = company_filter(base, company)
    per_supplier = (
        base.group_by(pi.supplier)
        .aggregate(
            total_invoices=base.count(),
            total_purchases=pi.grand_total.sum(),
            outstanding=pi.outstanding_amount.clip(lower=0).sum(),
            avg_overdue_days=_open_overdue_days(pi, today).mean().fill_null(0),
            max_overdue_days=_open_overdue_days(pi, today).max().fill_null(0),
        )
        .order_by([ibis.desc("outstanding"), "supplier"])
        .limit(50)
        .execute()
    )

    # Join to Supplier for the supplier_name field. Same pattern as the
    # Customer join in _analyze_credit_risk.
    supplier_names = _display_names("Supplier", "supplier_name", per_supplier["supplier"].dropna().tolist())

    # The table lists the top 50 by amount owed; the true count lets the page say "Top 50 of M".
    suppliers_total = int(base.aggregate(n=pi.supplier.nunique()).execute().iloc[0]["n"] or 0)

    supplier_scores: list[dict] = []
    for r in per_supplier.to_dict(orient="records"):
        sup = r.get("supplier")
        if not sup:
            continue
        total_purchases = float(r.get("total_purchases") or 0)
        outstanding = float(r.get("outstanding") or 0)
        avg_overdue = float(r.get("avg_overdue_days") or 0)
        outstanding_ratio = (outstanding / total_purchases) if total_purchases > 0 else 0.0
        overdue_factor = max(0.0, avg_overdue) / 90.0
        risk_score = min(100.0, outstanding_ratio * 60.0 + overdue_factor * 40.0)
        supplier_scores.append(
            {
                "supplier": sup,
                "supplier_name": supplier_names.get(sup, sup),
                "total_invoices": int(r.get("total_invoices") or 0),
                "total_purchases": total_purchases,
                "outstanding": outstanding,
                "avg_overdue_days": round(avg_overdue, 1),
                "max_overdue_days": int(r.get("max_overdue_days") or 0),
                "risk_score": round(risk_score, 1),
                "risk_category": _risk_category(risk_score),
                "risk_color": _risk_color(_risk_category(risk_score)),
            }
        )

    # Both figures come from the whole ledger, weighted, and count only bills
    # that are actually past due -- the local average here included not-yet-due
    # bills, whose negative "days overdue" pulled the figure below the real
    # lateness of the money at risk.
    ap = open_balance_stats(company, "Purchase Invoice")
    aging = _aging_buckets_payables(company)

    return {
        "supplier_risk_scores": supplier_scores,
        "supplier_risk_scores_total": suppliers_total,
        "aging_analysis": aging,
        "total_outstanding": ap["total"],
        "high_risk_suppliers": sum(1 for s in supplier_scores if s["risk_category"] in ("High", "Critical")),
        "avg_days_overdue": ap["avg_days_overdue"],
        "avg_days_overdue_basis": AVG_OVERDUE_BASIS,
    }


def _aging_buckets_payables(company: str | None) -> list[dict]:
    """5 aging buckets for payables (Purchase Invoice) -- mirrors
    `_aging_buckets` (receivables) including its corrected overdue-days
    sign convention (`today - due_date`, not `due_date - today`; see the
    comment on `_aging_buckets` for the bug this avoids)."""
    pi = t("Purchase Invoice")
    today = datetime.now().date()
    q = pi.filter(pi.docstatus == 1, pi.outstanding_amount > 0)
    q = company_filter(q, company)
    today_d = ibis.literal(today).cast("date")
    days_overdue = ibis.ifelse(
        pi.due_date.isnull(),
        ibis.literal(0),
        ibis.greatest(today_d.delta(pi.due_date.cast("date"), unit="day"), 0),
    )
    bucket = ibis.cases(
        *[(days_overdue <= hi, name) for name, _lo, hi in AGING_BUCKETS if hi is not None],
        else_=AGING_BUCKETS[-1][0],
    )
    bucketed = q.mutate(b=bucket)
    df = bucketed.group_by("b").aggregate(
        invoice_count=bucketed.count(), outstanding_amount=pi.outstanding_amount.sum()
    ).execute()
    by_bucket = {r["b"]: r for r in df.to_dict(orient="records")}
    order = [name for name, _lo, _hi in AGING_BUCKETS]
    out = []
    for name in order:
        r = by_bucket.get(name, {})
        out.append(
            {
                "aging_bucket": name,
                "invoice_count": int(r.get("invoice_count") or 0),
                "outstanding_amount": float(r.get("outstanding_amount") or 0),
            }
        )
    return out


def _analyze_cashflow_risk(
    company: str | None,
    *,
    cashflow_score: float | None = None,
    total_receivables: float | None = None,
    total_payables: float | None = None,
) -> dict:
    """Cashflow risk detail sub-dict.

    ``cashflow_score``, ``total_receivables``, and ``total_payables`` are
    passed in from ``run_risk_intelligence`` (which already computed them for
    ``_overview``) to avoid re-running the same queries. The three fields were
    absent from the previous return dict, leaving the Cash Flow Risk tab
    without its component score and the exposure detail without the
    receivables/payables totals that credit_risk and payables_risk already held.
    """
    overdue_days_trend = _overdue_days_trend(company)
    cash = _current_cash_position(company)
    liquid = _liquid_cash_position(company)
    runway = _cash_runway_months(company, liquid)

    # Working capital: current_assets - current_liabilities.
    current_assets = _gl_balance_for_account_types(
        ["Receivable", "Cash", "Bank", "Stock"], company
    )
    current_liabilities = _gl_balance_for_account_types(
        ["Payable", "Tax"], company
    )
    working_capital = current_assets - current_liabilities
    wc_ratio = (current_assets / current_liabilities) if current_liabilities else 0.0

    concentration = _customer_concentration(company)
    top_customer_share = concentration[0]["revenue_share"] if concentration else 0.0

    net_exposure = (
        total_receivables - total_payables
        if total_receivables is not None and total_payables is not None
        else None
    )

    return {
        "overdue_days_trend": overdue_days_trend,
        "exposure_trend": _exposure_trend(company),
        "current_working_capital": working_capital,
        "working_capital_ratio": round(wc_ratio, 2),
        "current_cash_position": cash,
        "current_cash_basis": TOTAL_CASH_BASIS,
        "liquid_cash_position": liquid,
        "liquid_cash_basis": LIQUID_CASH_BASIS,
        # The one cash rating on this page: liquid cash vs spend, as on Finance and Planning.
        "cash_risk": {
            "severity": cash_runway_severity(liquid, runway),
            "basis": LIQUID_CASH_BASIS,
            "runway_months": round(runway, 1),
            "runway_basis": "Liquid cash / average monthly purchase bills, last 6 months",
            "liquid_cash": liquid,
            "fd_balance": cash - liquid,
            "total_cash": cash,
            **_liquid_cash_change(company),
        },
        "customer_concentration": concentration,
        "customer_concentration_total": _customers_billed(company),
        "top_customer_share": top_customer_share,
        "concentration_limit_pct": CONCENTRATION_LIMIT_PCT,
        "cash_forecast": _forecast_cash_flow(company),
        # Fields added 2026-10: were absent from the sub-dict, so the Cash
        # Flow Risk tab had no component score and no receivables/payables
        # totals to display. The score lived only in overview.risk_components;
        # the totals lived only in credit_risk/payables_risk.
        "cashflow_score": cashflow_score,
        "total_receivables": total_receivables,
        "total_payables": total_payables,
        "net_exposure": net_exposure,
        # Stable aliases so old field names continue to work in cached payloads.
        "cash_position": cash,
        "net_working_capital": working_capital,
    }


def _exposure_trend(company: str | None) -> list[dict]:
    """Month-end receivable and payable balances for the last
    ``HISTORY_MONTHS`` months, each with the balance 12 months earlier.

    Unlike overdue-by-posting-month cohorts (which describe today's open book),
    this series reconstructs the actual ledger balance at each month end. The
    prior-year pair (``py_receivables``/``py_payables``) is the same cumulation read
    at the month 12 earlier, carried forward over months with no posting; it is
    ``None`` where the ledger holds no receivable or payable posting by then.
    """
    gl = gl_ledger(company)
    df = (
        gl.filter(gl.account_type.isin(["Receivable", "Payable"]))
        .group_by([gl.posting_date.truncate("M").name("month"), gl.account_type])
        .aggregate(net=(gl.debit.fill_null(0) - gl.credit.fill_null(0)).sum())
        .order_by("month")
        .execute()
    )
    running: dict[str, float] = {"Receivable": 0.0, "Payable": 0.0}
    by_month: dict[str, dict[str, float]] = {}
    for r in df.to_dict(orient="records"):
        month = r.get("month")
        if not month:
            continue
        running[r["account_type"]] += float(r.get("net") or 0)
        # Debit-positive for receivables, credit-positive for payables, so
        # both series read as "money at stake" rather than one going negative.
        by_month[str(month)[:7]] = {
            "receivables": round(running["Receivable"], 2),
            "payables": round(-running["Payable"], 2),
        }
    # This ledger carries future-dated postings, so the raw tail ran two
    # months past today and the last point was not "now" -- which is the one
    # point a reader anchors on, and the one that must tie to the exposure
    # figures in the header strip. Cumulation still walks those future rows
    # (they are real entries); only the reported window stops at this month.
    this_month = datetime.now().strftime("%Y-%m")
    ordered = sorted(by_month)

    def prior(period: str) -> dict:
        z = int(period[:4]) * 12 + int(period[5:7]) - 1 - 12
        py = f"{z // 12:04d}-{z % 12 + 1:02d}"
        i = bisect_right(ordered, py)
        if not i:
            return {"py_receivables": None, "py_payables": None}
        bal = by_month[ordered[i - 1]]
        return {"py_receivables": bal["receivables"], "py_payables": bal["payables"]}

    periods = [p for p in ordered if p <= this_month][-HISTORY_MONTHS:]
    return [{"period": p, **by_month[p], **prior(p)} for p in periods]


def _overdue_days_trend(company: str | None) -> list[dict]:
    si = t("Sales Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    today = datetime.now().date()
    q = company_filter(
        si.filter(si.docstatus == 1, si.posting_date >= cutoff, si.posting_date <= today), company
    )
    days_overdue = _open_overdue_days(q, today)
    df = (
        q.mutate(month=q.posting_date.truncate("M"), days=days_overdue)
        .group_by("month")
        .aggregate(
            avg_days_overdue=days_overdue.mean(),
            monthly_sales=q.grand_total.sum(),
            month_end_outstanding=q.outstanding_amount.clip(lower=0).sum(),
        )
        .order_by("month")
        .execute()
    )
    out: list[dict] = []
    for r in df.to_dict(orient="records"):
        m = r.get("month")
        ado = r.get("avg_days_overdue")
        out.append(
            {
                "period": str(m)[:7] if m else None,
                "avg_days_overdue": round(float(ado), 1) if ado is not None and ado == ado else None,
                "monthly_sales": float(r.get("monthly_sales") or 0),
                "month_end_outstanding": float(r.get("month_end_outstanding") or 0),
            }
        )
    return out


def _customers_billed(company: str | None) -> int:
    """Customers with an invoice in the history window: the M of the concentration table's "top 10 of M"."""
    si = t("Sales Invoice")
    q = company_filter(si.filter(si.docstatus == 1, si.posting_date >= _months_ago(HISTORY_MONTHS)), company)
    return int(q.aggregate(n=si.customer.nunique()).execute().iloc[0]["n"] or 0)


def _customer_concentration(company: str | None) -> list[dict]:
    si = t("Sales Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    q = company_filter(
        si.filter(si.docstatus == 1, si.posting_date >= cutoff), company
    )
    # Net of tax and credit notes in base currency, as every revenue figure on the other dashboards.
    total = q.aggregate(v=si.base_net_total.sum()).execute().iloc[0]["v"] or 0
    by_customer = (
        q.group_by(si.customer, si.customer_name)
        .aggregate(revenue=si.base_net_total.sum())
        .order_by([ibis.desc("revenue"), "customer"])
        .limit(10)
        .execute()
    )
    out: list[dict] = []
    for r in by_customer.to_dict(orient="records"):
        rev = float(r.get("revenue") or 0)
        share = (rev / float(total) * 100.0) if total else 0.0
        out.append(
            {
                "customer": r.get("customer"),
                "customer_name": r.get("customer_name"),
                "revenue": rev,
                "revenue_share": round(share, 2),
            }
        )
    return out


def _analyze_operational_risk(company: str | None) -> dict:
    inventory_risks = _inventory_risks()
    supplier_performance = _supplier_performance(company)
    approval = _approval_time()
    process_risks = {
        "invoice_error_rate": _invoice_error_rate(),
        # Days, as before; the seconds and the sample behind it are beside it because a
        # figure of minutes would round to 0.0 days.
        "average_approval_time": approval["days"] if approval else None,
        "average_approval_seconds": approval["seconds"] if approval else None,
        "approval_sample": approval["n"] if approval else 0,
        "approval_basis": approval["basis"] if approval else None,
        # Not measured: no uptime or outage record exists on the site. Error Log is an error
        # trail, Scheduled Job Log has no failures and Downtime Entry is manufacturing workstations.
        "system_downtime_incidents": None,
    }

    return {
        "inventory_risks": inventory_risks,
        "supplier_performance": supplier_performance,
        "process_risks": process_risks,
        "top_inventory_risk": inventory_risks[0] if inventory_risks else None,
        "worst_supplier": max(
            supplier_performance,
            key=lambda x: x["reliability_risk_score"],
            default=None,
        ),
    }


def _approval_time() -> dict | None:
    """Average wait of a document in a workflow approval state, last ``HISTORY_MONTHS`` months.

    Source: completed ``Workflow Action`` rows (created when a document reaches a state that
    needs someone to act, completed when they do). Only states after the workflow's first
    one and before submission (``doc_status`` 0) count: the first state is the author
    working, and later ones (approved, cancelled) are not approvals. ``None`` when no
    workflow is active or no action completed in the window; that is "not measured", not 0.
    """
    approval_states: set[tuple[str, str]] = set()
    # Workflow definitions only classify states; the action rows below carry the permissions.
    wf, st = frappe.qb.DocType("Workflow"), frappe.qb.DocType("Workflow Document State")
    rows = (
        frappe.qb.from_(st)
        .join(wf)
        .on(st.parent == wf.name)
        .select(wf.name, wf.document_type, st.state, st.idx, st.doc_status)
        .where(wf.is_active == 1)
        .run(as_dict=True)
    )
    first: dict[str, int] = {}
    for r in rows:
        first[r.name] = min(first.get(r.name, r.idx), r.idx)
    for r in rows:
        if r.idx != first[r.name] and str(r.doc_status) == "0":
            approval_states.add((r.document_type, r.state))
    if not approval_states:
        return None

    wa = t("Workflow Action")
    done = wa.filter(wa.status == "Completed", wa.modified >= _months_ago(HISTORY_MONTHS))
    df = (
        done.group_by([done.reference_doctype, done.workflow_state])
        .aggregate(
            n=done.status.count(),
            # float64: DuckDB's epoch() keeps the fraction, which an int64 result column rejects
            seconds=(done.modified.epoch_seconds() - done.creation.epoch_seconds()).cast("float64").sum(),
        )
        .execute()
    )
    n = seconds = 0
    for r in df.to_dict(orient="records"):
        if (r["reference_doctype"], r["workflow_state"]) in approval_states:
            n += int(r["n"])
            seconds += float(r["seconds"] or 0)
    if not n:
        return None
    avg = seconds / n
    return {
        "seconds": round(avg, 1),
        "days": round(avg / 86400, 4),
        "n": n,
        "basis": (
            f"Mean time from a document reaching an approval state to the action on it, "
            f"{n} completed actions in the last {HISTORY_MONTHS} months"
        ),
    }


def _inventory_risks() -> list[dict]:
    """Per-item-group inventory risk. Ibis join of Item (filtered to
    stock items) and Bin (grouped), bucketed in Python on the small
    (<=20-row) result. ``stock_value`` comes straight off ``Bin`` --
    ERPNext's stock ledger already maintains it per warehouse/item
    (``actual_qty * valuation_rate``), so no extra join is needed.
    """
    item = t("Item")
    items = item.filter(item.is_stock_item == 1).select(item.name, item.item_group)
    bins = _active_bins()
    joined = items.join(bins, items.name == bins.item_code).select(
        items.name, items.item_group, bins.projected_qty, bins.stock_value
    )
    mutated = joined.mutate(stockout=joined.projected_qty.fill_null(0) <= 0)
    df = (
        mutated.group_by(mutated.item_group)
        .aggregate(
            total_items=mutated.count(),
            stockout_items=mutated.stockout.sum(),
            stock_value=mutated.stock_value.fill_null(0).sum(),
        )
        .execute()
    )
    out: list[dict] = []
    for r in df.to_dict(orient="records"):
        total = int(r.get("total_items") or 0)
        stockouts = int(r.get("stockout_items") or 0)
        ratio = (stockouts / total) if total else 0.0
        score = min(100.0, ratio * 100.0)
        out.append(
            {
                "item_group": r.get("item_group") or "Unknown",
                "total_items": total,
                "stockout_items": stockouts,
                "stock_value": float(r.get("stock_value") or 0),
                "stockout_risk_score": round(score, 1),
                "risk_category": _risk_category(score),
            }
        )
    return sorted(out, key=lambda x: (-x["stockout_items"], x["item_group"]))


def _supplier_performance(company: str | None) -> list[dict]:
    """Delivery reliability per supplier from Purchase Orders and their receipts.

    Delay = first submitted Purchase Receipt date minus the PO due date; a PO not
    yet received counts as late by its days past due, and one not yet due is left
    out (the same population the Procurement on-time rate uses). Purchase Invoice
    posting vs due date, used before, is the credit period and was always early.
    """
    from nakhoda.intelligence.permissions import permitted_companies

    # Direct qb reads apply no row permission: pin them to the companies this caller may see.
    allowed = permitted_companies(None)
    companies = [c for c in allowed if c == company] if company else allowed
    if not companies:
        return []
    po, supplier = frappe.qb.DocType("Purchase Order"), frappe.qb.DocType("Supplier")
    pri, pr = frappe.qb.DocType("Purchase Receipt Item"), frappe.qb.DocType("Purchase Receipt")
    receipt = (
        frappe.qb.from_(pri)
        .join(pr)
        .on((pr.name == pri.parent) & (pr.docstatus == 1))
        .select(pri.purchase_order, Min(pr.posting_date).as_("first_pr"))
        .groupby(pri.purchase_order)
    ).as_("r")
    submitted, today = po.docstatus == 1, CurDate()
    total_orders = Sum(Case().when(submitted, 1).else_(0))
    total_value = Sum(Case().when(submitted, po.base_grand_total).else_(0))
    measurable = (
        submitted
        & po.schedule_date.isnotnull()
        & (receipt.first_pr.isnotnull() | (po.schedule_date < today))
    )
    delay_days = CustomFunction("DATEDIFF", ["end", "start"])(Coalesce(receipt.first_pr, today), po.schedule_date)
    query = (
        frappe.qb.from_(po)
        .left_join(supplier)
        .on(supplier.name == po.supplier)
        .left_join(receipt)
        .on(receipt.purchase_order == po.name)
        .select(
            po.supplier,
            supplier.supplier_name,
            total_orders.as_("total_orders"),
            total_value.as_("total_value"),
            Avg(Case().when(measurable, delay_days)).as_("avg_delay_days"),
            Sum(Case().when(po.docstatus == 2, 1).else_(0)).as_("cancelled_orders"),
        )
        .where(po.docstatus.isin([1, 2]) & (po.transaction_date >= _months_ago(HISTORY_MONTHS)))
        .groupby(po.supplier, supplier.supplier_name)
        .having(total_orders > 5)
        .orderby(total_value, order=frappe.qb.desc)
        .limit(20)
    )
    query = query.where(po.company.isin(companies))
    rows = query.run(as_dict=True)
    out: list[dict] = []
    for r in rows:
        delay_avg = None if r.avg_delay_days is None else round(float(r.avg_delay_days), 1)
        cancel_rate = float(r.cancelled_orders or 0) / float((r.total_orders or 0) + (r.cancelled_orders or 0))
        score = min(100.0, max(0.0, delay_avg or 0.0) / 30.0 * 50.0 + cancel_rate * 50.0)
        out.append(
            {
                "supplier": r.supplier,
                "supplier_name": r.supplier_name or r.supplier,
                "total_orders": int(r.total_orders or 0),
                "total_value": float(r.total_value or 0),
                "avg_delay_days": delay_avg,
                "cancelled_orders": int(r.cancelled_orders or 0),
                "reliability_risk_score": round(score, 1),
                "risk_category": _risk_category(score),
            }
        )
    return out


def _analyze_compliance_risk(company: str | None) -> dict:
    from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence
    import nakhoda.intelligence.india_tax_intelligence.data as india_tax_data

    try:
        tax_intel = IndiaTaxIntelligence(period="fy")
        fy_start = str(tax_intel.fiscal_year["year_start_date"])
        today_str = datetime.now().strftime("%Y-%m-%d")

        if tax_intel.india_compliance_installed:
            filing = india_tax_data.get_filing_compliance(tax_intel, fy_start, today_str)
            einvoice = india_tax_data.get_einvoice_status(tax_intel, fy_start, today_str)
        else:
            filing = {"gstr1": {"status": "Not Available"}, "gstr3b": {"status": "Not Available"}}
            einvoice = {"coverage_pct": None, "pending_value": 0}
    except Exception:
        filing = {"gstr1": {"status": "Not Available"}, "gstr3b": {"status": "Not Available"}}
        einvoice = {"coverage_pct": None, "pending_value": 0}

    gst_status = {
        "gstr1_status": filing.get("gstr1", {}).get("status", "No Data"),
        "gstr1_overdue": filing.get("gstr1", {}).get("overdue", 0),
        "gstr3b_overdue": filing.get("gstr3b", {}).get("overdue", 0),
        "gstr1_latest_period": filing.get("gstr1", {}).get("latest_period", ""),
        "gstr3b_status": filing.get("gstr3b", {}).get("status", "No Data"),
        "gstr3b_latest_period": filing.get("gstr3b", {}).get("latest_period", ""),
        "einvoice_coverage_pct": einvoice.get("irn_coverage_pct"),
        "einvoice_coverage_target_pct": india_tax_data.EINVOICE_COMPLIANCE["coverage_target_pct"],
        "einvoice_pending_value": einvoice.get("pending_value", 0),
    }

    # Document completeness audit. Two table reads combined into one
    # Python result so the response shape stays a single array.
    document_audit = _document_audit(company)

    # GST/PAN registration: read from the Company master (not invented).
    # `get_cached_doc` does not itself check permissions -- gate explicitly,
    # since this endpoint's own entry check only requires Sales Invoice read
    # (see `nakhoda.api.intelligence.risk.risk_intelligence`), which said nothing about
    # Company. Without this a Sales-Invoice-only user could read another
    # company's GSTIN/PAN through the compliance tab.
    gstin, pan = "", ""
    if company and frappe.has_permission("Company", "read", doc=company):
        try:
            company_doc = frappe.get_cached_doc("Company", company)
            gstin = (company_doc.get("gstin") or "").strip()
            pan = (company_doc.get("pan") or "").strip()
        except Exception:
            pass
    licenses = [
        {
            "license_type": "GST Registration",
            "reference": gstin or "Not on file",
            "status": "Registered" if gstin else "Not Registered",
            "risk_level": "Low" if gstin else "High",
        },
        {
            "license_type": "PAN",
            "reference": pan or "Not on file",
            "status": "Registered" if pan else "Not Registered",
            "risk_level": "Low" if pan else "High",
        },
    ]

    compliance_issues: list[dict] = []
    for audit in document_audit:
        if audit["total_docs"] > 0:
            rate = audit["incomplete_docs"] / audit["total_docs"] * 100.0
            if rate > 5:
                compliance_issues.append(
                    {
                        "issue": f"High incomplete {audit['document_type']} rate",
                        "severity": "Medium" if rate < 20 else "High",
                        "rate": round(rate, 2),
                    }
                )
    for return_type, status_key in (("GSTR-1", "gstr1"), ("GSTR-3B", "gstr3b")):
        st = gst_status[f"{status_key}_status"]
        if st in ("Pending", "Overdue"):
            word = "overdue" if st == "Overdue" else "pending"
            compliance_issues.append(
                {"issue": f"{return_type} returns {word} for this fiscal year", "severity": "High", "rate": None}
            )
    if not gstin:
        compliance_issues.append(
            {"issue": "No GSTIN on file for this company", "severity": "High", "rate": None}
        )

    overall_score = min(100, len(compliance_issues) * 15)
    return {
        "gst_status": gst_status,
        "document_audit": document_audit,
        "licenses": licenses,
        "compliance_issues": compliance_issues,
        "overall_compliance_score": overall_score,
        "compliance_category": _risk_category(overall_score),
        "score_rule": "15 points per open compliance issue, capped at 100",
    }


def _document_audit(company: str | None) -> list[dict]:
    """Incomplete document counts for Sales Invoice and Purchase Invoice."""
    out: list[dict] = []

    si = t("Sales Invoice")
    si_q = company_filter(
        si.filter(si.docstatus == 1), company
    )
    si_total = int(si_q.count().execute())
    si_incomplete = int(
        si_q.filter((si.customer_name.isnull()) | (si.customer_name == ""))
        .count()
        .execute()
    )
    out.append(
        {
            "document_type": "Sales Invoice",
            "total_docs": si_total,
            "incomplete_docs": si_incomplete,
        }
    )

    pi = t("Purchase Invoice")
    pi_q = company_filter(pi.filter(pi.docstatus == 1), company)
    pi_total = int(pi_q.count().execute())
    pi_incomplete = int(
        pi_q.filter((pi.supplier_name.isnull()) | (pi.supplier_name == ""))
        .count()
        .execute()
    )
    out.append(
        {
            "document_type": "Purchase Invoice",
            "total_docs": pi_total,
            "incomplete_docs": pi_incomplete,
        }
    )

    return out


def _generate_predictive_analytics(company: str | None) -> dict:
    cash_forecast = _forecast_cash_flow(company)
    revenue_forecast = _forecast_revenue(company)
    payment_risk_forecast = _predict_payment_delays(company)
    anomalies = _detect_anomalies(company)
    early_warnings = _early_warnings(cash_forecast, company)

    return {
        "cash_flow_forecast": cash_forecast,
        "revenue_forecast": revenue_forecast,
        "payment_risk_forecast": payment_risk_forecast,
        "anomalies": anomalies,
        "anomalies_label": "Invoice-day anomalies",
        "anomalies_basis": "Daily scan: sales and purchase invoice days among the last 7 invoicing days more than 2 standard deviations from the last month's daily average. Not the ledger-entry ranking",
        "early_warnings": early_warnings,
        "forecast_confidence": None,  # No model performance tracking exists.
        "last_model_training": datetime.now().isoformat(),
    }


def _forecast_cash_flow(company: str | None) -> dict:
    """Moving-average cash forecast over the next 30 days: today's book cash
    balance plus the average daily net cash flow of the last 30 days of
    ledger activity (calendar days, so quiet days count as zero), trended by
    the last week's pace. Cash is Bank + Cash + Fixed Deposit, matching the
    Cash Position everywhere else. No sklearn / no Prophet."""
    import pandas as pd

    gl = gl_ledger(company)
    today = datetime.now().date()
    cutoff = _months_ago(6)
    df = (
        gl.filter(
            gl.account_type.isin(["Cash", "Bank"]) | gl.account_name.lower().like(FD_PREFIX + "%"),
            gl.posting_date >= cutoff,
            gl.posting_date <= today,
        )
        .select(
            posting_date=gl.posting_date,
            amount=gl.debit.fill_null(0) - gl.credit.fill_null(0),
        )
        .execute()
    )
    if df.empty or df["posting_date"].nunique() < 7:
        return {
            "status": "insufficient_data",
            "message": _("Need at least 7 days of cash flow data"),
        }

    df["posting_date"] = pd.to_datetime(df["posting_date"])
    daily = df.groupby("posting_date")["amount"].sum().astype(float)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max()), fill_value=0.0)
    values = daily.tolist()
    recent_avg = sum(values[-30:]) / min(30, len(values))
    weekly_avg = sum(values[-7:]) / min(7, len(values))
    trend = (weekly_avg - recent_avg) / abs(recent_avg) if recent_avg else 0.0

    forecast = []
    balance = _current_cash_position(company)
    opening = balance
    liquid_now = _liquid_cash_position(company)
    for i in range(1, 31):
        d = today + timedelta(days=i)
        balance += recent_avg * (1 + trend * (i / 30.0))
        # ±15 % of the movement so far, symmetric around the projected balance.
        band = abs(balance - opening) * 0.15
        forecast.append(
            {
                "ds": d.strftime("%Y-%m-%d"),
                "yhat": round(float(balance), 2),
                "yhat_lower": round(float(balance - band), 2),
                "yhat_upper": round(float(balance + band), 2),
            }
        )
    ending = forecast[-1]["yhat"]
    # Actual book cash for the last 30 days, walked back from today's balance by the
    # daily movement already read above, so the forecast starts where the line ends.
    history: list[dict] = []
    after = 0.0
    for ts, amount in reversed(list(daily.tail(30).items())):
        history.append({"ds": ts.strftime("%Y-%m-%d"), "balance": round(float(opening - after), 2)})
        after += float(amount)
    history.reverse()
    return {
        "status": "success",
        "forecast": forecast,
        "history": history,
        # The path starts from TOTAL cash (fixed deposits included); liquid cash is shown
        # beside it because the two differ by the whole fixed-deposit balance.
        "basis": "Total cash incl. fixed deposits, 30-day moving-average projection of ledger cash movement",
        "total_cash": round(opening, 2),
        "liquid_cash": round(liquid_now, 2),
        "fd_balance": round(opening - liquid_now, 2),
        "ending_total_cash": ending,
        "ending_liquid_cash": round(liquid_now + (ending - opening), 2),
        "liquid_basis": LIQUID_CASH_BASIS,
        "model_performance": {
            "method": "Moving Average",
            "periods": 30,
            "data_points": len(values),
            "trend": f"{trend * 100:.1f}%",
        },
    }


def _forecast_revenue(company: str | None) -> dict:
    """Trailing-30-calendar-day net revenue, in company base currency, returns netted."""
    si = t("Sales Invoice")
    today = datetime.now().date()
    start = today - timedelta(days=29)
    q = company_filter(
        si.filter(si.docstatus == 1, si.posting_date >= start, si.posting_date <= today), company
    )
    daily = q.group_by(si.posting_date).aggregate(revenue=si.base_net_total.fill_null(0).sum()).execute()
    if daily.empty:
        return {
            "status": "insufficient_data",
            "message": _("No submitted revenue in the trailing 30 days"),
        }

    by_date = {getdate(r["posting_date"]): float(r["revenue"] or 0) for r in daily.to_dict("records")}
    values = [by_date.get(start + timedelta(days=i), 0.0) for i in range(30)]
    recent_avg = sum(values) / 30
    weekly_avg = sum(values[-7:]) / 7
    trend = (weekly_avg - recent_avg) / recent_avg if recent_avg else 0.0

    forecast = []
    total_forecast = 0.0
    base_date = today
    for i in range(1, 31):
        d = base_date + timedelta(days=i)
        predicted = recent_avg * (1 + trend * (i / 30.0))
        forecast.append(
            {
                "ds": d.strftime("%Y-%m-%d"),
                "yhat": round(float(predicted), 2),
                "yhat_lower": round(float(predicted - abs(predicted) * 0.15), 2),
                "yhat_upper": round(float(predicted + abs(predicted) * 0.15), 2),
            }
        )
        total_forecast += float(predicted)
    history = [
        {"ds": (start + timedelta(days=i)).strftime("%Y-%m-%d"), "actual": round(v, 2)}
        for i, v in enumerate(values)
    ]
    return {
        "status": "success",
        "forecast": forecast,
        "history": history,
        "total_forecasted_revenue": round(total_forecast, 2),
        "model_performance": {
            "method": "Moving Average",
            "data_points": len(values),
            "trend": f"{trend * 100:.1f}%",
        },
    }


def _predict_payment_delays(company: str | None) -> dict:
    """Customers whose paid invoices have a high average days-to-pay."""
    si = t("Sales Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    q = with_paid_date(company_filter(
        si.filter(si.docstatus == 1, si.outstanding_amount == 0, si.posting_date >= cutoff),
        company,
    ))
    delay = ibis.ifelse(
        q.paid_date.isnull() | q.due_date.isnull(),
        ibis.null(),
        q.paid_date.delta(q.due_date.cast("date"), unit="day"),
    )
    df = (
        q.group_by(q.customer)
        .aggregate(
            avg_delay=delay.mean(),
            delay_stddev=delay.std(),
            payment_count=q.count(),
        )
        .execute()
    )
    df = df[df["payment_count"] > 5]
    high_risk = []
    market_delays: list[float] = []
    for r in df.to_dict(orient="records"):
        avg_delay = r.get("avg_delay")
        if avg_delay is None:
            continue
        market_delays.append(float(avg_delay))
        if avg_delay > 30:
            score = min(100.0, (avg_delay / 90.0) * 100.0)
            high_risk.append(
                {
                    "customer": r.get("customer"),
                    "avg_delay_days": round(float(avg_delay), 1),
                    "risk_score": round(score, 1),
                    "risk_category": _risk_category(score),
                }
            )
    high_risk.sort(key=lambda x: (-x["risk_score"], x["customer"]))
    high_risk = high_risk[:10]
    names = _display_names("Customer", "customer_name", [r["customer"] for r in high_risk])
    for r in high_risk:
        r["customer_name"] = names.get(r["customer"], r["customer"])
    return {
        "high_risk_customers": high_risk,
        "average_market_delay": (
            round(sum(market_delays) / len(market_delays), 1) if market_delays else 0.0
        ),
    }


def _detect_anomalies(company: str | None) -> list[dict]:
    """Revenue + expense anomalies via simple 2-sigma z-score on the
    daily aggregate, computed in Python on a ~30-row series."""
    anomalies: list[dict] = []

    si = t("Sales Invoice")
    cutoff = _months_ago(1)
    q = company_filter(
        si.filter(si.docstatus == 1, si.posting_date >= cutoff), company
    )
    rev_df = (
        q.mutate(d=si.posting_date)
        .group_by("d")
        .aggregate(daily_revenue=si.grand_total.sum())
        .order_by("d")
        .execute()
    )
    if not rev_df.empty:
        values = rev_df["daily_revenue"].astype(float).tolist()
        if len(values) >= 3:
            mean = sum(values) / len(values)
            std = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
            for d, v in zip(rev_df["d"].tolist()[-7:], values[-7:]):
                if std and abs(v - mean) > 2 * std:
                    pct = (abs(v - mean) / mean * 100.0) if mean else 0.0
                    anomalies.append(
                        {
                            "type": "revenue_anomaly",
                            "date": str(d),
                            "description": f"Revenue {v:,.0f} is {pct:.1f}% from average",
                            "severity": "medium" if abs(v - mean) < 3 * std else "high",
                            # The day's own revenue, not the deviation: the
                            # queue column is "how much is at stake", and the
                            # % gap is already in ``description``.
                            "amount": v,
                        }
                    )

    pi = t("Purchase Invoice")
    q = company_filter(
        pi.filter(pi.docstatus == 1, pi.posting_date >= cutoff), company
    )
    exp_df = (
        q.mutate(d=pi.posting_date)
        .group_by("d")
        .aggregate(daily_expenses=pi.grand_total.sum())
        .order_by("d")
        .execute()
    )
    if not exp_df.empty:
        values = exp_df["daily_expenses"].astype(float).tolist()
        if len(values) >= 3:
            mean = sum(values) / len(values)
            std = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
            for d, v in zip(exp_df["d"].tolist()[-7:], values[-7:]):
                if std and abs(v - mean) > 2 * std:
                    pct = (abs(v - mean) / mean * 100.0) if mean else 0.0
                    anomalies.append(
                        {
                            "type": "expense_anomaly",
                            "date": str(d),
                            "description": f"Expenses {v:,.0f} is {pct:.1f}% from average",
                            "severity": "medium" if abs(v - mean) < 3 * std else "high",
                            "amount": v,
                        }
                    )

    return anomalies[-20:]


def _early_warnings(cash_forecast: dict, company: str | None = None) -> list[dict]:
    warnings: list[dict] = []
    if cash_forecast and cash_forecast.get("status") == "success":
        forecast_list = cash_forecast.get("forecast", [])
        if forecast_list:
            future = forecast_list[-1].get("yhat", 0)
            if future < 500_000:
                warnings.append(
                    {
                        "type": "cash_flow",
                        "severity": "critical",
                        "title": "Cash Flow Warning",
                        "description": (
                            f"Forecast total cash incl. fixed deposits in 30 days: {_plain_money(future, _base_currency(company))}; "
                            f"liquid cash (fixed deposits excluded): {_plain_money(cash_forecast.get('ending_liquid_cash', 0), _base_currency(company))}"
                        ),
                        "timeframe": "Next 30 days",
                        "amount": float(future),
                    }
                )
    if datetime.now().month in (12, 1, 2):
        warnings.append(
            {
                "type": "seasonal",
                "severity": "medium",
                "title": "Seasonal Risk Period",
                "description": "Holiday season may affect cash flow and collections",
                "timeframe": "Dec to Feb",
            }
        )
    return warnings


def _gl_balance_for_account_types(
    account_types: list[str],
    company: str | None,
    *,
    include_fixed_deposits: bool = True,
    as_of=None,
) -> float:
    """Sum of (debit - credit) for leaf accounts of the given types.

    Fixed-deposit accounts count as cash, by name, the same way the Finance
    dashboard's total cash does; they are not typed Bank on this ledger.
    `include_fixed_deposits=False` gives liquid cash.
    """
    gl = gl_ledger(company)
    if as_of is not None:
        gl = gl.filter(gl.posting_date <= as_of)
    is_fd = gl.account_name.lower().like(FD_PREFIX + "%")
    match = gl.account_type.isin(account_types)
    if not include_fixed_deposits:
        match = match & ~is_fd
    elif "Cash" in account_types:
        match = match | is_fd
    net = gl.debit.fill_null(0) - gl.credit.fill_null(0)
    if account_types == ["Payable", "Tax"]:
        net = gl.credit.fill_null(0) - gl.debit.fill_null(0)
    val = gl.filter(match).aggregate(v=net.sum()).execute().iloc[0]["v"] or 0
    return float(val)


def _current_cash_position(company: str | None) -> float:
    """Total cash: bank + cash + fixed deposits (the forecast's starting balance)."""
    return _gl_balance_for_account_types(["Cash", "Bank"], company)


def _liquid_cash_position(company: str | None) -> float:
    """Spendable cash: bank + cash, fixed deposits excluded (Finance's liquid cash)."""
    return _gl_balance_for_account_types(["Cash", "Bank"], company, include_fixed_deposits=False)


def _liquid_cash_change(company: str | None) -> dict:
    """Liquid cash against the close of last month, as a percentage.

    Both balances are counted to the same cut-off (today vs the last day of last
    month): this ledger carries future-dated postings, and the headline figure
    includes them, so subtracting the headline from a dated balance would count
    them as growth. ``None`` when last month closed at about zero, where a
    percentage means nothing.
    """
    today = datetime.now().date()
    prior_end = today.replace(day=1) - timedelta(days=1)
    args = (["Cash", "Bank"], company)
    prior = _gl_balance_for_account_types(*args, include_fixed_deposits=False, as_of=prior_end)
    now = _gl_balance_for_account_types(*args, include_fixed_deposits=False, as_of=today)
    return {
        "liquid_cash_change_pct": round((now - prior) / abs(prior) * 100, 1) if abs(prior) >= 1 else None,
        "liquid_cash_change_basis": f"vs end of {prior_end.strftime('%Y-%m')}",
    }


def _active_bins():
    """Per-item Bin totals over *active* SKUs only -- the Inventory dashboard's
    definition (any non-zero actual/reserved/ordered qty), with its projected-stock
    stockout rule (projected_qty summed over warehouses). The item master
    holds hundreds of catalogue items that never carried stock; counting those
    as "stockouts" read 96.7% here against 56.2% on Inventory."""
    bin_ = t("Bin")
    active = bin_.filter((bin_.actual_qty != 0) | (bin_.reserved_qty != 0) | (bin_.ordered_qty != 0))
    return active.group_by(active.item_code).aggregate(
        actual_qty=active.actual_qty.sum(), projected_qty=active.projected_qty.sum(), stock_value=active.stock_value.sum()
    )


def _active_sku_count() -> int:
    item = t("Item")
    bins = _active_bins()
    joined = item.filter(item.is_stock_item == 1).join(bins, item.name == bins.item_code)
    return int(joined.count().execute())


def _stockout_count() -> int:
    """Active SKUs whose total projected quantity across every warehouse is <= 0. Bin is
    pre-aggregated per item, so each SKU is counted once."""
    item = t("Item")
    bins = _active_bins()
    joined = item.filter(item.is_stock_item == 1).join(bins, item.name == bins.item_code)
    return int(joined.filter(joined.projected_qty <= 0).count().execute())


def _top_supplier_share() -> float:
    """Top supplier's share of total purchase spend over the trailing
    ``HISTORY_MONTHS`` window, as a 0-100 percentage.

    Previously returned the raw top-supplier total with no denominator --
    a multi-hundred-thousand-currency-unit number consumed everywhere
    (``_aggregate_operational_risk``, the risk matrix) as if it were
    already a 0-100 percentage. That silently saturated operational risk
    to 100/Critical for any business with real purchase volume.
    """
    pi = t("Purchase Invoice")
    cutoff = _months_ago(HISTORY_MONTHS)
    q = pi.filter(pi.docstatus == 1, pi.posting_date >= cutoff)
    total = q.aggregate(v=pi.base_grand_total.sum()).execute().iloc[0]["v"] or 0
    if not total:
        return 0.0
    df = (
        q.group_by(pi.supplier)
        .aggregate(v=pi.base_grand_total.sum())
        .order_by([ibis.desc("v"), "supplier"])
        .limit(1)
        .execute()
    )
    if df.empty:
        return 0.0
    top = float(df.iloc[0]["v"] or 0)
    return round(min(100.0, top / float(total) * 100.0), 1)


def _invoice_error_rate() -> float:
    total = _scalar_count("Sales Invoice")
    cancelled = _scalar_count("Sales Invoice", filters={"docstatus": 2})
    if not total:
        return 0.0
    return cancelled / total * 100.0
