# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Executive Intelligence API endpoints.

Thin whitelisted wrappers around the rollup in
``nakhoda.intelligence.executive_intelligence``. Every endpoint:

1. Gates on ``frappe.has_permission(<doctype>, "read", throw=True)``
   before any data access. Per-department endpoints gate on the doctype
   the requested department actually exposes (see ``_DEPARTMENT_DOCTYPE``
   below) so a Sales-only user cannot pass department="hr" and read
   payroll data.
2. Reads the rollup via ``get_cached_executive_summary``, which serves it
   from cache and recomputes it in a background job on a miss (the same
   ``cached_run`` pattern every other ``nakhoda.api.intelligence.*`` dashboard
   uses) instead of computing the ~60-215s nine-domain fan-out inline in
   the request. Endpoints then apply their own permission-scoping /
   department filtering to whatever the cache returns -- see
   ``_scoped_rollup``.
3. Returns the standard ``{"status": "success", "data": ...}`` envelope
   on success, ``{"status": "error", "message": ...}`` on a non-
   permission failure, or ``{"status": "warming"}`` while the first
   compute is still running. ``frappe.PermissionError`` is re-raised so
   Frappe's own auth layer returns 403.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

import frappe
from frappe import _

from nakhoda.api.response import error, success
from nakhoda.intelligence.drilldown import permitted_count as _permitted_count
from nakhoda.intelligence.ibis_source import base_currency
from nakhoda.intelligence.permissions import permitted_company
from nakhoda.intelligence.utils import parse_detail_filters

# Each department's rollup surfaces a different doctype's data. The
# frontend selects via ``department=``; this map is the one place that
# needs to know which doctype guards which domain's read.
_DEPARTMENT_DOCTYPE = {
    "financial": "GL Entry",
    "sales": "Sales Invoice",
    "customer": "Customer",
    "operations": "Purchase Order",
    "risk": "Sales Invoice",
    "hr": "Salary Slip",
    "manufacturing": "Work Order",
    "marketing": "Lead",
}

# The DocType each drill-down metric reads, checked before the filters are parsed.
_METRIC_DOCTYPE = {
    "revenue_invoices": "Sales Invoice",
    "active_employees": "Employee",
    "open_orders": "Sales Order",
    "open_pos": "Purchase Order",
}


def _permitted_departments(user: Optional[str] = None) -> set:
    """Departments (see ``_DEPARTMENT_DOCTYPE``) the current user can read.

    The rollup fans out to every domain in one response; gating the whole
    endpoint on a single doctype (the bug this replaces) let a user with
    only Sales Invoice read access pull HR/financial/manufacturing figures
    too. Checked non-throwing per doctype so the caller gets the *subset*
    they can see rather than an all-or-nothing 403.
    """
    return {
        dept
        for dept, doctype in _DEPARTMENT_DOCTYPE.items()
        if frappe.has_permission(doctype, "read", user=user)
    }


def _scoped_rollup(rollup: Dict[str, Any], permitted: set) -> Dict[str, Any]:
    """Redact the cross-domain rollup down to what ``permitted`` can see.

    ``kpis``/``alerts``/``strengths`` are per-department and filterable in place.
    ``business_health_score``/``trends``/``narrative`` are composites
    computed across *every* domain (see ``_business_health_score`` /
    ``_trend_sparklines`` / ``_narrative`` in ``executive_intelligence.py``)
    -- a partial-access user shown a blended composite could infer roughly
    what the hidden departments' numbers are from how the composite moves,
    so those are omitted rather than exposed in some "sanitized" form,
    unless the caller can read every department.
    """
    kpis = rollup.get("kpis", {}) or {}
    scoped_kpis = {k: v for k, v in kpis.items() if k in permitted}
    alerts = rollup.get("alerts", []) or []
    # Keyed by domain: ``department`` is a translated display label ("People"), not a key.
    scoped_alerts = [a for a in alerts if a.get("domain") in permitted]
    out = dict(rollup)
    out["kpis"] = scoped_kpis
    out["alerts"] = scoped_alerts
    out["strengths"] = [x for x in rollup.get("strengths", []) or [] if x.get("domain") in permitted]
    if not set(_DEPARTMENT_DOCTYPE) <= permitted:
        out["business_health_score"] = None
        out["trends"] = None
        out["narrative"] = None
        out["restricted_note"] = _(
            "Business health score, trends, and narrative are composites across "
            "every department and are only shown to users with read access to "
            "all of them. You have access to: {0}."
        ).format(", ".join(sorted(scoped_kpis)) or "none")
    return out


@frappe.whitelist()
def get_executive_summary(period: str = "YTD") -> Dict[str, Any]:
    """Return the executive summary rollup, scoped to the caller's departments.

    Reads the same shape the ``ExecutiveDashboard.vue`` consumes:
    ``business_health_score``, ``alerts``, ``kpis.<domain>``, ``trends``,
    ``narrative``, plus ``period`` / ``generated_at`` / ``currency`` --
    but ``kpis``/``alerts`` are filtered to departments the caller can
    read, and the cross-domain composites are omitted unless the caller
    can read every department (see ``_scoped_rollup``).
    """
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        return success(_scoped_rollup(envelope["data"], permitted))
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_deck_period(period: str = "YTD") -> Dict[str, Any]:
    """ISO window a board-deck period choice (MTD/QTD/YTD/TTM or ``custom:<start>:<end>``) covers.

    The deck sends each dashboard the vocabulary its endpoint reads (`period` or `date_filter`), so
    it needs the one fiscal-aware window these resolve to, the same one the executive rollup reports."""
    frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import _period_window
    from nakhoda.intelligence.utils import canonical_period

    period = canonical_period(period)
    window = _period_window(period)
    if not (window["period_start"] and window["period_end"]):
        return error(_("Could not resolve the period {0}").format(period))
    return success({"period": period, **window})


@frappe.whitelist()
def get_business_health_score(period: str = "YTD") -> Dict[str, Any]:
    """Return the ``business_health_score`` block, if the caller can read
    every department -- it is a composite across all of them (see
    ``_scoped_rollup``)."""
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        scoped = _scoped_rollup(envelope["data"], permitted)
        health = scoped.get("business_health_score")
        if health is None:
            return success({"restricted_note": scoped.get("restricted_note")})
        return success(health)
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_executive_kpis(department: Optional[str] = None, period: str = "YTD") -> Dict[str, Any]:
    """Return the KPI block: one domain if ``department`` is given (gated on
    that domain's doctype), otherwise every domain the caller can read."""
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    if department:
        frappe.has_permission(_DEPARTMENT_DOCTYPE.get(department, "Sales Invoice"), "read", throw=True)
        envelope = get_cached_executive_summary(period)
        if envelope.get("status") != "success":
            return envelope
        try:
            kpis = envelope["data"].get("kpis", {}) or {}
            return success(kpis.get(department, {}))
        except Exception as e:
            return error(str(e))
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        kpis = envelope["data"].get("kpis", {}) or {}
        return success({k: v for k, v in kpis.items() if k in permitted})
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_executive_alerts(period: str = "YTD") -> Dict[str, Any]:
    """Return the alerts list, filtered to departments the caller can read."""
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        alerts = envelope["data"].get("alerts", []) or []
        return success([a for a in alerts if a.get("department", "").lower() in permitted])
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_executive_trends(period: str = "YTD") -> Dict[str, Any]:
    """Return the trend sparkline series, if the caller can read every
    department -- the series span all of them (see ``_scoped_rollup``)."""
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        scoped = _scoped_rollup(envelope["data"], permitted)
        trends = scoped.get("trends")
        if trends is None:
            return success({"restricted_note": scoped.get("restricted_note")})
        return success(trends)
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_executive_insights(query: str, complexity: str = "Medium", period: str = "YTD") -> Dict[str, Any]:
    """Return the executive rollup as a snapshot for an open-ended query,
    scoped to the caller's departments (see ``_scoped_rollup``).

    The current implementation does not call an LLM: it returns the
    same rollup the dashboard uses, tagged with the user's query and
    complexity. If a future rewrite wants to wire this through an LLM,
    replace the body of this function (and only this function) — the
    permission gate, success/error envelope, and contract are
    preserved.
    """
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        return success(
            {
                "query": query,
                "complexity": complexity,
                "rollup": _scoped_rollup(envelope["data"], permitted),
            }
        )
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_department_insights(department: str, query: Optional[str] = None, period: str = "YTD") -> Dict[str, Any]:
    """Return one department's KPI block plus its underlying rollup.

    Permission is gated on the doctype that the requested department
    exposes — see ``_DEPARTMENT_DOCTYPE``. A user with Sales Invoice
    read access cannot use department="hr" to read payroll data.
    """
    department_doctype = _DEPARTMENT_DOCTYPE.get(department, "Sales Invoice")
    frappe.has_permission(department_doctype, "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        rollup = envelope["data"]
        kpis = rollup.get("kpis", {}) or {}
        dept_kpis = kpis.get(department, {})
        return success(
            {
                "department": department,
                "query": query,
                "kpis": dept_kpis,
                "alerts": [a for a in (rollup.get("alerts") or []) if a.get("department", "").lower() == department],
            }
        )
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_strategic_recommendations(focus_area: str = "overall", period: str = "YTD") -> Dict[str, Any]:
    """Return strategic recommendations derived from the rollup.

    No LLM call: the recommendations are the alerts list (each alert
    is a recommendation "address this department's RAG-red KPI"),
    filtered to departments the caller can read and optionally further
    narrowed to the focus area's department.
    """
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        rollup = envelope["data"]
        alerts = [a for a in (rollup.get("alerts", []) or []) if a.get("department", "").lower() in permitted]
        focus_dept = {
            "financial": "Financial",
            "sales": "Sales",
            "customer": "Customer",
            "operations": "Operations",
            "risk": "Risk",
            "hr": "Hr",
            "manufacturing": "Manufacturing",
        }.get(focus_area.lower())
        recs = [a for a in alerts if not focus_dept or a.get("department", "").lower() == focus_dept.lower()]
        return success({"focus_area": focus_area, "recommendations": recs})
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def analyze_executive_query(query: str, period: str = "YTD") -> Dict[str, Any]:
    """Return the rollup tagged with the user's query, scoped to the
    caller's departments (see ``_scoped_rollup``).

    No LLM call: the executive rollup is the analysis. (The previous
    version of this endpoint also returned the same rollup; the
    difference is only that the data it returns is now real instead of
    fabricated from pandas/sklearn models that never saw this site.)
    """
    permitted = _permitted_departments()
    if not permitted:
        frappe.has_permission("Sales Invoice", "read", throw=True)
    from nakhoda.intelligence.executive_intelligence import get_cached_executive_summary

    envelope = get_cached_executive_summary(period)
    if envelope.get("status") != "success":
        return envelope
    try:
        return success({"query": query, "analysis": _scoped_rollup(envelope["data"], permitted)})
    except Exception as e:
        return error(str(e))


@frappe.whitelist(methods=["POST"])
def generate_executive_report(report_type: str = "daily") -> Dict[str, Any]:
    """Generate a fresh report and persist it (PDF + ``Executive Report`` doc)."""
    try:
        frappe.has_permission("Executive Report", "read", throw=True)
        from nakhoda.intelligence.reports.executive_reports import ExecutiveReports

        reports = ExecutiveReports()
        if report_type == "daily":
            result = reports.generate_daily_executive_report()
        elif report_type == "weekly":
            result = reports.generate_weekly_executive_report()
        elif report_type == "monthly":
            result = reports.generate_monthly_executive_report()
        else:
            return error(_("Unknown report type: {0}").format(report_type))
        if not result.get("success"):
            return error(result.get("error") or _("Report generation failed"))
        return success({"report_name": result["report_name"], "report_type": report_type})
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist(methods=["POST"])
def send_executive_report(report_type: str = "daily") -> Dict[str, Any]:
    """Generate a fresh report and email it to the recipients set in
    Nakhoda Intelligence Settings. The caller supplies no addresses: a
    client-supplied list would let any report reader mail the rollup anywhere."""
    try:
        frappe.has_permission("Executive Report", "read", throw=True)
        from nakhoda.intelligence.reports.executive_reports import send_executive_report_email

        result = send_executive_report_email(report_type=report_type)
        if result.get("error"):
            return error(result["error"])
        return success(result)
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_executive_reports_status() -> Dict[str, Any]:
    """Return the schedule: the enabled Flow Triggers that send each executive report.

    Permission-gated on ``Executive Report`` read — anyone with
    dashboard read access can see when the next report will run.
    """
    try:
        frappe.has_permission("Executive Report", "read", throw=True)
        from nakhoda.ai.executive import schedule_status

        return success(schedule_status())
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_recent_executive_reports(limit: int = 10) -> Dict[str, Any]:
    """List recent ``Executive Report`` docs."""
    try:
        frappe.has_permission("Executive Report", "read", throw=True)
        rows = frappe.get_list(
            "Executive Report",
            fields=["name as id", "report_type", "report_date", "status", "creation as created"],
            order_by="creation desc",
            limit_page_length=int(limit),
        )
        return success({"reports": rows, "count": len(rows)})
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def download_executive_report(report_id: str) -> Dict[str, Any]:
    """Return the download URL of the PDF attached to a generated report."""
    try:
        frappe.has_permission("Executive Report", "read", throw=True)
        try:
            frappe.has_permission("Executive Report", "read", doc=report_id, throw=True)
        except frappe.DoesNotExistError:
            return error(_("Report {0} not found").format(report_id))
        pdf_file = frappe.db.get_value("Executive Report", report_id, "pdf_file")
        if not pdf_file:
            return error(_("No PDF is attached to this report"))
        return success({"download_url": pdf_file})
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def preview_executive_report_data(report_type: str = "daily", report_id: str | None = None) -> Dict[str, Any]:
    """Return a generated report's data: the one named by `report_id`, else the latest of `report_type`, else generate one."""
    try:
        from nakhoda.intelligence.reports.executive_reports import key_metrics_meta

        frappe.has_permission("Executive Report", "read", throw=True)
        header: Dict[str, Any] = {}
        if report_id:
            try:
                frappe.has_permission("Executive Report", "read", doc=report_id, throw=True)
            except frappe.DoesNotExistError:
                return error(_("Report {0} not found").format(report_id))
            name = report_id
        else:
            existing = frappe.get_list(
                "Executive Report",
                filters={"report_type": report_type, "status": "Generated"},
                fields=["name"],
                order_by="creation desc",
                limit_page_length=1,
            )
            name = existing[0].name if existing else None
        if name:
            header = frappe.db.get_value(
                "Executive Report",
                name,
                ["report_data", "report_type", "report_date", "generated_at", "period_covered"],
                as_dict=True,
            ) or {}
            raw = header.pop("report_data", None)
            report_data = json.loads(raw) if raw else {}
            report_type = header.get("report_type") or report_type
        else:
            from nakhoda.intelligence.reports.executive_reports import ExecutiveReports

            reports = ExecutiveReports()
            if report_type == "daily":
                result = reports.generate_daily_executive_report()
            elif report_type == "weekly":
                result = reports.generate_weekly_executive_report()
            elif report_type == "monthly":
                result = reports.generate_monthly_executive_report()
            else:
                return error(_("Unknown report type: {0}").format(report_type))
            if not result.get("success"):
                return error(result.get("error") or _("Could not generate preview"))
            report_data = result["report_data"]
            header = {
                "report_type": report_type,
                "report_date": report_data.get("report_date"),
                "generated_at": report_data.get("generated_at"),
                "period_covered": report_data.get("period_covered"),
            }

        modules_with_data = [
            module for module, data in (report_data.get("detailed_data") or {}).items() if data
        ]
        # Chosen from the companies the caller may see, not the site's Global Defaults.
        currency = base_currency(permitted_company(None))
        return success(
            {
                "report_id": name,
                "report_type": header.get("report_type"),
                "report_date": header.get("report_date"),
                "generated_at": header.get("generated_at"),
                "period_covered": header.get("period_covered") or report_data.get("period_covered"),
                "executive_summary": report_data.get("executive_summary", ""),
                "key_metrics": report_data.get("key_metrics", {}),
                "key_metrics_target": report_data.get("key_metrics_target", {}),
                "key_metrics_py": report_data.get("key_metrics_py", {}),
                "key_metrics_meta": key_metrics_meta(report_data.get("report_type") or report_type, currency),
                "alerts": report_data.get("alerts", []),
                "modules_with_data": modules_with_data,
                "currency": currency,
            }
        )
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_executive_detail(metric: str, filters: str) -> dict:
    """Drill-down endpoint: return the underlying rows for a headline KPI.

    Not wrapped in success/error because the function either returns
    the data shape the drill-down component expects, or throws a
    Frappe ValidationError on an unknown metric. Permission is gated
    per metric on the doctype that holds the data.
    """
    # Permission first, before the filters are parsed or the metric is
    # recognised: a caller who may not read the DocType learns nothing else.
    detail_doctype = _METRIC_DOCTYPE.get(metric, "Sales Invoice")
    frappe.has_permission(detail_doctype, "read", throw=True)

    f, page = parse_detail_filters(filters)
    page_size = 50
    start = (page - 1) * page_size
    # Raises PermissionError for a company the caller may not see; None means
    # every company they may see (get_list below applies their permissions).
    company = permitted_company(f)

    if metric == "revenue_invoices":
        frappe.has_permission("Sales Invoice", "read", throw=True)
        # Same basis as the "Revenue 12m" card (executive_intelligence._trend_sparklines):
        # trailing 12 months, submitted, credit notes excluded, tax-exclusive.
        from nakhoda.intelligence.utils import parse_date_filter

        win_start, _end = parse_date_filter("12m")
        db_filters = {"docstatus": 1, "is_return": 0}
        if win_start:
            db_filters["posting_date"] = (">=", win_start.date())
        if company:
            db_filters["company"] = company
        rows = frappe.get_list(
            "Sales Invoice",
            filters=db_filters,
            fields=["name", "customer", "customer_name", "posting_date", "base_net_total"],
            start=start, page_length=page_size, order_by="posting_date desc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": _("Invoice"), "fieldname": "name", "fieldtype": "Link", "options": "Sales Invoice"},
                {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer"},
                {"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date"},
                {"label": _("Net Total"), "fieldname": "base_net_total", "fieldtype": "Currency"},
            ],
            "rows": rows,
            "total": _permitted_count("Sales Invoice", db_filters),
        }

    if metric == "active_employees":
        frappe.has_permission("Employee", "read", throw=True)
        db_filters = {"status": "Active"}
        rows = frappe.get_list(
            "Employee",
            filters=db_filters,
            fields=["name", "employee_name", "department", "designation"],
            start=start, page_length=page_size, order_by="employee_name asc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": _("Employee"), "fieldname": "name", "fieldtype": "Link", "options": "Employee"},
                {"label": _("Name"), "fieldname": "employee_name", "fieldtype": "Data"},
                {"label": _("Department"), "fieldname": "department", "fieldtype": "Data"},
                {"label": _("Designation"), "fieldname": "designation", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": _permitted_count("Employee", db_filters),
        }

    if metric == "open_orders":
        frappe.has_permission("Sales Order", "read", throw=True)
        db_filters = {"docstatus": 1, "status": ("not in", ["Completed", "Cancelled", "Closed"])}
        if company:
            db_filters["company"] = company
        rows = frappe.get_list(
            "Sales Order",
            filters=db_filters,
            fields=["name", "customer", "customer_name", "transaction_date", "base_grand_total", "status"],
            start=start, page_length=page_size, order_by="transaction_date desc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": _("Order"), "fieldname": "name", "fieldtype": "Link", "options": "Sales Order"},
                {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer"},
                {"label": _("Date"), "fieldname": "transaction_date", "fieldtype": "Date"},
                {"label": _("Total"), "fieldname": "base_grand_total", "fieldtype": "Currency"},
                {"label": _("Status"), "fieldname": "status", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": _permitted_count("Sales Order", db_filters),
        }

    if metric == "open_pos":
        frappe.has_permission("Purchase Order", "read", throw=True)
        db_filters = {"docstatus": 1, "status": ("not in", ["Completed", "Cancelled", "Closed"])}
        if company:
            db_filters["company"] = company
        rows = frappe.get_list(
            "Purchase Order",
            filters=db_filters,
            fields=["name", "supplier", "supplier_name", "transaction_date", "grand_total", "status"],
            start=start, page_length=page_size, order_by="transaction_date desc",
            ignore_permissions=False,
        )
        return {
            "columns": [
                {"label": _("PO"), "fieldname": "name", "fieldtype": "Link", "options": "Purchase Order"},
                {"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier"},
                {"label": _("Date"), "fieldname": "transaction_date", "fieldtype": "Date"},
                {"label": _("Total"), "fieldname": "grand_total", "fieldtype": "Currency"},
                {"label": _("Status"), "fieldname": "status", "fieldtype": "Data"},
            ],
            "rows": rows,
            "total": _permitted_count("Purchase Order", db_filters),
        }

    frappe.throw(_("Unknown metric: {0}").format(metric), frappe.ValidationError)
