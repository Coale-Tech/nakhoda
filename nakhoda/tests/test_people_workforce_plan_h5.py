# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""People check H5: workforce plan gaps = approved positions - filled.

`WorkforceGaps` is the pure rule (a bare site is enough). `WorkforcePlanOnSite` runs the real
`HRIntelligence._workforce_plan` and `train()` over Staffing Plans and Employees written for
the test. Run with bench `run-tests --module nakhoda.tests.test_people_workforce_plan_h5`.

Simulated: plans, plan rows and employees are written with `db_insert` (no HRMS validation,
no Designation or Department records for the made-up designations) and committed, because the
intelligence reader has its own ibis connection. They all start with `NKH5` and are deleted in
tearDownClass; a crashed run's leftovers are swept by the next one.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta

import frappe

from nakhoda.tests.restricted_fixture import clear_request_memos, has_ibis, on_a_site

PREFIX = "NKH5"
COMPANY = "JKM Chemtrade"
SALES, EXPORT = "Sales - JKM", "Export - JKM"
A, B, C = f"{PREFIX} Role A", f"{PREFIX} Role B", f"{PREFIX} Role C"


def _staff(department, designation, count):
	return {"department": department, "designation": designation, "count": count}


def _pos(department, designation, positions):
	return {"department": department, "designation": designation, "positions": positions}


class WorkforceGaps(unittest.TestCase):
	def setUp(self):
		try:
			from nakhoda.intelligence.hr_intelligence import workforce_gaps
		except ImportError as e:  # frappe absent on a bare interpreter
			self.skipTest(f"hr_intelligence needs frappe and ibis: {e}")
		self.gaps = workforce_gaps

	def row(self, out, designation, department=None):
		return next(r for r in out["rows"] if r["designation"] == designation and r["department"] == department)

	def test_gap_is_approved_less_filled(self):
		out = self.gaps([_pos(None, "A", 5)], [_staff("X", "A", 2)])
		self.assertEqual(self.row(out, "A"), {"department": None, "designation": "A", "approved": 5, "filled": 2, "gap": 3, "over_by": 0})
		self.assertEqual((out["approved_positions"], out["filled_positions"], out["open_positions"], out["over_filled"]), (5, 2, 3, 0))

	def test_over_filled_has_a_negative_gap_and_an_over_by(self):
		out = self.gaps([_pos(None, "A", 1)], [_staff("X", "A", 3)])
		r = self.row(out, "A")
		self.assertEqual((r["gap"], r["over_by"]), (-2, 2))
		# An over-filled position does not cancel an open one elsewhere.
		out = self.gaps([_pos(None, "A", 1), _pos(None, "B", 4)], [_staff("X", "A", 3), _staff("X", "B", 1)])
		self.assertEqual((out["open_positions"], out["over_filled"]), (3, 2))

	def test_duplicate_rows_add_up_and_the_people_are_counted_once(self):
		out = self.gaps([_pos(None, "A", 3), _pos(None, "A", 2)], [_staff("X", "A", 1), _staff("Y", "A", 1)])
		self.assertEqual(len(out["rows"]), 1)
		r = self.row(out, "A")
		self.assertEqual((r["approved"], r["filled"], r["gap"]), (5, 2, 3))

	def test_a_department_plan_counts_only_that_department(self):
		out = self.gaps([_pos("X", "A", 2)], [_staff("X", "A", 1), _staff("Y", "A", 4), _staff("X", "B", 7)])
		r = self.row(out, "A", "X")
		self.assertEqual((r["approved"], r["filled"], r["gap"]), (2, 1, 1))

	def test_rows_are_largest_gap_first(self):
		out = self.gaps([_pos(None, "A", 1), _pos(None, "B", 5), _pos(None, "C", 3)], [_staff("X", "C", 3)])
		self.assertEqual([r["designation"] for r in out["rows"]], ["B", "A", "C"])


@unittest.skipUnless(on_a_site() and has_ibis(), "needs a site and ibis: use bench run-tests")
class WorkforcePlanOnSite(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		frappe.set_user("Administrator")
		_sweep()
		today = date.today()
		cls.today = today
		d = lambda days: (today + timedelta(days=days)).isoformat()  # noqa: E731

		# Before any plan of ours exists: nothing in force on the site (the site's own plan has ended).
		assert not frappe.db.count(
			"Staffing Plan", {"docstatus": 1, "from_date": ("<=", today), "to_date": (">=", today)}
		), "a Staffing Plan is in force on this site; H5 needs none besides its own"
		# A draft plan in force today is not an approved plan.
		_plan("DRAFT", None, d(-10), d(10), [(A, 9)], docstatus=0)
		frappe.db.commit()
		clear_request_memos()
		cls.hr = _hr()
		cls.no_plan = cls.hr._workforce_plan()

		_plan("P1", None, d(-10), d(10), [(A, 3), (B, 1), (A, 2)])  # company-wide, a duplicate Role A row
		_plan("P2", SALES, d(-10), d(10), [(C, 2)])  # a department plan
		_plan("EXPIRED", None, d(-100), d(-50), [(A, 100)])  # submitted, not in force
		for i, (dept, role, status) in enumerate(
			[
				(SALES, A, "Active"), (EXPORT, A, "Active"),  # Role A: 2 filled
				(SALES, B, "Active"), (SALES, B, "Active"), (EXPORT, B, "Active"),  # Role B: 3 filled
				(SALES, C, "Active"), (EXPORT, C, "Active"),  # Role C: 1 filled in Sales, 1 elsewhere
				(SALES, A, "Left"),  # not filled
			]
		):
			_employee(f"{PREFIX}-EMP-{i}", dept, role, status)
		frappe.db.commit()
		clear_request_memos()
		cls.hr = _hr()
		cls.plan = cls.hr._workforce_plan()
		cls.payload = cls.hr.train()["workforce_plan"]

	@classmethod
	def tearDownClass(cls) -> None:
		frappe.set_user("Administrator")
		_sweep()
		clear_request_memos()

	def test_no_plan_in_force_is_none_not_zero_and_says_why(self):
		p = self.no_plan
		self.assertFalse(p["available"])
		self.assertEqual(p["rows"], [])
		for key in ("approved_positions", "filled_positions", "open_positions", "over_filled"):
			self.assertIsNone(p[key], key)
		self.assertIn("No submitted Staffing Plan covers today", p["note"])  # the draft does not count

	def test_rows_are_approved_less_filled_with_duplicates_summed(self):
		rows = {(r["designation"], r["department"]): r for r in self.plan["rows"]}
		self.assertEqual(set(rows), {(A, None), (B, None), (C, SALES)})
		a, b, c = rows[(A, None)], rows[(B, None)], rows[(C, SALES)]
		self.assertEqual((a["approved"], a["filled"], a["gap"], a["over_by"]), (5, 2, 3, 0))  # 3 + 2 approved; Left and expired ignored
		self.assertEqual((b["approved"], b["filled"], b["gap"], b["over_by"]), (1, 3, -2, 2))  # over-filled
		self.assertEqual((c["approved"], c["filled"], c["gap"], c["over_by"]), (2, 1, 1, 0))  # the Export Role C does not fill a Sales position

	def test_totals_and_basis(self):
		p = self.plan
		self.assertTrue(p["available"])
		self.assertEqual((p["approved_positions"], p["filled_positions"], p["open_positions"], p["over_filled"]), (8, 6, 4, 2))
		self.assertEqual({x["name"] for x in p["plans"]}, {f"{PREFIX}-P1", f"{PREFIX}-P2"})
		self.assertIsNone(p["note"])

	def test_the_overview_payload_carries_the_same_figures(self):
		self.assertEqual(self.payload["rows"], self.plan["rows"])
		self.assertEqual(self.payload["open_positions"], self.plan["open_positions"])


def _hr():
	from nakhoda.intelligence.hr_intelligence import HRIntelligence

	hr = HRIntelligence(period="TTM")
	assert hr.company == COMPANY, f"H5 expects {COMPANY} as the default company, got {hr.company}"
	return hr


def _raw(doctype: str, name: str, **fields) -> None:
	doc = frappe.get_doc({"doctype": doctype, **fields})
	doc.name = name
	doc.db_insert()


def _plan(key, department, start, end, rows, docstatus=1) -> None:
	name = f"{PREFIX}-{key}"
	_raw("Staffing Plan", name, company=COMPANY, department=department, from_date=start, to_date=end, docstatus=docstatus)
	for i, (designation, n) in enumerate(rows, start=1):
		_raw(
			"Staffing Plan Detail", f"{name}-{i}", parent=name, parenttype="Staffing Plan",
			parentfield="staffing_details", idx=i, designation=designation, number_of_positions=n, docstatus=docstatus,
		)


def _employee(name, department, designation, status) -> None:
	_raw(
		"Employee", name, first_name=name, employee_name=name, company=COMPANY, department=department,
		designation=designation, status=status, gender="Male", date_of_birth="1990-01-01", date_of_joining="2020-01-01",
	)


def _sweep() -> None:
	frappe.db.delete("Staffing Plan Detail", {"parent": ("like", f"{PREFIX}%")})
	frappe.db.delete("Staffing Plan", {"name": ("like", f"{PREFIX}%")})
	frappe.db.delete("Employee", {"name": ("like", f"{PREFIX}%")})
	frappe.db.commit()


if __name__ == "__main__":
	unittest.main()
