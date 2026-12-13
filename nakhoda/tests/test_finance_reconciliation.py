"""Finance tie-outs on the scratch site (read-only).

Run from the bench `sites` directory:
	NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_finance_reconciliation

The payloads are computed fresh (no cache read or write) once per module, since each
takes about 20 seconds. The module skips when the site cannot be reached. Checks that
need data the site does not have assert shape and null-not-zero instead and say so.
"""

import unittest
from datetime import date

import frappe

SITE = "nkjn.localhost"
FIN = SF = PERIOD = BUDGET = None


def setUpModule():
	global FIN, SF, PERIOD, BUDGET
	try:
		frappe.init(SITE, sites_path=".")
		frappe.connect()
	except Exception as e:  # no site here: nothing to reconcile
		raise unittest.SkipTest(f"{SITE} unavailable: {e}")
	frappe.set_user("Administrator")
	from nakhoda.intelligence.budget_variance_intelligence import BudgetVarianceIntelligence
	from nakhoda.intelligence.financial_intelligence import FinancialIntelligence
	from nakhoda.intelligence.strategic_finance import run_strategic_finance_intelligence, run_strategic_finance_period

	FIN = FinancialIntelligence(date_filter="12m").train()
	SF = run_strategic_finance_intelligence()
	PERIOD = run_strategic_finance_period("fy")
	BUDGET = BudgetVarianceIntelligence().get_budget_variance_overview()


def tearDownModule():
	if frappe.db:
		frappe.destroy()


def _n(v):
	return float(v or 0)


class TestAgingTiesToLedger(unittest.TestCase):
	"""F2: aging buckets sum to the open invoice balance for the same date."""

	def _check(self, side, doctype):
		p = FIN[side]
		buckets = p["aging_buckets"]
		self.assertAlmostEqual(sum(_n(b["amount"]) for b in buckets), _n(p["total_outstanding"]), delta=1.0)
		self.assertEqual(sum(int(b["count"]) for b in buckets), p["invoice_count"])
		self.assertTrue(all(_n(b["amount"]) >= 0 for b in buckets))
		from nakhoda.intelligence.finance_days import open_invoice_balances

		ledger = open_invoice_balances(FIN["company"], doctype, [date.today().isoformat()])[0]
		self.assertAlmostEqual(_n(p["total_outstanding"]), ledger, delta=1.0)
		self.assertIsNotNone(p["gl_balance"])  # control-account balance is shown beside it, not tied to it

	def test_receivables(self):
		self._check("receivables", "Sales Invoice")

	def test_payables(self):
		self._check("payables", "Purchase Invoice")


class TestDaysOutstandingFormula(unittest.TestCase):
	"""F3: DSO / DPO equal open balance over average daily billing, computed by hand."""

	def _hand(self, doctype):
		from nakhoda.intelligence.finance_days import days_outstanding_detail, open_invoice_balances
		from nakhoda.intelligence.utils import date_filter_bounds

		start, end = date_filter_bounds("12m")
		d = days_outstanding_detail(FIN["company"], doctype, start, end)
		self.assertIsNotNone(d, f"no {doctype} billing on the site")
		t = frappe.qb.DocType(doctype)
		from frappe.query_builder.functions import Sum

		billed = (
			frappe.qb.from_(t).select(Sum(t.base_grand_total))
			.where((t.company == FIN["company"]) & (t.docstatus == 1) & t.posting_date.between(d["window_start"], d["window_end"]))
			.run()[0][0]
		)
		window_days = (date.fromisoformat(d["window_end"]) - date.fromisoformat(d["window_start"])).days + 1
		balance = open_invoice_balances(FIN["company"], doctype, [date.today().isoformat()])[0]
		return d, balance / (float(billed) / window_days)

	def test_dso_matches_hand_computation(self):
		d, by_hand = self._hand("Sales Invoice")
		self.assertAlmostEqual(d["days"], by_hand, places=6)
		self.assertAlmostEqual(FIN["receivables"]["current_dso"], by_hand, delta=0.06)

	def test_dpo_matches_hand_computation(self):
		d, by_hand = self._hand("Purchase Invoice")
		self.assertAlmostEqual(d["days"], by_hand, places=6)
		self.assertAlmostEqual(FIN["payables"]["current_dpo"], by_hand, delta=0.06)

	def test_cash_conversion_cycle_is_dso_plus_dio_minus_dpo(self):
		wc = PERIOD["working_capital"]
		if None in (wc["dso"], wc["dio"], wc["dpo"]):
			self.assertIsNone(wc["cash_conversion_cycle"])  # unmeasured, not 0
		else:
			self.assertAlmostEqual(wc["cash_conversion_cycle"], wc["dso"] + wc["dio"] - wc["dpo"], delta=0.2)


class TestCashForecastBounds(unittest.TestCase):
	"""F6: optimistic is never below base and pessimistic never above it."""

	def test_scenarios_bracket_the_base_line_every_day(self):
		cf = SF["cash_forecast"]
		base, opt, pess = cf["base_forecast"], cf["optimistic_forecast"], cf["pessimistic_forecast"]
		self.assertTrue(base)
		self.assertEqual(len(base), len(opt))
		self.assertEqual(len(base), len(pess))
		for b, o, p in zip(base, opt, pess):
			self.assertEqual(b["date"], o["date"])
			self.assertGreaterEqual(o["balance"], b["balance"], b["date"])
			self.assertLessEqual(p["balance"], b["balance"], b["date"])

	def test_weekly_and_end_positions_bracket_too(self):
		cf = SF["cash_forecast"]
		for w in cf["weekly_summary"]:
			self.assertGreaterEqual(w["optimistic_balance"], w["base_balance"])
			self.assertLessEqual(w["pessimistic_balance"], w["base_balance"])
		end = cf["end_of_period"]
		self.assertGreaterEqual(end["optimistic"], end["base"])
		self.assertLessEqual(end["pessimistic"], end["base"])
		self.assertEqual(end["base"], cf["base_forecast"][-1]["balance"])

	def test_forecast_starts_the_day_after_it_was_built(self):
		first = date.fromisoformat(SF["cash_forecast"]["base_forecast"][0]["date"])
		self.assertEqual((first - date.today()).days, 1)  # the frontend's stale check relies on this


class TestThirteenWeek(unittest.TestCase):
	"""F7: opening balance is liquid cash; weekly flows chain and sum to the change in cash."""

	def setUp(self):
		self.tw = SF["thirteen_week_forecast"]
		self.weeks = self.tw["weeks"]
		self.forecast = [w for w in self.weeks if w["is_forecast"]]

	def test_opening_balance_is_liquid_cash(self):
		self.assertAlmostEqual(self.tw["opening_balance"], FIN["cash_flow"]["liquid_cash"], places=2)
		self.assertAlmostEqual(self.forecast[0]["opening_balance"], FIN["cash_flow"]["liquid_cash"], places=2)

	def test_each_week_opens_where_the_last_closed(self):
		for prev, cur in zip(self.weeks, self.weeks[1:]):
			self.assertAlmostEqual(cur["opening_balance"], prev["closing_balance"], places=2, msg=cur["week_label"])

	def test_each_week_closes_at_opening_plus_net_flow(self):
		for w in self.weeks:
			self.assertAlmostEqual(w["closing_balance"], w["opening_balance"] + w["net_flow"], delta=0.05, msg=w["week_label"])
			self.assertAlmostEqual(w["net_flow"], w["inflows"]["total"] - w["outflows"]["total"], delta=0.05, msg=w["week_label"])

	def test_flows_sum_to_the_closing_change(self):
		s = self.tw["summary"]
		self.assertAlmostEqual(sum(w["net_flow"] for w in self.forecast), s["ending_cash"] - self.forecast[0]["opening_balance"], delta=0.5)
		self.assertAlmostEqual(s["ending_cash"], self.forecast[-1]["closing_balance"], places=2)
		self.assertAlmostEqual(s["net_cash_flow"], s["total_inflows"] - s["total_outflows"], delta=0.5)

	def test_minimum_balance_is_the_lowest_week_close(self):
		s = self.tw["summary"]
		self.assertAlmostEqual(s["minimum_balance"], min(w["closing_balance"] for w in self.forecast), places=2)


class TestSameFigureOnEveryTab(unittest.TestCase):
	"""F9: one figure, one value, wherever it appears."""

	def test_liquid_cash(self):
		cash = FIN["cash_flow"]["liquid_cash"]
		for name, v in (
			("executive summary", SF["executive_summary"]["cash_liquid"]),
			("cash forecast", SF["cash_forecast"]["current_cash"]),
			("13-week", SF["thirteen_week_forecast"]["opening_balance"]),
		):
			self.assertAlmostEqual(v, cash, places=2, msg=name)

	def test_working_capital_cash_is_total_cash_including_deposits(self):
		self.assertAlmostEqual(PERIOD["working_capital"]["cash"], FIN["cash_flow"]["total_cash"], places=2)

	def test_working_capital_balances_match_receivables_and_payables(self):
		wc = PERIOD["working_capital"]
		self.assertAlmostEqual(wc["receivables"], FIN["receivables"]["total_outstanding"], delta=1.0)
		self.assertAlmostEqual(wc["total_current_liabilities"], FIN["payables"]["total_outstanding"], delta=1.0)

	def test_dso_and_dpo(self):
		wc = PERIOD["working_capital"]
		self.assertEqual(wc["dso"], FIN["receivables"]["current_dso"])
		self.assertEqual(wc["dpo"], FIN["payables"]["current_dpo"])

	def test_profit_and_revenue_overview_vs_executive(self):
		o, e = FIN["overview"], SF["executive_summary"]
		self.assertAlmostEqual(o["ytd_revenue"], e["ytd_revenue"], places=2)
		self.assertAlmostEqual(o["ytd_expenses"], e["ytd_expenses"], places=2)
		self.assertAlmostEqual(o["ytd_profit"], e["ytd_net_income"], places=2)
		self.assertAlmostEqual(o["ytd_ebitda"], e["ytd_ebitda"], places=2)
		self.assertAlmostEqual(o["net_margin"], e["net_margin"], delta=0.05)

	def test_ratio_cards_margins_equal_the_current_ratios(self):
		rt = PERIOD["ratio_trends"]
		cards = {c["name"]: c["value"] for c in rt["ratio_cards"]}
		self.assertEqual(cards["Gross Margin"], rt["current_ratios"]["gross_margin"])
		self.assertEqual(cards["Net Margin"], rt["current_ratios"]["net_margin"])


class TestForexRateDate(unittest.TestCase):
	"""F8: unrealised gain or loss states the rate date it was measured at. The site has no foreign
	currency invoice, so the revaluation itself is covered by test_finance_forex_rate_date; this
	asserts the live payload's shape."""

	def test_totals_and_basis(self):
		fx = FIN["forex"]
		self.assertTrue(fx["rate_basis"])
		self.assertIn("rates_as_of", fx)
		self.assertIsInstance(fx["unrated_currencies"], list)
		if not fx["exposure_summary"]:  # deferred: nothing to revalue on this site
			self.assertEqual(fx["net_unrealized"], 0.0)  # no exposure: a true zero
			self.assertIsNone(fx["rates_as_of"])
			return
		for row in fx["exposure_summary"]:
			self.assertEqual(row["rate_date"] is None, row["current_rate"] is None)
		self.assertAlmostEqual(fx["net_unrealized"] or 0, (fx["total_unrealized_ar"] or 0) - (fx["total_unrealized_ap"] or 0), delta=0.01)


class TestBudgetVarianceEmptySite(unittest.TestCase):
	"""F5 (live part): without a submitted Budget nothing is invented. Adverse/favourable and exact
	cost-centre matching are covered on seeded fixtures in test_budget_variance_rules."""

	def test_no_budget_means_no_figures_not_zeros(self):
		self.assertIn("has_budget", BUDGET)
		if BUDGET["has_budget"]:
			self.skipTest("site has a Budget; the seeded rules are in test_budget_variance_rules")
		self.assertFalse(BUDGET.get("summary"))
		self.assertFalse(BUDGET.get("errors"))


if __name__ == "__main__":
	unittest.main()
