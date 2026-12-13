"""Procurement tab verdicts (P7): severity bands and wording for normal, empty, unknown and boundary payloads.

Pure functions over fake payloads. Missing data returns no brief; it is never read as zero or as "low".
"""

import unittest

from nakhoda.intelligence.tab_briefs import procurement


class TestSuppliersBrief(unittest.TestCase):
	def _p(self, rate, **sp):
		return {"base_currency": "INR", "supplier_performance": {"avg_on_time_rate": rate, **sp}}

	def test_missing_rate_is_no_brief_not_zero(self):
		self.assertIsNone(procurement._suppliers({}))
		self.assertIsNone(procurement._suppliers({"supplier_performance": {"avg_on_time_rate": None}}))

	def test_on_time_bands_at_the_boundaries(self):
		for rate, sev in ((100, "low"), (90, "low"), (89.9, "medium"), (70, "medium"), (69.9, "high"), (0, "high")):
			with self.subTest(rate=rate):
				self.assertEqual(procurement._suppliers(self._p(rate))["severity"], sev)

	def test_measured_zero_is_stated_as_zero(self):
		self.assertIn("0%", procurement._suppliers(self._p(0))["headline"])

	def test_quality_and_lead_time_only_when_measured(self):
		b = procurement._suppliers(self._p(95, quality_status="success", avg_quality_rate=88, avg_lead_time=1))
		self.assertIn("quality 88%", b["headline"])
		self.assertIn("1 day", b["headline"])
		bare = procurement._suppliers(self._p(95, quality_status="error", avg_quality_rate=88))
		self.assertNotIn("quality", bare["headline"])
		self.assertNotIn("lead time", bare["headline"])

	def test_zero_on_time_suppliers_are_named_with_their_spend_only_for_a_complete_list(self):
		rows = [
			{"supplier_name": "A", "on_time_rate": 0, "total_value": 100},
			{"supplier_name": "B", "on_time_rate": 0, "total_value": 900},
			{"supplier_name": "C", "on_time_rate": 100, "total_value": 5},
		]
		b = procurement._suppliers(self._p(60, all_suppliers=rows, total_suppliers=3))
		self.assertIn("2 suppliers at 0% on-time account for ₹1,000", b["headline"])
		self.assertIn("The largest by value is B", b["actions"][0]["text"])
		self.assertIn("1 of 3 suppliers are at 100%", b["details"][0]["text"])
		partial = procurement._suppliers(self._p(60, all_suppliers=rows, total_suppliers=40))
		self.assertNotIn("at 0% on-time", partial["headline"])
		self.assertNotIn("actions", partial)


class TestAnalyticsBrief(unittest.TestCase):
	def _p(self, n, pending_pos=None, **pa):
		return {"base_currency": "INR", "purchase_analytics": {"pending_count": n, "pending_value": 500, "pending_pos": pending_pos or [], **pa}}

	def test_unknown_pending_count_is_no_brief(self):
		self.assertIsNone(procurement._analytics({}))
		self.assertIsNone(procurement._analytics({"purchase_analytics": {"pending_count": None}}))

	def test_none_pending_is_low(self):
		b = procurement._analytics(self._p(0))
		self.assertEqual(b["severity"], "low")
		self.assertNotIn("actions", b)

	def test_pending_without_age_is_medium(self):
		self.assertEqual(procurement._analytics(self._p(3, [{"days_pending": None}]))["severity"], "medium")

	def test_oldest_pending_boundary_at_fourteen_days(self):
		self.assertEqual(procurement._analytics(self._p(2, [{"days_pending": 14}]))["severity"], "medium")
		b = procurement._analytics(self._p(2, [{"days_pending": 3}, {"days_pending": 15}]))
		self.assertEqual(b["severity"], "high")
		self.assertIn("the oldest 15 days", b["headline"])
		self.assertEqual(b["actions"][0]["impact"], "₹500")

	def test_cycle_times_only_when_measured(self):
		b = procurement._analytics(self._p(1, avg_po_to_grn_days=4.5, avg_grn_to_invoice_days=None))
		self.assertIn("PO to GRN 4.5 days", b["headline"])
		self.assertNotIn("GRN to invoice", b["headline"])


class TestPricingBrief(unittest.TestCase):
	def test_no_items_is_no_brief(self):
		self.assertIsNone(procurement._pricing({}))
		self.assertIsNone(procurement._pricing({"price_intelligence": {"items_analyzed": 0, "price_increases_count": 0}}))
		self.assertIsNone(procurement._pricing({"price_intelligence": {"items_analyzed": 5, "price_increases_count": None}}))

	def test_share_above_average_and_severity(self):
		b = procurement._pricing({"price_intelligence": {"items_analyzed": 4, "price_increases_count": 1}})
		self.assertIn("1 of 4 items analyzed (25%)", b["headline"])
		self.assertEqual(b["severity"], "medium")
		self.assertEqual(procurement._pricing({"price_intelligence": {"items_analyzed": 4, "price_increases_count": 0}})["severity"], "low")

	def test_largest_increase_states_its_basis(self):
		inc = [
			{"item_name": "Small", "last_rate": 11, "avg_rate": 10, "price_variance_pct": 10, "purchase_count": 3},
			{"item_name": "Big", "last_rate": 30, "avg_rate": 20, "price_variance_pct": 50, "purchase_count": 4},
		]
		b = procurement._pricing({"base_currency": "INR", "price_intelligence": {"items_analyzed": 9, "price_increases_count": 2, "price_increases": inc, "total_potential_savings": 1234}})
		self.assertIn("Big was last bought at ₹30.00 against an average of ₹20.00 (50% above) over 4 purchases", b["details"][0]["text"])
		self.assertIn("₹1,234", b["headline"])


class TestRisksBrief(unittest.TestCase):
	def _p(self, score, **ra):
		return {"base_currency": "INR", "risk_analysis": {"risk_score": score, **ra}}

	def test_unscored_is_no_brief_but_zero_is_low(self):
		self.assertIsNone(procurement._risks({}))
		self.assertIsNone(procurement._risks(self._p(None)))
		self.assertEqual(procurement._risks(self._p(0))["severity"], "low")

	def test_risk_bands_at_the_boundaries(self):
		for score, sev in ((30, "low"), (30.1, "medium"), (60, "medium"), (60.1, "high"), (100, "high")):
			with self.subTest(score=score):
				b = procurement._risks(self._p(score))
				self.assertEqual(b["severity"], sev)
				self.assertIn(f"risk is {sev.capitalize()} at {score}/100", b["headline"])

	def test_concentration_single_source_and_exposure(self):
		b = procurement._risks(self._p(
			50,
			supplier_concentration=[{"concentration_pct": 12}, {"concentration_pct": 41.5}, {"concentration_pct": None}],
			single_source_count=1,
			single_source_value=900,
			payment_exposure=[{"supplier_name": "Acme", "outstanding": 70}],
		))
		self.assertIn("largest supplier is 41.5% of period spend", b["headline"])
		self.assertIn("1 item has a single supplier, ₹900", b["headline"])
		self.assertEqual(b["actions"][0]["impact"], "₹900")
		self.assertIn("Acme", b["details"][0]["text"])

	def test_plural_single_source(self):
		b = procurement._risks(self._p(50, single_source_count=2, single_source_value=1))
		self.assertIn("2 items have a single supplier", b["headline"])


class TestForecastsBrief(unittest.TestCase):
	def _p(self, direction="up", **extra):
		fc = [{"period": f"2027-0{i}", "predicted_spend": 100 * i} for i in (1, 2, 3, 4)]
		return {"base_currency": "INR", "forecasts": {"forecasts": fc, "trend_direction": direction, "trend_amount": 25, **extra}}

	def test_no_forecast_is_no_brief(self):
		self.assertIsNone(procurement._forecasts({}))
		self.assertIsNone(procurement._forecasts({"forecasts": {"forecasts": []}}))

	def test_uses_the_next_three_months_and_a_rising_trend_is_medium(self):
		b = procurement._forecasts(self._p("up"))
		self.assertIn("trending up by ₹25 a month", b["headline"])
		self.assertIn("next 3 months forecast ₹600", b["headline"])
		self.assertNotIn("2027-04", b["headline"])
		self.assertEqual(b["severity"], "medium")

	def test_flat_or_unknown_trend_is_low_and_not_stated(self):
		for d in ("flat", None):
			b = procurement._forecasts(self._p(d))
			self.assertEqual(b["severity"], "low")
			self.assertNotIn("trending", b["headline"])

	def test_budget_action_only_with_a_measured_average(self):
		self.assertNotIn("actions", procurement._forecasts(self._p()))
		b = procurement._forecasts(self._p(avg_monthly_spend=150))
		self.assertIn("₹450 at the historical monthly average", b["actions"][0]["text"])


class TestBriefsAssembly(unittest.TestCase):
	def test_empty_payload_has_no_briefs(self):
		self.assertEqual(procurement.briefs({}), {})

	def test_only_tabs_with_a_verdict_are_returned(self):
		out = procurement.briefs({"risk_analysis": {"risk_score": 10}})
		self.assertEqual(list(out), ["risks"])


if __name__ == "__main__":
	unittest.main()
