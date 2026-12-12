"""The pure helpers behind the one-definition figures: counts, item labels, revenue growth, board text."""

from __future__ import annotations

import unittest

from nakhoda.intelligence.india_tax_intelligence.control import _plain_board_text
from nakhoda.intelligence.shared_metrics import fmt_count, label_items, revenue_growth


class TestSharedMetricsLabels(unittest.TestCase):
    def test_counts_carry_thousands_separators(self):
        self.assertEqual(fmt_count(3763), "3,763")
        self.assertEqual(fmt_count(None), "0")

    def test_same_name_items_get_their_code_and_unique_names_stay_plain(self):
        rows = label_items([
            {"item_code": "A", "item_name": "Glycerine"},
            {"item_code": "B", "item_name": "Glycerine"},
            {"item_code": "C", "item_name": "Maize"},
        ])
        self.assertEqual([r["item_label"] for r in rows], ["Glycerine (A)", "Glycerine (B)", "Maize"])

    def test_revenue_growth_reads_the_sales_payload_unchanged(self):
        sales = {"summary": {"trailing_12m": {"growth_pct": -11.7, "basis": "b"}}}
        self.assertEqual(revenue_growth(sales), {"value": -11.7, "basis": "b"})

    def test_board_text_drops_agent_boilerplate_and_regroups_lakh_amounts(self):
        raw = "12 record(s), ₹ 2,81,38,168.84 open. Sourced from the tax_compliance intelligence agent. Unchanged."
        self.assertEqual(_plain_board_text(raw), "12 records, ₹ 28,138,169 open. Unchanged.")
