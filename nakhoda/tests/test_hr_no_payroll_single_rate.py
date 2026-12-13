"""HR: with no Salary Slips every payroll figure is None (not a 0 cost), and the payload carries one exit rate,
`attrition_metrics.attrition_rate_pct`, not a second `turnover_rate_pct`.

Pure: the corpora and the Salary Slip table are stubbed; the headcount and payroll code is the real one.

	cd ~/ERPNext/nakhoda_scratch/sites && NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_hr_no_payroll_single_rate
"""

import unittest
from unittest.mock import patch

from nakhoda.intelligence import hr_intelligence as hr
from nakhoda.intelligence.hr_intelligence import HRIntelligence

FIGURES = ("total_payroll_cost", "average_salary", "cost_per_employee", "employees_on_payroll", "deduction_rate_pct")


def _model() -> HRIntelligence:
	m = object.__new__(HRIntelligence)
	m.period = "YTD"
	m._compressed_corpora = lambda: {
		"total_active": 10, "new_hires": 2, "total_exits": 3, "voluntary_exits": 2, "involuntary_exits": 1,
		"prior_new_hires": 0, "prior_exits": 0, "department_breakdown": [],
	}
	m._headcount_bounds = lambda: (9, 10)
	m._headcount_trend = lambda: []
	m._headcount_trend_prior = lambda: []
	return m


class TestNoPayroll(unittest.TestCase):
	def test_no_salary_slip_table_leaves_every_figure_unmeasured(self):
		with patch.object(hr, "frappe") as fake_frappe:
			fake_frappe.db.table_exists.return_value = False
			pay = _model()._analyze_payroll()
		self.assertEqual(pay["payroll_efficiency"], "no_data")
		self.assertTrue(pay["payroll_data_note"])
		for key in FIGURES:
			self.assertIsNone(pay[key], key)


class TestOneExitRate(unittest.TestCase):
	def test_headcount_has_no_turnover_rate_and_attrition_is_the_one_rate(self):
		m = _model()
		headcount, attrition = m._analyze_headcount(), m._analyze_attrition()
		self.assertNotIn("turnover_rate_pct", headcount)
		self.assertAlmostEqual(attrition["attrition_rate_pct"], round(3 / 9.5 * 100, 2))


if __name__ == "__main__":
	unittest.main()
