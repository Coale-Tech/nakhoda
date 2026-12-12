"""Prior-year headcount points, the TTM start date type, and the seasonal-naive baseline."""

from datetime import date, timedelta
import unittest
from unittest.mock import patch

import ibis
import pandas as pd

from nakhoda.intelligence import hr_intelligence
from nakhoda.intelligence.sales_forecasting import _naive_baseline


class TestPeopleMarketingBaselines(unittest.TestCase):
	def test_headcount_trend_prior_is_the_same_dates_one_year_earlier(self):
		employees = pd.DataFrame({
			"status": ["Active", "Active", "Inactive", "Active"],
			"date_of_joining": pd.to_datetime(["2025-01-01", "2025-02-10", "2025-04-15", "2025-03-05"]),
			"relieving_date": pd.to_datetime(["NaT", "2025-03-20", "NaT", "NaT"]),
		})
		table = ibis.duckdb.connect().create_table("Employee", employees)
		model = object.__new__(hr_intelligence.HRIntelligence)
		model.from_date, model.to_date = date(2026, 2, 1), date(2026, 4, 10)
		with patch.object(hr_intelligence, "t", return_value=table):
			current = model._headcount_trend()
			prior = model._headcount_trend_prior()
		self.assertEqual(len(prior), len(current))
		self.assertEqual([p["aligned_to"] for p in prior], [c["date"] for c in current])
		self.assertEqual([p["headcount"] for p in prior], [1, 2, 2, 2])

	def test_ttm_period_start_is_a_date(self):
		start = hr_intelligence._period_start_date("TTM")
		self.assertIsInstance(start, date)
		self.assertEqual(start.year, date.today().year - 1)

	def test_naive_baseline_scores_model_and_naive_on_the_same_days(self):
		days = [date(2026, 1, 1) + timedelta(days=i) for i in range(14)]
		y = [10.0] * 7 + [20.0] * 7
		fitted = [15.0] * 14
		out = _naive_baseline(days, y, fitted)
		# Only the second week has a value a week earlier: naive says 10 for 20 (sMAPE 66.7), model says 15 (28.6).
		self.assertEqual(out["naive_n"], 7)
		self.assertAlmostEqual(out["naive_smape"], 66.67, places=2)
		self.assertAlmostEqual(out["model_smape_on_naive_days"], 28.57, places=2)

	def test_naive_baseline_is_empty_without_a_week_earlier_day(self):
		self.assertEqual(_naive_baseline([date(2026, 1, 1), date(2026, 1, 3)], [1.0, 2.0], [1.0, 2.0]), {})
