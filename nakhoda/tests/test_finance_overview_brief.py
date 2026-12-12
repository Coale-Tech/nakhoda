"""Finance Overview verdict: states the profit and cash condition in words, never the strip's figures."""

import unittest

from nakhoda.intelligence.tab_briefs import finance_actuals


def _payload(profit, liquid, runway, severity=None):
	return {
		"base_currency": "KES",
		"overview": {"period": {"start": "2026-04-01", "end": "2026-12-09", "profit": profit}},
		"cash_flow": {"liquid_cash": liquid, "runway_months": runway, "runway_severity": severity},
	}


class TestFinanceOverviewBrief(unittest.TestCase):
	def test_profit_with_overdrawn_cash(self):
		b = finance_actuals._overview(_payload(500, -10, 0))
		self.assertEqual(b["severity"], "critical")
		self.assertEqual(b["headline"], "From 2026-04-01 to 2026-12-09 the business made a profit, but liquid cash is overdrawn.")

	def test_loss_with_healthy_cash(self):
		b = finance_actuals._overview(_payload(-500, 1000, None))
		self.assertEqual(b["severity"], "medium")
		self.assertTrue(b["headline"].endswith("the business made a loss."))

	def test_loss_with_short_runway(self):
		b = finance_actuals._overview(_payload(-1, 100, 2.0))
		self.assertTrue(b["headline"].endswith("a loss and liquid cash is running short."))

	def test_healthy(self):
		b = finance_actuals._overview(_payload(500, 1000, None))
		self.assertEqual(b["severity"], "low")

	def test_no_window_no_brief(self):
		self.assertIsNone(finance_actuals._overview({"overview": {}, "cash_flow": {}}))

	def test_overview_is_registered(self):
		self.assertIn("overview", finance_actuals.briefs(_payload(500, 1000, None)))
