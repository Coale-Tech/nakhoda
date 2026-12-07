# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
ML Scheduler Tasks
Manual training of ML models.

Design: every trainer function is invoked directly from the foreground
process, as the calling user (`nakhoda.api.intelligence.model_ops.retrain`
and `general.run_all_models` call them). These functions are NOT registered
in `hooks.py` `scheduler_events` -- every dashboard now computes its own data
fresh via Ibis on each request instead of training then caching a model (see
`nakhoda.intelligence.base`). There is no cache for these functions to warm.

The fork's Administrator-run cache warmers (`run_daily_intelligence`,
`warm_dashboard_caches`, `run_all_ml_models`) and its manager e-mail alerts
(`_send_reorder_alert`, `_send_churn_risk_alert`) are not ported: warming is
per user (`nakhoda.intelligence.utils`), and nothing here e-mails anyone.
"""

import frappe


# ── Individual model trainers ──────────────────────────────────────────────
# Each follows the same pattern:
#   1. Lazy import of the model function/class (inside the function body)
#   2. Compute fresh -- there is no cache to fill; every ML module is pure
#      Ibis now and answers synchronously (see `nakhoda.intelligence.base`)
#   3. frappe.log_error on failure (standard Frappe error logging)
#   4. Return dict with status key



def train_customer_segmentation():
    """Daily: Train customer segmentation model"""
    try:
        from nakhoda.intelligence.customer import compute_rfm_segmentation

        frappe.logger().info("Starting scheduled customer segmentation training")
        result = compute_rfm_segmentation()

        if result.get('status') == 'success':
            frappe.logger().info(
                f"Customer segmentation completed: "
                f"{result.get('total_customers', 0)} customers, "
                f"{len(result.get('segments') or [])} segments"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled customer segmentation failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_sales_forecast():
    """Daily: Train sales forecasting model"""
    try:
        from nakhoda.intelligence.sales_forecasting import run_sales_forecast

        frappe.logger().info("Starting scheduled sales forecast training")
        result = run_sales_forecast()

        if result.get('status') == 'success':
            frappe.logger().info(
                f"Sales forecast completed: method={result.get('method', 'unknown')}"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled sales forecast failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_payment_prediction():
    """Daily: Train payment prediction model"""
    try:
        from nakhoda.intelligence.payment_prediction import PaymentPrediction

        frappe.logger().info("Starting scheduled payment prediction training")
        model = PaymentPrediction()
        result = model.train()

        if result.get('status') == 'success':
            frappe.logger().info(
                f"Payment prediction completed: "
                f"{result.get('training_samples', 0)} training samples scored"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled payment prediction failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_abc_xyz_classification():
    """Daily: Train ABC/XYZ inventory classification"""
    try:
        from nakhoda.intelligence.inventory_intelligence import ABCXYZClassification

        frappe.logger().info("Starting scheduled ABC/XYZ classification")
        model = ABCXYZClassification()
        result = model.train()

        if result.get('status') == 'success':
            frappe.logger().info(
                f"ABC/XYZ classification completed: "
                f"{result.get('total_items', 0)} items classified"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled ABC/XYZ classification failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_demand_forecast():
    """Daily: Train demand forecasting model"""
    try:
        from nakhoda.intelligence.demand_forecasting import DemandForecasting

        frappe.logger().info("Starting scheduled demand forecast training")
        model = DemandForecasting()
        result = model.train()

        if result.get('status') == 'success':
            frappe.logger().info(
                f"Demand forecast completed: "
                f"{result.get('total_items_analyzed', 0)} items analyzed"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled demand forecast failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_product_recommendations():
    """Daily: Train product recommendation model"""
    try:
        from nakhoda.intelligence.product_recommendations import ProductRecommendations

        frappe.logger().info("Starting scheduled product recommendation training")
        model = ProductRecommendations()
        result = model.train()

        if result.get('status') == 'success':
            summary = result.get('transaction_summary', {})
            frappe.logger().info(
                f"Product recommendations completed: "
                f"{summary.get('total_items', 0)} items across "
                f"{summary.get('total_transactions', 0)} transactions"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled product recommendations failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_customer_intelligence():
    """Daily: Train comprehensive customer intelligence model"""
    try:
        from nakhoda.intelligence.customer import compute_customer_intelligence

        frappe.logger().info("Starting scheduled customer intelligence training")
        result = compute_customer_intelligence()

        if result.get('status') == 'success':
            summary = result.get('summary', {})
            at_risk = len(result.get('at_risk_customers', []))
            frappe.logger().info(
                f"Customer intelligence completed: "
                f"{summary.get('total_customers', 0)} customers analyzed, "
                f"{at_risk} at risk"
            )
        else:
            frappe.logger().warning(
                f"Customer intelligence failed: {result.get('message', 'Unknown error')}"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled customer intelligence failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_sales_intelligence():
    """Daily: Train comprehensive sales intelligence model"""
    try:
        from nakhoda.intelligence.sales_intelligence import run_sales_intelligence

        frappe.logger().info("Starting scheduled sales intelligence training")
        result = run_sales_intelligence()

        if result.get('status') == 'success':
            summary = result.get('summary', {})
            frappe.logger().info(
                f"Sales intelligence completed: "
                f"{summary.get('total_transactions', 0)} transactions analyzed, "
                f"Revenue: {summary.get('total_revenue', 0):,.0f}, "
                f"MoM: {summary.get('mom_growth', 0):+.1f}%, "
                f"Margin: {summary.get('overall_margin', 0):.1f}%"
            )
        else:
            frappe.logger().warning(
                f"Sales intelligence failed: {result.get('message', 'Unknown error')}"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled sales intelligence failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_procurement_intelligence():
    """Daily: Train procurement intelligence model."""
    try:
        from nakhoda.intelligence.procurement_intelligence import ProcurementIntelligence

        frappe.logger().info("Starting scheduled procurement intelligence training")
        model = ProcurementIntelligence()
        result = model.train()

        if result.get("status") == "success" or "spend_overview" in result:
            frappe.logger().info("Procurement intelligence training completed")
        else:
            frappe.logger().warning(
                f"Procurement intelligence failed: {result.get('message', 'Unknown error')}"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled procurement intelligence failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_breakeven_engine():
    """Weekly: Train break-even engine and warm caches."""
    try:
        from nakhoda.intelligence.breakeven_engine import BreakevenEngine

        frappe.logger().info("Starting scheduled break-even engine training")
        engine = BreakevenEngine()
        result = engine.train()

        if result.get('status') == 'success':
            data = result.get('data', {})
            frappe.logger().info(
                f"Break-even engine completed: "
                f"coverage={data.get('coverage', 0):.2f}, "
                f"items={len(data.get('item_breakeven', {}).get('items', []))}, "
                f"ROCE={data.get('roce', {}).get('roce', 0):.2f}%"
            )
        else:
            frappe.logger().warning(
                f"Break-even engine failed: {result.get('message', 'Unknown error')}"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled break-even engine failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_india_tax_intelligence():
    """Daily: Train India tax intelligence and warm caches."""
    try:
        from nakhoda.intelligence.india_tax_intelligence import IndiaTaxIntelligence

        frappe.logger().info("Starting scheduled India tax intelligence training")
        model = IndiaTaxIntelligence()
        result = model.train()

        if result.get("status") == "success":
            frappe.logger().info(
                f"India tax intelligence completed: "
                f"gst_summary={len(result.get('gst_summary', []))} months, "
                f"compliance_score={result.get('compliance_score', 0):.1f}"
            )
        else:
            frappe.logger().warning(
                f"India tax intelligence failed: {result.get('message', 'Unknown error')}"
            )

        return result

    except Exception as e:
        frappe.log_error(f"Scheduled India tax intelligence failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_lead_conversion():
    """Daily: fit the lead → win classifier on closed leads and score open ones."""
    try:
        from nakhoda.intelligence.lead_conversion import LeadConversion

        frappe.logger().info("Starting scheduled lead conversion training")
        result = LeadConversion().train()
        frappe.logger().info(f"Lead conversion training: {result.get('status')}")
        return result
    except Exception as e:
        frappe.log_error(f"Scheduled lead conversion training failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}


def train_gl_anomaly():
    """Daily: rank ledger entries by how unlike the rest of the ledger they are."""
    try:
        from nakhoda.intelligence.gl_anomaly import GLAnomalyDetection

        frappe.logger().info("Starting scheduled ledger anomaly scan")
        result = GLAnomalyDetection().train()
        frappe.logger().info(f"Ledger anomaly scan: {result.get('status')}")
        return result
    except Exception as e:
        frappe.log_error(f"Scheduled ledger anomaly scan failed: {str(e)}", "ML Scheduler")
        return {"status": "error", "message": str(e)}
