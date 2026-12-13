# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""People dashboard check H3 on real Salary Slips (run with bench `run-tests`).

H3  Payroll per head uses the same headcount as the overview.
    Real `HRIntelligence(period="custom:...").train()` payloads over real, submitted Salary
    Slips written for the site's active employees. The product's rule, stated beside the
    figure on the page ("N of M employees paid"), is that cost per employee divides by the
    employees paid in the window, and the overview headcount is M. The two coincide when
    everyone on the books was paid; when only some were, the figure is NOT divided by the
    overview headcount. This test pins both cases and the disclosure, so the check can be read
    as: the divisor is a headcount the page names, and it is the overview's whenever the
    population is the same.

    Simulated: slips are written with `db_insert` (no payroll entry, no GL), committed because
    the intelligence reader has its own ibis connection, and deleted in tearDownClass.

H5  Workforce plan: gaps = approved positions - filled.  Covered in
    `test_people_workforce_plan_h5.py` (the Workforce planning tab's "Approved positions and
    gaps" panel, `HRIntelligence._workforce_plan`).
"""

from __future__ import annotations

import unittest

import frappe

from nakhoda.tests.restricted_fixture import clear_request_memos, has_ibis, on_a_site

PREFIX = "NKT3"
ALL_PAID = "custom:2030-01-01:2030-01-31"
SOME_PAID = "custom:2030-03-01:2030-03-31"


def _sweep() -> None:
	frappe.db.delete("Salary Slip", {"name": ("like", f"{PREFIX}%")})
	frappe.db.commit()


def _slip(name: str, employee: str, start: str, end: str, gross: float) -> None:
	doc = frappe.get_doc(
		{
			"doctype": "Salary Slip",
			"employee": employee,
			"start_date": start,
			"end_date": end,
			"posting_date": end,
			"docstatus": 1,
			"gross_pay": gross,
			"total_deduction": gross * 0.1,
			"net_pay": gross * 0.9,
		}
	)
	doc.name = name
	doc.db_insert()


@unittest.skipUnless(on_a_site() and has_ibis(), "needs a site and ibis: use bench run-tests")
class PeopleH3PayrollPerHead(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		frappe.set_user("Administrator")
		_sweep()
		assert not frappe.db.count("Salary Slip", {"start_date": ("between", ["2030-01-01", "2030-03-31"])}), (
			"2030-01..03 is not empty on this site; H3 needs an empty window"
		)
		cls.staff = frappe.get_all("Employee", {"status": "Active"}, pluck="name", order_by="name")
		assert len(cls.staff) >= 4, "H3 needs at least four active employees"

		# Everyone is paid in January, and the first employee has two slips (a bonus run): one head, two slips.
		cls.all_gross = 0.0
		for i, emp in enumerate(cls.staff):
			gross = 1000.0 + 100 * i
			_slip(f"{PREFIX}-A{i}", emp, "2030-01-01", "2030-01-31", gross)
			cls.all_gross += gross
		_slip(f"{PREFIX}-A-bonus", cls.staff[0], "2030-01-01", "2030-01-31", 500.0)
		cls.all_gross += 500.0

		# Only the first three are paid in March.
		cls.some_gross = 0.0
		for i, emp in enumerate(cls.staff[:3]):
			gross = 2000.0 + 100 * i
			_slip(f"{PREFIX}-B{i}", emp, "2030-03-01", "2030-03-31", gross)
			cls.some_gross += gross
		frappe.db.commit()

		from nakhoda.intelligence.hr_intelligence import HRIntelligence

		clear_request_memos()
		cls.everyone = HRIntelligence(period=ALL_PAID).train()
		clear_request_memos()
		cls.some = HRIntelligence(period=SOME_PAID).train()

	@classmethod
	def tearDownClass(cls) -> None:
		frappe.set_user("Administrator")
		_sweep()
		clear_request_memos()

	def test_everyone_paid_per_head_is_gross_over_the_overview_headcount(self):
		pay, hc = self.everyone["payroll_metrics"], self.everyone["headcount_metrics"]
		n = len(self.staff)
		self.assertEqual(hc["total_employees"], n)
		self.assertEqual(pay["employees_on_payroll"], n)  # the bonus slip is not a second head
		self.assertAlmostEqual(pay["total_payroll_cost"], self.all_gross, places=2)
		self.assertAlmostEqual(pay["cost_per_employee"], self.all_gross / hc["total_employees"], places=2)

	def test_partly_paid_per_head_divides_by_the_paid_heads_and_names_the_overview_headcount(self):
		pay, hc = self.some["payroll_metrics"], self.some["headcount_metrics"]
		n = len(self.staff)
		self.assertEqual((pay["employees_on_payroll"], hc["total_employees"]), (3, n))
		self.assertAlmostEqual(pay["total_payroll_cost"], self.some_gross, places=2)
		self.assertAlmostEqual(pay["cost_per_employee"], self.some_gross / 3, places=2)
		# Not the overview headcount: dividing three people's pay by everyone would understate it.
		self.assertNotAlmostEqual(pay["cost_per_employee"], self.some_gross / hc["total_employees"], places=2)
		# The page prints "3 of N employees paid": both numbers are in this one payload.
		self.assertLess(pay["employees_on_payroll"], hc["total_employees"])

	def test_headcount_on_the_payroll_tab_is_the_overview_headcount_in_both_windows(self):
		for p in (self.everyone, self.some):
			dept = p["department_health"]["department_metrics"]
			self.assertEqual(sum(d["headcount"] for d in dept.values()), p["headcount_metrics"]["total_employees"])


if __name__ == "__main__":
	unittest.main()
