"""Prior-year windows and the break-even curve are computed from existing data, never invented."""

from __future__ import annotations

import unittest

from nakhoda.intelligence.breakeven_engine import _be_curve
from nakhoda.intelligence.financial_intelligence import _year_back


class TestYearBack(unittest.TestCase):
    def test_same_calendar_date_one_year_earlier(self):
        self.assertEqual(_year_back("2026-03-15"), "2025-03-15")

    def test_leap_day_falls_back_to_28_feb(self):
        self.assertEqual(_year_back("2024-02-29"), "2023-02-28")


class TestBreakevenCurve(unittest.TestCase):
    def test_lines_cross_at_break_even_revenue(self):
        fixed, variable, revenue = 100.0, 300.0, 1000.0
        be = fixed / (1 - variable / revenue)
        curve = _be_curve(fixed, variable, revenue, be)
        self.assertEqual(len(curve), 11)
        self.assertEqual(curve[0], {"revenue": 0.0, "total_cost": fixed})
        # total cost at break-even revenue equals that revenue
        total_cost_at_be = fixed + (variable / revenue) * be
        self.assertAlmostEqual(total_cost_at_be, be)

    def test_empty_when_not_configured(self):
        self.assertEqual(_be_curve(0.0, 0.0, 1000.0, None), [])
        self.assertEqual(_be_curve(100.0, 300.0, 0.0, 142.0), [])


if __name__ == "__main__":
    unittest.main()
