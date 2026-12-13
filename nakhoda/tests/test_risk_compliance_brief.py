"""Risk compliance verdict: an unconfirmed GST filing is never read as low risk, and Pending is never called overdue."""

import unittest

from nakhoda.intelligence.tab_briefs import risk


def _brief(gst: dict, component="Low"):
	p = {
		"overview": {"risk_components": {"compliance_risk": {"category": component}}},
		"compliance_risk": {"gst_status": gst},
	}
	return risk._compliance(p)


class TestRiskComplianceBrief(unittest.TestCase):
	def test_unconfirmed_filing_is_at_least_medium(self):
		b = _brief({"gstr1_status": "Unknown", "gstr3b_status": "Unknown"})
		self.assertEqual(b["severity"], "medium")
		self.assertIn("not confirmed", b["headline"])

	def test_confirmed_filing_stays_low(self):
		b = _brief({"gstr1_status": "Compliant", "gstr3b_status": "Not Due"})
		self.assertEqual(b["severity"], "low")
		self.assertIn("up to date", b["headline"])

	def test_overdue_is_high_with_a_filing_action(self):
		b = _brief({"gstr1_status": "Overdue", "gstr1_overdue": 2, "gstr3b_status": "Compliant"})
		self.assertEqual(b["severity"], "high")
		self.assertIn("GSTR-1 has 2 overdue periods", b["headline"])

	def test_pending_is_not_called_overdue(self):
		b = _brief({"gstr1_status": "Pending", "gstr3b_status": "Compliant"})
		self.assertNotIn("overdue", b["headline"])
		self.assertNotEqual(b["severity"], "high")
