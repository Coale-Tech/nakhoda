# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""I9: the inventory tab brief rule table. Pure functions over fake payloads.

Normal, empty, unknown and boundary inputs for every tab: severity and the figures
quoted in the sentence. Missing data is never read as zero or as "low".
"""

import unittest

from nakhoda.intelligence.tab_briefs import inventory as inv

CUR = "USD"


def _turnover(groups, overall=6.0, dsi=60):
	return {
		"base_currency": CUR,
		"turnover_analysis": {
			"overall_turnover_ratio": overall,
			"days_sales_inventory": dsi,
			"by_product_group": groups,
		},
	}


def _group(name="Tools", sales=1000, ratio=2.0, value=500, dsi=180):
	return {"item_group": name, "sales_12m": sales, "turnover_ratio": ratio, "current_stock_value": value, "dsi": dsi}


class Format(unittest.TestCase):
	def test_large_quantities_are_not_printed_in_scientific_notation(self):
		self.assertEqual(inv._num(1234567), "1,234,567")
		self.assertEqual(inv._num(62795), "62,795")

	def test_one_decimal_is_kept_only_when_present(self):
		self.assertEqual(inv._num(2.0), "2")
		self.assertEqual(inv._num(2.46), "2.5")
		self.assertEqual(inv._num(0), "0")
		self.assertEqual(inv._num(100), "100")


class Turnover(unittest.TestCase):
	def test_slowest_group_below_overall_is_medium_and_names_the_group(self):
		b = inv._turnover(_turnover([_group("Tools", ratio=2.0), _group("Paint", ratio=9.0)]))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("Tools turns at 2× against 6× overall", b["headline"])
		self.assertEqual(b["actions"][0]["title"], "Review stock levels in Tools")

	def test_slowest_group_at_overall_is_low_with_no_action(self):
		b = inv._turnover(_turnover([_group("Tools", ratio=6.0)]))
		self.assertEqual(b["severity"], "low")
		self.assertNotIn("actions", b)

	def test_no_overall_ratio_gives_no_brief(self):
		self.assertIsNone(inv._turnover(_turnover([_group()], overall=None)))

	def test_groups_without_sales_or_ratio_are_ignored(self):
		self.assertIsNone(inv._turnover(_turnover([_group(sales=0), _group(ratio=None)])))

	def test_empty_payload_gives_no_brief(self):
		self.assertIsNone(inv._turnover({}))

	def test_missing_group_dsi_is_not_printed_as_zero_days(self):
		g = _group(dsi=None)
		b = inv._turnover(_turnover([g]))
		self.assertNotIn("0 days", b["headline"])
		self.assertNotIn("of that group's sales", b["headline"])


class AbcXyz(unittest.TestCase):
	def _p(self, a_value=80, b_value=15, c_value=5, az=None):
		return {
			"base_currency": CUR,
			"abc_xyz": {
				"total_items": 100,
				"abc_summary": [
					{"class": "A", "item_count": 10, "total_value": a_value},
					{"class": "B", "item_count": 30, "total_value": b_value},
					{"class": "C", "item_count": 60, "total_value": c_value},
				],
				"matrix": [az] if az else [],
			},
		}

	def test_share_of_a_class_is_quoted_and_is_not_a_severity(self):
		b = inv._abc_xyz(self._p())
		self.assertEqual(b["severity"], "none")
		self.assertIn("10 A-class items of 100 classified carry 80.0%", b["headline"])

	def test_az_items_are_called_out_when_present(self):
		b = inv._abc_xyz(self._p(az={"class": "AZ", "item_count": 3}))
		self.assertIn("3 AZ items combine high value with erratic demand", b["headline"])

	def test_no_a_class_or_no_value_gives_no_brief(self):
		self.assertIsNone(inv._abc_xyz({"abc_xyz": {"abc_summary": [{"class": "B", "item_count": 1, "total_value": 5}]}}))
		self.assertIsNone(inv._abc_xyz(self._p(a_value=0, b_value=0, c_value=0)))
		self.assertIsNone(inv._abc_xyz({"abc_xyz": None}))


class Aging(unittest.TestCase):
	def _p(self, mid=0, old=0, analysed=28, oldest=None):
		return {
			"base_currency": CUR,
			"aging_analysis": {
				"total_items_analyzed": analysed,
				"age_buckets": {
					"0-30 days": {"count": 1, "value": 10},
					"181-365 days": {"count": mid, "value": 100 * mid},
					"365+ days": {"count": old, "value": 50 * old},
				},
				"oldest_items": oldest or [],
			},
		}

	def test_nothing_past_180_days_is_low(self):
		b = inv._aging(self._p())
		self.assertEqual((b["severity"], b["headline"]), ("low", "No stock is older than 180 days."))

	def test_stock_in_the_181_to_365_bucket_is_medium(self):
		b = inv._aging(self._p(mid=2))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("2 items older than 180 days hold", b["headline"])

	def test_any_stock_over_365_days_is_high(self):
		self.assertEqual(inv._aging(self._p(old=1))["severity"], "high")

	def test_oldest_item_days_to_365_boundary(self):
		def when(age):
			return inv._aging(self._p(old=1, oldest=[{"item_name": "Salt", "avg_age_days": age}]))["headline"]

		self.assertIn("is 364 days old and reaches 365 days in 1 day", when(364))
		self.assertIn("is 365 days old and is past 365 days", when(365))

	def test_oldest_item_without_a_name_falls_back_to_its_code(self):
		b = inv._aging(self._p(old=1, oldest=[{"item_code": "SB1", "avg_age_days": 400}]))
		self.assertIn("SB1 is 400 days old", b["headline"])

	def test_no_buckets_gives_no_brief(self):
		self.assertIsNone(inv._aging({"aging_analysis": {"age_buckets": {}}}))
		self.assertIsNone(inv._aging({}))

	def test_no_stock_to_age_is_not_rated_low(self):
		p = self._p(analysed=0)
		for k in p["aging_analysis"]["age_buckets"].values():
			k["count"] = 0
		self.assertEqual(inv._aging(p)["severity"], "none")


class Procurement(unittest.TestCase):
	def _p(self, n, reorder, orders=None):
		return {
			"base_currency": CUR,
			"procurement_insights": {"pending_orders_count": n, "reorder_count": reorder, "pending_orders": orders or []},
		}

	def test_boundaries_are_the_overview_badge_cut_points(self):
		self.assertEqual(inv._procurement(self._p(10, 5))["severity"], "medium")
		self.assertEqual(inv._procurement(self._p(11, 0))["severity"], "high")
		self.assertEqual(inv._procurement(self._p(0, 6))["severity"], "high")

	def test_nothing_open_and_nothing_to_reorder_is_low(self):
		self.assertEqual(inv._procurement(self._p(0, 0))["severity"], "low")

	def test_open_orders_alone_are_medium(self):
		self.assertEqual(inv._procurement(self._p(3, 0))["severity"], "medium")

	def test_unknown_reorder_count_is_not_low(self):
		b = inv._procurement(self._p(0, None))
		self.assertEqual(b["severity"], "none")
		self.assertNotIn("below reorder level", b["headline"])

	def test_unknown_order_count_gives_no_brief(self):
		self.assertIsNone(inv._procurement({"procurement_insights": {}}))

	def test_orders_over_90_days_are_summed_and_the_oldest_named(self):
		orders = [
			{"days_pending": 120, "grand_total": 500},
			{"days_pending": 91, "grand_total": 250},
			{"days_pending": 90, "grand_total": 999},
		]
		b = inv._procurement(self._p(3, 0, orders))
		self.assertIn("2 of the 3 oldest are over 90 days, worth $750, the oldest 120 days", b["headline"])
		self.assertTrue(any("Chase purchase orders" in a["title"] for a in b["actions"]))


class Warehouses(unittest.TestCase):
	def _p(self, reserved=0.0, ordered=0.0, qty=100.0, recs=None):
		return {
			"base_currency": CUR,
			"transfer_recommendations": recs or [],
			"warehouse_analysis": {
				"total_stock_value": 1000,
				"by_warehouse": [
					{"warehouse": "Main", "item_count": 3, "total_qty": qty, "stock_value": 1000, "reserved_qty": reserved, "ordered_qty": ordered, "pct_of_total": 100},
				],
				"multi_warehouse_items": [],
			},
		}

	def test_balanced_stock_is_low(self):
		self.assertEqual(inv._warehouses(self._p(reserved=10))["severity"], "low")

	def test_reserved_beyond_on_hand_and_on_order_is_medium_with_the_gap(self):
		b = inv._warehouses(self._p(reserved=150, ordered=20))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("leaving 30 uncovered", b["actions"][0]["text"])

	def test_reserved_exactly_covered_by_stock_and_orders_is_low(self):
		self.assertEqual(inv._warehouses(self._p(reserved=120, ordered=20))["severity"], "low")

	def test_transfer_recommendations_make_it_medium(self):
		self.assertEqual(inv._warehouses(self._p(recs=[{}]))["severity"], "medium")

	def test_no_warehouses_gives_no_brief(self):
		self.assertIsNone(inv._warehouses({"warehouse_analysis": {"by_warehouse": []}}))
		self.assertIsNone(inv._warehouses({}))


class ItemwiseBreakeven(unittest.TestCase):
	def _r(self, items, fixed=1000):
		return {"items": items, "period": "Q1", "date_range": {"start": "2026-01-01", "end": "2026-03-31"}, "total_fixed_costs": fixed}

	def test_item_below_break_even_is_high(self):
		b = inv.lazy_itemwise_be(self._r([{"coverage": 0.9}, {"coverage": 2.0}]))
		self.assertEqual(b["severity"], "high")
		self.assertIn("1 sell below their break-even quantity", b["headline"])

	def test_coverage_of_exactly_one_is_not_below(self):
		self.assertEqual(inv.lazy_itemwise_be(self._r([{"coverage": 1.0}]))["severity"], "low")

	def test_unmeasured_coverage_is_not_counted_below(self):
		self.assertEqual(inv.lazy_itemwise_be(self._r([{"coverage": None}]))["severity"], "low")

	def test_no_fixed_costs_cannot_be_rated(self):
		b = inv.lazy_itemwise_be(self._r([{"coverage": 0.5}], fixed=0))
		self.assertEqual(b["severity"], "none")
		self.assertIn("Nakhoda Intelligence Settings", b["headline"])

	def test_zero_items_and_unknown_payload(self):
		self.assertEqual(inv.lazy_itemwise_be(self._r([]))["severity"], "none")
		self.assertIsNone(inv.lazy_itemwise_be({}))


class Registry(unittest.TestCase):
	def test_empty_payload_returns_no_briefs_and_never_raises(self):
		self.assertEqual(inv.briefs({}), {})

	def test_tab_ids_match_the_page(self):
		p = {}
		p.update(_turnover([_group()]))
		self.assertEqual(set(inv.briefs(p)), {"turnover"})
