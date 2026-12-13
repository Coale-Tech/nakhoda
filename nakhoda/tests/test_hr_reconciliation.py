"""H1 to H5. The People payload adds up to itself.

Runs on the scratch site through the endpoint the page calls (read-only) and is skipped when no
site is reachable. Run from the bench's `sites` directory:
`NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_hr_reconciliation`.

The scratch site has no Salary Slips, so the payroll ties (H3) are asserted on the no-data shape
and on the formula applied to whatever figures are returned; the figures themselves are deferred.
"""

import functools
import os
import unittest

import frappe

from nakhoda.intelligence import hr_intelligence

SITE = os.environ.get("NAKHODA_TEST_SITE", "nkjn.localhost")


def _connect() -> bool:
	if getattr(frappe, "db", None):
		return True
	try:
		frappe.init(site=SITE, sites_path=os.environ.get("NAKHODA_SITES_PATH", "."))
		frappe.connect()
		frappe.set_user("Administrator")
	except Exception:
		return False
	return True


@functools.lru_cache(maxsize=None)
def _payload(period: str) -> dict:
	from nakhoda.api.intelligence.hr import get_hr_overview

	frappe.set_user("Administrator")
	return get_hr_overview(period=period)["data"]


@unittest.skipUnless(_connect(), "needs a site: run from the bench sites dir, or set NAKHODA_TEST_SITE")
class TestHRPayloadTies(unittest.TestCase):
	PERIODS = ("YTD", "TTM")

	def each_period(self):
		for period in self.PERIODS:
			with self.subTest(period=period):
				yield _payload(period)

	def test_h1_headcount_waterfall(self):
		for p in self.each_period():
			h = p["headcount_metrics"]
			# opening + hires - exits (+ the stated other movements) = closing
			self.assertEqual(h["opening_headcount"] + h["new_hires"] - h["exits"] + h["headcount_flow_gap"], h["closing_headcount"])
			self.assertEqual(h["net_growth"], h["closing_headcount"] - h["opening_headcount"])
			self.assertIn(f"{h['closing_headcount']} at end", h["headcount_flow_basis"])

	def test_h1_growth_rate_is_net_growth_over_opening(self):
		for p in self.each_period():
			h = p["headcount_metrics"]
			if h["opening_headcount"]:
				self.assertEqual(h["growth_rate_pct"], round(h["net_growth"] / h["opening_headcount"] * 100, 2))

	def test_h2_attrition_is_exits_over_average_headcount(self):
		for p in self.each_period():
			h, a = p["headcount_metrics"], p["attrition_metrics"]
			average = (h["opening_headcount"] + h["closing_headcount"]) / 2
			self.assertEqual(a["total_exits"], h["exits"])
			self.assertEqual(a["attrition_rate_pct"], round(h["exits"] / average * 100, 2) if average else None)

	def test_h2_voluntary_plus_involuntary_plus_unspecified_is_every_exit(self):
		for p in self.each_period():
			a = p["attrition_metrics"]
			self.assertEqual(a["voluntary_exits"] + a["involuntary_exits"] + a["unspecified_exits"], a["total_exits"])

	def test_h2_period_basis_is_stated_and_the_risk_card_reads_the_same_rate(self):
		for p in self.each_period():
			self.assertEqual(p["attrition_metrics"]["period_label"], p["period"])
			self.assertIn(p["period"], p["attrition_metrics"]["label"])
			self.assertEqual(p["attrition_risk"]["current_attrition_rate"], p["attrition_metrics"]["attrition_rate_pct"])

	def test_h3_payroll_no_data_says_why_and_the_compensation_tab_agrees(self):
		for p in self.each_period():
			pay = p["payroll_metrics"]
			if pay["payroll_efficiency"] == "no_data":
				self.assertTrue(pay["payroll_data_note"])
				self.assertIsNone(pay["employees_on_payroll"])
				self.assertIsNone(pay["total_payroll_cost"])
				self.assertEqual(p["compensation_analysis"]["pay_equity_status"], "no_data")
			else:
				# Payroll per head divides by the employees paid in the window, the figure it states beside it.
				self.assertAlmostEqual(pay["cost_per_employee"], pay["total_payroll_cost"] / pay["employees_on_payroll"], places=2)
				self.assertLessEqual(pay["employees_on_payroll"], p["headcount_metrics"]["total_employees"] + p["headcount_metrics"]["exits"])

	def test_h4_no_small_department_has_an_individual_level_figure(self):
		for p in self.each_period():
			dh = p["department_health"]
			floor = dh["min_department_staff"]
			self.assertEqual(floor, hr_intelligence.MIN_DEPARTMENT_STAFF)
			for name, d in dh["department_metrics"].items():
				if d["headcount"] < floor:
					self.assertIsNone(d["payroll_cost"], name)
					self.assertIsNone(d["cost_per_employee"], name)
			for row in p["compensation_analysis"].get("department_breakdown", []):
				self.assertGreaterEqual(row["employee_count"], floor)

	def test_h4_departments_add_up_to_the_headcount(self):
		for p in self.each_period():
			dh = p["department_health"]
			self.assertEqual(sum(d["headcount"] for d in dh["department_metrics"].values()), p["headcount_metrics"]["total_employees"])
			self.assertEqual(dh["total_departments"], len(dh["department_metrics"]))

	def test_h5_hiring_need_is_projected_exits_plus_growth_hires(self):
		for p in self.each_period():
			hf, h = p["hiring_forecast"], p["headcount_metrics"]
			self.assertEqual(hf["total_hiring_need"], hf["projected_exits_next_quarter"] + hf["growth_based_hiring"])
			self.assertEqual(hf["exits_in_period"], h["exits"])
			expected = int(p["attrition_metrics"]["attrition_rate_pct"] / 100 * hr_intelligence.QUARTER_DAYS / hf["period_days"] * h["total_employees"])
			self.assertEqual(hf["projected_exits_next_quarter"], expected)
			self.assertEqual(hf["hiring_urgency"], "high" if hf["total_hiring_need"] > h["total_employees"] * 0.1 else "normal")

	def test_h5_the_forecast_states_its_basis(self):
		for p in self.each_period():
			self.assertIn("Forecast", p["hiring_forecast"]["projection_basis"])


if __name__ == "__main__":
	unittest.main()
