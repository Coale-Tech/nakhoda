"""Risk dashboard: with no active stock items the stockout likelihood and the operational score are
not measured (None), never a reassuring 0, and the overall score carries on over what was measured.

The stock queries are patched (`_active_sku_count`, `_stockout_count`); the scoring code is the real one.

	cd ~/ERPNext/nakhoda_scratch && NO_PROXY='*' bench --site nkjn.localhost run-tests --module nakhoda.tests.test_risk_operational_unmeasured
"""

from unittest.mock import patch

from frappe.tests import IntegrationTestCase

from nakhoda.intelligence import risk_intelligence as ri


def _register(items, stockouts):
	with (
		patch.object(ri, "_active_sku_count", return_value=items),
		patch.object(ri, "_stockout_count", return_value=stockouts),
		patch.object(ri, "_top_supplier_share", return_value=10.0),
	):
		return {r["name"]: r for r in ri._risk_matrix(40.0, 30.0, 20.0, 10.0)}


class TestUnmeasuredOperationalRisk(IntegrationTestCase):
	def test_no_active_items_means_no_stockout_likelihood(self):
		r = _register(0, 0)["Inventory stockout"]
		self.assertIsNone(r["probability"])
		self.assertIsNone(r["risk_score"])
		self.assertIsNone(r["risk_category"])

	def test_the_register_still_scores_the_other_risks_and_lists_the_unmeasured_last(self):
		rows = list(_register(0, 0).values())
		self.assertEqual(rows[-1]["name"], "Inventory stockout")
		self.assertTrue(all(r["risk_score"] is not None for r in rows[:-1]))

	def test_with_items_the_stockout_likelihood_is_the_share_of_items(self):
		r = _register(8, 2)["Inventory stockout"]
		self.assertEqual(r["probability"], 25.0)
		self.assertEqual(r["risk_score"], 10.0)  # 25 x impact 40 / 100

	def test_a_site_with_no_stockouts_is_measured_zero_not_unmeasured(self):
		self.assertEqual(_register(8, 0)["Inventory stockout"]["probability"], 0.0)

	def test_operational_score_is_none_without_active_items_and_a_number_with_them(self):
		with patch.object(ri, "_active_sku_count", return_value=0):
			self.assertIsNone(ri._aggregate_operational_risk())
		with (
			patch.object(ri, "_active_sku_count", return_value=10),
			patch.object(ri, "_stockout_count", return_value=5),
			patch.object(ri, "_top_supplier_share", return_value=0.0),
			patch.object(ri, "_invoice_error_rate", return_value=0.0),
		):
			self.assertEqual(ri._aggregate_operational_risk(), 20.0)

	def test_verdict_skips_an_unmeasured_component(self):
		v = ri._risk_verdict(10.0, 20.0, None, 5.0, 14.0, [])
		self.assertNotIn("Operational", v)
		self.assertIn("Cash flow", v)


class TestOverviewOverUnmeasuredComponent(IntegrationTestCase):
	def _overview(self, operational):
		with (
			patch.object(ri, "_top_alerts", return_value=[]),
			patch.object(ri, "_risk_matrix", return_value=[]),
			patch.object(ri, "_scalar_count", return_value=1),
			patch.object(ri, "_active_sku_count", return_value=0),
		):
			return ri._overview(None, 40.0, 20.0, operational, 10.0, [])

	def test_overall_score_is_the_weighted_average_of_what_was_measured(self):
		o = self._overview(None)
		w = ri.WEIGHTS
		measured = w["credit"] + w["cashflow"] + w["compliance"]
		expected = (40.0 * w["credit"] + 20.0 * w["cashflow"] + 10.0 * w["compliance"]) / measured
		self.assertAlmostEqual(o["aggregate_risk_score"], round(expected, 1), delta=0.05)
		op = o["risk_components"]["operational_risk"]
		self.assertEqual((op["score"], op["category"], op["weight_pct"], op["contribution"]), (None, None, None, None))
		self.assertEqual(op["unmeasured_reason"], "No active stock items")
		self.assertIsNone(o["risk_components"]["credit_risk"]["unmeasured_reason"])
		# the shown contributions still add up to the shown overall score
		self.assertAlmostEqual(sum(c["contribution"] for c in o["risk_components"].values() if c["contribution"] is not None), o["aggregate_risk_score"], delta=0.3)

	def test_all_measured_keeps_the_plain_weighted_sum(self):
		o = self._overview(30.0)
		w = ri.WEIGHTS
		self.assertAlmostEqual(o["aggregate_risk_score"], round(40.0 * w["credit"] + 20.0 * w["cashflow"] + 30.0 * w["operational"] + 10.0 * w["compliance"], 1), delta=0.05)
		self.assertEqual(o["risk_components"]["operational_risk"]["weight_pct"], 25)
