"""I7: a stockout is an item whose PROJECTED quantity (Bin.projected_qty: actual + ordered - reserved ...),
summed over warehouses, is <= 0.

On-order stock rescues an item, stock reserved beyond what is on hand makes it a stockout, stock on hand with a
zero valuation rate is not one, and a bin holding nothing at all is not counted. This file replaces
test_inventory_stockout_actual_qty (same cases, the rule changed from actual to projected quantity).

Seeds Items and Bins inside the test and rolls them back. The drill-down is the real endpoint; it lists the
same population as the card (`test_inventory_reconciliation.test_i7_drill_down_lists_the_same_items_as_the_card`).

	cd ~/ERPNext/nakhoda_scratch && NO_PROXY='*' bench --site nkjn.localhost run-tests --module nakhoda.tests.test_inventory_stockout_projected_qty
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from nakhoda.api.intelligence.inventory import get_inventory_detail

# item suffix: (actual, reserved, ordered, valuation_rate, counted as a stockout)
CASES = {
	"EMPTYBIN": (0, 0, 0, 5, False),  # a bin holding nothing at all is not counted
	"NEG": (-5, 0, 0, 5, True),
	"ONORDER": (0, 0, 50, 5, False),  # projected = +50, actual = 0: covered by the open order, not a stockout
	"RESERVED": (10, 20, 0, 5, True),  # projected = -10, actual = 10: committed beyond what is on hand
	"ZEROVALUE": (5, 0, 0, 0, False),  # stock on hand with no value is not a stockout
	"STOCKED": (40, 0, 0, 5, False),
}


class TestStockoutCountsProjectedQuantity(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		wh = frappe.db.get_value("Warehouse", {"is_group": 0}, ["name", "company"], as_dict=True)
		if not wh:
			self.skipTest("no leaf warehouse on the site")
		self.company = wh.company
		hsn = frappe.db.get_value("GST HSN Code", {}, "name") if frappe.db.exists("DocType", "GST HSN Code") else None
		for suffix, (actual, reserved, ordered, rate, _) in CASES.items():
			code = f"I7-PIN-{suffix}"
			frappe.get_doc({
				"doctype": "Item", "item_code": code, "item_name": code, "item_group": "All Item Groups",
				"stock_uom": "Nos", "is_stock_item": 1, **({"gst_hsn_code": hsn} if hsn else {}),
			}).insert(ignore_permissions=True)
			frappe.get_doc({
				"doctype": "Bin", "item_code": code, "warehouse": wh.name, "actual_qty": actual,
				"reserved_qty": reserved, "ordered_qty": ordered, "valuation_rate": rate,
				"stock_uom": "Nos",
			}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback()

	def _listed(self):
		seen, page = {}, 1
		while True:
			data = get_inventory_detail("out_of_stock_items", json.dumps({"company": self.company, "page": page}))
			data = data.get("data", data)
			seen.update({r["item_code"]: r for r in data["rows"]})
			if page * 50 >= data["total"]:
				return seen
			page += 1

	def test_stockout_is_decided_by_projected_quantity_not_actual(self):
		listed = self._listed()
		for suffix, (*_, expected) in CASES.items():
			with self.subTest(item=suffix):
				self.assertEqual(f"I7-PIN-{suffix}" in listed, expected)

	def test_listed_rows_carry_actual_reserved_on_order_and_projected_for_the_reader(self):
		row = self._listed()["I7-PIN-RESERVED"]
		self.assertEqual((row["actual_qty"], row["reserved_qty"], row["ordered_qty"], row["projected_qty"]), (10, 20, 0, -10))

	def test_drill_down_has_a_projected_qty_column(self):
		data = get_inventory_detail("out_of_stock_items", json.dumps({"company": self.company}))
		data = data.get("data", data)
		self.assertIn(("Projected qty", "projected_qty"), [(c["label"], c["fieldname"]) for c in data["columns"]])

	def test_card_count_matches_the_seeded_cases(self):
		from nakhoda.intelligence.inventory_intelligence import InventoryIntelligence

		listed = {k for k in self._listed() if k.startswith("I7-PIN-")}
		self.assertEqual(listed, {f"I7-PIN-{k}" for k, v in CASES.items() if v[-1]})
		# The card reads through a separate connection, which does not see the uncommitted seeds: it must equal
		# the drill-down's rows once those are set aside.
		so = InventoryIntelligence()._stock_overview()
		self.assertEqual(so["out_of_stock_count"], len([k for k in self._listed() if not k.startswith("I7-PIN-")]))
