"""Finance and Strategic finance compute cold inside a budget, without per-week tax queries.

Run from the bench `sites` directory:
	NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_finance_cold_budget

Measured on the scratch site (nkjn.localhost, quiet machine): Finance 7 s, Strategic finance
5-6 s, its period view 4-5 s. The 13-week forecast used to ask for GST output, GST input and TDS
once per due date (about 17 statements, 20 s of it ibis compile on a loaded machine); it now asks
once per source for the whole horizon. The budget is generous (60 s) because the same work took
5x longer on a loaded host; the query-count checks are what pin the repeated-query fix.
"""

import time
import unittest
from datetime import date, timedelta
from unittest import mock

import frappe

SITE = "nkjn.localhost"
COLD_BUDGET_SECONDS = 60.0


def setUpModule():
	try:
		frappe.init(SITE, sites_path=".")
		frappe.connect()
	except Exception as e:  # no site here: nothing to time
		raise unittest.SkipTest(f"{SITE} unavailable: {e}")
	frappe.set_user("Administrator")


def tearDownModule():
	if frappe.db:
		frappe.destroy()


def _model():
	from nakhoda.intelligence.strategic_finance.model import StrategicFinanceIntelligence

	frappe.local.nakhoda_ml_executed = None
	return StrategicFinanceIntelligence()


class TestFinanceColdBudget(unittest.TestCase):
	def _timed(self, fn):
		frappe.local.nakhoda_ml_executed = frappe.local.nakhoda_gp_line_cache = None
		frappe.local.nakhoda_gl_ledger = None
		start = time.perf_counter()
		payload = fn()
		took = time.perf_counter() - start
		self.assertEqual(payload.get("status"), "success")
		self.assertLess(took, COLD_BUDGET_SECONDS, f"cold compute took {took:.1f}s")

	def test_financial_intelligence_cold(self):
		from nakhoda.intelligence.financial_intelligence import FinancialIntelligence

		self._timed(lambda: FinancialIntelligence(date_filter="12m").train())

	def test_strategic_finance_cold(self):
		from nakhoda.intelligence.strategic_finance import run_strategic_finance_intelligence

		self._timed(run_strategic_finance_intelligence)

	def test_strategic_finance_period_cold(self):
		from nakhoda.intelligence.strategic_finance import run_strategic_finance_period

		self._timed(lambda: run_strategic_finance_period("fy"))


class TestScheduledTaxQueries(unittest.TestCase):
	def setUp(self):
		from nakhoda.intelligence.india_tax_intelligence import data as tax

		if not tax.check_india_compliance_installed():
			self.skipTest("india_compliance not installed: scheduled taxes are 0 without queries")
		self.tax = tax
		today = date.today()
		self.first = today - timedelta(days=today.weekday())
		self.last = self.first + timedelta(weeks=13) - timedelta(days=1)

	def test_horizon_loads_each_source_once(self):
		from nakhoda.intelligence.strategic_finance import data

		model = _model()
		with (
			mock.patch.object(self.tax, "get_gst_output_tax", wraps=self.tax.get_gst_output_tax) as out,
			mock.patch.object(self.tax, "get_gst_input_tax", wraps=self.tax.get_gst_input_tax) as inp,
			mock.patch.object(self.tax, "get_tds_summary", wraps=self.tax.get_tds_summary) as tds,
		):
			data.prefetch_scheduled_taxes(model, self.first, self.last)
			for week in range(13):
				start = self.first + timedelta(weeks=week)
				data.get_scheduled_taxes(model, start, start + timedelta(days=6))
		self.assertEqual((out.call_count, inp.call_count, tds.call_count), (1, 1, 0))

	def test_range_equals_month_by_month(self):
		"""The batching rests on this: a wide window returns the same per-month figures."""
		from nakhoda.intelligence.strategic_finance import data

		batched = _model()
		data.prefetch_scheduled_taxes(batched, self.first, self.last)
		memo = data._scheduled_tax_memo(batched)
		self.assertTrue(memo["gst"], "the horizon holds at least one due date")
		for month in memo["gst"]:
			year, mon = map(int, month.split("-"))
			start = date(year, mon, 1)
			end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
			single = _model()
			data._load_scheduled_tax_months(single, [(start, end)])
			alone = data._scheduled_tax_memo(single)
			self.assertEqual(memo["gst"][month], alone["gst"][month], month)
			self.assertEqual(memo["tds"][month], alone["tds"][month], month)

	def test_tds_matches_summary(self):
		"""The monthly TDS figure is the one `get_tds_summary` reports as total_payable."""
		from nakhoda.intelligence.strategic_finance import data

		model = _model()
		today = date.today()
		end = today.replace(day=1) - timedelta(days=1)
		start = end.replace(day=1)
		data._load_scheduled_tax_months(model, [(start, end)])
		summary = self.tax.get_tds_summary(model, str(start), str(end))
		self.assertEqual(data._scheduled_tax_memo(model)["tds"][start.strftime("%Y-%m")], float(summary["total_payable"]))


class TestPermissionMemos(unittest.TestCase):
	def test_readers_and_companies_resolved_once_per_request(self):
		from nakhoda.intelligence import permissions

		frappe.local.insights_ml_permissions = None
		with mock.patch.object(permissions, "_parents", wraps=permissions._parents) as parents:
			permissions._permitted_readers("Sales Invoice Item")
			permissions._permitted_readers("Sales Invoice Item")
		self.assertEqual(parents.call_count, 1)

		with mock.patch.object(frappe, "get_list", wraps=frappe.get_list) as get_list:
			permissions.permitted_company(None)
			permissions.permitted_companies(None)
		company_reads = [c for c in get_list.call_args_list if c.args and c.args[0] == "Company"]
		self.assertEqual(len(company_reads), 1)


class TestExecutiveLeanPaths(unittest.TestCase):
	"""The Executive rollup computes only what it reads of Finance and Risk. These pin that the
	lean paths return the same figures as the full pipelines."""

	def setUp(self):
		frappe.local.nakhoda_ml_executed = frappe.local.nakhoda_gp_line_cache = frappe.local.nakhoda_gl_ledger = None

	def test_finance_executive_view_matches_train(self):
		from nakhoda.intelligence.financial_intelligence import FinancialIntelligence

		window = "custom:2025-04-01:2026-03-31"
		lean = FinancialIntelligence(date_filter=window).executive_view()
		full = FinancialIntelligence(date_filter=window).train()
		for key in ("revenue", "expenses", "profit", "start", "end"):
			self.assertEqual(lean["overview"]["period"][key], full["overview"]["period"][key], key)
		for key in ("as_of", "total_cash", "liquid_cash", "runway_months", "runway_severity", "runway_basis"):
			self.assertEqual(lean["cash_flow"][key], full["cash_flow"][key], key)

	def test_risk_headline_matches_full_scores(self):
		from nakhoda.intelligence.risk_intelligence import run_risk_headline, run_risk_intelligence

		lean = run_risk_headline()["overview"]
		full = run_risk_intelligence()["overview"]
		self.assertEqual(lean["aggregate_risk_score"], full["aggregate_risk_score"])
		self.assertEqual(
			{k: v["score"] for k, v in lean["risk_components"].items()},
			{k: v["score"] for k, v in full["risk_components"].items()},
		)

	def test_rollup_runs_the_sparklines_beside_the_domains(self):
		from nakhoda.intelligence import executive_intelligence as ex

		seen = {}

		def fork_map(thunks):
			seen["n"] = len(thunks)
			return [{}] * len(thunks)

		with (
			mock.patch("nakhoda.intelligence.utils.fork_map", fork_map),
			mock.patch.object(ex, "_trend_sparklines", return_value={}) as trends,
			mock.patch.object(ex, "_financial_kpis", return_value={}),
		):
			try:
				ex.get_executive_summary("YTD")
			except Exception:
				pass  # the stubbed domains cannot feed the KPI builders; only the fan-out is under test
		self.assertEqual(seen.get("n"), 10)
		trends.assert_not_called()  # it is a thunk handed to fork_map, not a serial call afterwards
