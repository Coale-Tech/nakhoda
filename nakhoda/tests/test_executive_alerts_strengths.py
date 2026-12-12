"""Executive alerts skip valueless and neutral KPIs; strengths say when lower is better."""

from __future__ import annotations

import unittest

from nakhoda.intelligence import executive_intelligence as executive


def _kpis():
	k = {
		"operations": {
			"stockout_rate": {"label": "Stockout Rate %", "value": None, "format": "percentage", "target": 2.0, "rag_status": "amber"},
			"inventory_value": {"label": "Inventory Value", "value": 0, "format": "currency", "target": 0, "rag_status": "amber"},
			"turns": {"label": "Inventory Turns", "value": 1.0, "format": "decimal", "target": 4, "rag_status": "amber"},
		},
		"risk": {
			"aggregate_risk": {"label": "Aggregate Risk Score", "value": 0, "format": "risk_score", "target": 30, "rag_status": "green"},
		},
	}
	executive._tag_direction(k)
	return k


class TestExecutiveAlertsStrengths(unittest.TestCase):
	def test_only_real_concerns_become_alerts(self):
		messages = [a["message"] for a in executive._executive_alerts(_kpis())]
		self.assertEqual(len(messages), 1)
		self.assertIn("Inventory Turns", messages[0])

	def test_lower_is_better_strength_is_labelled(self):
		(s,) = executive._strengths(_kpis())
		self.assertEqual(s["label"], "Aggregate Risk Score (lower is better)")
