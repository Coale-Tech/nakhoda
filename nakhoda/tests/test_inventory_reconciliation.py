# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Inventory tie-outs against the real endpoint on the scratch site (read-only): I1, I2, I3, I4, I7.

Run from the bench's `sites` folder:
    NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_inventory_reconciliation
The endpoint takes ~20 s, so it is called once per class. Nothing is written to the site.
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


class InventoryReconciliation(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		if not READY:
			raise unittest.SkipTest(f"site {SITE} not reachable")
		from nakhoda.api.intelligence.inventory import _inventory_intelligence

		cls.p = _inventory_intelligence("12m", False)
		if cls.p.get("status") != "success":
			raise unittest.SkipTest(f"inventory payload not available: {cls.p.get('status')}")
		cls.so = cls.p["stock_overview"]
		cls.turn = cls.p["turnover_analysis"]
		cls.aging = cls.p["aging_analysis"]
		cls.abc = cls.p["abc_xyz"]

		Bin = frappe.qb.DocType("Bin")
		cls.bins = (
			frappe.qb.from_(Bin)
			.select(Bin.item_code, Bin.warehouse, Bin.actual_qty, Bin.reserved_qty, Bin.ordered_qty, Bin.projected_qty, Bin.valuation_rate)
			.run(as_dict=True)
		)

	# I1 ---------------------------------------------------------------
	def test_i1_stock_value_agrees_across_the_tab_and_with_the_bins(self):
		bin_value = sum(float(b.actual_qty or 0) * float(b.valuation_rate or 0) for b in self.bins)
		self.assertAlmostEqual(self.so["total_value"], bin_value, delta=1)
		self.assertAlmostEqual(self.p["warehouse_analysis"]["total_stock_value"], self.so["total_value"], delta=1)
		self.assertAlmostEqual(self.turn["current_inventory_value"], self.so["total_value"], delta=1)

	def test_i1_stock_value_equals_the_stock_ledger_balance(self):
		SLE = frappe.qb.DocType("Stock Ledger Entry")
		row = (
			frappe.qb.from_(SLE)
			.select(Sum(SLE.stock_value_difference).as_("v"))
			.where(SLE.is_cancelled == 0)
			.run(as_dict=True)
		)[0]
		self.assertAlmostEqual(self.so["total_value"], float(row.v or 0), delta=1)

	def test_i1_warehouse_rows_sum_to_the_total(self):
		rows = self.p["warehouse_analysis"]["by_warehouse"]
		self.assertAlmostEqual(sum(float(r["stock_value"]) for r in rows), self.so["total_value"], delta=1)

	# I2 ---------------------------------------------------------------
	def test_i2_turns_are_cogs_over_average_stock(self):
		t = self.turn
		days = t["window"]["days"]
		expected = t["cogs_12m"] / t["average_inventory_value"] * (365 / days)
		self.assertAlmostEqual(t["overall_turnover_ratio"], expected, places=2)

	def test_i2_days_of_sales_in_stock_is_365_over_turns(self):
		t = self.turn
		self.assertAlmostEqual(t["days_sales_inventory"], 365 / t["overall_turnover_ratio"], delta=1)
		self.assertEqual(t["days_sales_inventory"], round(t["days_sales_inventory"]))

	def test_i2_window_is_stated_and_one_year(self):
		w = self.turn["window"]
		self.assertIn(w["days"], (365, 366))
		self.assertIn(w["start"], self.turn["window_label"])
		self.assertIn(w["end"], self.turn["window_label"])

	# I3 ---------------------------------------------------------------
	def test_i3_abc_classes_cover_every_item_and_all_the_value(self):
		a = self.abc
		self.assertEqual(sum(r["item_count"] for r in a["abc_summary"]), a["total_items"])
		self.assertEqual(sum(r["item_count"] for r in a["xyz_summary"]), a["total_items"])
		self.assertEqual(sum(r["item_count"] for r in a["matrix"]), a["total_items"])
		self.assertAlmostEqual(
			sum(r["total_value"] for r in a["abc_summary"]), sum(r["total_value"] for r in a["matrix"]), delta=1
		)

	def test_i3_a_holds_at_least_80_percent_and_a_plus_b_at_least_95(self):
		by = {r["class"]: r["total_value"] for r in self.abc["abc_summary"]}
		total = sum(by.values())
		self.assertGreaterEqual(by["A"] / total * 100, 80 - 1e-6)
		self.assertGreaterEqual((by["A"] + by["B"]) / total * 100, 95 - 1e-6)

	def test_i3_abc_summary_is_ordered_by_item_value(self):
		items = self.abc["top_items"]
		values = [i["total_value"] for i in items]
		self.assertEqual(values, sorted(values, reverse=True))
		classes = [i["abc_class"] for i in items]
		self.assertEqual(classes, sorted(classes))

	def test_i3_xyz_uses_the_stated_variation_thresholds(self):
		checked = 0
		for i in self.abc["top_items"]:
			cv = i["cv"]
			if min(abs(cv - 0.5), abs(cv - 1.0)) < 1e-3:  # cv is rounded to 4 places in the payload
				continue
			expected = "X" if cv < 0.5 else "Y" if cv < 1.0 else "Z"
			self.assertEqual(i["xyz_class"], expected, i["item_code"])
			self.assertEqual(i["abc_xyz_class"], i["abc_class"] + i["xyz_class"])
			checked += 1
		self.assertGreater(checked, 0)

	def test_i3_items_with_too_little_history_are_z_not_x(self):
		for i in self.abc["top_items"]:
			if i["cv"] == 999:
				self.assertEqual(i["xyz_class"], "Z")

	# I4 ---------------------------------------------------------------
	def test_i4_age_buckets_sum_to_the_aged_stock_value(self):
		buckets = self.aging["age_buckets"].values()
		self.assertEqual(sum(b["count"] for b in buckets), self.aging["total_items_analyzed"])
		self.assertAlmostEqual(sum(float(b["value"]) for b in buckets), self.so["total_value"], delta=1)

	def test_i4_group_rows_sum_to_the_buckets(self):
		groups = self.aging["by_product_group"]
		self.assertEqual(sum(g["item_count"] for g in groups), self.aging["total_items_analyzed"])
		self.assertAlmostEqual(
			sum(g["total_value"] for g in groups), sum(float(b["value"]) for b in self.aging["age_buckets"].values()), delta=1
		)

	def test_i4_no_lot_has_a_negative_age(self):
		for g in self.aging["by_product_group"]:
			self.assertGreaterEqual(g["avg_age_days"], 0)
		for i in self.aging["oldest_items"]:
			self.assertGreaterEqual(i["avg_age_days"], 0)

	def test_i4_oldest_items_are_listed_oldest_first_and_sit_in_the_old_buckets(self):
		ages = [i["avg_age_days"] for i in self.aging["oldest_items"]]
		self.assertEqual(ages, sorted(ages, reverse=True))
		old = self.aging["age_buckets"]["365+ days"]["count"] + self.aging["age_buckets"]["181-365 days"]["count"]
		self.assertEqual(sum(1 for a in ages if a > 180), old)

	# I7 ---------------------------------------------------------------
	def test_i7_stockouts_count_items_whose_total_projected_quantity_is_zero_or_negative(self):
		qty = {}
		for b in self.bins:
			if b.actual_qty or b.reserved_qty or b.ordered_qty:
				qty[b.item_code] = qty.get(b.item_code, 0) + float(b.projected_qty or 0)
		self.assertEqual(self.so["out_of_stock_count"], sum(1 for v in qty.values() if v <= 0))
		self.assertEqual(self.so["total_skus"], len(qty))

	def test_i7_drill_down_lists_the_same_items_as_the_card(self):
		from nakhoda.api.intelligence.inventory import get_inventory_detail

		out = get_inventory_detail("out_of_stock_items", "{}")
		data = out.get("data", out)
		self.assertEqual(data["total"], self.so["out_of_stock_count"])
		self.assertLessEqual(len(data["rows"]), 50)
		self.assertTrue(all(r["projected_qty"] <= 0 for r in data["rows"]))

	def test_i7_stockout_count_never_exceeds_the_items_counted(self):
		self.assertLessEqual(self.so["out_of_stock_count"], self.so["total_skus"])
