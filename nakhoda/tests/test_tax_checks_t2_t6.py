# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Tax dashboard checks T2 and T6, on real records.

Run on a site (bench `run-tests --module nakhoda.tests.test_tax_checks_t2_t6`).

T2  Output tax less input credit = net payable; matches the GST return log.
    Real submitted Sales and Purchase Invoices (with their tax rows) and real GST Return
    Log rows are written for two months of an otherwise empty window (2030-01, 2030-02) and the
    real `IndiaTaxIntelligence.train()` payload is read. The GST Return Log stores filing
    status and period, not tax amounts, so "matches the log" is asserted as: the log row of a
    month is the one that sets the filing state on that month's net payable row, and the log
    counts in the window equal the logged periods.

    Simulated: the invoices are written with `db_insert` (no GL, no stock, no item or account
    validation) because the check is about the tax figures, and committed because the
    intelligence reader runs on its own ibis connection. They are deleted in tearDownClass.

T6  Notices list sorted by due date, overdue first; deadline shown.
    Real `JKM Tax Legal Case` documents (controller validation included, rolled back after
    each test) go through the real `get_legal_register`; the rows are then ordered by the
    page's own `sortLegalRows` / `legalDeadline` (`taxLogic.ts`) run under bun. Skipped when
    bun is not installed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from datetime import timedelta
from pathlib import Path

import frappe

from nakhoda.tests.restricted_fixture import clear_request_memos, has_ibis, on_a_site

PREFIX = "NKT2"
COMPANY = "JKM Chemtrade"
WINDOW = "custom:2030-01-01:2030-02-28"


def _raw(doctype: str, name: str, **fields) -> None:
	doc = frappe.get_doc({"doctype": doctype, **fields})
	doc.name = name
	doc.db_insert()


def _invoice(doctype: str, name: str, party: dict, posting_date: str, net_total: float, taxes: dict) -> None:
	"""A submitted invoice with one tax row per component in `taxes` (cgst/sgst/igst -> amount)."""
	child = "Sales Taxes and Charges" if doctype == "Sales Invoice" else "Purchase Taxes and Charges"
	_raw(
		doctype,
		name,
		company=COMPANY,
		posting_date=posting_date,
		docstatus=1,
		base_net_total=net_total,
		net_total=net_total,
		**party,
	)
	has_type = frappe.db.has_column(child, "gst_tax_type")
	for idx, (component, amount) in enumerate(taxes.items(), start=1):
		_raw(
			child,
			f"{name}-T{idx}",
			parent=name,
			parenttype=doctype,
			parentfield="taxes",
			idx=idx,
			docstatus=1,
			account_head=f"{'Output' if doctype == 'Sales Invoice' else 'Input'} Tax {component.upper()} - JKM",
			base_tax_amount=amount,
			tax_amount=amount,
			**({"gst_tax_type": component} if has_type else {}),
		)


def _sweep() -> None:
	for parent, child in (
		("Sales Invoice", "Sales Taxes and Charges"),
		("Purchase Invoice", "Purchase Taxes and Charges"),
	):
		frappe.db.delete(child, {"parent": ("like", f"{PREFIX}%")})
		frappe.db.delete(parent, {"name": ("like", f"{PREFIX}%")})
	frappe.db.delete("GST Return Log", {"name": ("like", f"{PREFIX}%")})
	frappe.db.commit()


@unittest.skipUnless(on_a_site() and has_ibis(), "needs a site and ibis: use bench run-tests")
class TaxT2NetPayable(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		frappe.set_user("Administrator")
		_sweep()
		clash = frappe.db.count("Sales Invoice", {"posting_date": ("between", ["2030-01-01", "2030-02-28"])})
		clash += frappe.db.count("Purchase Invoice", {"posting_date": ("between", ["2030-01-01", "2030-02-28"])})
		assert not clash, "2030-01..02 is not empty on this site; T2 needs an empty window"

		cust, supp = {"customer": f"{PREFIX} Customer"}, {"supplier": f"{PREFIX} Supplier"}
		# January: output 1800 + 360 = 2160, input 720 + 90 = 810, net payable 1350.
		_invoice("Sales Invoice", f"{PREFIX}-SI-1", cust, "2030-01-15", 10000, {"cgst": 900, "sgst": 900})
		_invoice("Sales Invoice", f"{PREFIX}-SI-2", cust, "2030-01-20", 2000, {"igst": 360})
		_invoice("Purchase Invoice", f"{PREFIX}-PI-1", supp, "2030-01-10", 4000, {"cgst": 360, "sgst": 360})
		_invoice("Purchase Invoice", f"{PREFIX}-PI-2", supp, "2030-01-25", 1000, {"igst": 90})
		# February: output 180, input 900: a net credit of 720 that carries forward, never a payment.
		_invoice("Sales Invoice", f"{PREFIX}-SI-3", cust, "2030-02-10", 1000, {"cgst": 90, "sgst": 90})
		_invoice("Purchase Invoice", f"{PREFIX}-PI-3", supp, "2030-02-12", 5000, {"cgst": 450, "sgst": 450})
		# January's GSTR-3B is filed, February's is logged but not filed.
		for name, period, status in ((f"{PREFIX}-LOG-1", "012030", "Filed"), (f"{PREFIX}-LOG-2", "022030", "Not Filed")):
			_raw(
				"GST Return Log",
				name,
				return_type="GSTR3B",
				return_period=period,
				company=COMPANY,
				gstin="29ABCDE1234F1Z5",
				filing_status=status,
				filing_preference="Monthly",
			)
		frappe.db.commit()
		clear_request_memos()

		from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence

		cls.p = IndiaTaxIntelligence(period=WINDOW).train()

	@classmethod
	def tearDownClass(cls) -> None:
		frappe.set_user("Administrator")
		_sweep()
		clear_request_memos()

	def test_monthly_output_and_input_are_the_components_of_the_invoices(self):
		out = {r["month"]: r for r in self.p["gst_summary"]}
		inp = {r["month"]: r for r in self.p["input_tax"]}
		self.assertEqual((out["2030-01"]["cgst"], out["2030-01"]["sgst"], out["2030-01"]["igst"]), (900, 900, 360))
		self.assertEqual((inp["2030-01"]["cgst"], inp["2030-01"]["sgst"], inp["2030-01"]["igst"]), (360, 360, 90))
		self.assertEqual((out["2030-02"]["cgst"], out["2030-02"]["sgst"]), (90, 90))
		self.assertEqual((inp["2030-02"]["cgst"], inp["2030-02"]["sgst"]), (450, 450))

	def test_headline_net_gst_is_output_less_input_credit(self):
		# (2160 + 180) - (810 + 900) = 630. Adding the credit instead of subtracting gives 4050.
		self.assertAlmostEqual(self.p["net_gst"], 630.0, places=2)

	def test_net_payable_per_period_is_output_less_input_and_a_credit_is_never_a_payment(self):
		periods = {r["period"]: r for r in self.p["tax_cash_outlook"]["gst_periods"]}
		jan, feb = periods["2030-01"], periods["2030-02"]
		self.assertEqual((jan["output_tax"], jan["input_tax"], jan["net_payable"]), (2160.0, 810.0, 1350.0))
		self.assertEqual((feb["output_tax"], feb["input_tax"], feb["net_payable"]), (180.0, 900.0, 0.0))

	def test_the_return_log_sets_the_filing_state_of_the_same_period(self):
		periods = {r["period"]: r for r in self.p["tax_cash_outlook"]["gst_periods"]}
		self.assertEqual(periods["2030-01"]["filing_state"], "filed")  # log 012030 Filed
		self.assertEqual(periods["2030-02"]["filing_state"], "not_filed")  # log 022030 Not Filed
		# Filed cash has already left: January is not on the payment calendar, February owes nothing.
		events = [e["label"] for slot in self.p["tax_cash_outlook"]["weeks"] for e in slot["events"]]
		self.assertNotIn("GSTR-3B 2030-01", events)

	def test_filing_compliance_counts_the_logged_periods_of_the_window(self):
		f = self.p["filing_compliance"]["gstr3b"]
		self.assertEqual((f["total"], f["filed"]), (2, 1))


@unittest.skipUnless(on_a_site(), "needs a site: use bench run-tests")
class TaxT6NoticesOrder(unittest.TestCase):
	BUN = shutil.which("bun")
	TAX_LOGIC = Path(__file__).resolve().parents[2] / "frontend/src/intelligence/pages/taxLogic.ts"

	def setUp(self) -> None:
		frappe.set_user("Administrator")
		from nakhoda.intelligence.india_tax_intelligence import control

		self.control = control
		self.today = control._today()
		d = lambda days: (self.today + timedelta(days=days)).isoformat()  # noqa: E731
		# (title, demand, dates). Expected page order: B, A, C, F, D, E.
		cases = [
			("A reply overdue 3d", 1000, {"statutory_reply_date": d(-3)}),
			("B hearing overdue 10d, reply later", 500, {"hearing_date": d(-10), "statutory_reply_date": d(5)}),
			("C appeal in 5d", 9000, {"appeal_limitation_date": d(5)}),
			("D reply in 20d", 100, {"statutory_reply_date": d(20)}),
			("E undated, largest", 99999, {}),
			("F reply in 20d, larger", 5000, {"statutory_reply_date": d(20)}),
		]
		for title, demand, dates in cases:
			frappe.get_doc(
				{
					"doctype": "JKM Tax Legal Case",
					"naming_series": "JKM-TLC-.#####",
					"title": f"{PREFIX} {title}",
					"company": COMPANY,
					"case_type": "GST",
					"matter": "Notice",
					"stage": "Notice",
					"status": "Open",
					"received_date": d(-40),
					"demand_amount": demand,
					**dates,
				}
			).insert(ignore_permissions=True)
		# A closed matter with a long-past date must not be on the register at all.
		frappe.get_doc(
			{
				"doctype": "JKM Tax Legal Case",
				"naming_series": "JKM-TLC-.#####",
				"title": f"{PREFIX} G closed",
				"company": COMPANY,
				"case_type": "GST",
				"matter": "Notice",
				"stage": "Closure",
				"status": "Closed",
				"closure_decision": "Dropped by the authority",
				"received_date": d(-200),
				"statutory_reply_date": d(-100),
				"demand_amount": 1,
			}
		).insert(ignore_permissions=True)

		from nakhoda.intelligence.india_tax_intelligence.model import IndiaTaxIntelligence

		reg = control.get_legal_register(IndiaTaxIntelligence(period="fy"))
		self.rows = [r for r in reg["rows"] if (r["title"] or "").startswith(PREFIX)]

	def tearDown(self) -> None:
		frappe.db.rollback()

	def _page_order(self) -> list[dict]:
		"""The rows as `TaxIntelligence.vue` orders and labels them: `sortLegalRows`, then `legalDeadline`."""
		if not self.BUN:
			self.skipTest("bun is not installed; cannot run the page's own sort")
		script = (
			"const m = await import(process.argv[1]);"
			"const rows = JSON.parse(await Bun.stdin.text());"
			"console.log(JSON.stringify(m.sortLegalRows(rows).map(r => ({title: r.title, deadline: m.legalDeadline(r)}))));"
		)
		out = subprocess.run(
			[self.BUN, "-e", script, str(self.TAX_LOGIC)],
			input=json.dumps(self.rows, default=str),
			capture_output=True,
			text=True,
			timeout=60,
			check=True,
		)
		return json.loads(out.stdout)

	def test_register_rows_carry_the_binding_date_and_overdue_flag(self):
		by = {r["title"].split(" ")[1]: r for r in self.rows}
		self.assertEqual(sorted(by), ["A", "B", "C", "D", "E", "F"])  # G is closed
		got = {k: (r["next_date_label"], r["due_in_days"], r["overdue"]) for k, r in by.items()}
		self.assertEqual(
			got,
			{
				"A": ("Reply", -3, True),
				"B": ("Hearing", -10, True),  # the hearing outranks the later reply window
				"C": ("Appeal", 5, False),
				"D": ("Reply", 20, False),
				"E": ("", None, False),
				"F": ("Reply", 20, False),
			},
		)

	def test_page_lists_overdue_first_then_nearest_date_undated_last_ties_by_exposure(self):
		order = [r["title"].split(" ")[1] for r in self._page_order()]
		self.assertEqual(order, ["B", "A", "C", "F", "D", "E"])

	def test_page_shows_the_deadline_of_each_matter(self):
		deadline = {r["title"].split(" ")[1]: r["deadline"] for r in self._page_order()}
		fmt = lambda days: (self.today + timedelta(days=days)).isoformat()  # noqa: E731
		self.assertEqual(deadline["A"], {"label": "Reply", "date": fmt(-3), "note": "overdue by 3 days"})
		self.assertEqual(deadline["B"], {"label": "Hearing", "date": fmt(-10), "note": "overdue by 10 days"})
		self.assertEqual(deadline["C"], {"label": "Appeal", "date": fmt(5), "note": "in 5 days"})
		self.assertIsNone(deadline["E"])  # the page prints "Not dated"


if __name__ == "__main__":
	unittest.main()
