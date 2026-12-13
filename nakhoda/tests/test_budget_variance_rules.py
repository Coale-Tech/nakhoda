"""F5: budget variance direction (adverse vs favourable) and exact (account, cost center) matching."""

import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from nakhoda.intelligence import budget_variance_intelligence as bv
from nakhoda.intelligence.budget_variance_intelligence import BudgetVarianceIntelligence, _is_favorable, sum_budgeted_pairs


def _model(budgets, actuals):
	m = object.__new__(BudgetVarianceIntelligence)
	m.fy_start_date, m.fy_end_date, m.budget_end = date(2026, 4, 1), date(2027, 3, 31), date(2027, 3, 31)
	m._errors = []
	m._budget_rows = budgets
	m._fetch_actual_data = lambda: actuals
	m._calculate_variance_trend = lambda: "stable"
	m._get_ytd_performance = lambda: {}
	return m


def _budget(account, cc, amount, root="Expense"):
	return {"account": account, "cost_center": cc, "budget_amount": amount, "start": date(2026, 4, 1), "end": date(2027, 3, 31), "distribution": [], "root_type": root, "account_type": None}


class TestFavourable(unittest.TestCase):
	def test_direction_by_root_type(self):
		for root, actual, budget, expected in (
			("Expense", 90, 100, True),
			("Expense", 100, 100, True),  # on budget is not adverse
			("Expense", 101, 100, False),
			("Income", 101, 100, True),
			("Income", 100, 100, False),
			("Income", 99, 100, False),
		):
			with self.subTest(root=root, actual=actual):
				self.assertEqual(_is_favorable(root, actual, budget), expected)

	def test_no_budget_is_neither_favourable_nor_adverse(self):
		self.assertIsNone(_is_favorable("Expense", 50, 0))
		self.assertIsNone(_is_favorable("Income", 50, None))


class TestSummaryDirection(unittest.TestCase):
	def test_underspend_is_favourable_not_adverse(self):
		m = _model([_budget("Rent", "CC1", 1000.0)], [{"account": "Rent", "cost_center": "CC1", "actual_amount": 600.0}])
		s = m._get_variance_summary()
		self.assertEqual(s["adverse_variance"], 0)
		self.assertGreater(s["favorable_variance"], 0)

	def test_overspend_is_adverse_and_income_shortfall_is_adverse(self):
		budgets = [_budget("Rent", "CC1", 1000.0), _budget("Sales", "CC1", 1000.0, "Income")]
		actuals = [
			{"account": "Rent", "cost_center": "CC1", "actual_amount": 1100.0},
			{"account": "Sales", "cost_center": "CC1", "actual_amount": 900.0},
		]
		s = _model(budgets, actuals)._get_variance_summary()
		self.assertEqual(s["favorable_variance"], 0)
		self.assertGreater(s["adverse_variance"], 0)
		self.assertAlmostEqual(s["adverse_variance"], 200.0)  # 100 over on rent plus 100 short on sales

	def test_each_merged_line_carries_its_own_flag(self):
		budgets = [_budget("Rent", "CC1", 1000.0), _budget("Sales", "CC1", 1000.0, "Income")]
		actuals = [
			{"account": "Rent", "cost_center": "CC1", "actual_amount": 900.0},
			{"account": "Sales", "cost_center": "CC1", "actual_amount": 900.0},
		]
		rows = {r["account"]: r["favorable"] for r in _model(budgets, actuals)._merge_budget_actual(budgets, actuals)}
		self.assertEqual(rows, {"Rent": True, "Sales": False})


class TestExactCostCenterMatching(unittest.TestCase):
	def test_merge_matches_the_exact_pair_only(self):
		budgets = [_budget("Rent", "CC1", 1000.0)]
		actuals = [
			{"account": "Rent", "cost_center": "CC1", "actual_amount": 700.0},
			{"account": "Rent", "cost_center": "CC10", "actual_amount": 5000.0},  # prefix of the name, a different cost center
			{"account": "Rent", "cost_center": "CC2", "actual_amount": 9000.0},
		]
		(row,) = _model(budgets, actuals)._merge_budget_actual(budgets, actuals)
		self.assertEqual(row["actual_amount"], 700.0)

	def test_sum_budgeted_pairs_ignores_cross_combinations(self):
		# budgets are A/1 and B/2; A posted to cost center 2 and B to 1 are not budgeted
		posted = [
			{"account": "A", "cost_center": "1", "actual_amount": 10.0},
			{"account": "A", "cost_center": "2", "actual_amount": 1000.0},
			{"account": "B", "cost_center": "1", "actual_amount": 1000.0},
			{"account": "B", "cost_center": "2", "actual_amount": 5.0},
		]
		self.assertEqual(sum_budgeted_pairs(posted, {("A", "1"), ("B", "2")}), 15.0)

	def test_sum_budgeted_pairs_empty(self):
		self.assertEqual(sum_budgeted_pairs([], {("A", "1")}), 0)
		self.assertEqual(sum_budgeted_pairs([{"account": "A", "cost_center": "1", "actual_amount": 3.0}], set()), 0)

	def test_ytd_actual_uses_pairs_and_agrees_with_the_summary_actual(self):
		budgets = [_budget("A", "1", 100.0), _budget("B", "2", 100.0)]
		posted = [
			{"account": "A", "cost_center": "1", "actual_amount": 10.0},
			{"account": "A", "cost_center": "2", "actual_amount": 1000.0},
			{"account": "B", "cost_center": "2", "actual_amount": 5.0},
		]

		class Query:
			def select(self, *a):
				return self

			where = groupby = select

			def run(self, as_dict=False):
				return posted

		col = SimpleNamespace(isin=lambda values: values)
		gl = SimpleNamespace(account=col, cost_center=col)
		m = _model(budgets, [])
		with patch.object(m, "_signed_actual", return_value=(Query(), gl, None, None)):
			ytd = m._budgeted_actual(date(2026, 4, 1), date(2027, 3, 31))
		summary_actual = sum(r["actual_amount"] for r in m._merge_budget_actual(budgets, [p for p in posted if p["cost_center"] in ("1", "2")]))
		self.assertEqual(ytd, 15.0)
		self.assertEqual(ytd, summary_actual)

	def test_no_budget_means_no_query(self):
		m = _model([], [])
		with patch.object(m, "_signed_actual", side_effect=AssertionError("queried without a budget")):
			self.assertEqual(m._budgeted_actual(date(2026, 4, 1), date(2026, 4, 30)), 0.0)


class TestVarianceStatus(unittest.TestCase):
	def test_status_cut_points_are_symmetric_in_sign(self):
		m = object.__new__(BudgetVarianceIntelligence)
		for pct, expected in ((0, "excellent"), (5, "excellent"), (5.1, "good"), (10, "good"), (15, "acceptable"), (25, "poor"), (25.1, "critical"), (-5, "excellent"), (-25.1, "critical")):
			with self.subTest(pct=pct):
				self.assertEqual(m._get_variance_status(pct), expected)


if __name__ == "__main__":
	unittest.main()
