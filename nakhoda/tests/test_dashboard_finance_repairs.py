"""Executive consumers preserve measured values, missing data and financial margin basis."""

from __future__ import annotations

from datetime import date, datetime
import unittest
from unittest.mock import patch

import ibis

from nakhoda.api.intelligence.executive import _scoped_rollup
from nakhoda.intelligence import executive_intelligence as executive
from nakhoda.intelligence.financial_intelligence import FinancialIntelligence


class TestExecutiveFinanceRepairs(unittest.TestCase):
    def test_successful_source_payloads_reach_executive_cards(self):
        financial = executive._financial_kpis({
            "status": "success",
            "overview": {"ytd_revenue": 1000, "ytd_profit": 100},
            "cash_flow": {"liquid_cash": 200, "runway_months": 2},
        })
        customer = executive._customer_kpis({
            "status": "success",
            "summary": {"avg_churn_risk": 3, "avg_health_score": 80, "avg_clv": 200,
                        "total_customers": 5, "quote_conversion_rate": 40, "total_quotes": 10},
        })
        hr = executive._hr_kpis({
            "status": "success",
            "headcount_metrics": {"total_employees": 10, "net_growth": 2},
            "attrition_metrics": {"attrition_rate_pct": 5},
            "engagement_indicators": {"engagement_score": 75},
        })
        self.assertEqual(financial["revenue"]["value"], 1000)
        self.assertEqual(financial["net_margin"]["value"], 10)
        self.assertEqual(customer["health_score"]["value"], 80)
        self.assertEqual(hr["headcount"]["value"], 10)
        self.assertEqual(hr["headcount"]["net_change"], 2)

    def test_missing_source_metrics_are_not_zero_cards(self):
        financial = executive._financial_kpis({"overview": {"ytd_revenue": 100}})
        customer = executive._customer_kpis({"summary": {"total_customers": 2, "avg_health_score": 80}})
        hr = executive._hr_kpis({"headcount_metrics": {"total_employees": 10}})
        self.assertIsNone(financial["net_margin"]["value"])
        self.assertIsNone(customer["churn_risk"]["value"])
        self.assertIsNone(customer["avg_clv"]["value"])
        self.assertIsNone(customer["quote_conversion"]["value"])
        self.assertIsNone(hr["attrition_rate"]["value"])
        self.assertIsNone(hr["engagement_score"]["value"])

    def test_manufacturing_keeps_measured_completion_without_equipment_data(self):
        result = executive._manufacturing_kpis({
            "production_metrics": {"total_work_orders": 4, "completion_rate_pct": 75},
            "oee_analysis": {"message": "No equipment denominator"},
            "capacity_utilization": {"message": "No capacity denominator"},
        })
        self.assertEqual(result["on_time_completion"]["value"], 75)
        self.assertIsNone(result["oee"]["value"])
        self.assertIsNone(result["capacity_utilization"]["value"])
        self.assertEqual(executive._manufacturing_kpis({
            "production_metrics": {"total_work_orders": 0},
        })["status"], "unavailable")

    def test_health_scores_only_measured_leaves_and_explains_coverage(self):
        kpis = {
            "financial": {"margin": {"value": 10, "rag_status": "green"},
                          "runway": {"value": None, "rag_status": "amber"}},
            "sales": {"growth": {"value": -2, "rag_status": "red"}},
            "hr": {"engagement": {"value": None, "rag_status": "green"}},
            "customer": {"status": "unavailable"},
        }
        health = executive._business_health_score(kpis)
        self.assertEqual(health["department_scores"], {"financial": 100, "sales": 30})
        self.assertAlmostEqual(health["overall_score"], 68.9)
        self.assertEqual(health["coverage"]["scored_departments"], ["financial", "sales"])
        self.assertEqual(health["coverage"]["scored_count"], 2)
        self.assertEqual(health["coverage"]["total_count"], 7)
        self.assertEqual(health["coverage"]["weight_pct"], 45)
        self.assertIn("hr", health["coverage"]["unavailable_departments"])
        scoped = _scoped_rollup({"kpis": kpis, "business_health_score": health}, {"sales"})
        self.assertIsNone(scoped["business_health_score"])
        self.assertEqual(set(scoped["kpis"]), {"sales"})

    def test_empty_health_is_unmeasured_and_zero_is_still_measured(self):
        health = executive._business_health_score({})
        self.assertIsNone(health["overall_score"])
        self.assertEqual(health["overall_rag"], "none")
        measured = executive._business_health_score({
            "sales": {"margin": {"value": 0, "rag_status": "red"}},
        })
        self.assertEqual(measured["department_scores"], {"sales": 30})
        self.assertEqual(measured["overall_score"], 30)
        narrative = executive._narrative({}, health, "YTD")
        self.assertNotIn("0.0/100", narrative)

    def test_executive_gross_margin_uses_costed_margin_not_summary_alias(self):
        result = executive._sales_kpis({
            "summary": {"overall_margin": 7.8, "total_revenue": 1000},
            "margins": {"overall_margin": 32.5, "total_revenue": 1000},
        })
        self.assertEqual(result["profit_margin"]["value"], 32.5)
        self.assertEqual(result["profit_margin"]["target"], 25)
        with patch.object(executive, "revenue_growth", return_value={"value": None, "basis": None}):
            self.assertIsNone(executive._sales_kpis({})["profit_margin"]["value"])

    def test_selected_financial_period_is_used_without_requerying(self):
        with patch.object(executive, "_gl_period_pnl", side_effect=AssertionError("duplicate P&L")):
            result = executive._financial_kpis({
                "overview": {"period": {"revenue": 200, "profit": 40}},
            }, "custom:2026-01-01:2026-02-28")
        self.assertEqual(result["revenue"]["value"], 200)
        self.assertEqual(result["net_margin"]["value"], 20)

    def test_inventory_turns_missing_valuation_remains_unmeasured(self):
        with patch("nakhoda.intelligence.shared_metrics.inventory_turnover", return_value={"turnover_ratio": None}):
            self.assertIsNone(executive._trailing_12m_turns({}))
        self.assertIsNone(executive._trailing_12m_turns({
            "window": {"days": 365}, "overall_turnover_ratio": None,
        }))
        with patch.object(executive, "_trailing_12m_turns", return_value=None):
            result = executive._operations_kpis({}, {})
        self.assertIsNone(result["inventory_turns"]["value"])

    def test_reports_and_agent_do_not_turn_missing_health_into_a_score(self):
        from nakhoda.intelligence.agents.executive_agent import ExecutiveIntelligenceAgent
        from nakhoda.intelligence.reports.executive_reports import ExecutiveReports

        health = executive._business_health_score({})
        report_data = {"executive": {"business_health_score": health}}
        reports = object.__new__(ExecutiveReports)
        reports.currency = "KES"
        with patch("nakhoda.intelligence.reports.executive_reports.logger.error", side_effect=AssertionError("report error")):
            for make_summary in (
                reports._generate_daily_executive_summary,
                reports._generate_weekly_executive_summary,
                reports._generate_monthly_executive_summary,
            ):
                self.assertNotIn("/100", make_summary(report_data))
            self.assertIsNone(reports._extract_daily_key_metrics(report_data)["business_health_score"])
            self.assertEqual(reports._identify_daily_alerts(report_data), [])
            self.assertEqual(reports._assess_monthly_business_health(report_data)["overall_health"], "no_data")
            self.assertNotIn("/100", reports._generate_board_summary(report_data)["executive_summary"])
        agent = object.__new__(ExecutiveIntelligenceAgent)
        compressed = agent.compress_context(report_data["executive"])
        self.assertIsNone(compressed["overall_health_score"])
        self.assertEqual(compressed["coverage"], health["coverage"])
        self.assertNotIn("/100", compressed["summary"])
        self.assertEqual(reports._health_category(0), "needs_attention")


class TestFinancialOverviewMarginRepair(unittest.TestCase):
    def test_overview_exposes_the_same_selected_period_margin_in_both_shapes(self):
        as_of = date(2026, 6, 30)
        con = ibis.duckdb.connect()
        try:
            ledger = con.create_table("finance_repair_ledger", ibis.memtable({
                "posting_date": [as_of, as_of],
                "root_type": ["Income", "Expense"],
                "credit": [1000.0, 0.0], "debit": [0.0, 800.0],
                "account": ["Sales", "Costs"], "account_type": ["Income Account", "Expense Account"],
                "parent_account": ["Income", "Expenses"],
            }))
            model = object.__new__(FinancialIntelligence)
            model.fiscal_year = {"start_date": "2026-01-01"}
            model.date_filter = "12m"
            for margin in (32.5, 0, None):
                with (
                    self.subTest(margin=margin),
                    patch("nakhoda.intelligence.financial_intelligence._today", return_value=as_of.isoformat()),
                    patch("nakhoda.intelligence.financial_intelligence.datetime") as clock,
                    patch.object(model, "_gl_with_account", return_value=ledger),
                    patch.object(model, "_window", return_value=("2026-01-01", as_of.isoformat())),
                    patch.object(model, "_period_pnl", return_value={"gross_margin": margin}),
                ):
                    clock.now.return_value = datetime(2026, 6, 30)
                    overview = model._calculate_financial_overview()
                self.assertEqual(overview["gross_margin"], margin)
                self.assertEqual(overview["period"]["gross_margin"], margin)
        finally:
            con.disconnect()
