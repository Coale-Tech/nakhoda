# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""ML1: a model row shows its sample size and training date, and nothing is predicted below the minimum sample.

Sample gates are exercised with the counting step patched, so no site data is read or written.
"""

import unittest
from unittest.mock import patch

import frappe

SITE = "nkjn.localhost"
READY = False


def setUpModule():
	global READY
	try:
		if not getattr(frappe, "db", None):
			frappe.init(site=SITE, sites_path=".")
			frappe.connect()
		frappe.set_user("Administrator")
		READY = True
	except Exception:  # no bench on this machine
		READY = False


class Rows(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")
		from nakhoda.api.intelligence import model_ops

		cls.m = model_ops

	def _describe(self, key, payload):
		spec = next(s for s in self.m.MODELS if s["key"] == key)
		with patch.object(self.m, "_resolve_trainer", return_value=lambda: payload):
			return self.m._describe(spec)

	def test_trained_row_carries_sample_size_and_a_training_date(self):
		row = self._describe("customer_segmentation", {"status": "success", "total_customers": 120, "segments": [1, 2]})
		self.assertEqual(row["state"], "trained")
		self.assertEqual(row["rows"], 120)
		self.assertTrue(row["trained_at"])

	def test_every_model_reports_its_sample_size_from_its_own_payload(self):
		payloads = {
			"sales_forecast": {"status": "success", "forecast": [1, 2, 3], "metrics": {}},
			"demand_forecast": {"status": "success", "total_items_analyzed": 40},
			"lead_conversion": {"status": "success", "training": {"closed_total": 321}},
			"gl_anomaly": {"status": "success", "scanned": 9000, "flagged": 3},
			"payment_model": {"status": "success", "training_samples": 77},
			"product_recommendations": {"status": "success", "transaction_summary": {"total_transactions": 15}},
			"customer_segmentation": {"status": "success", "total_customers": 5},
		}
		expected = {"sales_forecast": 3, "demand_forecast": 40, "lead_conversion": 321, "gl_anomaly": 9000,
			"payment_model": 77, "product_recommendations": 15, "customer_segmentation": 5}
		self.assertEqual({s["key"] for s in self.m.MODELS}, set(payloads))
		for key, payload in payloads.items():
			row = self._describe(key, payload)
			self.assertEqual(row["rows"], expected[key], key)
			self.assertTrue(row["trained_at"], key)

	def test_below_the_minimum_sample_the_row_is_blocked_with_no_quality_or_date(self):
		row = self._describe("lead_conversion", {"status": "insufficient_data", "message": "Needs at least 50 won"})
		self.assertEqual(row["state"], "blocked_on_data")
		self.assertIsNone(row["rows"])
		self.assertIsNone(row["quality"])
		self.assertIsNone(row["trained_at"])
		self.assertIn("Needs at least 50", row["detail"])

	def test_a_failed_trainer_is_an_error_row_with_no_date(self):
		spec = next(s for s in self.m.MODELS if s["key"] == "gl_anomaly")
		with patch.object(self.m, "_resolve_trainer", return_value=lambda: (_ for _ in ()).throw(RuntimeError("boom"))):
			row = self.m._describe(spec)
		self.assertEqual(row["state"], "error")
		self.assertIsNone(row["trained_at"])
		self.assertIsNone(row["rows"])

	def test_an_empty_payload_is_never_trained(self):
		row = self._describe("sales_forecast", {})
		self.assertEqual((row["state"], row["trained_at"], row["rows"]), ("never_trained", None, None))


class SampleGates(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")

	def test_lead_conversion_does_not_score_below_50_won_or_50_lost(self):
		from nakhoda.intelligence.lead_conversion import MIN_CLASS_EXAMPLES, LeadConversion

		self.assertEqual(MIN_CLASS_EXAMPLES, 50)
		for won, lost in ((49, 5000), (5000, 49), (0, 0)):
			lc = LeadConversion()
			with patch.object(LeadConversion, "_count_outcomes", return_value=(won, lost)):
				out = lc.train()
			self.assertEqual(out["status"], "insufficient_data", (won, lost))
			self.assertNotIn("leads", out)

	def test_lead_conversion_gate_opens_at_exactly_the_minimum(self):
		from nakhoda.intelligence.lead_conversion import LeadConversion

		# The work behind the gate is stubbed to return, not raise: a raised stop would be caught and
		# written to the Error Log as a failed scoring run.
		with patch.object(LeadConversion, "_count_outcomes", return_value=(50, 50)), patch.object(
			LeadConversion, "_win_rates_by", return_value={}
		), patch.object(LeadConversion, "_score_open_leads", return_value=[]), patch.object(
			frappe, "log_error"
		) as log_error:
			out = LeadConversion().train()
		self.assertEqual(out["status"], "success")
		log_error.assert_not_called()

	def test_gl_anomaly_does_not_rank_below_500_entries(self):
		from nakhoda.intelligence.gl_anomaly import MIN_ENTRIES, GLAnomalyDetection as GLAnomaly

		self.assertEqual(MIN_ENTRIES, 500)
		with patch.object(GLAnomaly, "_count_entries", return_value=499):
			out = GLAnomaly().train()
		self.assertEqual(out["status"], "insufficient_data")
		self.assertEqual(out["entries"], 499)
		self.assertNotIn("anomalies", out)

	def test_gl_anomaly_gate_opens_at_exactly_the_minimum(self):
		from nakhoda.intelligence.gl_anomaly import GLAnomalyDetection as GLAnomaly

		with patch.object(GLAnomaly, "_count_entries", return_value=500), patch.object(
			GLAnomaly, "_rank_entries", return_value=[]
		), patch.object(frappe, "log_error") as log_error:
			out = GLAnomaly().train()
		self.assertEqual(out["status"], "success")
		log_error.assert_not_called()
