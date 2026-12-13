# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""MF1: OEE = availability x performance x quality, each between 0 and 1 (0..100 as percentages).

`_calculate_oee` only measures performance; availability and quality need workstation capacity and
QC data this app does not source, so no composite is ever published. The tests pin that: a composite
appears only when every factor does, equals their product, and no factor leaves 0..100.
Live checks run read-only against the scratch site, which has no Work Orders (deferred: no data).
"""

import unittest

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


def _data(produced, planned, stations=()):
	return {
		"work_order_summary": {"total_qty_produced": produced, "total_qty_planned": planned},
		"workstation_utilization": [{"workstation": w, "total_minutes": 60, "job_count": 1} for w in stations],
	}


class OeeFormula(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")
		from nakhoda.intelligence.manufacturing_intelligence import ManufacturingIntelligence

		cls.mi = ManufacturingIntelligence()

	def _check(self, out):
		a, p, q, score = (out.get(k) for k in ("availability_pct", "performance_pct", "quality_pct", "oee_score_pct"))
		for v in (a, p, q, score):
			if v is not None:
				self.assertGreaterEqual(v, 0)
				self.assertLessEqual(v, 100)
		if score is None:
			self.assertFalse(None not in (a, p, q), "all three factors present but no OEE published")
		else:
			self.assertNotIn(None, (a, p, q), "OEE published from partial factors")
			self.assertAlmostEqual(score, a * p * q / 10000, delta=0.01)

	def test_performance_is_produced_over_planned(self):
		out = self.mi._calculate_oee(_data(80, 100))
		self.assertEqual(out["performance_pct"], 80.0)
		self._check(out)

	def test_over_production_is_capped_at_one_hundred_percent(self):
		out = self.mi._calculate_oee(_data(130, 100))
		self.assertEqual(out["performance_pct"], 100.0)
		self._check(out)

	def test_nothing_produced_against_a_plan_is_a_measured_zero(self):
		out = self.mi._calculate_oee(_data(0, 100))
		self.assertEqual(out["performance_pct"], 0.0)
		self._check(out)

	def test_nothing_planned_is_unmeasured_not_zero(self):
		out = self.mi._calculate_oee(_data(0, 0, stations=["WS1"]))
		self.assertIsNone(out["performance_pct"])
		self._check(out)

	def test_no_signal_at_all_has_no_oee_keys(self):
		out = self.mi._calculate_oee(_data(0, 0))
		self.assertEqual(set(out), {"message"})

	def test_partial_factors_never_make_a_composite(self):
		for produced, planned in ((50, 100), (100, 100), (200, 100)):
			out = self.mi._calculate_oee(_data(produced, planned, stations=["WS1"]))
			self.assertIsNone(out["oee_score_pct"])
			self.assertIsNone(out["availability_pct"])
			self.assertIsNone(out["quality_pct"])
			self.assertTrue(out["oee_data_note"])


class MonthlyGrowth(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")
		from nakhoda.intelligence.manufacturing_intelligence import ManufacturingIntelligence

		cls.mi = ManufacturingIntelligence()

	def _growth(self, trend):
		data = {"work_order_summary": {"total_orders": 1}, "monthly_trend": [{"produced_qty": q} for q in trend]}
		return self.mi._analyze_production(data)["monthly_growth_rate"]

	def test_growth_is_measured_between_the_last_two_months(self):
		self.assertEqual(self._growth([100, 150]), 50.0)
		self.assertEqual(self._growth([200, 100]), -50.0)
		self.assertEqual(self._growth([100, 100]), 0.0)

	def test_no_growth_is_stated_without_two_months_or_a_base(self):
		self.assertIsNone(self._growth([]))
		self.assertIsNone(self._growth([100]))
		self.assertIsNone(self._growth([0, 100]))


class LiveSite(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")
		from nakhoda.api.intelligence.manufacturing import get_manufacturing_overview

		cls.d = get_manufacturing_overview("YTD")["data"]

	def test_mf1_live_oee_is_never_a_figure_without_its_factors(self):
		# deferred: this site has no Work Orders, so only "nothing invented" is checkable
		oee = self.d["oee_analysis"]
		self.assertIsNone(oee.get("oee_score_pct"))
		self.assertIsNone(oee.get("availability_pct"))
		self.assertIsNone(oee.get("quality_pct"))

	def test_live_empty_period_is_null_not_zero(self):
		pm = self.d["production_metrics"]
		self.assertEqual(pm["total_work_orders"], 0)
		for k in ("completion_rate_pct", "quantity_achievement_pct", "monthly_growth_rate"):
			self.assertIsNone(pm[k], k)

	def test_live_every_tab_has_a_brief_when_there_are_no_work_orders(self):
		self.assertEqual(set(self.d["tab_briefs"]), {"oee", "capacity", "forecast", "recommendations"})
		for b in self.d["tab_briefs"].values():
			self.assertEqual(b["severity"], "medium")
