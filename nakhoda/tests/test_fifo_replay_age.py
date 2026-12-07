# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""`_fifo_replay_age`: qty-weighted age of stock still on hand, replayed FIFO (pure function)."""

from __future__ import annotations

import unittest
from datetime import date


class FifoReplayAge(unittest.TestCase):
	def setUp(self):
		try:
			from nakhoda.intelligence.inventory_intelligence import _fifo_replay_age
		except ImportError as e:  # frappe / ibis absent on a bare interpreter
			self.skipTest(f"inventory_intelligence needs frappe and ibis: {e}")
		self.age = _fifo_replay_age
		self.today = date(2026, 1, 1)

	def test_single_receipt_never_consumed(self):
		# age = days since that receipt
		self.assertEqual(self.age([(10, date(2025, 12, 1))], self.today), 31)

	def test_partial_consume_eats_oldest_layer_first(self):
		# Only the newer layer remains on hand, so the age is its age, not a blend.
		ledger = [
			(10, date(2025, 1, 1)),  # oldest layer, fully consumed below
			(10, date(2025, 12, 1)),  # newer layer, untouched
			(-10, date(2025, 12, 15)),  # consumes exactly the old layer
		]
		self.assertEqual(self.age(ledger, self.today), 31)

	def test_fully_consumed_item_is_excluded(self):
		ledger = [(5, date(2025, 1, 1)), (-5, date(2025, 6, 1))]
		self.assertIsNone(self.age(ledger, self.today))

	def test_qty_weighted_average_across_layers(self):
		ledger = [
			(10, date(2025, 11, 1)),  # 61 days old
			(10, date(2025, 12, 1)),  # 31 days old
		]
		self.assertEqual(self.age(ledger, self.today), 46.0)  # (10*61 + 10*31) / 20


if __name__ == "__main__":
	unittest.main()
