# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""`_risk_verdict`: the server-computed hero title of the risk dashboard (pure function)."""

from __future__ import annotations

import unittest


class RiskVerdict(unittest.TestCase):
	def setUp(self):
		try:
			from nakhoda.intelligence.risk_intelligence import WEIGHTS, _risk_verdict
		except ImportError as e:  # frappe / ibis absent on a bare interpreter
			self.skipTest(f"risk_intelligence needs frappe and ibis: {e}")
		self.weights, self.verdict = WEIGHTS, _risk_verdict

	def test_cashflow_primary_with_critical(self):
		# cash flow 70.8 * 0.30 = 21.24 > credit 44.0 * 0.30 = 13.2
		v = self.verdict(44.0, 70.8, 41.3, 0.0, 44.8, [{"severity": "critical"}])
		self.assertIn("Cash Flow", v)
		self.assertIn("critical", v)

	def test_credit_primary_no_alerts(self):
		# credit 80 * 0.30 = 24 > cashflow 20 * 0.30 = 6
		w = self.weights
		total = 80.0 * w["credit"] + 20.0 * w["cashflow"] + 10.0 * w["operational"] + 5.0 * w["compliance"]
		v = self.verdict(80.0, 20.0, 10.0, 5.0, total, [])
		self.assertIn("Credit", v)
		self.assertNotIn("critical", v)


if __name__ == "__main__":
	unittest.main()
