# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Manufacturing tab brief rule table (X2): pure functions over fake payloads.

Empty (no Work Orders), measured, unknown and boundary inputs. An unmeasured period
never reads as zero or as "low".
"""

import unittest

from nakhoda.intelligence.tab_briefs import manufacturing as mfg


def _p(total=5, **sections):
	return {"production_metrics": {"total_work_orders": total, **sections.pop("pm", {})}, **sections}


class Oee(unittest.TestCase):
	def _sev(self, score):
		return mfg._oee(_p(oee_analysis={"oee_score_pct": score}))["severity"]

	def test_boundaries(self):
		self.assertEqual(self._sev(85), "low")
		self.assertEqual(self._sev(84.99), "medium")
		self.assertEqual(self._sev(65), "medium")
		self.assertEqual(self._sev(64.99), "high")
		self.assertEqual(self._sev(0), "high")

	def test_cut_points_match_the_page(self):
		# ManufacturingIntelligence.vue: OEE_BENCHMARK_PCT = 85, OEE_WARN_PCT = 65
		self.assertEqual((mfg.OEE_GOOD_PCT, mfg.OEE_WARN_PCT), (85, 65))

	def test_components_that_exist_are_quoted_and_missing_ones_are_left_out(self):
		b = mfg._oee(_p(oee_analysis={"oee_score_pct": 70, "performance_pct": 80, "availability_pct": None}))
		self.assertEqual(b["headline"], "OEE is 70%, performance 80%.")

	def test_unmeasured_score_gives_no_brief_not_a_zero(self):
		self.assertIsNone(mfg._oee(_p(oee_analysis={"oee_score_pct": None, "performance_pct": 90})))
		self.assertIsNone(mfg._oee(_p(oee_analysis={})))

	def test_unknown_work_order_count_is_not_the_empty_state(self):
		self.assertIsNone(mfg._oee({"oee_analysis": {"oee_score_pct": None}}))

	def test_no_work_orders_is_unmeasurable_and_says_why(self):
		b = mfg._oee(_p(total=0, oee_analysis={"message": "No workstation data available for OEE calculation"}, pm={"pending_material_requests": 2}))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("OEE is unmeasurable: 0 Work Orders recorded.", b["headline"])
		self.assertIn("No workstation data available for OEE calculation.", b["headline"])
		self.assertIn("2 material requests pending", b["headline"])


class Capacity(unittest.TestCase):
	def _b(self, util, n=None):
		return mfg._capacity(_p(capacity_utilization={"overall_utilization_pct": util}, bottleneck_analysis={"bottleneck_count": n}))

	def test_any_bottleneck_is_high(self):
		self.assertEqual(self._b(40, 1)["severity"], "high")

	def test_boundary_at_ninety_percent_overload(self):
		self.assertEqual(self._b(90)["severity"], "medium")
		self.assertEqual(self._b(89.9)["severity"], "low")

	def test_zero_bottlenecks_is_not_high(self):
		b = self._b(50, 0)
		self.assertEqual(b["severity"], "low")
		self.assertIn("with 0 bottlenecks", b["headline"])

	def test_unknown_bottleneck_count_is_not_quoted(self):
		self.assertNotIn("bottleneck", self._b(50)["headline"])

	def test_unmeasured_utilization_gives_no_brief(self):
		self.assertIsNone(self._b(None, 3))

	def test_no_work_orders_is_unmeasurable(self):
		b = mfg._capacity(_p(total=0, capacity_utilization={"message": "No workstation capacity data available"}))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("Capacity is unmeasurable", b["headline"])


class Forecast(unittest.TestCase):
	def test_measured(self):
		b = mfg._forecast(_p(pm={"total_production_qty": 12345, "monthly_growth_rate": -3.5}))
		self.assertEqual((b["severity"], b["headline"]), ("low", "12,345 units produced, monthly growth -3.5%."))

	def test_growth_that_is_not_measurable_is_not_quoted_as_zero(self):
		b = mfg._forecast(_p(pm={"total_production_qty": 10, "monthly_growth_rate": None}))
		self.assertEqual(b["headline"], "10 units produced.")

	def test_unknown_quantity_gives_no_brief(self):
		self.assertIsNone(mfg._forecast(_p(pm={"total_production_qty": None})))

	def test_no_work_orders(self):
		b = mfg._forecast(_p(total=0, production_forecast={"message": "Insufficient data for production forecasting"}))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("No production forecast", b["headline"])


class Recommendations(unittest.TestCase):
	def test_priority_decides_severity_case_insensitively(self):
		recs = [{"priority": "High", "title": "A"}, {"priority": "medium", "title": "B"}]
		b = mfg._recommendations(_p(recommendations=recs))
		self.assertEqual(b["severity"], "high")
		self.assertIn("2 recommendations, 1 high priority.", b["headline"])
		self.assertEqual(mfg._recommendations(_p(recommendations=[{"priority": "medium"}]))["severity"], "medium")

	def test_critical_counts_as_high_priority(self):
		self.assertEqual(mfg._recommendations(_p(recommendations=[{"priority": "critical"}]))["severity"], "high")

	def test_no_recommendations_is_not_an_all_clear(self):
		b = mfg._recommendations(_p(recommendations=[]))
		self.assertEqual(b["severity"], "none")
		self.assertIn("zero alerts is not an all clear", b["headline"])

	def test_no_recommendations_and_no_work_orders_is_medium(self):
		self.assertEqual(mfg._recommendations(_p(total=0, recommendations=[]))["severity"], "medium")

	def test_error_row_from_the_generator_is_not_a_recommendation(self):
		self.assertIsNone(mfg._recommendations(_p(recommendations=[{"error": "boom"}])))

	def test_absent_recommendations_give_no_brief(self):
		self.assertIsNone(mfg._recommendations({}))


class Registry(unittest.TestCase):
	def test_empty_payload_gives_no_briefs(self):
		self.assertEqual(mfg.briefs({}), {})

	def test_empty_site_has_a_brief_on_every_tab(self):
		self.assertEqual(set(mfg.briefs(_p(total=0, recommendations=[]))), {"oee", "capacity", "forecast", "recommendations"})
