# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Price dashboard checks (map PR1, PR2).

Two layers:

* `FakeTables`: the real query functions run against small duckdb tables, so the
  rules (discount = (list - invoiced) / list, margin on invoiced cost, floor
  breaches only for open quotations under the floor) are proven with known
  numbers and need no site.
* `LiveTies`: the payload of the scratch site recomputed with `frappe.qb`
  (read-only). Needs NAKHODA_TEST_SITE or a bench run.
"""

from __future__ import annotations

import os
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import frappe
import ibis

from nakhoda.intelligence import price_intelligence as pi

TODAY = date.today()
RECENT = TODAY - timedelta(days=10)
OLD = TODAY - timedelta(days=400)


def _connect() -> bool:
	try:
		if frappe.db:
			return True
	except Exception:
		pass
	site = os.environ.get("NAKHODA_TEST_SITE")
	if not site:
		return False
	frappe.init(site=site)
	frappe.connect()
	return True


class FakeTables(unittest.TestCase):
	def setUp(self) -> None:
		self.con = ibis.duckdb.connect()
		mk = lambda tbl, /, **cols: self.con.create_table(tbl, ibis.memtable(cols))  # noqa: E731
		self.tables = {
			"Sales Invoice": mk(
				"si",
				name=["S1", "S2", "S3", "S4", "S5"],
				docstatus=[1, 1, 1, 1, 0],
				is_return=[0, 0, 1, 0, 0],
				posting_date=[RECENT, RECENT, RECENT, OLD, RECENT],
			),
			# S1: A costed + A uncosted + B uncosted + D no list price; S2: C sold at a loss;
			# S3 is a return, S4 is outside the window, S5 is a draft: none of them count.
			"Sales Invoice Item": mk(
				"sii",
				parent=["S1", "S1", "S1", "S1", "S2", "S3", "S4", "S5"],
				item_code=["A", "A", "B", "D", "C", "A", "A", "A"],
				stock_qty=[10, 10, 4, 3, 5, 10, 10, 10],
				base_net_amount=[1000.0, 1200.0, 400.0, 90.0, 400.0, 5000.0, 7000.0, 9000.0],
				incoming_rate=[80.0, 0.0, 0.0, 20.0, 100.0, 1.0, 1.0, 1.0],
				price_list_rate=[120.0, 120.0, 100.0, 0.0, 90.0, 999.0, 999.0, 999.0],
			),
			"Item": mk("item", name=["A", "B", "C", "D"], item_name=["Alpha", "Beta", "Gamma", "Delta"], item_group=["G"] * 4),
		}

	def tearDown(self) -> None:
		self.con.disconnect()

	def _patched(self):
		return patch.object(pi, "t", side_effect=self.tables.__getitem__), patch.object(
			pi, "company_filter", side_effect=lambda q, c: q
		)

	def _rows(self, fn, *a, **kw):
		p1, p2 = self._patched()
		with p1, p2:
			return {r["item_code"]: r for r in fn(*a, **kw)}

	# -- PR1: margin on invoiced cost ---------------------------------------

	def test_pr1_margin_uses_the_cost_booked_on_the_invoice_lines(self):
		rows = self._rows(pi._realised_margin, None, limit=None)
		a = rows["A"]
		# Only the costed line counts: price 100, cost 80, margin 20 (20%).
		self.assertEqual((a["unit_cost"], a["margin_per_unit"], a["margin_pct"]), (80.0, 20.0, 20.0))
		# The shown average price still covers every line of the item.
		self.assertEqual(a["avg_rate"], 110.0)
		self.assertEqual(a["revenue"], 2200.0)

	def test_pr1_loss_is_negative_not_hidden(self):
		c = self._rows(pi._realised_margin, None, limit=None)["C"]
		self.assertEqual((c["unit_cost"], c["margin_pct"]), (100.0, -25.0))

	def test_pr1_unknown_cost_is_null_never_a_full_margin(self):
		rows = self._rows(pi._realised_margin, None, limit=None)
		self.assertIsNone(rows["B"]["unit_cost"])
		self.assertIsNone(rows["B"]["margin_pct"])
		self.assertIsNone(rows["B"]["margin_per_unit"])

	def test_pr1_returns_drafts_and_other_windows_are_excluded(self):
		rows = self._rows(pi._realised_margin, None, limit=None)
		self.assertEqual(rows["A"]["qty"], 20)
		prior = self._rows(pi._realised_margin, None, limit=None, prior=True)
		self.assertEqual(list(prior), ["A"])
		self.assertEqual(prior["A"]["revenue"], 7000.0)

	def test_pr1_weighted_margin_is_over_costed_lines_of_measured_items(self):
		p1, p2 = self._patched()
		with p1, p2:
			rows = pi._realised_margin(None, limit=None)
		# A: revenue 1000 cost 800; C: 400 / 500; D: 90 / 60 -> (1490 - 1360) / 1490. B has no cost and is left out.
		self.assertEqual(pi._weighted_margin_pct(rows), 8.7)
		self.assertIsNone(pi._weighted_margin_pct([r for r in rows if r["item_code"] == "B"]))
		self.assertIsNone(pi._weighted_margin_pct([]))

	def test_pr1_discount_is_list_minus_invoiced_over_list(self):
		rows = self._rows(pi._discount_pressure, None, limit=None)
		a = rows["A"]
		self.assertEqual((a["list_value"], a["revenue"], a["discount_value"]), (2400.0, 2200.0, 200.0))
		self.assertAlmostEqual(a["discount_value"] / a["list_value"] * 100, 8.33, places=2)
		self.assertEqual(a["line_count"], 2)

	def test_pr1_only_priced_discounted_lines_count(self):
		rows = self._rows(pi._discount_pressure, None, limit=None)
		# B sold at list (400 for 4 x 100), C at 90 list for 80 realised -> 50 discount; D has no list price.
		self.assertNotIn("D", rows)
		self.assertNotIn("B", rows)
		self.assertEqual(rows["C"]["discount_value"], 50.0)
		self.assertEqual(list(rows), ["A", "C"])

	# -- PR2: floor breaches ----------------------------------------------------

	def _breaches(self, quotes, items):
		con = self.con
		tables = {
			"Quotation": con.create_table("q", ibis.memtable(quotes)),
			"Quotation Item": con.create_table("qi", ibis.memtable(items)),
		}
		meta = MagicMock()
		meta.get_field.return_value = object()
		with patch.object(pi, "t", side_effect=tables.__getitem__), patch.object(pi.frappe, "get_meta", return_value=meta):
			return pi._floor_breaches()

	def test_pr2_only_open_quotations_below_their_floor_are_listed(self):
		out = self._breaches(
			dict(
				name=["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"],
				docstatus=[1, 1, 1, 2, 0, 1, 1],
				status=["Open", "Open", "Lost", "Cancelled", "Draft", "Partially Ordered", "Ordered"],
				customer_name=["c"] * 7,
			),
			dict(
				parent=["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"],
				item_code=["I"] * 7,
				rate=[90.0, 100.0, 50.0, 50.0, 50.0, 95.0, 50.0],
				# Q5 has no floor set (0), Q2 is exactly at its floor.
				jkm_floor_price=[100.0, 100.0, 100.0, 100.0, 0.0, 100.0, 100.0],
				qty=[10.0] * 7,
			),
		)
		self.assertEqual(out["status"], "available")
		self.assertEqual([r["quotation"] for r in out["rows"]], ["Q1", "Q6"])
		for row in out["rows"]:
			self.assertLess(row["rate"], row["floor_price"])
		self.assertEqual([r["shortfall"] for r in out["rows"]], [100.0, 50.0])

	def test_pr2_no_breach_is_an_empty_available_list_not_unavailable(self):
		out = self._breaches(
			dict(name=["Q1"], docstatus=[1], status=["Open"], customer_name=["c"]),
			dict(parent=["Q1"], item_code=["I"], rate=[120.0], jkm_floor_price=[100.0], qty=[1.0]),
		)
		self.assertEqual((out["status"], out["rows"]), ("available", []))

	def test_pr2_site_without_floor_field_says_so_instead_of_failing(self):
		meta = MagicMock()
		meta.get_field.return_value = None
		with patch.object(pi.frappe, "get_meta", return_value=meta), patch.object(pi.frappe, "_", side_effect=lambda s: s):
			out = pi._floor_breaches()
		self.assertEqual((out["status"], out["rows"]), ("unavailable", []))
		self.assertTrue(out["message"])


@unittest.skipUnless(_connect(), "needs a site: set NAKHODA_TEST_SITE or use bench run-tests")
class LiveTies(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		frappe.set_user("Administrator")
		cls.data = pi.get_selling_price_intelligence()
		cls.company = cls.data["company"]
		cls.start = cls.data["period"]["start"]

	def _lines(self, extra=None):
		si, sii = frappe.qb.DocType("Sales Invoice"), frappe.qb.DocType("Sales Invoice Item")
		cond = (si.docstatus == 1) & (si.is_return == 0) & (si.posting_date >= self.start) & (sii.stock_qty > 0)
		if self.company:
			cond &= si.company == self.company
		if extra is not None:
			cond &= extra(sii)
		return frappe.qb.from_(sii).inner_join(si).on(sii.parent == si.name).where(cond), sii

	def test_pr1_discount_total_is_sum_of_item_discounts_and_listed_rows_are_the_largest(self):
		q, sii = self._lines(lambda s: s.price_list_rate > 0)
		rows = q.select(sii.item_code, sii.price_list_rate, sii.stock_qty, sii.base_net_amount).run()
		per_item: dict[str, float] = {}
		for code, plr, qty, net in rows:
			per_item[code] = per_item.get(code, 0.0) + float(plr) * float(qty) - float(net)
		positive = sorted((v for v in per_item.values() if v > 0), reverse=True)
		self.assertAlmostEqual(self.data["discount_total"], sum(positive), delta=1.0)
		listed = [r["discount_value"] for r in self.data["discount_pressure"]]
		self.assertEqual(listed, sorted(listed, reverse=True))
		for a, b in zip(listed, positive):
			self.assertAlmostEqual(a, b, delta=0.5)
		self.assertLessEqual(sum(listed), self.data["discount_total"] + 0.01)

	def test_pr1_capped_lists_carry_their_true_totals(self):
		self.assertGreaterEqual(self.data["margin_by_item_total"], len(self.data["margin_by_item"]))
		self.assertGreaterEqual(self.data["discount_pressure_total"], len(self.data["discount_pressure"]))
		self.assertLessEqual(len(self.data["margin_by_item"]), 25)
		self.assertLessEqual(len(self.data["discount_pressure"]), 15)

	def test_pr1_margin_rows_tie_to_invoice_line_cost(self):
		for r in self.data["margin_by_item"][:3]:
			q, sii = self._lines(lambda s, c=r["item_code"]: s.item_code == c)
			lines = q.select(sii.stock_qty, sii.base_net_amount, sii.incoming_rate).run()
			costed = [(float(qty), float(net), float(rate)) for qty, net, rate in lines if rate and rate > 0]
			self.assertAlmostEqual(r["revenue"], sum(float(l[1]) for l in lines), delta=1.0, msg=r["item_code"])
			if not costed:
				self.assertIsNone(r["margin_pct"])
				continue
			rev = sum(c[1] for c in costed)
			cost = sum(c[0] * c[2] for c in costed)
			self.assertAlmostEqual(r["margin_pct"], (rev - cost) / rev * 100, delta=0.1, msg=r["item_code"])

	def test_pr1_headline_margin_and_revenue_tie_to_invoice_lines(self):
		q, sii = self._lines()
		lines = q.select(sii.stock_qty, sii.base_net_amount, sii.incoming_rate).run()
		self.assertAlmostEqual(self.data["summary"]["revenue"], sum(float(l[1]) for l in lines), delta=1.0)
		costed = [(float(qty), float(net), float(rate)) for qty, net, rate in lines if rate and rate > 0]
		rev = sum(c[1] for c in costed)
		cost = sum(c[0] * c[2] for c in costed)
		self.assertAlmostEqual(self.data["summary"]["margin_pct"], (rev - cost) / rev * 100, delta=0.1)

	def test_pr1_every_margin_is_cost_over_price_arithmetic(self):
		for r in self.data["margin_by_item"]:
			if r["unit_cost"] is None:
				self.assertIsNone(r["margin_pct"])
				continue
			self.assertAlmostEqual(r["margin_per_unit"] / (r["margin_per_unit"] + r["unit_cost"]) * 100, r["margin_pct"], delta=0.3)

	def test_pr2_floor_section_is_well_formed(self):
		fb = self.data["floor_breaches"]
		self.assertIn(fb["status"], ("available", "unavailable"))
		for row in fb["rows"]:
			self.assertLess(row["rate"], row["floor_price"])


if __name__ == "__main__":
	unittest.main()
