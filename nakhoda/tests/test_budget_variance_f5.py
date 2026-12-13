"""F5 (backend): duplicate budget rows, budget-to-date against actual-to-date, exact cost-centre scoping
and the endpoint's arguments.

The GL query is simulated (a recording query object, or the SQL text of the real query builder); the
merge, summary and account-actual logic under test is the real code.

	cd ~/ERPNext/nakhoda_scratch && NO_PROXY='*' bench --site nkjn.localhost run-tests --module nakhoda.tests.test_budget_variance_f5
"""

import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from frappe.tests import IntegrationTestCase

from nakhoda.api.intelligence import strategic_finance
from nakhoda.intelligence.budget_variance_intelligence import BudgetVarianceIntelligence

FY_START, FY_END = date(2026, 4, 1), date(2027, 3, 31)


def _budget(account, cc, amount, root="Expense", name="B"):
	return {
		"budget_name": name, "account": account, "cost_center": cc, "budget_amount": amount,
		"start": FY_START, "end": FY_END, "distribution": [], "root_type": root, "account_type": None,
	}


def _model(budgets, actuals, budget_end=FY_END):
	m = object.__new__(BudgetVarianceIntelligence)
	m.fy_start_date, m.fy_end_date, m.budget_end = FY_START, FY_END, budget_end
	m.companies = ["Test Co"]
	m._errors = []
	m._budget_rows = budgets
	m._fetch_actual_data = lambda: actuals
	m._calculate_variance_trend = lambda: "stable"
	m._get_ytd_performance = lambda: {}
	return m


def _actual(account, cc, amount):
	return {"account": account, "cost_center": cc, "actual_amount": amount}


class TestDuplicateBudgetRows(IntegrationTestCase):
	"""Two submitted Budgets on the same account and cost centre must not count the actual twice."""

	def test_actual_counts_once_and_budgets_add_up(self):
		budgets = [_budget("Rent", "CC1", 600.0, name="B1"), _budget("Rent", "CC1", 400.0, name="B2")]
		actuals = [_actual("Rent", "CC1", 900.0)]
		(row,) = _model(budgets, actuals)._merge_budget_actual(budgets, actuals)
		self.assertEqual(row["actual_amount"], 900.0)
		self.assertAlmostEqual(row["budget_amount"], 1000.0)
		self.assertTrue(row["favorable"])  # 900 spent against 1000 is not adverse

	def test_summary_total_actual_is_not_inflated(self):
		budgets = [_budget("Rent", "CC1", 600.0, name="B1"), _budget("Rent", "CC1", 400.0, name="B2")]
		s = _model(budgets, [_actual("Rent", "CC1", 1100.0)])._get_variance_summary()
		self.assertEqual(s["total_actual"], 1100.0)
		self.assertAlmostEqual(s["total_budget"], 1000.0)
		self.assertAlmostEqual(s["adverse_variance"], 100.0)  # not 2 x 1100 - 1000 = 1200 of "spend"
		self.assertEqual(s["favorable_variance"], 0)


class TestSummaryMixedIncomeAndExpense(IntegrationTestCase):
	"""Income and expense lines are not added into one variance: the total uses the profit-and-loss sign."""

	def _summary(self, income_actual, expense_actual):
		budgets = [_budget("Sales", "CC1", 1000.0, root="Income", name="B1"), _budget("Rent", "CC1", 600.0, name="B2")]
		actuals = [_actual("Sales", "CC1", income_actual), _actual("Rent", "CC1", expense_actual)]
		return _model(budgets, actuals)._get_variance_summary()

	def test_income_beat_and_expense_overspend_net_off_instead_of_adding(self):
		s = self._summary(1200.0, 700.0)  # +200 income beat, 100 overspend
		self.assertAlmostEqual(s["total_variance"], 100.0)  # (1200-1000) + (600-700); the old sum was +300
		self.assertAlmostEqual(s["favorable_variance"], 200.0)
		self.assertAlmostEqual(s["adverse_variance"], 100.0)

	def test_total_variance_is_net_actual_profit_less_net_budgeted_profit(self):
		s = self._summary(900.0, 500.0)
		self.assertAlmostEqual(s["total_variance"], (900.0 - 500.0) - (1000.0 - 600.0))

	def test_underspend_with_income_shortfall_is_negative_when_the_profit_is_below_plan(self):
		self.assertAlmostEqual(self._summary(800.0, 550.0)["total_variance"], -150.0)  # -200 income, +50 expense

	def test_percentage_is_of_gross_budget_and_utilisation_is_expense_only(self):
		s = self._summary(1200.0, 700.0)
		self.assertAlmostEqual(s["total_budget"], 1600.0)
		self.assertAlmostEqual(s["variance_percentage"], 100.0 / 1600.0 * 100)
		self.assertAlmostEqual(s["expense_budget"], 600.0)
		self.assertAlmostEqual(s["budget_utilization"], 700.0 / 600.0 * 100)


class TestBudgetToDateAgainstActualToDate(IntegrationTestCase):
	def test_budget_is_prorated_to_the_cut_off_not_the_full_year(self):
		cut_off = date(2026, 9, 30)  # 183 of 365 days
		budgets = [_budget("Rent", "CC1", 3650.0)]
		(row,) = _model(budgets, [_actual("Rent", "CC1", 1830.0)], budget_end=cut_off)._merge_budget_actual(budgets, [_actual("Rent", "CC1", 1830.0)])
		self.assertAlmostEqual(row["budget_amount"], 1830.0)  # 3650 * 183 / 365
		self.assertAlmostEqual(row["variance"], 0.0)  # on pace is on budget, not -50%

	def test_actual_query_stops_at_today_even_for_a_full_year_range(self):
		m = _model([], [])
		query, GLEntry, _, signed = m._signed_actual(FY_START, date(2999, 12, 31))
		sql = str(query.select(GLEntry.account, GLEntry.cost_center))
		self.assertNotIn("2999", sql)


class TestAccountActualCostCentres(IntegrationTestCase):
	"""The per-account line compares a budget on cost centre CC1 only with what posted to CC1."""

	def test_account_actual_is_limited_to_budgeted_cost_centres(self):
		m = _model([_budget("Rent", "CC1", 1000.0), _budget("Rent", "CC2", 500.0, name="B2"), _budget("Fuel", "CC9", 50.0, name="B3")], [])
		seen = []

		class Query:
			def select(self, *a):
				return self

			def where(self, cond):
				seen.append(cond)
				return self

			def run(self):
				return [(10.0,)]

		with patch.object(m, "_signed_actual", return_value=(Query(), _Cols(), None, None)):
			self.assertEqual(m._account_actual("Rent", FY_START, FY_END), 10.0)
		self.assertIn(("cc", "in", ["CC1", "CC2"]), seen)  # not CC9, not every cost centre

	def test_unbudgeted_account_has_no_actual(self):
		m = _model([_budget("Rent", "CC1", 1000.0)], [])
		with patch.object(m, "_signed_actual", side_effect=AssertionError("queried an unbudgeted account")):
			self.assertEqual(m._account_actual("Fuel", FY_START, FY_END), 0.0)


class _Col:
	def __init__(self, name):
		self.name = name

	def __eq__(self, other):
		return (self.name, "==", other)

	def isin(self, values):
		return (self.name, "in", sorted(values))


class _Cols:
	account = _Col("account")
	cost_center = _Col("cc")


class TestEndpointArguments(IntegrationTestCase):
	def test_company_and_fiscal_year_reach_the_model(self):
		model = MagicMock()
		model.get_budget_variance_overview.return_value = {"has_budget": False}
		with (
			patch("nakhoda.intelligence.budget_variance_intelligence.BudgetVarianceIntelligence", return_value=model) as cls,
			patch.object(strategic_finance, "authorize_dashboard"),
			patch.object(strategic_finance.frappe, "has_permission"),
		):
			strategic_finance.get_budget_variance_overview(company="Test Co", fiscal_year="2026-2027")
		cls.assert_called_once_with(company="Test Co", fiscal_year="2026-2027")
		model.get_budget_variance_overview.assert_called_once_with()


if __name__ == "__main__":
	unittest.main()
