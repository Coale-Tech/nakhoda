"""The hiring forecast scales the selected period's rate to a quarter; it must not assume a 12-month window."""

from datetime import date
import unittest
from unittest.mock import patch

from nakhoda.intelligence import hr_intelligence


def _forecast(from_date: date, to_date: date, headcount: int, rate_pct: float, net_growth: int):
	model = object.__new__(hr_intelligence.HRIntelligence)
	model.from_date, model.to_date = from_date, to_date
	hc = {"total_employees": headcount, "net_growth": net_growth}
	attr = {"attrition_rate_pct": rate_pct, "total_exits": 0, "period_label": "Period"}
	with patch.object(model, "_analyze_headcount", return_value=hc), patch.object(model, "_analyze_attrition", return_value=attr):
		return model._forecast_hiring_needs()


class TestHrProjectionBasis(unittest.TestCase):
	def test_a_quarter_long_period_is_not_scaled(self):
		out = _forecast(date(2026, 1, 1), date(2026, 4, 1), headcount=100, rate_pct=8, net_growth=4)
		self.assertEqual(out["period_days"], 91)
		self.assertEqual(out["projected_exits_next_quarter"], 8)
		self.assertEqual(out["growth_based_hiring"], 4)

	def test_a_year_long_period_is_scaled_to_a_quarter(self):
		out = _forecast(date(2025, 4, 1), date(2026, 3, 31), headcount=100, rate_pct=16, net_growth=8)
		self.assertEqual(out["period_days"], 365)
		self.assertEqual(out["projected_exits_next_quarter"], 4)
		self.assertEqual(out["growth_based_hiring"], 2)

	def test_a_short_period_is_scaled_up(self):
		out = _forecast(date(2026, 4, 1), date(2026, 4, 30), headcount=100, rate_pct=2, net_growth=1)
		self.assertEqual(out["period_days"], 30)
		self.assertEqual(out["projected_exits_next_quarter"], 6)
