# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""The Machine Learning dashboard's API: model health, and the two models that
have no home on a domain dashboard.

Model health is the page worth centralising. Duplicating the domain charts here
would make a forecast less useful by moving it away from the revenue it
forecasts; what genuinely has nowhere to live is the answer to "is this model
trained, on what, by which method, and how well". Every model in the app
silently degrades when its data or its library is missing -- the forecasters
fell back to a moving average for months without anyone seeing it -- so a page
that states each model's actual method and precondition is the fix for the class
of problem, not decoration.
"""

import json
from typing import Any, Dict, List

import frappe
from frappe import _
from frappe.utils import now

from nakhoda.api.response import error, success
from nakhoda.intelligence.drilldown import permitted_count
from nakhoda.intelligence.user_names import full_names
from nakhoda.intelligence.serialization import sanitize_for_json
from nakhoda.intelligence.utils import parse_detail_filters

# Every model the app trains, with the precondition that decides whether it is
# allowed to run at all. This is the health page's data source; it exists
# because something reads it, not as scaffolding.
#
#   trainer   dotted path `retrain`/`_describe` import and call, with no args,
#             to get this model's current payload -- there is no cache or
#             disk snapshot behind any of these (see `nakhoda.intelligence.base`)
#   gate      human-readable precondition, checked in the model itself
MODELS: List[Dict[str, str]] = [
    {
        "key": "sales_forecast",
        "label": "Sales Forecast",
        "kind": "Time series",
        "trainer": "nakhoda.intelligence.scheduler.train_sales_forecast",
        "gate": "None; closed-form linear trend over daily sales, 0 forecast rows below 2 days of history",
    },
    {
        "key": "demand_forecast",
        "label": "Demand Forecast",
        "kind": "Time series",
        "trainer": "nakhoda.intelligence.scheduler.train_demand_forecast",
        "gate": "Needs item-level sales history in the last 24 months",
    },
    {
        "key": "lead_conversion",
        "label": "Lead Conversion",
        "kind": "Weighted score",
        "trainer": "nakhoda.intelligence.scheduler.train_lead_conversion",
        "gate": "50+ won and 50+ lost leads",
    },
    {
        "key": "gl_anomaly",
        "label": "Ledger Anomalies",
        "kind": "Anomaly detection",
        "trainer": "nakhoda.intelligence.scheduler.train_gl_anomaly",
        "gate": "500+ ledger entries in the window",
    },
    {
        "key": "payment_model",
        "label": "Payment Default",
        "kind": "Weighted score",
        "trainer": "nakhoda.intelligence.scheduler.train_payment_prediction",
        "gate": "None; weighted rule score over invoice and customer signals",
    },
    {
        "key": "product_recommendations",
        "label": "Product Recommendations",
        "kind": "Co-occurrence",
        "trainer": "nakhoda.intelligence.scheduler.train_product_recommendations",
        "gate": "10+ submitted sales invoices with 2+ line items",
    },
    {
        "key": "customer_segmentation",
        "label": "Customer Segmentation",
        "kind": "Segmentation",
        "trainer": "nakhoda.intelligence.scheduler.train_customer_segmentation",
        "gate": "None; RFM quintile scoring",
    },
]


def _resolve_trainer(dotted_path: str):
    """Import and return the callable a `MODELS` trainer path names."""
    import importlib

    module_path, _sep, attr = dotted_path.rpartition(".")
    return getattr(importlib.import_module(module_path), attr)


# Tables each trainer reads, taken from the compiled SQL of every trainer (the guard
# `test_model_health_cache.test_declared_tables_cover_what_trainers_read` re-traces them,
# so a trainer that starts reading a new table fails the test instead of serving stale rows).
_TRAINER_TABLES: Dict[str, tuple] = {
    "sales_forecast": ("Sales Invoice",),
    "demand_forecast": ("Bin", "Sales Invoice", "Sales Invoice Item"),
    "lead_conversion": ("Lead", "Opportunity"),
    "gl_anomaly": ("GL Entry",),
    "payment_model": ("Sales Invoice",),
    "product_recommendations": ("Item", "Sales Invoice", "Sales Invoice Item"),
    "customer_segmentation": ("Sales Invoice",),
}

# Backstop for what the version cannot see (a Company or Global Defaults edit).
_ROW_TTL = 3600


def _table_version(doctype: str) -> list:
    """Row count and newest `modified` of the rows this user may read in `doctype`.

    Read through `t()`, so it is the same permitted slice the trainer reads: a change the user
    cannot see cannot change their payload, and one they can see always moves this. A cancel or
    an edit moves `modified`, an insert moves both, a delete moves the count.
    """
    from nakhoda.intelligence.ibis_source import t

    table = t(doctype)
    row = table.aggregate(n=table.count(), m=table.modified.max()).execute().iloc[0]
    return [int(row["n"] or 0), str(row["m"])]


def _row_version(key: str) -> str | None:
    """What decides a model's row: the data it reads, today's date, the language, the default
    company. `None` when the data cannot be read for this user, which means compute live."""
    from nakhoda.intelligence.ibis_source import default_company

    memo = getattr(frappe.local, "nakhoda_model_versions", None)
    if memo is None:
        memo = frappe.local.nakhoda_model_versions = {}
    try:
        parts = []
        for doctype in _TRAINER_TABLES[key]:
            if doctype not in memo:
                memo[doctype] = _table_version(doctype)
            parts.append([doctype, memo[doctype]])
    except Exception:
        return None
    return json.dumps(
        [parts, frappe.utils.nowdate(), frappe.local.lang, default_company()],
        default=str,
    )


def _libraries() -> Dict[str, Any]:
    """`ensure_dependencies()`, remembered for the interpreter that answered it.

    The answer is "what this interpreter can import", the same for every user, and finding it
    imports sklearn, scipy and statsmodels: 4-9 s in a worker that has not loaded them yet, on
    the first open of the page. Not user data, so one shared entry per interpreter, for an hour
    (a `pip install` followed by a worker restart shows within that hour, or at once on Refresh).
    """
    import sys

    from nakhoda.intelligence.base import ensure_dependencies
    from nakhoda.intelligence.utils import _refresh_requested

    key = f"nakhoda_ml_libraries::{sys.executable}::{frappe.session.user}"
    hit = None if _refresh_requested() else frappe.cache.get_value(key)
    if isinstance(hit, dict):
        return hit
    found = ensure_dependencies()
    frappe.cache.set_value(key, found, expires_in_sec=_ROW_TTL)
    return found


def _describe_cached(spec: Dict[str, str]) -> Dict[str, Any]:
    """`_describe`, reused while nothing it reads has changed.

    A trainer is deterministic over its data, so re-running it on an unchanged ledger only
    reproduces the same row. The row is stored per user and permission set (`_scoped`), next to
    the version of the tables it was computed from; any change to those, a new day, or the
    Refresh flag recomputes it, and `trained_at` then says when it actually was.
    """
    from nakhoda.intelligence.utils import _refresh_requested, _scoped

    cache_key = _scoped(f"nakhoda_model_health_row::{spec['key']}")
    version = _row_version(spec["key"])
    if version is not None and not _refresh_requested():
        hit = frappe.cache.get_value(cache_key)
        if isinstance(hit, dict) and hit.get("version") == version:
            return hit["row"]

    row = _describe(spec)
    if version is not None and row["state"] in ("trained", "blocked_on_data"):
        frappe.cache.set_value(cache_key, {"version": version, "row": row}, expires_in_sec=_ROW_TTL)
    return row


def _describe(spec: Dict[str, str]) -> Dict[str, Any]:
    """One row of the health table: is it trained, when, on what, how well.

    There is no cache or disk snapshot to read anymore -- every domain model
    computes fresh per call (see `nakhoda.intelligence.base`) -- so this runs the exact
    trainer the Retrain button queues and reports what it returns right now.
    "Trained" means this call just succeeded against this site's real data,
    not that someone clicked Retrain at some point in the past.
    """
    row: Dict[str, Any] = {
        "key": spec["key"],
        "label": spec["label"],
        "kind": spec["kind"],
        "trainer": spec["trainer"],
        "gate": spec["gate"],
        "trained_at": None,
        "state": "never_trained",
        "method": None,
        "rows": None,
        "quality": None,
        "baseline": None,
        "detail": None,
    }

    try:
        payload = _resolve_trainer(spec["trainer"])() or {}
    except Exception as e:
        row["state"] = "error"
        row["detail"] = str(e)
        return row

    if not payload:
        return row

    status = payload.get("status")
    if status == "insufficient_data":
        row["state"] = "blocked_on_data"
        row["detail"] = payload.get("message") or _("Not enough data yet.")
        return row
    if status == "error":
        row["state"] = "error"
        row["detail"] = payload.get("message") or _("Unknown error.")
        return row

    row["state"] = "trained"
    row["trained_at"] = now()

    # Each model reports its shape differently; read what it actually emits
    # rather than forcing a common envelope none of them was written to.
    if spec["key"] == "sales_forecast":
        row["method"] = payload.get("method")
        row["rows"] = len(payload.get("forecast") or [])
        metrics = payload.get("metrics") or {}
        # Both figures compare the fitted line with the days it was fitted on (in sample), not with days held out.
        if metrics.get("smape") is not None:
            row["quality"] = _("In-sample forecast error {0}% over {1} days").format(round(metrics["smape"], 1), metrics.get("n_points"))
            if metrics.get("naive_smape") is not None:
                # Model and naive scored on the same days, so the two errors compare.
                row["baseline"] = {
                    "model_smape": metrics.get("model_smape_on_naive_days"),
                    "naive_smape": metrics["naive_smape"],
                    "n": metrics.get("naive_n"),
                    "basis": metrics.get("naive_basis"),
                }
        elif metrics.get("rmse") is not None:
            from nakhoda.intelligence.ibis_source import base_currency, default_company

            row["quality"] = _("In-sample typical daily miss {0} {1} over {2} days").format(
                base_currency(default_company()), f"{metrics['rmse']:,.0f}", metrics.get("n_points")
            )
    elif spec["key"] == "demand_forecast":
        row["method"] = "Weighted 3-month average + trend"
        row["rows"] = payload.get("total_items_analyzed")
        row["quality"] = _("{0} reorder now, {1} monitor").format(
            payload.get("reorder_now_count", 0), payload.get("monitor_count", 0)
        )
    elif spec["key"] == "lead_conversion":
        training = payload.get("training") or {}
        metrics = payload.get("metrics") or {}
        row["method"] = "Weighted rule score"
        row["rows"] = training.get("closed_total")
        row["quality"] = metrics.get("note")
    elif spec["key"] == "gl_anomaly":
        row["method"] = "Z-score vs ledger distribution"
        row["rows"] = payload.get("scanned")
        row["quality"] = _("{0} flagged").format(payload.get("flagged"))
    elif spec["key"] == "payment_model":
        metrics = payload.get("metrics") or {}
        row["method"] = payload.get("model") or "weighted_rule_score"
        row["rows"] = payload.get("training_samples")
        row["quality"] = metrics.get("note")
    elif spec["key"] == "product_recommendations":
        summary = payload.get("transaction_summary") or {}
        rules = payload.get("association_rules") or {}
        row["method"] = "Co-occurrence pairs"
        row["rows"] = summary.get("total_transactions")
        row["quality"] = _("{0} rules, {1} pairs").format(
            rules.get("total_rules", 0), len(payload.get("frequently_bought_together") or [])
        )
    elif spec["key"] == "customer_segmentation":
        row["method"] = "RFM quintiles"
        row["rows"] = payload.get("total_customers")
        row["quality"] = _("{0} segments").format(len(payload.get("segments") or []))

    return row


# The tables every model reads, and which module depends on each. Row counts
# against this list are what "profile the data volumes on production" was
# asking for: whether the four modules that compute over empty tables here are
# empty on the site you are actually looking at. Answering it in the page beats
# answering it once, by hand, over a bench shell.
SOURCE_TABLES: List[Dict[str, str]] = [
    {"doctype": "Sales Invoice", "used_by": "Sales, revenue, forecasts"},
    {"doctype": "Sales Invoice Item", "used_by": "Demand forecast, product mix"},
    {"doctype": "Purchase Invoice", "used_by": "Procurement spend"},
    {"doctype": "Purchase Order", "used_by": "Procurement cycle times"},
    {"doctype": "Lead", "used_by": "Lead conversion"},
    {"doctype": "GL Entry", "used_by": "Ledger anomalies, financials"},
    {"doctype": "Work Order", "used_by": "Manufacturing intelligence"},
    {"doctype": "Employee", "used_by": "HR intelligence"},
    {"doctype": "Salary Slip", "used_by": "HR payroll analytics"},
    {"doctype": "Budget", "used_by": "Budget variance"},
    {"doctype": "Delivery Note", "used_by": "ESG intelligence"},
]


def _data_volumes() -> List[Dict[str, Any]]:
    """Row count per source table, so an empty module is visibly empty.

    A missing DocType is reported as such rather than as zero: an app that is
    not installed and a table with no rows look identical on a dashboard, and
    they call for opposite responses.
    """
    volumes = []
    for spec in SOURCE_TABLES:
        doctype = spec["doctype"]
        if not frappe.db.exists("DocType", doctype):
            rows, state = None, "absent"
        else:
            try:
                rows = frappe.db.count(doctype)
                state = "populated" if rows else "empty"
            except Exception:
                rows, state = None, "absent"
        volumes.append(
            {"doctype": doctype, "used_by": spec["used_by"], "rows": rows, "state": state}
        )
    return volumes


@frappe.whitelist()
def model_health() -> Dict[str, Any]:
    """State of every model the app trains, and the two things that decide it.

    A model is only as good as the library that fits it and the table it reads,
    so both ship in the same payload: `libraries` reports what this interpreter
    can import and at what version, `data` reports the row count behind each
    module. Between them they answer, from inside whichever site is asking,
    the two questions that otherwise need a bench shell -- did the ML packages
    land on this host, and does this site actually hold the data its dashboards
    claim to analyse.
    """
    try:
        frappe.has_permission("Nakhoda Intelligence Settings", "read", throw=True)
        frappe.local.nakhoda_model_versions = None
        rows = [_describe_cached(spec) for spec in MODELS]
        libraries = _libraries()
        return success(
            {
                "models": rows,
                "trained": sum(1 for row in rows if row["state"] == "trained"),
                "total": len(rows),
                "libraries": libraries,
                "libraries_missing": sorted(k for k, v in libraries.items() if v is None),
                "data": _data_volumes(),
            }
        )
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def retrain(model: str) -> Dict[str, Any]:
    """Retrain one model synchronously and return its fresh result.

    There is no cache to fill; this recomputes the model the same way the
    domain dashboard that owns it would, on demand.
    """
    try:
        frappe.has_permission("Nakhoda Intelligence Settings", "write", throw=True)
        spec = next((item for item in MODELS if item["key"] == model), None)
        if not spec:
            frappe.throw(_("Unknown model: {0}").format(model))
        assert spec is not None  # frappe.throw always raises; narrows the type for the checker

        from nakhoda.intelligence.utils import run

        # The row on the health page must not outlive an explicit retrain.
        from nakhoda.intelligence.utils import _scoped

        frappe.cache.delete_value(_scoped(f"nakhoda_model_health_row::{model}"))
        return sanitize_for_json(run(_resolve_trainer(spec["trainer"]), spec["label"]))
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def lead_conversion(refresh: bool = False) -> Dict[str, Any]:
    """Win probability for open leads, and historical win rate by source.

    ``refresh`` is kept for backward compatibility with older frontend
    callers; the score is always computed live, so it has no effect.
    """
    try:
        frappe.has_permission("Lead", "read", throw=True)
        from nakhoda.intelligence.lead_conversion import LeadConversion
        from nakhoda.intelligence.tab_briefs import attach_lazy
        from nakhoda.intelligence.tab_briefs.marketing import lazy_winprob

        return attach_lazy(success(LeadConversion().predict()), lazy_winprob, "mkt-winprob")
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def gl_anomalies(refresh: bool = False) -> Dict[str, Any]:
    """Ledger entries ranked by how unlike the rest of the ledger they are.

    ``refresh`` is kept for backward compatibility with older frontend
    callers; the ranking is always computed live, so it has no effect.
    """
    try:
        frappe.has_permission("GL Entry", "read", throw=True)
        from nakhoda.intelligence.gl_anomaly import GLAnomalyDetection

        return success(GLAnomalyDetection().predict())
    except frappe.PermissionError:
        raise
    except Exception as e:
        return error(str(e))


@frappe.whitelist()
def get_ml_detail(metric: str, filters: str) -> dict:
    """Rows behind one ``_data_volumes()`` count.

    The health table shows ``frappe.db.count(doctype)`` with no record list
    anywhere else on the page -- the one genuine aggregate on this dashboard,
    unlike the model rows above it which already state their own method and
    quality inline. ``doctype`` is restricted to ``SOURCE_TABLES`` so this
    whitelisted endpoint cannot be used to browse an arbitrary doctype; the
    columns are the standard Frappe fields every doctype has, since the eleven
    source tables share no domain-specific field in common.
    """
    # Permission first: `parse_detail_filters` throws a ValidationError on a
    # malformed filter string, which must not be what a caller without access sees.
    frappe.has_permission("Nakhoda Intelligence Settings", "read", throw=True)
    f, page = parse_detail_filters(filters)
    page_size = 50
    start = (page - 1) * page_size

    if metric == "data_volume":
        doctype = f.get("doctype")
        allowed = {spec["doctype"] for spec in SOURCE_TABLES}
        if doctype not in allowed:
            frappe.throw(_("Unknown source table: {0}").format(doctype), frappe.ValidationError)
        frappe.has_permission(doctype, "read", throw=True)
        rows = frappe.get_list(
            doctype,
            fields=["name", "owner", "creation", "modified"],
            start=start, page_length=page_size, order_by="creation desc",
            ignore_permissions=False,
        )
        owner_names = full_names(r.get("owner") for r in rows)
        for r in rows:
            r["owner_id"] = r.get("owner") or ""
            r["owner"] = owner_names.get(r["owner_id"], "")
        return {
            "columns": [
                {"label": "Name", "fieldname": "name", "fieldtype": "Link", "options": doctype},
                {"label": "Owner", "fieldname": "owner", "fieldtype": "Data"},
                {"label": "Created", "fieldname": "creation", "fieldtype": "Date"},
                {"label": "Modified", "fieldname": "modified", "fieldtype": "Date"},
            ],
            "rows": rows,
            "total": permitted_count(doctype),
        }

    frappe.throw(_("Unknown metric: {0}").format(metric), frappe.ValidationError)
