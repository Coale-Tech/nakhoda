# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""India Tax Intelligence API — GST, ITC, TDS, e-Invoice, e-Waybill, HSN, compliance.

Pure-Ibis: every endpoint returns the same shape the legacy
`tax_intelligence` model emitted, with no model training and no fork into
RQ. The full `tax_intelligence` payload is served from cache and recomputed
by a background job per period; the slices below compute per call.

The company is chosen from the ones the caller may see (`company` argument,
else their default, else every company they may see) -- never the site's
Global Defaults company. Every direct query-builder read below filters on
`permitted_companies`.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Coalesce, Count, NullIf, Sum, Trim
from typing import Any, Dict

from nakhoda.api.response import success, error
from nakhoda.intelligence.permissions import permitted_companies
from nakhoda.intelligence.user_names import full_names
from nakhoda.intelligence.utils import cached_run, parse_detail_filters, run


# `period` is one of `3m` / `6m` / `12m` / `fy`, or a `custom:<start>:<end>`
# range (see `nakhoda.intelligence.utils.parse_custom_range`), and is resolved
# inside the model. Anything else -- including an unset value -- coerces to
# `fy`; see `_coerce_period`. `date_filter` is a different endpoint family's
# param name (see `nakhoda.intelligence.utils.parse_date_filter`) and is not
# accepted here.
_PERIOD_KEYS = ("3m", "6m", "12m", "fy")

# The DocType each drill-down metric reads; an unknown metric is checked
# against the ledger (what the section endpoints need) before it is rejected.
_METRIC_DOCTYPE = {
    "tax_invoices": "Sales Invoice",
    "irn_missing": "Sales Invoice",
    "ewaybill_pending": "Sales Invoice",
    "reconciliation_unactioned": "GST Inward Supply",
    "itc_at_risk": "GST Inward Supply",
    "action_queue": "JKM Action",
    "legal_cases": "JKM Tax Legal Case",
    "tds_suppliers_no_pan": "Purchase Invoice",
}


def _coerce_period(period: str | None) -> str:
    if not period:
        return "fy"
    p = str(period).strip().lower()
    if p in _PERIOD_KEYS:
        return p
    from nakhoda.intelligence.utils import parse_custom_range
    return p if parse_custom_range(p) else "fy"


def _compute(period: str, company: str | None = None) -> Dict[str, Any]:
    """Single synchronous compute. Returns the full payload."""
    from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence
    return IndiaTaxIntelligence(
        period=period, filters={"company": company} if company else None
    ).train()


def _section(period: str, key: str, default, company: str | None = None):
    payload = _compute(period, company)
    return payload.get(key, default if default is not None else {})


# ── Primary endpoint ──────────────────────────────────────────────────────────

@frappe.whitelist()
def tax_intelligence(refresh: bool = False, period: str = "fy", company: str | None = None) -> Dict[str, Any]:
    """Full India tax intelligence: GST, ITC, TDS, e-Invoice, filing, reconciliation.

    `period` is one of `3m` / `6m` / `12m` / `fy` and selects the reporting
    window. `company` narrows it to one company the caller may see. `refresh`
    queues a recompute and keeps serving the payload it already has. Served
    from cache, recomputed in the background per period -- see
    `nakhoda.intelligence.utils.cached_run`.
    """
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        # Raises PermissionError for a company the caller may not see, before
        # anything is queued under their name.
        permitted_companies({"company": company})
        coerced = _coerce_period(period)
        return cached_run(
            lambda: run(lambda: _compute(coerced, company), "Tax intelligence"),
            # `:v2` retires payloads cached before the action board and legal register showed full names (they held the user's email).
            cache_key=f"insights_ml_tax_intelligence:v2:{coerced}:{company or ''}",
        )
    except (frappe.PermissionError, frappe.ServiceUnavailableError):
        raise
    except Exception as e:
        return error("Failed to load tax intelligence", exc=e)


# ── Supplementary section endpoints ──────────────────────────────────────────

@frappe.whitelist()
def gst_summary(period: str = "fy", company: str | None = None) -> Dict[str, Any]:
    """Monthly CGST / SGST / IGST output-tax summary."""
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        return success(_section(_coerce_period(period), "gst_summary", [], company))
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error("Failed to load GST summary", exc=e)


@frappe.whitelist()
def itc_health(period: str = "fy", company: str | None = None) -> Dict[str, Any]:
    """ITC availability, claims, ineligible credits and utilisation %."""
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        return success(_section(_coerce_period(period), "itc_health", {}, company))
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error("Failed to load ITC health", exc=e)


@frappe.whitelist()
def tds_summary(period: str = "fy", company: str | None = None) -> Dict[str, Any]:
    """TDS payable by section, total payable, receivable, net position."""
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        return success(_section(_coerce_period(period), "tds_summary", {}, company))
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error("Failed to load TDS summary", exc=e)


@frappe.whitelist()
def get_tax_detail(metric: str, filters: str) -> dict:
    """Row-level detail behind a tax metric, for the drill-down panel.

    Kept on the same dotted path (`nakhoda.api.intelligence.tax.get_tax_detail`)
    because the Tax Intelligence dashboard's drill-down opens this URL
    directly. The handler reads Sales Invoice rows in the period of the
    dashboard view, optionally filtered to a single HSN code. Built with
    `frappe.qb`; values are bound parameters, not interpolated SQL.
    """
    # Permission first, before the filters are parsed or the metric is
    # recognised: a caller who may not read the DocType learns nothing else.
    detail_doctype = _METRIC_DOCTYPE.get(metric, "GL Entry")
    frappe.has_permission(detail_doctype, "read", throw=True)

    f, page = parse_detail_filters(filters)
    page_size = 50
    start = (page - 1) * page_size
    # Raises PermissionError for a company the caller may not see; otherwise
    # the chosen company, or every company they may see. Never unfiltered.
    companies = permitted_companies(f)
    hsn_code = f.get("hsn_code")
    period = _coerce_period(f.get("period") or "fy")

    if metric == "tax_invoices":
        from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence
        win = IndiaTaxIntelligence(period=period, filters=f)._window()

        SI = frappe.qb.DocType("Sales Invoice")
        SII = frappe.qb.DocType("Sales Invoice Item")
        query = (
            frappe.qb.from_(SI)
            .select(
                SI.name,
                SI.customer,
                SI.posting_date,
                SI.base_grand_total.as_("grand_total"),
                SI.base_total_taxes_and_charges.as_("total_taxes_and_charges"),
            )
            .where(
                (SI.docstatus == 1)
                & (SI.total_taxes_and_charges > 0)
                & (SI.posting_date.between(win.get("start"), win.get("end")))
                & SI.company.isin(companies)
            )
        )
        if hsn_code:
            hsn_subquery = (
                frappe.qb.from_(SII)
                .select(SII.parent)
                .where((SII.parent == SI.name) & (SII.gst_hsn_code == hsn_code))
            )
            query = query.where(SI.name.isin(hsn_subquery))

        rows = (
            query.orderby(SI.posting_date, order=frappe.qb.desc)
            .orderby(SI.name, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)

        return {
            "columns": [
                {"label": _("Invoice"), "fieldname": "name", "fieldtype": "Link",
                 "options": "Sales Invoice"},
                {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link",
                 "options": "Customer"},
                {"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date"},
                {"label": _("Grand Total"), "fieldname": "grand_total", "fieldtype": "Currency"},
                {"label": _("Tax Amount"), "fieldname": "total_taxes_and_charges",
                 "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": total,
        }

    if metric == "irn_missing":
        needs_irn_categories = [
            "Registered Regular", "Registered Composition",
            "SEZ supply with payment of tax", "SEZ supply without payment of tax",
            "Deemed Export", "Overseas", "SEZ",
        ]

        from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence
        win = IndiaTaxIntelligence(period=period, filters=f)._window()

        SI = frappe.qb.DocType("Sales Invoice")
        query = (
            frappe.qb.from_(SI)
            .select(SI.name, SI.customer, SI.posting_date, SI.gst_category, SI.base_grand_total.as_("grand_total"))
            .where(
                (SI.docstatus == 1)
                & SI.gst_category.isin(needs_irn_categories)
                & ((SI.irn.isnull()) | (SI.irn == ""))
                & SI.posting_date.between(win.get("start"), win.get("end"))
                & SI.company.isin(companies)
            )
        )

        rows = (
            query.orderby(SI.posting_date, order=frappe.qb.desc)
            .orderby(SI.name, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)

        return {
            "columns": [
                {"label": _("Invoice"), "fieldname": "name", "fieldtype": "Link",
                 "options": "Sales Invoice"},
                {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link",
                 "options": "Customer"},
                {"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date"},
                {"label": _("GST Category"), "fieldname": "gst_category", "fieldtype": "Data"},
                {"label": _("Grand Total"), "fieldname": "grand_total", "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": total,
        }

    if metric == "ewaybill_pending":
        from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence
        win = IndiaTaxIntelligence(period=period, filters=f)._window()

        SI = frappe.qb.DocType("Sales Invoice")
        query = (
            frappe.qb.from_(SI)
            .select(SI.name, SI.customer, SI.posting_date, SI.base_grand_total.as_("grand_total"))
            .where(
                (SI.docstatus == 1)
                & (SI.e_waybill_status == "Pending")
                & SI.posting_date.between(win.get("start"), win.get("end"))
                & SI.company.isin(companies)
            )
        )

        rows = (
            query.orderby(SI.posting_date, order=frappe.qb.desc)
            .orderby(SI.name, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)

        return {
            "columns": [
                {"label": _("Invoice"), "fieldname": "name", "fieldtype": "Link",
                 "options": "Sales Invoice"},
                {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link",
                 "options": "Customer"},
                {"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date"},
                {"label": _("Grand Total"), "fieldname": "grand_total", "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": total,
        }

    if metric == "reconciliation_unactioned":
        GIS = frappe.qb.DocType("GST Inward Supply")
        query = (
            frappe.qb.from_(GIS)
            .select(
                GIS.name,
                GIS.supplier_name,
                GIS.supplier_gstin,
                GIS.bill_no,
                GIS.bill_date,
                GIS.taxable_value,
                GIS.match_status,
            )
            .where((GIS.action.isnull()) | (GIS.action == "No Action"))
            .where(GIS.company.isin(companies))
        )

        rows = (
            query.orderby(GIS.bill_date, order=frappe.qb.desc)
            .orderby(GIS.name, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)

        return {
            "columns": [
                {"label": _("Supplier"), "fieldname": "supplier_name", "fieldtype": "Data"},
                {"label": _("GSTIN"), "fieldname": "supplier_gstin", "fieldtype": "Data"},
                {"label": _("Bill No"), "fieldname": "bill_no", "fieldtype": "Data"},
                {"label": _("Bill Date"), "fieldname": "bill_date", "fieldtype": "Date"},
                {"label": _("Taxable Value"), "fieldname": "taxable_value", "fieldtype": "Currency"},
                {"label": _("Match Status"), "fieldname": "match_status", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": total,
        }

    if metric == "itc_at_risk":
        GIS = frappe.qb.DocType("GST Inward Supply")
        at_risk_tax = (
            Coalesce(GIS.igst, 0)
            + Coalesce(GIS.cgst, 0)
            + Coalesce(GIS.sgst, 0)
            + Coalesce(GIS.cess, 0)
        ).as_("at_risk_tax")
        query = (
            frappe.qb.from_(GIS)
            .select(
                GIS.name,
                GIS.supplier_name,
                GIS.supplier_gstin,
                GIS.bill_no,
                GIS.bill_date,
                GIS.taxable_value,
                at_risk_tax,
            )
            .where((GIS.gstr_1_filled.isnull()) | (GIS.gstr_1_filled == 0))
            .where(GIS.company.isin(companies))
        )

        rows = (
            query.orderby(GIS.bill_date, order=frappe.qb.desc)
            .orderby(GIS.name, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)

        return {
            "columns": [
                {"label": _("Supplier"), "fieldname": "supplier_name", "fieldtype": "Data"},
                {"label": _("GSTIN"), "fieldname": "supplier_gstin", "fieldtype": "Data"},
                {"label": _("Bill No"), "fieldname": "bill_no", "fieldtype": "Data"},
                {"label": _("Bill Date"), "fieldname": "bill_date", "fieldtype": "Date"},
                {"label": _("Taxable Value"), "fieldname": "taxable_value", "fieldtype": "Currency"},
                {"label": _("ITC At Risk"), "fieldname": "at_risk_tax", "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": total,
        }

    # --- control-layer drill-downs -------------------------------------------
    # The wireframe's action queue, legal register and PAN exception list. All
    # three read their DocType directly: the control sections travel in the
    # cached `tax_intelligence` payload already, so a drill must not trigger
    # another full recompute just to list rows the ledger can answer in one
    # query.

    if metric == "action_queue":
        # `JKM Action` carries no company column: it is scoped through the
        # linked `JKM Weekly Report`, exactly as the engine's action queue is
        # (an action with no plan belongs to no company and is listed).
        from nakhoda.intelligence.ibis_source import base_currency
        A = frappe.qb.DocType("JKM Action")
        R = frappe.qb.DocType("JKM Weekly Report")
        query = (
            frappe.qb.from_(A)
            .left_join(R)
            .on(R.name == A.plan)
            .select(
                A.name, A.title, A.priority, A.status, A.owner_role,
                A.due_date, A.impact_kes.as_("exposure"), A.area,
            )
            .where((A.plan_type == "Tax") & (A.status.isin(["To Do", "In Progress", "Blocked"])))
            .where(R.company.isin(companies) | A.plan.isnull() | (A.plan == ""))
        )
        rows = (
            query.orderby(A.due_date)
            .orderby(A.impact_kes, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)

        return {
            "base_currency": base_currency(companies[0]) if companies else None,
            "columns": [
                {"label": _("Action"), "fieldname": "name", "fieldtype": "Link",
                 "options": "JKM Action"},
                {"label": _("Exception"), "fieldname": "title", "fieldtype": "Data"},
                {"label": _("Risk"), "fieldname": "priority", "fieldtype": "Data"},
                {"label": _("Owner"), "fieldname": "owner_role", "fieldtype": "Data"},
                {"label": _("Due"), "fieldname": "due_date", "fieldtype": "Date"},
                {"label": _("Tax / Cash at Risk"), "fieldname": "exposure",
                 "fieldtype": "Currency"},
                {"label": _("Status"), "fieldname": "status", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": total,
        }

    if metric == "legal_cases":
        L = frappe.qb.DocType("JKM Tax Legal Case")
        query = (
            frappe.qb.from_(L)
            .select(
                L.name, L.title, L.case_type, L.authority, L.reference_no,
                L.total_exposure, L.stage, L.status, L.statutory_reply_date,
                L.business_owner, L.advisor,
            )
            .where(L.company.isin(companies))
        )
        rows = (
            query.orderby(L.statutory_reply_date)
            .orderby(L.total_exposure, order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        total = query.select(Count("*").as_("total")).run(as_dict=True)[0].get("total", 0)
        names = full_names(r.get(f) for r in rows for f in ("business_owner", "advisor"))
        for r in rows:
            for f in ("business_owner", "advisor"):
                r[f"{f}_id"] = r.get(f)
                r[f] = names.get(r.get(f), r.get(f))

        return {
            "columns": [
                {"label": _("Case"), "fieldname": "name", "fieldtype": "Link",
                 "options": "JKM Tax Legal Case"},
                {"label": _("Matter"), "fieldname": "title", "fieldtype": "Data"},
                {"label": _("Area / Case Type"), "fieldname": "case_type", "fieldtype": "Data"},
                {"label": _("Authority"), "fieldname": "authority", "fieldtype": "Data"},
                {"label": _("Reference"), "fieldname": "reference_no", "fieldtype": "Data"},
                {"label": _("Exposure"), "fieldname": "total_exposure", "fieldtype": "Currency"},
                {"label": _("Stage"), "fieldname": "stage", "fieldtype": "Data"},
                {"label": _("Next Legal Date"), "fieldname": "statutory_reply_date",
                 "fieldtype": "Date"},
                {"label": _("Owner"), "fieldname": "business_owner", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": total,
        }

    if metric == "tds_suppliers_no_pan":
        # s.206AA exposure list: suppliers we already withhold from whose PAN
        # is blank. PAN is read from `Supplier.pan` (india_compliance) with
        # `tax_id` as the fallback -- the same precedence the detector uses,
        # because reading `tax_id` alone reported every TDS supplier here as
        # PAN-less while all of them held a valid PAN in `pan`.
        S = frappe.qb.DocType("Supplier")
        PI = frappe.qb.DocType("Purchase Invoice")
        pan_field = S.pan if frappe.db.has_column("Supplier", "pan") else S.tax_id
        pan_expr = Coalesce(NullIf(Trim(pan_field), ""), Trim(Coalesce(S.tax_id, "")))

        query = (
            frappe.qb.from_(PI)
            .join(S)
            .on(S.name == PI.supplier)
            .select(
                PI.supplier,
                S.supplier_name,
                S.tax_withholding_category,
                Count(PI.name).as_("invoices"),
                Sum(Coalesce(PI.base_net_total, 0)).as_("base_net_total"),
            )
            .where((PI.docstatus == 1) & (PI.apply_tds == 1) & (pan_expr == ""))
            .where(PI.company.isin(companies))
            .groupby(PI.supplier, S.supplier_name, S.tax_withholding_category)
        )

        rows = (
            query.orderby(Sum(Coalesce(PI.base_net_total, 0)), order=frappe.qb.desc)
            .limit(page_size)
            .offset(start)
            .run(as_dict=True)
        )
        # One row per supplier, so the page total is a distinct-supplier count.
        # `Count("*")` on the grouped query counts rows *within* each group.
        count_q = (
            frappe.qb.from_(PI)
            .join(S)
            .on(S.name == PI.supplier)
            .select(Count(PI.supplier).distinct().as_("total"))
            .where((PI.docstatus == 1) & (PI.apply_tds == 1) & (pan_expr == ""))
            .where(PI.company.isin(companies))
        )
        total = count_q.run(as_dict=True)[0].get("total", 0)

        return {
            "columns": [
                {"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link",
                 "options": "Supplier"},
                {"label": _("Name"), "fieldname": "supplier_name", "fieldtype": "Data"},
                {"label": _("TDS Category"), "fieldname": "tax_withholding_category",
                 "fieldtype": "Data"},
                {"label": _("Invoices"), "fieldname": "invoices", "fieldtype": "Int"},
                {"label": _("Net Billed"), "fieldname": "base_net_total",
                 "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": total,
        }

    frappe.throw(_("Unknown metric: {0}").format(metric), frappe.ValidationError)
