"""Selected dashboard windows, channel counts and actual per-rep monthly revenue."""

from datetime import date, datetime
import unittest
from unittest.mock import patch

import ibis
import pandas as pd

from nakhoda.api.intelligence import marketing
from nakhoda.intelligence import hr_intelligence, marketing_source_metrics, sales_intelligence
from nakhoda.intelligence.tab_briefs import hr as hr_briefs


class TestDashboardPeopleSalesRepairs(unittest.TestCase):
	def test_attrition_labels_follow_selected_period(self):
		for period in ("YTD", "TTM", "custom:2026-01-01:2026-03-31"):
			with self.subTest(period=period):
				model = object.__new__(hr_intelligence.HRIntelligence)
				model.period = period
				model.from_date, model.to_date = date(2026, 1, 1), date(2026, 3, 31)
				with (
					patch.object(model, "_compressed_corpora", return_value={"total_exits": 1, "voluntary_exits": 1, "involuntary_exits": 0}),
					patch.object(model, "_headcount_bounds", return_value=(10, 10)),
				):
					metrics = model._analyze_attrition()
				label = "2026-01-01 to 2026-03-31" if period.startswith("custom:") else period
				self.assertEqual(metrics["period_label"], label)
				self.assertIn(label, metrics["label"])
				brief = hr_briefs._attrition({"period": period, "attrition_metrics": metrics})
				self.assertIn(label, brief["headline"])
				if period == "YTD":
					self.assertNotIn("TTM", brief["headline"])

	def _crm_tables(self):
		con = ibis.duckdb.connect()
		lead = pd.DataFrame({
			"creation": pd.to_datetime(["2025-12-31", "2026-01-01", "2026-03-31 23:59:59", "2026-04-01"], format="mixed"),
			"source": ["Old", "Web", "Web", "Future"],
			"territory": ["Old", "East", "East", "Future"],
			"status": ["Converted", "Converted", "Interested", "Converted"],
			"lead_owner": ["a"] * 4, "docstatus": [0] * 4,
		})
		quote = pd.DataFrame({
			"creation": lead["creation"], "source": lead["source"],
			"status": ["Ordered"] * 4, "base_grand_total": [900.0, 100.0, 200.0, 800.0],
			"docstatus": [1] * 4,
		})
		gl = pd.DataFrame({
			"posting_date": pd.to_datetime(["2025-12-31", "2026-01-15", "2026-04-01"]).date,
			"utm_source": ["Web"] * 3, "debit": [900.0, 60.0, 800.0], "docstatus": [1] * 3,
		})
		return {name: con.create_table(name, frame) for name, frame in (("Lead", lead), ("Quotation", quote), ("GL Entry", gl))}

	def test_marketing_sources_territories_and_comparison_use_exact_window(self):
		tables = self._crm_tables()
		period = "custom:2026-01-01:2026-03-31"
		with (
			patch.object(marketing, "t", side_effect=lambda name, **kwargs: tables[name]),
			patch.object(marketing, "_company_currency", return_value="KES"),
		):
			out = marketing._compute_marketing_overview(date(2026, 1, 1), period)
		self.assertEqual(out["kpis"]["new_leads"], 2)
		self.assertEqual(out["kpis"]["won_value"], 300)
		self.assertEqual(out["source_performance"][0]["source"], "Web")
		self.assertEqual(len(out["source_performance"]), 1)
		self.assertEqual(out["source_performance"][0]["leads"], 2)
		self.assertEqual(out["source_performance"][0]["won_value"], 300)
		self.assertEqual(out["territory_performance"], [{"territory": "East", "leads": 2, "converted": 1}])
		self.assertEqual(out["period_comparison"]["current"]["leads"], 2)
		self.assertEqual(out["period_comparison"]["prior"]["leads"], 1)
		self.assertEqual(out["period_end"], "2026-03-31")

	def test_marketing_source_endpoints_share_custom_window_including_end_day(self):
		tables = self._crm_tables()
		with (
			patch.object(marketing_source_metrics, "t", side_effect=lambda name, **kwargs: tables[name]),
			patch.object(marketing.frappe, "has_permission", return_value=True),
		):
			out = marketing.source_metrics("custom:2026-01-01:2026-03-31")["data"]
		self.assertEqual(out["leads_by_source"], [{"source": "Web", "leads": 2}])
		self.assertEqual(out["hot_leads_by_source"], [{"source": "Web", "hot_leads": 1}])
		self.assertEqual(out["cost_per_lead"], [{"source": "Web", "leads": 2, "cost": 60.0, "cost_per_lead": 30.0}])
		self.assertEqual(out["territory_leads"][0]["leads"], 2)

	def test_rep_trends_follow_allocations_company_and_months_with_zero_fill(self):
		con = ibis.duckdb.connect()
		invoices = pd.DataFrame({
			"name": ["Jan", "Mar", "Return", "Outside", "Other"],
			"posting_date": pd.to_datetime(["2026-01-15", "2026-03-15", "2026-03-20", "2026-04-01", "2026-02-15"]).date,
			"base_net_total": [100.0, 200.0, -20.0, 999.0, 888.0],
			"customer": ["C"] * 5, "docstatus": [1] * 5,
			"is_return": [0, 0, 1, 0, 0], "company": ["Target"] * 4 + ["Other"],
		})
		teams = pd.DataFrame({
			"parent": ["Jan", "Jan", "Mar", "Mar", "Return", "Outside", "Other"],
			"parenttype": ["Sales Invoice"] * 7,
			"sales_person": ["A", "B", "A", "B", "A", "A", "A"],
			"allocated_amount": [60.0, 40.0, 150.0, 50.0, -20.0, 999.0, 888.0],
			"incentives": [0.0] * 7,
		})
		tables = {name: con.create_table(name, frame) for name, frame in (("Sales Invoice", invoices), ("Sales Team", teams))}
		gp = pd.DataFrame(columns=["parent", "gross_profit", "base_net_total"])
		with (
			patch.object(sales_intelligence, "t", side_effect=lambda name: tables[name]),
			patch.object(sales_intelligence, "cached_gp_lines", return_value=gp),
		):
			out = sales_intelligence.analyze_sales_reps("custom:2026-01-01:2026-03-31", company="Target")
		reps = {rep["sales_person"]: rep for rep in out["reps"]}
		self.assertEqual(reps["A"]["trend"], [{"period": "2026-01", "revenue": 60.0}, {"period": "2026-02", "revenue": 0.0}, {"period": "2026-03", "revenue": 130.0}])
		self.assertEqual([row["revenue"] for row in reps["B"]["trend"]], [40.0, 0.0, 50.0])
		for rep in reps.values():
			self.assertEqual(sum(row["revenue"] for row in rep["trend"]), rep["total_revenue"])
			self.assertEqual(rep["total_incentives"], 0)
		self.assertEqual(out["total_revenue"], 280)
