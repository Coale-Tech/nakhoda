# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""I8: itemwise break-even prices, costs and quantities in one unit (stock UOM). Read-only on the scratch site.

Run from the bench's `sites` folder:
    NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_breakeven_uom
"""

import unittest

import frappe
from frappe.query_builder.functions import Sum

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


class BreakevenUom(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")
		from nakhoda.intelligence.breakeven_engine import BreakevenEngine

		engine = BreakevenEngine()
		cls.out = engine.calculate_item_breakeven()
		start, end = cls.out["date_range"]["start"], cls.out["date_range"]["end"]
		sii = frappe.qb.DocType("Sales Invoice Item")
		si = frappe.qb.DocType("Sales Invoice")
		rows = (
			frappe.qb.from_(sii)
			.join(si)
			.on(sii.parent == si.name)
			.select(
				sii.item_code,
				Sum(sii.qty).as_("qty"),
				Sum(sii.stock_qty).as_("stock_qty"),
				Sum(sii.base_net_amount).as_("revenue"),
			)
			.where(si.docstatus == 1)
			.where(si.company.isin(engine.companies))
			.where(si.posting_date.between(start, engine._upto(end)))
			.groupby(sii.item_code)
			.run(as_dict=True)
		)
		cls.sold = {r.item_code: r for r in rows}

	def test_quantity_is_in_stock_uom(self):
		"""Each item's actual_qty is its invoiced stock_qty, never the selling-UOM qty."""
		checked = 0
		for item in self.out["items"]:
			s = self.sold.get(item["item_code"])
			if not s:
				continue
			checked += 1
			self.assertAlmostEqual(item["actual_qty"], float(s.stock_qty), delta=0.01, msg=item["item_code"])
		if not checked:
			self.skipTest("deferred: no invoiced items in the period")

	def test_price_is_revenue_per_stock_unit(self):
		"""selling_price x actual_qty equals revenue, so price and quantity share one unit."""
		for item in self.out["items"]:
			s = self.sold.get(item["item_code"])
			if not s or not float(s.stock_qty):
				continue
			# a price taken from the invoices (not the master-price fallback) reproduces the revenue
			self.assertAlmostEqual(
				item["selling_price"] * item["actual_qty"], float(s.revenue), delta=max(1.0, 0.001 * float(s.revenue)), msg=item["item_code"]
			)

	def test_uom_mismatch_is_visible_when_present(self):
		"""Where an item sold in a non-stock UOM exists, quantity differs from qty: proves the unit is stock."""
		mismatched = [c for c, s in self.sold.items() if abs(float(s.qty) - float(s.stock_qty)) > 0.01]
		if not mismatched:
			self.skipTest("deferred: every invoiced line on this site is already in stock UOM")
		by_code = {i["item_code"]: i for i in self.out["items"]}
		for code in mismatched:
			if code in by_code:
				self.assertNotAlmostEqual(by_code[code]["actual_qty"], float(self.sold[code].qty), delta=0.01)

	def test_margin_and_coverage_formulas(self):
		for item in self.out["items"]:
			if item["selling_price"] > 0:
				self.assertAlmostEqual(
					item["contribution_margin"], item["selling_price"] - item["variable_cost"], delta=0.011
				)
			else:
				self.assertEqual(item["contribution_margin"], 0.0)
			if item["be_qty"] <= 0:
				self.assertIsNone(item["coverage"], item["item_code"])  # not measured, never 0
			else:
				self.assertAlmostEqual(item["coverage"], item["actual_qty"] / item["be_qty"], delta=0.001)
