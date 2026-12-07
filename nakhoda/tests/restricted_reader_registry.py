"""Classification of every ported read endpoint for `test_restricted_reader`.

Generated from a probe on the jkm-data scratch site (nkjn): each endpoint was called as Administrator and as
the fixture users a and b. `ROW_SENSITIVE`: both restricted answers differ from Administrator. `ROW_INSENSITIVE`:
identical, with the reason. `NOT_READ_ENDPOINTS`: refused the fixture roles, or write/session endpoints.
`NEEDS_ARGS` also holds the arguments for those, so `test_endpoint_guard` can reach their gates."""

#: Endpoints whose answer must differ between a restricted user and Administrator on the fixture.
ROW_SENSITIVE: set[str] = {
	"nakhoda.api.intelligence.analytics.get_all_analytics_data",
	"nakhoda.api.intelligence.analytics.get_analytics_data",
	"nakhoda.api.intelligence.analytics.get_dashboard",
	"nakhoda.api.intelligence.breakeven.capital_efficiency",
	"nakhoda.api.intelligence.breakeven.cash_flow_breakeven",
	"nakhoda.api.intelligence.breakeven.item_breakeven",
	"nakhoda.api.intelligence.breakeven.item_lead_breakeven_ratio",
	"nakhoda.api.intelligence.breakeven.predict_breakeven_scenario",
	"nakhoda.api.intelligence.customer.at_risk_customers",
	"nakhoda.api.intelligence.customer.cross_sell_opportunities",
	"nakhoda.api.intelligence.customer.customer_counts",
	"nakhoda.api.intelligence.customer.customer_counts_by_period",
	"nakhoda.api.intelligence.customer.customer_intelligence",
	"nakhoda.api.intelligence.customer.customer_rankings",
	"nakhoda.api.intelligence.customer.customer_revenue_split",
	"nakhoda.api.intelligence.customer.customer_scorecard",
	"nakhoda.api.intelligence.customer.customer_segmentation",
	"nakhoda.api.intelligence.customer.customer_variance",
	"nakhoda.api.intelligence.customer.geographic_insights",
	"nakhoda.api.intelligence.customer.geography_breakdown",
	"nakhoda.api.intelligence.customer.geography_options",
	"nakhoda.api.intelligence.customer.get_customer_detail",
	"nakhoda.api.intelligence.customer.get_segment_summary",
	"nakhoda.api.intelligence.customer.next_best_actions",
	"nakhoda.api.intelligence.customer.purchase_patterns",
	"nakhoda.api.intelligence.executive.analyze_executive_query",
	"nakhoda.api.intelligence.executive.get_business_health_score",
	"nakhoda.api.intelligence.executive.get_department_insights",
	"nakhoda.api.intelligence.executive.get_executive_alerts",
	"nakhoda.api.intelligence.executive.get_executive_detail",
	"nakhoda.api.intelligence.executive.get_executive_insights",
	"nakhoda.api.intelligence.executive.get_executive_kpis",
	"nakhoda.api.intelligence.executive.get_executive_summary",
	"nakhoda.api.intelligence.executive.get_executive_trends",
	"nakhoda.api.intelligence.executive.get_strategic_recommendations",
	"nakhoda.api.intelligence.financial.get_cash_flow_analysis",
	"nakhoda.api.intelligence.financial.get_finance_detail",
	"nakhoda.api.intelligence.financial.get_financial_overview",
	"nakhoda.api.intelligence.financial.get_forex_exposure",
	"nakhoda.api.intelligence.general.demand_forecast",
	"nakhoda.api.intelligence.general.generate_presentation_data",
	"nakhoda.api.intelligence.general.get_high_risk_invoices",
	"nakhoda.api.intelligence.general.get_reorder_alerts",
	"nakhoda.api.intelligence.general.payment_risk_analysis",
	"nakhoda.api.intelligence.general.product_recommendations",
	"nakhoda.api.intelligence.general.recommend_for_cart",
	"nakhoda.api.intelligence.general.recommend_for_customer",
	"nakhoda.api.intelligence.general.recommend_for_item",
	"nakhoda.api.intelligence.general.run_all_models",
	"nakhoda.api.intelligence.inventory.get_aging_analysis",
	"nakhoda.api.intelligence.inventory.get_dead_stock",
	"nakhoda.api.intelligence.inventory.get_inventory_detail",
	"nakhoda.api.intelligence.inventory.get_inventory_recommendations",
	"nakhoda.api.intelligence.inventory.get_stock_overview",
	"nakhoda.api.intelligence.inventory.get_turnover_analysis",
	"nakhoda.api.intelligence.inventory.get_warehouse_analysis",
	"nakhoda.api.intelligence.inventory.inventory_classification",
	"nakhoda.api.intelligence.inventory.inventory_intelligence",
	"nakhoda.api.intelligence.inventory.item_breakeven",
	"nakhoda.api.intelligence.inventory.train_inventory_intelligence",
	"nakhoda.api.intelligence.marketing.cost_per_lead",
	"nakhoda.api.intelligence.marketing.get_crm_detail",
	"nakhoda.api.intelligence.marketing.get_marketing_overview",
	"nakhoda.api.intelligence.marketing.source_metrics",
	"nakhoda.api.intelligence.marketing.territory_leads",
	"nakhoda.api.intelligence.model_ops.gl_anomalies",
	"nakhoda.api.intelligence.model_ops.lead_conversion",
	"nakhoda.api.intelligence.price.get_selling_price_intelligence",
	"nakhoda.api.intelligence.price.price_forecast",
	"nakhoda.api.intelligence.risk.get_risk_detail",
	"nakhoda.api.intelligence.risk.risk_intelligence",
	"nakhoda.api.intelligence.sales.get_forecast_chart_data",
	"nakhoda.api.intelligence.sales.get_historical_and_forecast_by_dimension",
	"nakhoda.api.intelligence.sales.get_sales_detail",
	"nakhoda.api.intelligence.sales.margin_analysis",
	"nakhoda.api.intelligence.sales.payment_mix",
	"nakhoda.api.intelligence.sales.quotation_analytics",
	"nakhoda.api.intelligence.sales.revenue_breakdown",
	"nakhoda.api.intelligence.sales.sales_comparisons",
	"nakhoda.api.intelligence.sales.sales_forecast",
	"nakhoda.api.intelligence.sales.sales_intelligence",
	"nakhoda.api.intelligence.sales.sales_rep_performance",
	"nakhoda.api.intelligence.sales.source_attributed_sales",
	"nakhoda.api.intelligence.sales.territory_performance",
	"nakhoda.api.intelligence.sales.territory_sales_performance",
	"nakhoda.api.intelligence.sales.train_forecast_models",
	"nakhoda.api.intelligence.search.get_search_history",
	"nakhoda.api.intelligence.search.perform_cross_dashboard_search",
	"nakhoda.api.intelligence.search.search_domain_data",
	"nakhoda.api.intelligence.strategic_finance.strategic_finance_intelligence",
	"nakhoda.api.intelligence.strategic_finance.strategic_finance_period",
	"nakhoda.api.intelligence.tax.get_tax_detail",
	"nakhoda.api.intelligence.tax.gst_summary",
	"nakhoda.api.intelligence.tax.itc_health",
	"nakhoda.api.intelligence.tax.tax_intelligence",
	"nakhoda.api.intelligence.tax.tds_summary",
}

#: Endpoints (`module.function`) that carry no row data (settings, status, capability flags),
#: with the reason. They are still called as each user and still must not leak a canary.
ROW_INSENSITIVE: dict[str, str] = {
	"nakhoda.api.intelligence.customer.customer_intelligence_status": "warm-up status message; no rows",
	"nakhoda.api.intelligence.general.get_dashboard_data": "returns a fixed `not_implemented` status; no rows",
	"nakhoda.api.intelligence.general.get_ml_insights_summary": "returns a fixed `not_implemented` status; no rows",
	"nakhoda.api.intelligence.general.get_ml_status": "static model-registry message; no rows",
	"nakhoda.api.intelligence.inventory.get_transfer_recommendations": "empty list for Administrator on this data; no row evidence to claim sensitivity",
	"nakhoda.api.intelligence.search.get_available_search_filters": "static filter list; no rows",
	"nakhoda.api.intelligence.search.get_cross_dashboard_navigation": "navigation options computed from the given context only; no rows",
	"nakhoda.api.intelligence.search.get_search_help": "static help text; no rows",
	"nakhoda.api.intelligence.search.get_search_suggestions": "static suggestion list; no rows",
}

#: Endpoints that take a document name: `module.function` -> the keyword that receives it.
#: Each must raise PermissionError for a name the user cannot read.
DOCUMENT_ENDPOINTS: dict[str, str] = {}

#: Endpoints called with kwargs: `module.function` -> kwargs. Required arguments are listed here;
#: the rest reuse the parity registry's arguments so the answer is the one that was proved.
NEEDS_ARGS: dict[str, dict] = {
	"nakhoda.api.intelligence.knowledge_base.reindex_knowledge_base": {"kb_name": "NKCANARY Knowledge Base"},
	"nakhoda.api.intelligence.analytics.get_all_analytics_data": {
		"filters": '{"from_date": "2025-01-01", "to_date": "2026-09-14"}'
	},
	"nakhoda.api.intelligence.analytics.get_analytics_data": {
		"analytics_type": "financial",
		"filters": '{"from_date": "2025-01-01", "to_date": "2026-09-14"}',
	},
	"nakhoda.api.intelligence.analytics.get_dashboard": {
		"dashboard_type": "financial",
		"filters": '{"from_date": "2025-01-01", "to_date": "2026-09-14"}',
	},
	"nakhoda.api.intelligence.breakeven.breakeven_summary": {"fiscal_year": "2526", "period": "Quarterly"},
	"nakhoda.api.intelligence.breakeven.capital_efficiency": {"fiscal_year": "2526", "period": "Quarterly"},
	"nakhoda.api.intelligence.breakeven.cash_flow_breakeven": {"fiscal_year": "2526", "period": "Quarterly"},
	"nakhoda.api.intelligence.breakeven.employee_breakeven": {"fiscal_year": "2526", "period": "Quarterly"},
	"nakhoda.api.intelligence.breakeven.item_breakeven": {"fiscal_year": "2526", "period": "Quarterly"},
	"nakhoda.api.intelligence.breakeven.item_lead_breakeven_ratio": {
		"fiscal_year": "2526",
		"period": "Quarterly",
	},
	"nakhoda.api.intelligence.breakeven.predict_breakeven_scenario": {
		"fiscal_year": "2526",
		"period": "Quarterly",
	},
	"nakhoda.api.intelligence.customer.customer_360": {
		"date_filter": "custom:2025-01-01:2026-09-14",
		"customer_id": "CS00362",
	},
	"nakhoda.api.intelligence.customer.customer_360_detail": {
		"date_filter": "custom:2025-01-01:2026-09-14",
		"customer_id": "CS00362",
	},
	"nakhoda.api.intelligence.customer.customer_counts": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.customer.customer_counts_by_period": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.customer.customer_intelligence": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.customer.customer_intelligence_status": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.customer.customer_rankings": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.customer.customer_revenue_split": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.customer.customer_scorecard": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.customer.customer_segmentation": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.customer.customer_variance": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.customer.geography_breakdown": {
		"date_filter": "custom:2025-01-01:2026-09-14",
		"dimension": "territory",
	},
	"nakhoda.api.intelligence.customer.geography_options": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.customer.get_customer_detail": {
		"metric": "total_customers",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.customer.get_segment_summary": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.customer.purchase_patterns": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.dashboard_chat.get_quick_actions": {"dashboard_type": "sales"},
	"nakhoda.api.intelligence.dashboard_chat.get_recent_session": {"dashboard_type": "sales"},
	"nakhoda.api.intelligence.dashboard_chat.list_sessions": {"dashboard_type": "sales", "limit": 10},
	"nakhoda.api.intelligence.esg.get_esg_detail": {
		"metric": "employees_diversity",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.esg.get_esg_overview": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.executive.analyze_executive_query": {
		"period": "custom:2025-01-01:2026-09-14",
		"query": "how is the business doing",
	},
	"nakhoda.api.intelligence.executive.get_business_health_score": {
		"period": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.executive.get_department_insights": {
		"period": "custom:2025-01-01:2026-09-14",
		"department": "sales",
		"query": "sales",
	},
	"nakhoda.api.intelligence.executive.get_executive_alerts": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.executive.get_executive_detail": {
		"metric": "revenue_invoices",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.executive.get_executive_insights": {
		"period": "custom:2025-01-01:2026-09-14",
		"query": "revenue and receivables",
		"complexity": "Medium",
	},
	"nakhoda.api.intelligence.executive.get_executive_kpis": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.executive.get_executive_summary": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.executive.get_executive_trends": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.executive.get_recent_executive_reports": {"limit": 10},
	"nakhoda.api.intelligence.executive.get_strategic_recommendations": {
		"period": "custom:2025-01-01:2026-09-14",
		"focus_area": "overall",
	},
	"nakhoda.api.intelligence.financial.financial_intelligence": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.financial.get_finance_detail": {
		"metric": "outstanding_ar",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.general.demand_forecast": {"periods": 4, "top_items": 100},
	"nakhoda.api.intelligence.general.generate_presentation_data": {
		"dashboard_type": "sales",
		"presentation_type": "executive",
	},
	"nakhoda.api.intelligence.general.get_dashboard_data": {"dashboard_type": "sales"},
	"nakhoda.api.intelligence.general.recommend_for_cart": {"items": '["KCL97TIND", "FeSH"]'},
	"nakhoda.api.intelligence.general.recommend_for_customer": {"customer": "CS00362"},
	"nakhoda.api.intelligence.general.recommend_for_item": {"item_code": "KCL97TIND"},
	"nakhoda.api.intelligence.hr.analyze_hr_query": {"query": "attrition"},
	"nakhoda.api.intelligence.hr.get_attrition_analytics": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.hr.get_headcount_analytics": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.hr.get_hr_detail": {
		"metric": "total_employees",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.hr.get_hr_insights": {"query": "headcount", "complexity": "Medium"},
	"nakhoda.api.intelligence.hr.get_hr_overview": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.hr.get_payroll_analytics": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.hr.get_talent_analytics": {"focus_area": "retention"},
	"nakhoda.api.intelligence.inventory.get_aging_analysis": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.inventory.get_dead_stock": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.inventory.get_inventory_detail": {
		"metric": "total_skus",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.inventory.get_stock_overview": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.inventory.get_transfer_recommendations": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.inventory.get_turnover_analysis": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.inventory.get_warehouse_analysis": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.inventory.inventory_classification": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.inventory.inventory_intelligence": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.inventory.item_breakeven": {"fiscal_year": "2526", "period": "Quarterly"},
	"nakhoda.api.intelligence.manufacturing.get_manufacturing_detail": {
		"metric": "open_work_orders",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.manufacturing.get_manufacturing_overview": {
		"period": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.manufacturing.get_oee_analysis": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.marketing.cost_per_lead": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.marketing.get_crm_detail": {
		"metric": "leads",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.marketing.get_marketing_overview": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.marketing.source_metrics": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.marketing.territory_leads": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.model_ops.get_ml_detail": {
		"metric": "data_volume",
		"filters": '{"doctype": "Sales Invoice"}',
	},
	"nakhoda.api.intelligence.price.price_forecast": {"item_code": "CAMTCH", "horizon_days": 30},
	"nakhoda.api.intelligence.procurement.get_price_intelligence": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.get_procurement_detail": {
		"metric": "total_pos",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.procurement.get_procurement_forecast": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.get_procurement_insights": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.get_procurement_risks": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.get_purchase_analytics": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.get_spend_overview": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.get_supplier_performance": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.procurement.procurement_intelligence": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.risk.get_risk_detail": {
		"metric": "overdue_invoices",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.risk.risk_intelligence": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.get_historical_and_forecast_by_dimension": {
		"date_filter": "custom:2025-01-01:2026-09-14",
		"dimension": "product_group",
	},
	"nakhoda.api.intelligence.sales.get_sales_detail": {
		"metric": "total_orders",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.sales.margin_analysis": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.payment_mix": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.quotation_analytics": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.revenue_breakdown": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.sales_comparisons": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.sales_forecast": {"periods": 30},
	"nakhoda.api.intelligence.sales.sales_intelligence": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.sales_rep_performance": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.source_attributed_sales": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.territory_performance": {"date_filter": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.sales.territory_sales_performance": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.search.get_cross_dashboard_navigation": {
		"current_context": {"dashboard": "sales"},
		"target_query": "customers",
	},
	"nakhoda.api.intelligence.search.get_search_history": {"limit": 20},
	"nakhoda.api.intelligence.search.get_search_suggestions": {"partial_query": "top cust"},
	"nakhoda.api.intelligence.search.perform_cross_dashboard_search": {"query": "top customers by revenue"},
	"nakhoda.api.intelligence.search.search_domain_data": {"domain_id": "sales", "query": "invoices"},
	"nakhoda.api.intelligence.strategic_finance.get_budget_variance_overview": {"fiscal_year": "2627"},
	"nakhoda.api.intelligence.strategic_finance.strategic_finance_period": {
		"date_filter": "custom:2025-01-01:2026-09-14"
	},
	"nakhoda.api.intelligence.tax.get_tax_detail": {
		"metric": "tax_invoices",
		"filters": '{"date_filter": "custom:2025-01-01:2026-09-14", "period": "custom:2025-01-01:2026-09-14", "creation_from": "2025-01-01"}',
	},
	"nakhoda.api.intelligence.tax.gst_summary": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.tax.itc_health": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.tax.tax_intelligence": {"period": "custom:2025-01-01:2026-09-14"},
	"nakhoda.api.intelligence.tax.tds_summary": {"period": "custom:2025-01-01:2026-09-14"},
}

#: Write, side-effect or session endpoints, and endpoints whose dashboard gate refuses the fixture's
#: roles (Sales User, Accounts User, Desk User): not a "read endpoint" for this test.
NOT_READ_ENDPOINTS: dict[str, str] = {
	"nakhoda.api.intelligence.ai_insights.get_ai_insights": "calls the configured LLM provider (network, minutes on a local model); not a data read, the gate is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.breakeven.breakeven_summary": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.breakeven.employee_breakeven": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.customer.customer_360": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.customer.customer_360_detail": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.customer.refresh_scores": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.dashboard_chat.get_quick_actions": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.dashboard_chat.get_recent_session": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.dashboard_chat.get_session": "chat session endpoint: reads the caller's own Chat Session by id, no report data",
	"nakhoda.api.intelligence.dashboard_chat.list_sessions": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.dashboard_chat.send_message": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.dashboard_chat.start_new_session": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.dashboard_chat.update_session_context": "chat session endpoint: writes the caller's own Chat Session",
	"nakhoda.api.intelligence.esg.export_esg_report": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.esg.get_esg_detail": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.esg.get_esg_overview": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.executive.download_executive_report": "returns the file URL of one Executive Report by id; gated by has_permission on that document",
	"nakhoda.api.intelligence.executive.generate_executive_report": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.executive.get_executive_reports_status": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.executive.get_recent_executive_reports": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.executive.preview_executive_report_data": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.executive.send_executive_report": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.financial.financial_intelligence": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.financial.get_payables_analysis": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.financial.get_receivables_analysis": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.financial.train_financial_intelligence": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.general.export_presentation_pdf": "renders client-supplied data; reads no site data",
	"nakhoda.api.intelligence.general.export_presentation_powerpoint": "renders client-supplied data; reads no site data",
	"nakhoda.api.intelligence.hr.analyze_hr_query": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_attrition_analytics": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_headcount_analytics": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_hr_detail": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_hr_insights": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_hr_overview": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_payroll_analytics": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_talent_analytics": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.hr.get_workforce_planning": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.knowledge_base.reindex_knowledge_base": "write: rebuilds a knowledge-base index",
	"nakhoda.api.intelligence.manufacturing.get_capacity_analysis": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.manufacturing.get_manufacturing_detail": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.manufacturing.get_manufacturing_overview": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.manufacturing.get_manufacturing_recommendations": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.manufacturing.get_oee_analysis": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.manufacturing.get_production_forecast": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.model_ops.get_ml_detail": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.model_ops.model_health": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.model_ops.retrain": "write: queues model training",
	"nakhoda.api.intelligence.procurement.get_price_intelligence": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_procurement_detail": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_procurement_forecast": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_procurement_insights": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_procurement_risks": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_purchase_analytics": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_spend_overview": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.get_supplier_performance": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.procurement_intelligence": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.procurement.train_procurement_intelligence": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
	"nakhoda.api.intelligence.search.save_search_favorite": "write: stores a search favourite for the caller",
	"nakhoda.api.intelligence.strategic_finance.get_budget_variance_overview": "dashboard gate refuses the fixture roles; refusal is asserted by test_endpoint_guard",
}

#: A restricted fixture user owns no customers, so these answer an error envelope that is the correct
#: empty-scope answer, not a failure. Exact message, so any other error still fails the envelope test.
EMPTY_FOR_RESTRICTED: dict[str, str] = {
	"nakhoda.api.intelligence.customer.customer_intelligence": "No customer data found",
}
