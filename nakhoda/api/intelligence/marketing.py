# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Marketing Intelligence API Endpoints.

Pure-Ibis rewrite of the marketing surface. Every aggregate compiles to one
SQL statement and runs inside MariaDB; the Python process only materialises
the final, already-aggregated result (a few dozen rows in the worst case).

The two-line ``from nakhoda.intelligence.utils import run`` import at the top of
``run_lambda`` calls does the same role the older hand-rolled
``try / except / return success-or-error`` block did for every endpoint
elsewhere: a single call, a single ``success()`` envelope, with
``frappe.PermissionError`` re-raised unchanged and any other exception
turned into a logged ``error()`` response. ``get_marketing_overview`` (the
full dashboard payload) is served from cache and recomputed by a background
job per period (``cached_run``); everything else here has no cache and no
background work.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict

import frappe
import ibis
from frappe import _

from nakhoda.intelligence.drilldown import permitted_count as _permitted_count
from nakhoda.intelligence.ibis_source import plain_money as _plain_money, t
from nakhoda.intelligence.shared_metrics import fmt_count
from nakhoda.intelligence.utils import cached_run, canonical_period, parse_custom_range, parse_detail_filters, run
from nakhoda.intelligence.user_names import full_names
from nakhoda.api.response import success


# ERPNext Lead.status values, ordered along the CRM funnel. `Lead.status` is
# ERPNext's own progression field, so it is the honest funnel source rather
# than a synthesised join across Lead/Opportunity/Quotation.
_LEAD_OPEN_STATUSES = ("Lead", "Open", "Inquiry", "Interested")
_LEAD_WON_STATUSES = ("Converted",)


def _period_start(period: str):
    """Resolve a period keyword to an inclusive start ``date`` (datetime.date).

    Returns a ``datetime.date`` rather than a string so Ibis can pass it
    through as a real bound parameter (verified against MySQL backend).
    """
    from frappe.utils import add_months

    custom = parse_custom_range(period)
    if custom:
        return custom[0].date()
    now = datetime.now()
    if period == "MTD":
        return now.replace(day=1).date()
    if period == "QTD":
        quarter_start = ((now.month - 1) // 3) * 3 + 1
        return now.replace(month=quarter_start, day=1).date()
    if period == "YTD":
        return now.replace(month=1, day=1).date()
    return add_months(now.date(), -12)


def _period_end(period: str):
    custom = parse_custom_range(period)
    return custom[1].date() if custom else datetime.now().date()


def _add_months_safe(date_obj, months: int):
    """Shift a date-like by months, returning a ``datetime.date``."""
    from frappe.utils import add_months

    return add_months(date_obj, months)


def _company_currency() -> str:
    """Resolve the company reporting currency for currency display."""
    company = frappe.defaults.get_user_default("Company")
    return (
        frappe.db.get_value("Company", company, "default_currency") if company else None
    ) or frappe.db.get_default("currency") or ""


@frappe.whitelist()
def source_metrics(period: str = "YTD") -> Dict[str, Any]:
    """Get lead source metrics including cost per lead."""
    # Whitelisted endpoints get no automatic doctype gate. Reads Lead
    # (leads/hot-leads/territory) and, via get_cost_per_lead ->
    # get_source_costs, GL Entry -- gate on both before touching either.
    frappe.has_permission("Lead", "read", throw=True)
    frappe.has_permission("GL Entry", "read", throw=True)

    from nakhoda.intelligence.marketing_source_metrics import (
        get_cost_per_lead,
        get_hot_leads_by_source,
        get_leads_by_source,
        get_territory_leads,
    )

    start_date, end_date = _period_start(period), _period_end(period)

    return success({
        "leads_by_source": get_leads_by_source(start_date, end_date),
        "hot_leads_by_source": get_hot_leads_by_source(start_date, end_date),
        "cost_per_lead": get_cost_per_lead(start_date, end_date),
        "territory_leads": get_territory_leads(start_date, end_date),
    })


@frappe.whitelist()
def cost_per_lead(period: str = "YTD") -> Dict[str, Any]:
    """Get cost per lead by source."""
    # Reads both Lead (leads_by_source) and GL Entry (source_costs).
    frappe.has_permission("Lead", "read", throw=True)
    frappe.has_permission("GL Entry", "read", throw=True)

    from nakhoda.intelligence.marketing_source_metrics import get_cost_per_lead

    start_date, end_date = _period_start(period), _period_end(period)

    return success(get_cost_per_lead(start_date, end_date))


@frappe.whitelist()
def territory_leads(period: str = "YTD") -> Dict[str, Any]:
    """Get lead count by territory."""
    frappe.has_permission("Lead", "read", throw=True)

    from nakhoda.intelligence.marketing_source_metrics import get_territory_leads

    start_date, end_date = _period_start(period), _period_end(period)

    return success(get_territory_leads(start_date, end_date))


def _build_marketing_funnel(
    lead_totals: dict,
    quote_totals: list,
    won: dict,
    won_value: float,
    total: int,
    converted: int,
    scope: str = "all time",
) -> list:
    """Build the 4-stage marketing funnel with conversion-from-prev rates.

    Pure function of already-fetched query results -- no I/O, unit-testable
    without a DB fixture.
    """
    lost = int(lead_totals.get("lost") or 0)
    at_opp = int(lead_totals.get("at_opportunity") or 0)
    at_quot = int(lead_totals.get("at_quotation") or 0)

    funnel = [
        {"label": _("Leads"), "count": total, "value": None},
        {
            "label": _("Reached Opportunity"),
            # All leads at Opportunity status or beyond (includes those whose
            # quote was later lost: they DID reach Opportunity).
            "count": at_opp + at_quot + converted + lost,
            "value": None,
        },
        {
            "label": _("Quoted"),
            # Lead-based: leads whose status reached Quotation or beyond.
            # doc_count carries the total quotation document count; it can
            # exceed the lead count when multiple quotes are raised per lead.
            "count": at_quot + converted + lost,
            "value": sum(float(r.get("value") or 0) for r in quote_totals),
            "count_basis": f"Leads that reached Quotation or beyond, {scope}",
            "doc_count": sum(int(r["count"] or 0) for r in quote_totals),
            "doc_count_basis": f"Quotation documents of every status, {scope}",
        },
        {
            "label": _("Ordered"),
            # Lead-based: leads converted to customers. doc_count carries the
            # ordered quotation document count (one customer can have multiple
            # ordered quotes).
            "count": converted,
            "count_basis": f"Leads converted to customers, {scope}",
            "value": won_value,
            "doc_count": int(won.get("count") or 0),
            "doc_count_basis": f"Quotations with status Ordered, {scope} (one lead can have several)",
        },
    ]
    # All four stages now count the same unit (distinct leads), so
    # conversion_from_prev is meaningful at every stage.
    _COMPARABLE_TO_PREV = {1, 2, 3}
    for i, stage in enumerate(funnel):
        prev = funnel[i - 1]["count"] if i in _COMPARABLE_TO_PREV else None
        stage["conversion_from_prev"] = (
            round(stage["count"] / prev * 100, 1) if prev else None
        )
    return funnel


def _generate_marketing_alerts(
    total: int,
    open_leads: int,
    expired_value: float,
    won_value: float,
    trend: list,
    source_rows: list,
    days_stale,
    currency: str | None = None,
) -> list:
    """Threshold-based alert generation. Pure function of already-fetched
    query results -- no I/O, unit-testable without a DB fixture.
    """
    alerts = []
    if total and open_leads / total > 0.5:
        alerts.append({
            "key": "intake",
            "severity": "high",
            "title": _("Funnel is bottlenecked at intake"),
            "description": _("{0} of {1} leads ({2}%) are still unqualified.").format(
                fmt_count(open_leads), fmt_count(total), round(open_leads / total * 100)
            ),
        })
    if expired_value > won_value and expired_value > 0:
        alerts.append({
            "key": "expiry",
            "severity": "critical",
            "title": _("Quotations are expiring unconverted"),
            "description": _("{0} expired versus {1} ordered in this period.").format(
                _plain_money(expired_value, currency),
                _plain_money(won_value, currency),
            ),
        })
    if len(trend) >= 4:
        recent = sum(int(r["leads"] or 0) for r in trend[-3:]) / 3
        earlier = sum(int(r["leads"] or 0) for r in trend[:3]) / 3
        if earlier > 0 and recent < earlier * 0.5:
            alerts.append({
                "key": "volume",
                "severity": "critical",
                "title": _("Lead volume has collapsed"),
                "description": _("Averaging {0} per month, down from {1}.").format(
                    round(recent, 1), round(earlier, 1)
                ),
            })
    # Share of ALL leads. `source_rows` is capped at the top 12 sources, so
    # summing it overstated the share (71% against a true 70.4%).
    concentration = max((int(r["leads"] or 0) for r in source_rows), default=0)
    if total and concentration / total > 0.6:
        top = max(source_rows, key=lambda r: int(r["leads"] or 0))
        alerts.append({
            "key": "concentration",
            "severity": "medium",
            "title": _("Lead supply is concentrated in one channel"),
            "description": _("{0} accounts for {1}% of all leads, so the pipeline depends on a single source.").format(
                top["source"], round(concentration / total * 100)
            ),
        })
    if days_stale is not None and days_stale > 60:
        alerts.insert(0, {
            "key": "stale",
            "severity": "critical",
            "title": _("CRM data is not being maintained"),
            "description": _("The most recent lead or quotation is {0} days old, so the latest weeks are missing from every figure on this page.").format(
                fmt_count(days_stale)
            ),
        })
    return alerts


@frappe.whitelist()
def get_marketing_overview(period: str = "YTD") -> Dict[str, Any]:
    """Marketing and CRM overview built from ERPNext's built-in CRM.

    Sources are the standard ERPNext doctypes: Lead, Opportunity and
    Quotation. The separate Frappe CRM app (`CRM Lead` / `CRM Deal`) is
    intentionally NOT read; on this site those tables are empty and
    ERPNext's CRM module holds the real records.

    Deliberately omitted, because the underlying data makes them vanity
    panels:
      * anything keyed on `Opportunity.opportunity_amount`, which is 0 for
        every row on this site. Pipeline value comes from
        Quotation.base_grand_total, which is populated.
      * campaign-level reporting, with a single Campaign record in
        existence.
    """
    # Whitelisted endpoints get no automatic doctype gate, so check
    # explicitly before reading any CRM data.
    frappe.has_permission("Lead", "read", throw=True)
    frappe.has_permission("Quotation", "read", throw=True)

    period = canonical_period(period)
    start = _period_start(period)
    return cached_run(
        lambda: run(lambda: _compute_marketing_overview(start, period), "Marketing overview"),
        # `:v4` retires payloads cached before `owner_performance` showed the owner's full name (`:v3`: territory and owner rankings carried every row).
        cache_key=f"insights_ml_marketing_overview:v4:{period}",
    )


def _fill_empty_months(rows: list) -> list:
    """Add `{"leads": 0, "converted": 0}` for every month with no leads between the first and last month present.

    GROUP BY returns only months that have leads, so a quiet month would otherwise be a gap in the
    chart and drop out of month-on-month and average figures. Months after the last lead are not invented.
    """
    if len(rows) < 2:
        return rows
    by_month = {r["month"]: r for r in rows}
    (y, m), (last_y, last_m) = (int(p) for p in rows[0]["month"].split("-")), (int(p) for p in rows[-1]["month"].split("-"))
    out = []
    while (y, m) <= (last_y, last_m):
        key = f"{y:04d}-{m:02d}"
        out.append(by_month.get(key) or {"month": key, "leads": 0, "converted": 0})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _compute_marketing_overview(start, period: str) -> Dict[str, Any]:
    """Ibis-backed computation of the marketing overview payload.

    All aggregates below compile to a single SQL statement each and run
    inside MariaDB; the Python process only ever touches a handful of
    aggregated rows. ``start`` is a ``datetime.date`` so Ibis binds it as
    a proper parameter.
    """
    # `source` was dropped from both doctypes' meta in favour of UTM
    # tracking (`utm_source`), but this site never adopted UTM: `utm_source`
    # is 0% populated across 3,660 leads / 4,383 quotations, while the
    # orphaned `source` column (still physically in the table -- Frappe
    # does not drop columns when a field is removed) is 97.8% / 94.9%
    # populated with real channel data (IndiaMart, Trade India, Google, ...).
    # `extra_columns` reads it back without weakening row-level permissions.
    lead = t("Lead", extra_columns=("source",))
    quote = t("Quotation", extra_columns=("source",))

    # Date comparison includes the entire last day, including late CRM activity.
    start_str = str(start)
    end = _period_end(period)
    end_str = str(end)

    # The window of equal length immediately before the period: what every
    # overview KPI is compared against.
    prior_end = start - timedelta(days=1)
    prior_start = start - (end - start + timedelta(days=1))

    lead_total = lead.filter(lead["docstatus"] < 2)
    lead_window = lead_total.filter(lead_total.creation.date().between(start, end))
    lead_totals = {
        "total": 0,
        "in_period": 0,
        "converted_in_period": 0,
        "prior_in_period": 0,
        "prior_converted": 0,
        "open_leads": 0,
        "at_opportunity": 0,
        "at_quotation": 0,
        "converted": 0,
        "lost": 0,
        "at_opportunity_in_period": 0,
        "at_quotation_in_period": 0,
        "lost_in_period": 0,
    }
    # Pull the individual aggregate components back out of the combined
    # aggregate ("total submitted leads", "how many entered this period",
    # etc.). Single-row df, so .iloc[0] is the only row; the defaults
    # above stand if the query somehow comes back empty.
    lead_total_df = (
        lead_total.aggregate(
            total=lead_total.count(),
            in_period=lead_total.count(where=lead_total.creation.date().between(start, end)),
            converted_in_period=lead_total.count(
                where=(lead_total.status == "Converted") & lead_total.creation.date().between(start, end)
            ),
            prior_in_period=lead_total.count(where=lead_total.creation.date().between(prior_start, prior_end)),
            prior_converted=lead_total.count(
                where=(lead_total.status == "Converted")
                & lead_total.creation.date().between(prior_start, prior_end)
            ),
            open_leads=(lead_total["status"].isin(_LEAD_OPEN_STATUSES).cast("int").sum()),
            at_opportunity=((lead_total["status"] == "Opportunity").cast("int").sum()),
            at_quotation=((lead_total["status"] == "Quotation").cast("int").sum()),
            converted=((lead_total["status"] == "Converted").cast("int").sum()),
            lost=((lead_total["status"] == "Lost Quotation").cast("int").sum()),
            at_opportunity_in_period=lead_total.count(
                where=(lead_total.status == "Opportunity") & lead_total.creation.date().between(start, end)
            ),
            at_quotation_in_period=lead_total.count(
                where=(lead_total.status == "Quotation") & lead_total.creation.date().between(start, end)
            ),
            lost_in_period=lead_total.count(
                where=(lead_total.status == "Lost Quotation") & lead_total.creation.date().between(start, end)
            ),
        ).execute()
    )
    if lead_total_df is not None and len(lead_total_df):
        r = lead_total_df.iloc[0]
        lead_totals = {
            "total": int(r.get("total") or 0),
            "in_period": int(r.get("in_period") or 0),
            "converted_in_period": int(r.get("converted_in_period") or 0),
            "prior_in_period": int(r.get("prior_in_period") or 0),
            "prior_converted": int(r.get("prior_converted") or 0),
            "open_leads": int(r.get("open_leads") or 0),
            "at_opportunity": int(r.get("at_opportunity") or 0),
            "at_quotation": int(r.get("at_quotation") or 0),
            "converted": int(r.get("converted") or 0),
            "lost": int(r.get("lost") or 0),
            "at_opportunity_in_period": int(r.get("at_opportunity_in_period") or 0),
            "at_quotation_in_period": int(r.get("at_quotation_in_period") or 0),
            "lost_in_period": int(r.get("lost_in_period") or 0),
        }

    # Open pipeline value is a CURRENT-STATE question: a Draft quotation is
    # live money regardless of when it was raised, so this is not period
    # filtered either. Period-scoped intake lives in `kpis.new_leads`.
    quote_total = quote.filter(quote["docstatus"] < 2)
    quote_totals_df = (
        quote_total
        .group_by(quote_total["status"].name("status"))
        .aggregate(
            count=quote_total.count(),
            value=quote_total["base_grand_total"].sum(),
            # Period-scoped totals ride the same scan (conditional aggregate)
            # instead of a second Quotation group_by.
            period_count=quote_total.count(where=quote_total.creation.date().between(start, end)),
            period_value=quote_total["base_grand_total"].sum(
                where=quote_total.creation.date().between(start, end)
            ),
            prior_value=quote_total["base_grand_total"].sum(
                where=quote_total.creation.date().between(prior_start, prior_end)
            ),
        )
        .execute()
    )
    quote_totals = []
    period_by_status: dict = {}
    if quote_totals_df is not None and len(quote_totals_df):
        for _i, r in quote_totals_df.iterrows():
            quote_totals.append({
                "status": r.get("status"),
                "count": int(r.get("count") or 0),
                "value": float(r.get("value") or 0),
            })
            period_by_status[str(r.get("status") or "")] = {
                "count": int(r.get("period_count") or 0),
                "value": float(r.get("period_value") or 0),
                "prior_value": float(r.get("prior_value") or 0),
            }

    # How current is the CRM at all? A dashboard over abandoned data must
    # say so rather than rendering a wall of confident zeros.
    freshness_df = (
        lead.aggregate(latest_lead=lead["creation"].max())
        .cross_join(
            quote.aggregate(latest_quotation=quote["creation"].max())
        )
        .execute()
    )
    latest_lead = None
    latest_quotation = None
    if freshness_df is not None and len(freshness_df):
        r = freshness_df.iloc[0]
        latest_lead = r.get("latest_lead")
        latest_quotation = r.get("latest_quotation")

    from frappe.utils import date_diff, nowdate

    latest = max([d for d in (latest_lead, latest_quotation) if d], default=None)
    days_stale = date_diff(nowdate(), latest.date()) if latest else None
    by_status = {r["status"]: r for r in quote_totals}
    won = by_status.get("Ordered", {})   # all-time count kept for funnel doc_count
    draft = by_status.get("Draft", {})
    open_value = float(draft.get("value") or 0)   # all-time: live Draft is actionable regardless of age

    # Period-scoped KPI financials: won/expired/win-rate should reflect the
    # period the user chose. open_value stays all-time (a Draft quote is live
    # pipeline whether it was raised yesterday or a year ago).
    won_value = float(period_by_status.get("Ordered", {}).get("value") or 0)
    # Period-scoped won COUNT -- used as the drill-down denominator so the
    # "X orders" sublabel next to won_value and the drill total both reflect
    # the same window (audit fix 2026-10-26: all-time count was shown next to
    # a period-scoped value, making 271 TTM orders appear as 585).
    period_won_count = int(period_by_status.get("Ordered", {}).get("count") or 0)
    expired_value = float(period_by_status.get("Expired", {}).get("value") or 0)
    decided_value = won_value + expired_value + float(
        period_by_status.get("Lost", {}).get("value") or 0
    )

    # ── Source performance. The one panel that answers "which channel ──
    #    actually earns money", not just which one is loudest. ─────────────
    lead_source = lead_window
    quote_source = quote_total.filter(quote_total.creation.date().between(start, end))
    source_label = (
        ibis.cases(
            (lead_source["source"].notnull() & (lead_source["source"] != ""), lead_source["source"]),
            else_="Unattributed",
        )
    ).name("source")

    source_rows_df = (
        lead_source
        .group_by(source_label)
        .aggregate(
            leads=lead_source.count(),
            converted=((lead_source["status"] == "Converted").cast("int").sum()),
        )
        .order_by([ibis.desc("leads"), "source"])
        .limit(12)
        .execute()
    )
    source_rows = []
    if source_rows_df is not None and len(source_rows_df):
        for _i, r in source_rows_df.iterrows():
            source_rows.append({
                "source": r.get("source") or "Unattributed",
                "leads": int(r.get("leads") or 0),
                "converted": int(r.get("converted") or 0),
            })

    quote_source_label = (
        ibis.cases(
            (quote_source["source"].notnull() & (quote_source["source"] != ""), quote_source["source"]),
            else_="Unattributed",
        )
    ).name("source")

    quote_by_source_df = (
        quote_source
        .group_by(quote_source_label)
        .aggregate(
            quotations=quote_source.count(),
            quoted_value=quote_source["base_grand_total"].sum(),
            won_value=(
                ibis.cases(
                    (quote_source["status"] == "Ordered", quote_source["base_grand_total"]),
                    else_=0,
                ).sum()
            ),
        )
        .execute()
    )
    quote_by_source = []
    if quote_by_source_df is not None and len(quote_by_source_df):
        for _i, r in quote_by_source_df.iterrows():
            quote_by_source.append({
                "source": r.get("source") or "Unattributed",
                "quotations": int(r.get("quotations") or 0),
                "quoted_value": float(r.get("quoted_value") or 0),
                "won_value": float(r.get("won_value") or 0),
            })

    quote_map = {r["source"]: r for r in quote_by_source}
    for row in source_rows:
        q = quote_map.get(row["source"], {})
        leads = int(row["leads"] or 0)
        row["quotations"] = int(q.get("quotations") or 0)
        row["quoted_value"] = float(q.get("quoted_value") or 0)
        row["won_value"] = float(q.get("won_value") or 0)
        row["conversion_rate"] = round(int(row["converted"] or 0) / leads * 100, 1) if leads else None
        row["value_per_lead"] = round(row["won_value"] / leads, 2) if leads else None

    # ── Trend. Answers "what changed". ────────────────────────────────────
    trend_start = _add_months_safe(start, -12)
    # The chart needs a prior-year month for each month it draws, so the series reaches back at
    # least 36 months from the period end. The alerts and the summary keep the 12-months-before-start window.
    lead_trend = lead_total.filter(
        lead_total.creation.date().between(min(trend_start, _add_months_safe(end, -36)), end)
    )
    period_expr = lead_trend["creation"].strftime("%Y-%m")
    trend_df = (
        lead_trend
        .group_by(period_expr.name("month"))
        .aggregate(
            leads=lead_trend.count(),
            converted=((lead_trend["status"] == "Converted").cast("int").sum()),
        )
        .order_by("month")
        .execute()
    )
    trend_all = []
    if trend_df is not None and len(trend_df):
        for _i, r in trend_df.iterrows():
            trend_all.append({
                "month": str(r.get("month") or ""),
                "leads": int(r.get("leads") or 0),
                "converted": int(r.get("converted") or 0),
            })
    trend_all = _fill_empty_months(trend_all)
    trend_window_start = trend_start.strftime("%Y-%m")
    trend = [r for r in trend_all if r["month"] >= trend_window_start]

    # ISO 8601 everywhere: the page prints these labels as they arrive.
    def _month_label_day(d: str) -> str:
        return str(d)[:10]

    def _month_label(m: str) -> str:
        return m

    def _span(rows: list) -> dict:
        return {
            "leads": sum(r["leads"] for r in rows),
            "label": f"{_month_label(rows[0]['month'])}..{_month_label(rows[-1]['month'])}" if rows else None,
        }

    peak = max(trend, key=lambda r: r["leads"]) if trend else None
    trend_summary = {
        # One peak for the tile and the verdict; `label` is ready-to-print so the page needs no date parsing.
        "peak_month": {**peak, "label": _month_label(peak["month"])} if peak and peak["leads"] else None,
        "last_12_months": _span(trend[-12:]) if len(trend) >= 12 else None,
        "prior_12_months": _span(trend[-24:-12]) if len(trend) >= 24 else None,
        "basis": "Calendar months of lead creation: the 12 months before the period start through the latest month with data. Differs from kpis.new_leads, which counts the selected period only",
    }

    prior_leads = lead_totals["prior_in_period"]
    period_comparison = {
        "current": {
            "leads": lead_totals["in_period"],
            "label": f"{_month_label_day(start_str)}..{_month_label_day(end_str)}",
        },
        "prior": {
            "leads": prior_leads,
            "label": f"{_month_label_day(str(prior_start))}..{_month_label_day(str(prior_end))}",
        },
        "change_pct": round((lead_totals["in_period"] / prior_leads - 1) * 100, 1) if prior_leads else None,
    }
    change = period_comparison["change_pct"]
    if change is None:
        period_comparison["takeaway"] = _("No prior-period leads for comparison")
    else:
        period_comparison["takeaway"] = _("Lead intake changed {0}% versus {1}").format(
            f"{change:+g}", period_comparison["prior"]["label"]
        )

    pipeline_df = (
        lead_total
        .group_by(
            ibis.cases(
                (lead_total["status"].notnull() & (lead_total["status"] != ""), lead_total["status"]),
                else_="Unset",
            ).name("status")
        )
        .aggregate(count=lead_total.count())
        .order_by([ibis.desc("count"), "status"])
        .execute()
    )
    pipeline = []
    if pipeline_df is not None and len(pipeline_df):
        for _i, r in pipeline_df.iterrows():
            pipeline.append({
                "status": r.get("status") or "Unset",
                "count": int(r.get("count") or 0),
            })

    territory_df = (
        lead_window
        .group_by(
            ibis.cases(
                (lead_window["territory"].notnull() & (lead_window["territory"] != ""), lead_window["territory"]),
                else_="Unassigned",
            ).name("territory")
        )
        .aggregate(
            leads=lead_window.count(),
            converted=((lead_window["status"] == "Converted").cast("int").sum()),
        )
        .order_by([ibis.desc("leads"), "territory"])
        .execute()
    )
    territory = []
    if territory_df is not None and len(territory_df):
        for _i, r in territory_df.iterrows():
            territory.append({
                "territory": r.get("territory") or "Unassigned",
                "leads": int(r.get("leads") or 0),
                "converted": int(r.get("converted") or 0),
            })

    owner_df = (
        lead_window
        .group_by(
            ibis.cases(
                (lead_window["lead_owner"].notnull() & (lead_window["lead_owner"] != ""), lead_window["lead_owner"]),
                else_="Unassigned",
            ).name("owner")
        )
        .aggregate(
            leads=lead_window.count(),
            converted=((lead_window["status"] == "Converted").cast("int").sum()),
        )
        .order_by([ibis.desc("leads"), "owner"])
        .execute()
    )
    owners = []
    if owner_df is not None and len(owner_df):
        owner_names = full_names(owner_df["owner"].tolist())
        for _i, r in owner_df.iterrows():
            leads = int(r.get("leads") or 0)
            owner_id = r.get("owner") or "Unassigned"
            owners.append({
                "owner": owner_names.get(owner_id, owner_id),
                "owner_id": owner_id,
                "leads": leads,
                "converted": int(r.get("converted") or 0),
                "conversion_rate": round(int(r.get("converted") or 0) / leads * 100, 1) if leads else None,
            })
        owners.sort(key=lambda o: (-o["leads"], o["owner"].lower()))

    total = int(lead_totals["total"] or 0)
    converted = int(lead_totals["converted"] or 0)
    open_leads = int(lead_totals["open_leads"] or 0)

    # The funnel follows the selected period: leads created in it, by the stage they have reached.
    funnel = _build_marketing_funnel(
        {
            "lost": lead_totals["lost_in_period"],
            "at_opportunity": lead_totals["at_opportunity_in_period"],
            "at_quotation": lead_totals["at_quotation_in_period"],
        },
        [{"count": v["count"], "value": v["value"]} for v in period_by_status.values()],
        {"count": period_won_count},
        won_value,
        int(lead_totals["in_period"] or 0),
        int(lead_totals["converted_in_period"] or 0),
        scope="in the selected period",
    )
    currency = _company_currency()
    alerts = _generate_marketing_alerts(
        total, open_leads, expired_value, won_value, trend, source_rows, days_stale,
        currency,
    )

    period_leads = int(lead_totals["in_period"] or 0)

    def _change(current, prior):
        """Signed % change against the prior window; None without a non-zero prior figure."""
        return round((current / prior - 1) * 100, 1) if current is not None and prior else None

    def _pp(current, prior):
        """Percentage-point difference of two ratios; a % change of a % is not a variance."""
        return round(current - prior, 1) if current is not None and prior is not None else None

    def _prior_value(status: str) -> float:
        return float(period_by_status.get(status, {}).get("prior_value") or 0)

    period_conversion = (
        lead_totals.get("converted_in_period", 0) / period_leads * 100 if period_leads else None
    )
    prior_conversion = lead_totals["prior_converted"] / prior_leads * 100 if prior_leads else None
    prior_won = _prior_value("Ordered")
    prior_decided = prior_won + _prior_value("Expired") + _prior_value("Lost")
    win_rate = won_value / decided_value * 100 if decided_value else None
    prior_win_rate = prior_won / prior_decided * 100 if prior_decided else None

    return {
        "period": period,
        "currency": currency,
        "data_freshness": {
            "latest_activity": str(latest) if latest else None,
            "days_stale": days_stale,
        },
        "kpis": {
            "total_leads": total,
            "new_leads": period_leads,
            "period_label": period_comparison["current"]["label"],
            "new_leads_basis": "Leads created within the selected start and end dates",
            "period_conversion_rate": round(
                lead_totals.get("converted_in_period", 0) / period_leads * 100, 1
            ) if period_leads else None,
            "open_leads": open_leads,
            "converted_leads": converted,
            "converted_leads_basis": "Leads converted to customers, all time",
            "lead_conversion_rate": round(converted / total * 100, 1) if total else None,
            "open_quote_value": open_value,
            "won_value": won_value,
            "period_won_count": period_won_count,
            "period_won_count_basis": "Quotations with status Ordered in the selected period (the funnel Ordered doc_count)",
            "expired_value": expired_value,
            "win_rate_by_value": round(won_value / decided_value * 100, 1) if decided_value else None,
        },
        "kpi_deltas": {
            "new_leads": period_comparison["change_pct"],
            "conversion_rate": _pp(period_conversion, prior_conversion),
            "won_value": _change(won_value, prior_won),
            "win_rate_by_value": _pp(win_rate, prior_win_rate),
        },
        # Unit of each kpi_deltas entry: relative % change, or percentage points for ratios.
        "kpi_delta_units": {
            "new_leads": "%",
            "conversion_rate": "pp",
            "won_value": "%",
            "win_rate_by_value": "pp",
        },
        "period_start": start_str,
        "period_end": end_str,
        "period_comparison": period_comparison,
        "funnel": funnel,
        "source_performance": source_rows,
        "lead_trend": trend_all,
        "lead_trend_window_start": trend_window_start,
        "trend_summary": trend_summary,
        "pipeline_by_status": pipeline,
        "territory_performance": territory,
        "owner_performance": owners,
        "alerts": alerts,
    }


@frappe.whitelist()
def get_crm_detail(metric: str, filters: str) -> dict:
    f, page = parse_detail_filters(filters)
    page_size = 50
    start = (page - 1) * page_size

    if metric == "leads":
        frappe.has_permission("Lead", throw=True)
        db_filters = {"docstatus": 0}
        # Optional context filter from the funnel ("Reached Opportunity" ->
        # a list of statuses) or the "Where leads are sitting" status table
        # (a single status). Matches Frappe's own filter-tuple convention.
        status = f.get("status")
        if status:
            db_filters["status"] = ("in", status) if isinstance(status, list) else status
        # The funnel counts leads created in the selected period; the same bounds make the drill reconcile.
        if f.get("creation_from") and f.get("creation_to"):
            db_filters["creation"] = ("between", [f["creation_from"], f["creation_to"]])
        rows = frappe.get_list(
            "Lead",
            filters=db_filters,
            # `source` is not in Lead's current meta (see
            # `_compute_marketing_overview`), so `get_list` silently drops it
            # instead of erroring -- fetch it separately below, scoped to
            # just the already-permitted rows on this page.
            fields=["name", "lead_name", "company_name", "status", "lead_owner", "creation"],
            start=start, page_length=page_size, order_by="creation desc",
            ignore_permissions=False,
        )
        if rows:
            Lead = frappe.qb.DocType("Lead")
            names = [r["name"] for r in rows]
            source_rows = (
                frappe.qb.from_(Lead)
                .select(Lead.name, Lead.source)
                .where(Lead.name.isin(names))
                .run(as_dict=False)
            )
            source_by_name = dict(source_rows)
            for r in rows:
                r["source"] = source_by_name.get(r["name"]) or ""
            owner_names = full_names(r.get("lead_owner") for r in rows)
            for r in rows:
                r["lead_owner_id"] = r.get("lead_owner") or ""
                r["lead_owner"] = owner_names.get(r["lead_owner_id"], "")
        return {
            "columns": [
                {"label": "Lead", "fieldname": "name", "fieldtype": "Link", "options": "Lead"},
                {"label": "Name", "fieldname": "lead_name", "fieldtype": "Data"},
                {"label": "Company", "fieldname": "company_name", "fieldtype": "Data"},
                {"label": "Status", "fieldname": "status", "fieldtype": "Data"},
                {"label": "Source", "fieldname": "source", "fieldtype": "Data"},
                {"label": "Owner", "fieldname": "lead_owner", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": _permitted_count("Lead", db_filters),
        }

    if metric == "opportunities":
        frappe.has_permission("Opportunity", throw=True)
        db_filters = {"docstatus": 0, "status": ("not in", ["Closed", "Lost"])}
        rows = frappe.get_list(
            "Opportunity",
            filters=db_filters,
            fields=["name", "opportunity_from", "party_name", "opportunity_amount", "expected_closing", "status", "sales_stage"],
            start=start, page_length=page_size, order_by="expected_closing asc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": "Opportunity", "fieldname": "name", "fieldtype": "Link", "options": "Opportunity"},
                {"label": "From", "fieldname": "party_name", "fieldtype": "Data"},
                {"label": "Amount", "fieldname": "opportunity_amount", "fieldtype": "Currency"},
                {"label": "Closing", "fieldname": "expected_closing", "fieldtype": "Date"},
                {"label": "Stage", "fieldname": "sales_stage", "fieldtype": "Data"},
                {"label": "Status", "fieldname": "status", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": _permitted_count("Opportunity", db_filters),
        }

    if metric == "lost_opportunities":
        frappe.has_permission("Opportunity", throw=True)
        db_filters = {"docstatus": 0, "status": "Lost"}
        rows = frappe.get_list(
            "Opportunity",
            filters=db_filters,
            fields=["name", "party_name", "opportunity_amount", "lost_reasons", "modified"],
            start=start, page_length=page_size, order_by="modified desc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": "Opportunity", "fieldname": "name", "fieldtype": "Link", "options": "Opportunity"},
                {"label": "From", "fieldname": "party_name", "fieldtype": "Data"},
                {"label": "Amount", "fieldname": "opportunity_amount", "fieldtype": "Currency"},
                {"label": "Date", "fieldname": "modified", "fieldtype": "Date"},
            ],
            "rows": rows,
            "total": _permitted_count("Opportunity", db_filters),
        }

    if metric == "quotations":
        # Gap fix 2026-08-17: the funnel's "Quoted" / "Ordered" stages had
        # no drill-down at all. Mirrors `quote_total` in
        # `_compute_marketing_overview`: docstatus < 2 (Draft + Submitted,
        # excludes Cancelled), not period-filtered -- same population the
        # funnel counts, so the drill-down total matches the stage number.
        # creation_from (optional): when the caller passes the period start date
        # (e.g. the "Won (ordered)" KPI row whose value is period-scoped), the
        # drill is restricted to the same window so the money total reconciles.
        # Draft (Open pipeline) rows do NOT pass creation_from: an open quote is
        # live pipeline regardless of when it was raised (all-time is intentional).
        frappe.has_permission("Quotation", throw=True)
        db_filters = {"docstatus": ("<", 2)}
        status = f.get("status")
        if status:
            db_filters["status"] = ("in", status) if isinstance(status, list) else status
        creation_from = f.get("creation_from")
        if creation_from:
            db_filters["creation"] = (">=", creation_from)
        rows = frappe.get_list(
            "Quotation",
            filters=db_filters,
            fields=["name", "party_name", "status", "transaction_date", "base_grand_total"],
            start=start, page_length=page_size, order_by="transaction_date desc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": "Quotation", "fieldname": "name", "fieldtype": "Link", "options": "Quotation"},
                {"label": "Party", "fieldname": "party_name", "fieldtype": "Data"},
                {"label": "Status", "fieldname": "status", "fieldtype": "Data"},
                {"label": "Date", "fieldname": "transaction_date", "fieldtype": "Date"},
                {"label": "Amount", "fieldname": "base_grand_total", "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": _permitted_count("Quotation", db_filters),
        }

    frappe.throw(_("Unknown metric: {0}").format(metric), frappe.ValidationError)
