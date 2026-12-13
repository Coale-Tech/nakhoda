"""E2 and E3. The executive headline for each domain equals that domain's own figure,
and alerts and strengths are ranked worst and best first.

The live class reads the scratch site (read-only: it only calls the same compute functions the
dashboards call) and is skipped when no site is reachable. Run from the bench's `sites` directory:
`NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_executive_reconciliation`.
"""

import functools
import os
import unittest

import frappe

from nakhoda.intelligence import executive_intelligence as executive

SITE = os.environ.get("NAKHODA_TEST_SITE", "nkjn.localhost")
PERIOD = "YTD"


def _connect() -> bool:
	if getattr(frappe, "db", None):
		return True
	try:
		frappe.init(site=SITE, sites_path=os.environ.get("NAKHODA_SITES_PATH", "."))
		frappe.connect()
		frappe.set_user("Administrator")
	except Exception:
		return False
	return True


@functools.lru_cache(maxsize=1)
def _summary() -> dict:
	# Once per process: the roll-up forks a worker per domain and a second run in the same process is not clean.
	frappe.set_user("Administrator")
	return executive.get_executive_summary(PERIOD)


def _kpi(value, target, rag, direction="higher_is_better", label="K"):
	return {"label": label, "value": value, "target": target, "rag_status": rag, "direction": direction, "format": "percentage"}


class TestAlertAndStrengthRanking(unittest.TestCase):
	"""E3, offline: the order is a rule on the KPIs, not on dict order."""

	def test_alerts_are_worst_first_within_severity_and_red_before_amber(self):
		kpis = {
			"sales": {
				"mild": _kpi(9, 10, "red", label="Mild"),  # 10% short
				"deep": _kpi(2, 10, "red", label="Deep"),  # 80% short
			},
			"customer": {"watch": _kpi(8, 10, "amber", label="Watch")},
		}
		alerts = executive._executive_alerts(kpis)
		self.assertEqual([a["message"].split(" at ")[0] for a in alerts], ["Deep", "Mild", "Watch"])
		self.assertEqual([a["rag_status"] for a in alerts], ["red", "red", "amber"])
		self.assertLess(alerts[0]["vs_target_pct"], alerts[1]["vs_target_pct"])

	def test_critical_domain_outranks_a_wider_miss_in_a_lower_severity(self):
		kpis = {
			"financial": {"cash": _kpi(9, 10, "red", label="Cash")},  # critical: financial red
			"sales": {"deep": _kpi(1, 10, "red", label="Deep")},  # high: sales red
		}
		self.assertEqual([a["severity"] for a in executive._executive_alerts(kpis)], ["critical", "high"])

	def test_lower_is_better_miss_is_measured_the_right_way_round(self):
		self.assertEqual(executive._vs_target_pct(_kpi(15, 10, "red", "lower_is_better")), -50.0)
		self.assertEqual(executive._vs_target_pct(_kpi(5, 10, "green", "lower_is_better")), 50.0)
		self.assertEqual(executive._vs_target_pct(_kpi(15, 10, "green")), 50.0)

	def test_no_target_or_no_value_has_no_rank_and_sorts_last(self):
		self.assertIsNone(executive._vs_target_pct(_kpi(5, 0, "red")))
		self.assertIsNone(executive._vs_target_pct(_kpi(None, 10, "red")))
		kpis = {"sales": {"a": _kpi(1, 10, "red", label="A"), "b": _kpi(5, 0, "red", label="B")}}
		self.assertEqual([a["message"].split(" at ")[0] for a in executive._executive_alerts(kpis)], ["A", "B"])

	def test_strengths_are_best_first(self):
		kpis = {"sales": {"ok": _kpi(11, 10, "green", label="Ok"), "great": _kpi(20, 10, "green", label="Great")}, "risk": {"low": _kpi(5, 10, "green", "lower_is_better", label="Low")}}
		order = [s["label"].split(" (")[0] for s in executive._strengths(kpis)]
		self.assertEqual(order, ["Great", "Low", "Ok"])
		self.assertEqual([s["vs_target_pct"] for s in executive._strengths(kpis)], [100.0, 50.0, 10.0])

	def test_a_missing_value_is_neither_an_alert_nor_a_strength(self):
		kpis = {"sales": {"gone": _kpi(None, 10, "red"), "none": _kpi(None, 10, "green")}}
		self.assertEqual(executive._executive_alerts(kpis), [])
		self.assertEqual(executive._strengths(kpis), [])


@unittest.skipUnless(_connect(), "needs a site: run from the bench sites dir, or set NAKHODA_TEST_SITE")
class TestExecutiveHeadlinesTieToDomains(unittest.TestCase):
	"""E2: every headline figure is the figure the owning domain's own compute returns for the same window."""

	@classmethod
	def setUpClass(cls):
		cls.summary = _summary()
		cls.kpis = cls.summary["kpis"]
		cls.window = executive._resolve_date_filter(PERIOD)

	def test_people_headcount_attrition_engagement_equal_the_people_dashboard(self):
		from nakhoda.api.intelligence.hr import get_hr_overview

		hr = get_hr_overview(period=PERIOD)["data"]
		k = self.kpis["hr"]
		self.assertEqual(k["headcount"]["value"], hr["headcount_metrics"]["total_employees"])
		self.assertEqual(k["attrition_rate"]["value"], round(hr["attrition_metrics"]["attrition_rate_pct"], 2))
		self.assertEqual(k["engagement_score"]["value"], round(hr["engagement_indicators"]["engagement_score"], 1))

	def test_finance_revenue_and_margin_equal_the_finance_dashboard(self):
		from nakhoda.intelligence.financial_intelligence import FinancialIntelligence

		period = FinancialIntelligence(date_filter=self.window).train()["overview"]["period"]
		k = self.kpis["financial"]
		self.assertAlmostEqual(k["revenue"]["value"], period["revenue"], places=2)
		# The page prints the margin to one decimal, the executive keeps two.
		self.assertAlmostEqual(k["net_margin"]["value"], period["net_margin"], delta=0.05)

	def test_sales_growth_and_revenue_equal_the_sales_dashboard(self):
		from nakhoda.intelligence.sales_intelligence import get_sales_intelligence
		from nakhoda.intelligence.shared_metrics import revenue_growth

		sales = get_sales_intelligence(date_filter=self.window)
		k = self.kpis["sales"]
		self.assertEqual(k["growth_rate"]["value"], round(revenue_growth(sales)["value"], 2))
		# The open pipeline is the Marketing overview's open quote value, not the period's sales revenue.
		from nakhoda.api.intelligence.marketing import get_marketing_overview

		open_quotes = get_marketing_overview(period=PERIOD)["data"]["kpis"]["open_quote_value"]
		pipeline = k["pipeline_value"]["value"]
		if pipeline is None:  # no quotation at all: nothing to measure
			self.assertEqual(open_quotes, 0)
		else:
			self.assertAlmostEqual(pipeline, open_quotes, places=2)

	def test_risk_scores_equal_the_risk_dashboard(self):
		from nakhoda.intelligence.risk_intelligence import run_risk_intelligence

		overview = run_risk_intelligence()["overview"]
		self.assertEqual(self.kpis["risk"]["aggregate_risk"]["value"], round(overview["aggregate_risk_score"], 1))

	def test_customer_scores_equal_the_customer_dashboard(self):
		from nakhoda.api.intelligence.customer import customer_intelligence

		payload = customer_intelligence(date_filter=self.window)
		summary = (payload.get("data") or payload).get("summary") or {}
		if not summary:
			self.skipTest("customer dashboard is still computing")
		k = self.kpis["customer"]
		if k.get("status") == "unavailable":
			self.skipTest("customer domain unavailable on this site")
		self.assertAlmostEqual(k["churn_risk"]["value"], round(summary["avg_churn_risk"], 1), places=1)
		self.assertAlmostEqual(k["health_score"]["value"], round(summary["avg_health_score"], 1), places=1)

	def test_operations_stock_figures_equal_the_inventory_dashboard(self):
		from nakhoda.api.intelligence.inventory import get_stock_overview

		payload = get_stock_overview(date_filter=self.window)
		stock = (payload.get("data") or payload).get("stock_overview") or (payload.get("data") or payload)
		k = self.kpis["operations"]
		if k.get("status") == "unavailable":
			self.skipTest("operations domain unavailable on this site")
		self.assertAlmostEqual(k["inventory_value"]["value"], float(stock["total_value"]), places=2)
		self.assertEqual(k["stockout_rate"]["skus_total"], int(stock["total_skus"]))

	def test_manufacturing_figures_equal_the_manufacturing_dashboard(self):
		from nakhoda.api.intelligence.manufacturing import get_manufacturing_overview

		data = get_manufacturing_overview(period=PERIOD).get("data") or {}
		k = self.kpis["manufacturing"]
		if k.get("status") == "unavailable":
			# The dashboard has no work orders either: the roll-up must agree, not invent a figure.
			self.assertLessEqual(float((data.get("production_metrics") or {}).get("total_work_orders") or 0), 0)
			return
		self.assertAlmostEqual(
			k["on_time_completion"]["value"], round(data["production_metrics"]["completion_rate_pct"], 1), places=1
		)

	def test_finance_revenue_and_sales_revenue_are_the_same_period_and_say_so(self):
		# Two domains report revenue. The ledger (income accounts) and the invoices may differ,
		# but both must cover the executive's window, which the payload states.
		self.assertEqual(self.summary["period"], PERIOD)
		self.assertTrue(self.summary["period_start"] and self.summary["period_end"])
		self.assertIn(PERIOD, self.kpis["financial"]["revenue"]["label"])

	def test_every_unavailable_domain_is_marked_not_zero(self):
		for domain, block in self.kpis.items():
			if block.get("status") == "unavailable":
				self.assertNotIn("value", block, domain)


@unittest.skipUnless(_connect(), "needs a site: run from the bench sites dir, or set NAKHODA_TEST_SITE")
class TestExecutiveAlertsOnTheSite(unittest.TestCase):
	"""E3 on real data."""

	@classmethod
	def setUpClass(cls):
		cls.summary = _summary()

	def test_alerts_are_ranked_and_each_traces_to_a_kpi_off_target(self):
		rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
		by_label = {}
		for block in self.summary["kpis"].values():
			for kpi in (block or {}).values():
				if isinstance(kpi, dict) and kpi.get("label"):
					by_label[kpi["label"]] = kpi
		alerts = self.summary["alerts"]
		self.assertTrue(alerts, "the site has off-target KPIs; an empty list would hide them")
		for rag in ("red", "amber"):
			group = [a for a in alerts if a["rag_status"] == rag]
			keys = [(rank[a["severity"]], a["vs_target_pct"] is None, a["vs_target_pct"] or 0) for a in group]
			self.assertEqual(keys, sorted(keys), f"{rag} alerts out of order")
		for a in alerts:
			kpi = by_label[a["message"].split(" at ")[0]]
			self.assertEqual(kpi["rag_status"], a["rag_status"])
			self.assertIsNotNone(kpi["value"])
			self.assertNotEqual(kpi.get("direction"), "neutral")
			self.assertTrue(a["department"])  # the department is the next-action link target

	def test_strengths_are_green_with_a_target_and_best_first(self):
		strengths = self.summary["strengths"]
		margins = [s["vs_target_pct"] for s in strengths]
		self.assertEqual(margins, sorted(margins, key=lambda m: -(m or 0)))
		for s in strengths:
			domain, key = s["key"].split("-", 1)
			kpi = self.summary["kpis"][domain][key]
			self.assertEqual(kpi["rag_status"], "green")
			self.assertTrue(kpi["target"])


class TestPipelineKpi(unittest.TestCase):
	"""The pipeline KPI is the open pipeline value it is given, never the period's revenue."""

	def test_it_carries_the_open_pipeline_and_not_revenue(self):
		sales = {"summary": {"total_revenue": 999.0}, "revenue_metrics": {"total_revenue": 999.0}}
		self.assertEqual(executive._sales_kpis(sales, 125.0)["pipeline_value"]["value"], 125.0)

	def test_no_pipeline_source_is_none(self):
		sales = {"summary": {"total_revenue": 999.0}}
		self.assertIsNone(executive._sales_kpis(sales)["pipeline_value"]["value"])


if __name__ == "__main__":
	unittest.main()
