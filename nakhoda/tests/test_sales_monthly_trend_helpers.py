"""Prior-year month lookup and per-month top driver used by `comparisons.monthly_trend`."""

from datetime import date
import unittest

from nakhoda.intelligence.sales_intelligence import _prior_year_period, _top_drivers, _years_back


class TestSalesMonthlyTrendHelpers(unittest.TestCase):
	def test_years_back_handles_leap_day(self):
		self.assertEqual(_years_back(date(2026, 3, 10)), date(2025, 3, 10))
		self.assertEqual(_years_back(date(2028, 2, 29)), date(2027, 2, 28))

	def test_prior_year_period(self):
		self.assertEqual(_prior_year_period("2026-01"), "2025-01")

	def test_top_drivers_pick_largest_positive_and_share(self):
		rows = [
			{"period": "2026-01", "name": "A", "revenue": 30},
			{"period": "2026-01", "name": "B", "revenue": 70},
			{"period": "2026-01", "name": "C", "revenue": -20},
			{"period": "2026-02", "name": "A", "revenue": -5},
		]
		out = _top_drivers(rows, {"2026-01": 80, "2026-02": 0})
		self.assertEqual(out["2026-01"], {"name": "B", "revenue": 70.0, "share_pct": 87.5})
		self.assertNotIn("2026-02", out)
