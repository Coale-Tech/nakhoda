# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Every fork read/compute endpoint the parity harness calls, with fixed arguments.

Stdlib only: `capture_fork.py` imports it inside the fork bench and the parity test imports
it inside the Nakhoda bench, so both sides call exactly the same list.

Arguments hold no business data. Party, item, company and fiscal-year names are placeholders
(`{customer}`, `{company}`, ...) filled from `<reference dir>/entities.json`, which the capture
writes next to the reference outside the repository (the references carry real figures).

Windows (SPEC "Parity capture rules": frozen date 2026-09-15, the data spans 2025-01-01..2026-09-14):
- `full`   : the whole available range;
- `narrow` : 2026-01-01..2026-06-30;
- `date_filter` presets (`12m`, `3m`, `ytd`, `fy`) are added for the seven cached dashboards.

Run `python3 registry.py --check` to confirm that every fork endpoint is registered or listed in
`SKIPPED`, and that each registered Nakhoda function exists (static AST scan, no site needed).
"""

from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path

FULL = "custom:2025-01-01:2026-09-14"
NARROW = "custom:2026-01-01:2026-06-30"
WINDOW = {"full": FULL, "narrow": NARROW}
CREATION_FROM = {"full": "2025-01-01", "narrow": "2026-01-01"}
PRESETS = ("12m", "3m", "ytd", "fy")

# The cached dashboards that also run on the date presets.
PRESET_FNS = {
	"customer.customer_intelligence",
	"sales.sales_intelligence",
	"inventory.inventory_intelligence",
	"procurement.procurement_intelligence",
	"risk.risk_intelligence",
	"financial.financial_intelligence",
	"strategic_finance.strategic_finance_period",
}

# Documented ML paths: compared at rtol=atol=1e-6 instead of 1e-9. These fit statistical or
# tree models (statsmodels optimisers, sklearn forests/KMeans, Monte Carlo with a global seed),
# so a different BLAS thread schedule or sqlglot/duckdb build can move a fitted value by ~1e-7
# while the model is unchanged. Everything else is plain SQL aggregation and stays at 1e-9.
# Lists whose order is a tie-break of an unordered SQL GROUP BY (equal scores swap between runs
# of the same code): sorted on both sides before comparing (user-approved 2026-12-06).
# Keyed "domain.function"; `*` fans out over a list.
EXTRA_UNORDERED = {
	"sales.sales_intelligence": [("data", "dimensions", "by_territory")],
	"sales.revenue_breakdown": [("data", "by_territory")],
	"customer.cross_sell_opportunities": [("data", "opportunities", "*", "recommendations")],
	"general.recommend_for_cart": [("data", "cart_items")],
}

# Paths where the fork's own output is one arbitrary sample, so it cannot verify Nakhoda:
# `ORDER BY COUNT(*) DESC LIMIT 10` with ties at the cut (cross-sell) and `list(set)[:10]`
# (hash-seeded; recommend_for_customer). Blanked on both sides, counted as UNVERIFIED, never
# as passed (user-approved 2026-12-06). Nakhoda is deterministic: sorted, tie-break by item code.
FORK_NONDETERMINISTIC = {
	"customer.customer_360_detail": [("data", "cross_sell")],
	"customer.cross_sell_opportunities": [("data", "opportunities", "*", "recommendations")],
	"general.recommend_for_customer": [("data", "recommendations")],
}

RELAXED = {
	"sales.sales_forecast",
	"sales.get_forecast_chart_data",
	"sales.get_historical_and_forecast_by_dimension",
	"general.demand_forecast",
	"general.get_reorder_alerts",
	"general.payment_risk_analysis",
	"general.get_high_risk_invoices",
	"general.product_recommendations",
	"price.price_forecast",
	"price.get_selling_price_intelligence",
	"model_ops.gl_anomalies",
	"model_ops.lead_conversion",
	"customer.customer_segmentation",
	"customer.customer_intelligence",
	"customer.next_best_actions",
	"customer.at_risk_customers",
	"procurement.get_procurement_forecast",
	"procurement.procurement_intelligence",
	"manufacturing.get_production_forecast",
	"strategic_finance.strategic_finance_intelligence",
	"strategic_finance.strategic_finance_period",
	"financial.financial_intelligence",
	"inventory.inventory_intelligence",
	"inventory.inventory_classification",
	"risk.risk_intelligence",
	"executive.get_executive_summary",
}

# Params the endpoint receives as a JSON string; the harness encodes dict/list values.
JSON_PARAMS_DEFAULT = ("filters", "items")

# Fork functions deliberately not called, with the reason (the `--check` run requires every
# whitelisted fork function in the scanned files to be either registered or listed here).
SKIPPED = {
	# mutating
	"customer.refresh_scores": "mutating POST (writes scores)",
	"executive.generate_executive_report": "mutating POST (persists PDF + Executive Report)",
	"executive.send_executive_report": "mutating POST (sends email)",
	"executive.preview_executive_report_data": "generates and may persist an Executive Report when none exists",
	"search.save_search_favorite": "mutating POST",
	"dashboard_chat.start_new_session": "mutating POST",
	"dashboard_chat.send_message": "mutating POST and AI provider call",
	"dashboard_chat.update_session_context": "mutating POST",
	"knowledge_base.reindex_knowledge_base": "mutating POST (embeds through an AI provider)",
	"financial.train_financial_intelligence": "trains and stores a model",
	"inventory.train_inventory_intelligence": "trains and stores a model",
	"procurement.train_procurement_intelligence": "trains and stores a model",
	"sales.train_forecast_models": "trains and stores a model",
	"general.run_all_models": "trains every model (writes)",
	"model_ops.retrain": "trains and stores a model",
	# AI provider / network
	"ai_insights.get_ai_insights": "calls the AI provider",
	# file output, not data
	"esg.export_esg_report": "stub that returns a constant not_implemented envelope; export",
	"general.export_presentation_powerpoint": "export of a generated presentation",
	"general.export_presentation_pdf": "export of a generated presentation",
	# D7 exception list (scheduler/recipient surface is not ported)
	"executive.get_executive_reports_status": "reads the fork's hooks.py scheduler buckets (D7 exception)",
	# needs an id that only exists after a write
	"executive.download_executive_report": "needs a generated report id",
	"dashboard_chat.get_session": "needs a session id (list_sessions is covered)",
}

# The first element is the fork module, the second the Nakhoda module; both dotted.
_ML = ("insights.api.ml.{m}", "nakhoda.api.intelligence.{m}")
_CHAT = ("insights.api.dashboard_chat", "nakhoda.api.intelligence.dashboard_chat")
_ENGINE = ("insights.analytics.ml_engine", "nakhoda.api.intelligence.analytics")
_COLLECT = ("insights.analytics.collectors.api", "nakhoda.api.intelligence.analytics")

ENTRIES: list[dict] = []


def _paths(module):
	if module == "dashboard_chat":
		return _CHAT
	if module == "ml_engine":
		return _ENGINE
	if module == "collectors":
		return _COLLECT
	return (_ML[0].format(m=module), _ML[1].format(m=module))


def _add(domain, module, fn, label, kwargs, **flags):
	fork_mod, nk_mod = _paths(module)
	key = f"{module}.{fn}"
	ENTRIES.append(
		{
			"id": f"{domain}.{fn}[{label}]",
			"domain": domain,
			"fork": f"{fork_mod}.{fn}",
			"nakhoda": f"{nk_mod}.{fn}",
			"kwargs": kwargs,
			"window": flags.pop("window", label),
			"relaxed": key in RELAXED,
			"json_params": list(flags.pop("json_params", ())),
			**flags,
		}
	)


def fn(
	domain, module, name, kind=None, company=False, extra=None, windows=("full", "narrow"), tag=None, **flags
):
	"""Register `module.name`. kind: "date_filter" | "period" | "fy" | None (no window argument)."""
	extra = extra or {}
	base = {"company": "{company}"} if company else {}
	if kind is None:
		_add(domain, module, name, "default" + (f"|{tag}" if tag else ""), {**base, **extra}, **flags)
		return
	for w in windows:
		if kind == "fy":
			window_args = {"fiscal_year": "{fy_" + w + "}"}
		else:
			window_args = {kind: WINDOW[w]}
		_add(
			domain,
			module,
			name,
			w + (f"|{tag}" if tag else ""),
			{**base, **window_args, **extra},
			window=w,
			**flags,
		)
	if kind == "date_filter" and f"{module}.{name}" in PRESET_FNS:
		for preset in PRESETS:
			_add(
				domain, module, name, preset, {**base, "date_filter": preset, **extra}, window=preset, **flags
			)


def detail(domain, module, name, metrics, extra=None):
	"""A drill-down endpoint, one entry per metric and window (first page of rows)."""
	for metric in metrics:
		for w in ("full", "narrow"):
			filters = {
				"company": "{company}",
				"date_filter": WINDOW[w],
				"period": WINDOW[w],
				"creation_from": CREATION_FROM[w],
				**(extra or {}).get(metric, {}),
			}
			_add(
				domain,
				module,
				name,
				f"{metric}|{w}",
				{"metric": metric, "filters": filters},
				window=w,
				json_params=("filters",),
			)


def build():
	ENTRIES.clear()

	# breakeven (fiscal-year windows: full = FY 2025-26, narrow = the FY holding the frozen date)
	for name in (
		"item_breakeven",
		"predict_breakeven_scenario",
		"employee_breakeven",
		"cash_flow_breakeven",
		"capital_efficiency",
		"breakeven_summary",
		"item_lead_breakeven_ratio",
	):
		fn("breakeven", "breakeven", name, "fy", extra={"period": "Quarterly"})

	# customer
	for name in (
		"customer_segmentation",
		"get_segment_summary",
		"customer_intelligence",
		"customer_intelligence_status",
		"purchase_patterns",
		"geography_options",
		"customer_counts",
		"customer_counts_by_period",
		"customer_revenue_split",
		"customer_rankings",
		"customer_scorecard",
		"customer_variance",
	):
		fn("customer", "customer", name, "date_filter", company=True)
	fn("customer", "customer", "customer_360", "date_filter", extra={"customer_id": "{customer}"})
	fn(
		"customer",
		"customer",
		"customer_360_detail",
		"date_filter",
		company=True,
		extra={"customer_id": "{customer}"},
	)
	fn(
		"customer",
		"customer",
		"geography_breakdown",
		"date_filter",
		company=True,
		extra={"dimension": "territory"},
	)
	for name in ("cross_sell_opportunities", "at_risk_customers", "geographic_insights", "next_best_actions"):
		fn("customer", "customer", name, company=True)
	detail(
		"customer",
		"customer",
		"get_customer_detail",
		(
			"total_customers",
			"customer_revenue",
			"customers_by_health",
			"top_customers",
			"new_customers",
			"reactivated_customers",
			"customer_invoices",
		),
		extra={"customer_invoices": {"customer": "{customer}"}},
	)

	# esg (both overview and detail; the overview is a not_implemented stub in the fork)
	fn("esg", "esg", "get_esg_overview", "period", windows=("full",))
	detail("esg", "esg", "get_esg_detail", ("employees_diversity", "supplier_count"))

	# executive
	for name in (
		"get_executive_summary",
		"get_business_health_score",
		"get_executive_kpis",
		"get_executive_alerts",
		"get_executive_trends",
	):
		fn("executive", "executive", name, "period")
	fn(
		"executive",
		"executive",
		"get_executive_kpis",
		"period",
		extra={"department": "sales"},
		windows=("full",),
		tag="sales",
	)
	fn(
		"executive",
		"executive",
		"get_executive_insights",
		"period",
		extra={"query": "revenue and receivables", "complexity": "Medium"},
	)
	fn(
		"executive",
		"executive",
		"get_department_insights",
		"period",
		extra={"department": "sales", "query": "sales"},
	)
	fn("executive", "executive", "get_strategic_recommendations", "period", extra={"focus_area": "overall"})
	fn(
		"executive",
		"executive",
		"analyze_executive_query",
		"period",
		extra={"query": "how is the business doing"},
	)
	fn("executive", "executive", "get_recent_executive_reports", extra={"limit": 10})
	detail(
		"executive",
		"executive",
		"get_executive_detail",
		("revenue_invoices", "active_employees", "open_orders", "open_pos"),
	)

	# financial
	fn("financial", "financial", "financial_intelligence", "date_filter")
	for name in (
		"get_financial_overview",
		"get_cash_flow_analysis",
		"get_receivables_analysis",
		"get_payables_analysis",
		"get_forex_exposure",
	):
		fn("financial", "financial", name)
	detail(
		"financial",
		"financial",
		"get_finance_detail",
		(
			"outstanding_ar",
			"overdue_ar_90",
			"outstanding_ap",
			"cash_accounts",
			"working_capital_components",
			"cost_structure_accounts",
			"forex_exposure",
			"top_customers_ar",
			"top_suppliers_ap",
			"overdue_ap_90",
		),
	)

	# general
	for name in (
		"get_ml_status",
		"payment_risk_analysis",
		"get_high_risk_invoices",
		"get_reorder_alerts",
		"product_recommendations",
		"get_ml_insights_summary",
	):
		fn("general", "general", name)
	fn("general", "general", "demand_forecast", extra={"periods": 4, "top_items": 100})
	fn("general", "general", "recommend_for_item", extra={"item_code": "{item}"})
	fn("general", "general", "recommend_for_customer", extra={"customer": "{customer}"})
	fn("general", "general", "recommend_for_cart", extra={"items": "{cart_items}"}, json_params=("items",))
	fn("general", "general", "get_dashboard_data", extra={"dashboard_type": "sales"})
	fn(
		"general",
		"general",
		"generate_presentation_data",
		extra={"dashboard_type": "sales", "presentation_type": "executive"},
	)

	# hr
	for name in (
		"get_hr_overview",
		"get_headcount_analytics",
		"get_attrition_analytics",
		"get_payroll_analytics",
	):
		fn("hr", "hr", name, "period")
	fn("hr", "hr", "get_workforce_planning")
	fn("hr", "hr", "get_hr_insights", extra={"query": "headcount", "complexity": "Medium"})
	fn("hr", "hr", "get_talent_analytics", extra={"focus_area": "retention"})
	fn("hr", "hr", "analyze_hr_query", extra={"query": "attrition"})
	detail(
		"hr",
		"hr",
		"get_hr_detail",
		("total_employees", "recent_exits", "dept_employees", "employment_type", "dept_composition"),
		extra={"employment_type": {"employment_type": "Full-time"}},
	)

	# inventory
	for name in (
		"inventory_intelligence",
		"get_stock_overview",
		"get_turnover_analysis",
		"get_aging_analysis",
		"get_warehouse_analysis",
		"get_transfer_recommendations",
		"get_dead_stock",
		"inventory_classification",
	):
		fn("inventory", "inventory", name, "date_filter")
	fn("inventory", "inventory", "get_inventory_recommendations")
	fn("inventory", "inventory", "item_breakeven", "fy", extra={"period": "Quarterly"})
	detail(
		"inventory",
		"inventory",
		"get_inventory_detail",
		(
			"total_skus",
			"low_stock_items",
			"overstock_items",
			"out_of_stock_items",
			"dead_stock_items",
			"pending_orders",
			"reorder_items",
			"warehouse_stock",
		),
	)

	# manufacturing
	for name in ("get_manufacturing_overview", "get_oee_analysis"):
		fn("manufacturing", "manufacturing", name, "period")
	for name in ("get_capacity_analysis", "get_production_forecast", "get_manufacturing_recommendations"):
		fn("manufacturing", "manufacturing", name)
	detail(
		"manufacturing",
		"manufacturing",
		"get_manufacturing_detail",
		("open_work_orders", "completed_work_orders", "material_requests"),
	)

	# marketing
	for name in ("source_metrics", "cost_per_lead", "territory_leads", "get_marketing_overview"):
		fn("marketing", "marketing", name, "period")
	detail(
		"marketing",
		"marketing",
		"get_crm_detail",
		("leads", "opportunities", "lost_opportunities", "quotations"),
	)

	# model_ops
	fn("model_ops", "model_ops", "model_health")
	fn("model_ops", "model_ops", "lead_conversion")
	fn("model_ops", "model_ops", "gl_anomalies")
	_add(
		"model_ops",
		"model_ops",
		"get_ml_detail",
		"data_volume|default",
		{"metric": "data_volume", "filters": {"doctype": "Sales Invoice"}},
		json_params=("filters",),
	)

	# price
	fn("price", "price", "price_forecast", extra={"item_code": "{purchase_item}", "horizon_days": 30})
	fn("price", "price", "get_selling_price_intelligence")

	# procurement
	for name in (
		"procurement_intelligence",
		"get_procurement_insights",
		"get_spend_overview",
		"get_supplier_performance",
		"get_purchase_analytics",
		"get_price_intelligence",
		"get_procurement_risks",
		"get_procurement_forecast",
	):
		fn("procurement", "procurement", name, "date_filter")
	detail(
		"procurement",
		"procurement",
		"get_procurement_detail",
		(
			"total_pos",
			"supplier_performance",
			"pending_pos",
			"overdue_pos",
			"supplier_invoices",
			"overdue_invoices",
			"item_purchases",
		),
		extra={
			"supplier_performance": {"supplier": "{supplier}"},
			"supplier_invoices": {"supplier": "{supplier}"},
			"item_purchases": {"item_code": "{purchase_item}"},
		},
	)

	# risk
	fn("risk", "risk", "risk_intelligence", "date_filter")
	detail("risk", "risk", "get_risk_detail", ("overdue_invoices", "overdue_payables"))

	# sales
	fn("sales", "sales", "sales_forecast", extra={"periods": 30})
	fn("sales", "sales", "get_forecast_chart_data")
	for name in (
		"sales_intelligence",
		"payment_mix",
		"sales_rep_performance",
		"revenue_breakdown",
		"margin_analysis",
		"sales_comparisons",
		"source_attributed_sales",
		"quotation_analytics",
		"territory_sales_performance",
		"territory_performance",
	):
		fn("sales", "sales", name, "date_filter")
	fn(
		"sales",
		"sales",
		"get_historical_and_forecast_by_dimension",
		"date_filter",
		extra={"dimension": "product_group"},
	)
	detail(
		"sales",
		"sales",
		"get_sales_detail",
		(
			"total_orders",
			"pending_orders",
			"sales_by_territory",
			"quotations",
			"sales_by_source",
			"receivables",
			"unfulfilled_orders",
			"invoices_by_period",
		),
		extra={"invoices_by_period": {"invoice_period": "{invoice_period}"}},
	)

	# search. These two write a Search Activity Log row; the harness rolls the write back.
	fn("search", "search", "perform_cross_dashboard_search", extra={"query": "top customers by revenue"})
	fn("search", "search", "search_domain_data", extra={"domain_id": "sales", "query": "invoices"})
	fn("search", "search", "get_search_suggestions", extra={"partial_query": "top cust"})
	fn("search", "search", "get_search_history", extra={"limit": 20})
	fn(
		"search",
		"search",
		"get_cross_dashboard_navigation",
		extra={"current_context": {"dashboard": "sales"}, "target_query": "customers"},
	)
	fn("search", "search", "get_search_help")
	fn("search", "search", "get_available_search_filters")

	# strategic finance
	fn("strategic_finance", "strategic_finance", "strategic_finance_intelligence")
	fn("strategic_finance", "strategic_finance", "strategic_finance_period", "date_filter")
	fn(
		"strategic_finance",
		"strategic_finance",
		"get_budget_variance_overview",
		extra={"company": "{company}", "fiscal_year": "{fy_narrow}"},
	)

	# tax (period accepts 3m/6m/12m/fy or a custom range)
	for name in ("tax_intelligence", "gst_summary", "itc_health", "tds_summary"):
		fn("tax", "tax", name, "period")
	detail(
		"tax",
		"tax",
		"get_tax_detail",
		(
			"tax_invoices",
			"irn_missing",
			"ewaybill_pending",
			"reconciliation_unactioned",
			"itc_at_risk",
			"action_queue",
			"legal_cases",
			"tds_suppliers_no_pan",
		),
	)

	# analytics: collectors and the AI dashboard (AI provider stubbed off by the harness)
	for kind in ("financial", "sales", "procurement", "inventory", "production", "customer", "hr"):
		for w in ("full", "narrow"):
			_add(
				"analytics",
				"collectors",
				"get_analytics_data",
				f"{kind}|{w}",
				{"analytics_type": kind, "filters": _collector_filters(w)},
				window=w,
				json_params=("filters",),
			)
	_add(
		"analytics",
		"collectors",
		"get_all_analytics_data",
		"full",
		{"filters": _collector_filters("full")},
		window="full",
		json_params=("filters",),
	)
	for kind in ("financial", "sales", "procurement", "inventory", "production", "customer"):
		for w in ("full", "narrow"):
			_add(
				"analytics",
				"ml_engine",
				"get_dashboard",
				f"{kind}|{w}",
				{"dashboard_type": kind, "filters": _collector_filters(w)},
				window=w,
				json_params=("filters",),
				ai_off=True,
			)

	# dashboard chat (reads only)
	fn("dashboard_chat", "dashboard_chat", "get_recent_session", extra={"dashboard_type": "sales"})
	fn("dashboard_chat", "dashboard_chat", "list_sessions", extra={"dashboard_type": "sales", "limit": 10})
	for dtype in ("sales", "financial", "customer", "inventory", "hr"):
		_add(
			"dashboard_chat",
			"dashboard_chat",
			"get_quick_actions",
			dtype,
			{"dashboard_type": dtype},
			window="default",
		)
	return ENTRIES


def _collector_filters(window):
	lo, hi = {"full": ("2025-01-01", "2026-09-14"), "narrow": ("2026-01-01", "2026-06-30")}[window]
	return {"company": "{company}", "from_date": lo, "to_date": hi}


def resolve(entry, entities):
	"""The call's kwargs with placeholders filled and JSON-string params encoded."""

	def fill(value):
		if (
			isinstance(value, str)
			and value.startswith("{")
			and value.endswith("}")
			and value[1:-1] in entities
		):
			return entities[value[1:-1]]
		if isinstance(value, dict):
			return {k: fill(v) for k, v in value.items()}
		if isinstance(value, list):
			return [fill(v) for v in value]
		return value

	kwargs = fill(entry["kwargs"])
	for name in entry["json_params"]:
		if name in kwargs and not isinstance(kwargs[name], str):
			kwargs[name] = json.dumps(kwargs[name])
	return kwargs


# ---------------------------------------------------------------- static verification


def _whitelisted(path):
	tree = ast.parse(Path(path).read_text())
	return {
		n.name
		for n in tree.body
		if isinstance(n, ast.FunctionDef) and any("whitelist" in ast.unparse(d) for d in n.decorator_list)
	}


def check(fork_root=None, nakhoda_root=None):
	"""Return {"unregistered": [...], "missing_in_nakhoda": [...], "stale_skips": [...], "counts": {...}}."""
	fork_root = Path(
		fork_root
		or os.environ.get("NAKHODA_FORK_PKG")
		or "/Users/mac/ERPNext/nakhoda_scratch_fork/apps/insights/insights"
	)
	nakhoda_root = Path(nakhoda_root or Path(__file__).resolve().parents[2])
	build()
	files = {
		**{
			m: fork_root / "api" / "ml" / f"{m}.py"
			for m in (
				"breakeven",
				"customer",
				"esg",
				"executive",
				"financial",
				"general",
				"hr",
				"inventory",
				"manufacturing",
				"marketing",
				"model_ops",
				"price",
				"procurement",
				"risk",
				"sales",
				"search",
				"strategic_finance",
				"tax",
			)
		},
		"dashboard_chat": fork_root / "api" / "dashboard_chat.py",
		"ai_insights": fork_root / "api" / "ai_insights.py",
		"knowledge_base": fork_root / "api" / "knowledge_base.py",
		"ml_engine": fork_root / "analytics" / "ml_engine.py",
		"collectors": fork_root / "analytics" / "collectors" / "api.py",
	}
	registered = {(e["fork"].rsplit(".", 2)[1], e["fork"].rsplit(".", 1)[1]) for e in ENTRIES}
	by_module = {m: _whitelisted(p) for m, p in files.items()}
	unregistered = []
	for module, names in by_module.items():
		short = {"ml_engine": "ml_engine", "collectors": "api"}.get(module, module)
		for name in sorted(names):
			if (short, name) not in registered and f"{module}.{name}" not in SKIPPED:
				unregistered.append(f"{module}.{name}")
	stale = [k for k in SKIPPED if k.split(".", 1)[1] not in by_module.get(k.split(".", 1)[0], set())]
	nk_files = {
		p.stem: _whitelisted(p)
		for p in (nakhoda_root / "api" / "intelligence").glob("*.py")
		if p.stem != "__init__"
	}
	missing = sorted(
		{
			e["nakhoda"]
			for e in ENTRIES
			if e["nakhoda"].rsplit(".", 1)[1] not in nk_files.get(e["nakhoda"].rsplit(".", 2)[1], set())
		}
	)
	return {
		"entries": len(ENTRIES),
		"functions": len({e["fork"] for e in ENTRIES}),
		"skipped": len(SKIPPED),
		"unregistered": unregistered,
		"stale_skips": stale,
		"missing_in_nakhoda": missing,
	}


if __name__ == "__main__":
	if "--check" in sys.argv:
		print(json.dumps(check(), indent=1))
	else:
		build()
		print(json.dumps(ENTRIES[:3], indent=1), len(ENTRIES))
