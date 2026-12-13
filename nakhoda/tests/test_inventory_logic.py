# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""I3 (ABC classes) and I6 (transfers never draw a warehouse below its own need): pure logic."""

import unittest

from nakhoda.intelligence.inventory_intelligence import abc_class, plan_transfers


def _wh(name, qty, demand):
	return {"warehouse": name, "qty": qty, "daily_demand": demand, "days_of_supply": qty / demand if demand else 9999}


class AbcClass(unittest.TestCase):
	def test_boundaries_use_the_share_held_by_items_ranked_above(self):
		self.assertEqual(abc_class(0), "A")
		self.assertEqual(abc_class(79.99), "A")
		self.assertEqual(abc_class(80), "B")
		self.assertEqual(abc_class(94.99), "B")
		self.assertEqual(abc_class(95), "C")

	def test_one_dominant_item_is_class_a(self):
		# it carries 97% by itself; judged on its own cumulative share it used to fall into C
		self.assertEqual(abc_class(0.0), "A")

	def test_classes_cover_every_item(self):
		cum, seen = 0.0, []
		for share in (50, 30, 10, 5, 3, 2):
			seen.append(abc_class(cum))
			cum += share
		self.assertEqual(seen, ["A", "A", "B", "B", "C", "C"])


class PlanTransfers(unittest.TestCase):
	def _out(self, moves):
		out = {}
		for m in moves:
			out[m["from"]["warehouse"]] = out.get(m["from"]["warehouse"], 0) + m["qty"]
		return out

	def test_a_move_covers_the_shortfall_from_the_surplus(self):
		moves = plan_transfers([_wh("Low", 5, 1), _wh("High", 500, 1)])
		self.assertEqual([(m["from"]["warehouse"], m["to"]["warehouse"], m["qty"]) for m in moves], [("High", "Low", 25)])

	def test_a_source_is_never_drawn_below_thirty_days_of_its_own_demand(self):
		# surplus is 100 - 30 * 1.5 = 55 even though three destinations want 25 each
		wh = [_wh("A", 5, 1), _wh("B", 5, 1), _wh("C", 5, 1), _wh("Src", 100, 1.5)]
		out = self._out(plan_transfers(wh))
		self.assertLessEqual(out["Src"], 100 - 30 * 1.5 + 1e-9)
		self.assertGreaterEqual(100 - out["Src"], 30 * 1.5 - 1e-9)

	def test_a_destination_is_not_filled_beyond_its_need(self):
		wh = [_wh("Low", 5, 1), _wh("S1", 500, 1), _wh("S2", 500, 1)]
		self.assertAlmostEqual(sum(m["qty"] for m in plan_transfers(wh)), 25)

	def test_no_warehouse_goes_below_zero(self):
		wh = [_wh("L1", 0, 2), _wh("L2", 1, 2), _wh("S1", 130, 1), _wh("S2", 200, 2)]
		out = self._out(plan_transfers(wh))
		for w in wh:
			self.assertGreaterEqual(w["qty"] - out.get(w["warehouse"], 0), 0)

	def test_no_demand_means_no_move(self):
		self.assertEqual(plan_transfers([_wh("Low", 0, 0), _wh("High", 500, 0)]), [])

	def test_single_warehouse_or_balanced_stock_moves_nothing(self):
		self.assertEqual(plan_transfers([_wh("Only", 5, 1)]), [])
		self.assertEqual(plan_transfers([_wh("A", 30, 1), _wh("B", 40, 1)]), [])

	def test_a_warehouse_is_never_source_and_destination(self):
		moves = plan_transfers([_wh("L1", 2, 1), _wh("S1", 300, 1), _wh("S2", 200, 1)])
		self.assertFalse({m["from"]["warehouse"] for m in moves} & {m["to"]["warehouse"] for m in moves})
