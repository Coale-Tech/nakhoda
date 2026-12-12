# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Pure-logic checks for the Tax prior-year, forecast interval and grouped matrix additions."""

from __future__ import annotations

import unittest
from datetime import date


class TaxAdditions(unittest.TestCase):
	def setUp(self):
		try:
			from nakhoda.intelligence.india_tax_intelligence import analytics, control, model
		except ImportError as e:  # frappe / ibis absent on a bare interpreter
			self.skipTest(f"india_tax_intelligence needs frappe and ibis: {e}")
		self.analytics, self.control, self.model = analytics, control, model

	def test_t95_uses_table_then_normal(self):
		self.assertAlmostEqual(self.analytics._t95(1), 12.706, places=3)
		self.assertAlmostEqual(self.analytics._t95(500), 1.96)

	def test_monthly_net_gst_is_output_less_input(self):
		out = [{"month": "2026-01", "cgst": 100, "sgst": 100, "igst": 0}]
		inp = [{"month": "2026-01", "cgst": 30, "sgst": 30, "igst": 0}]
		self.assertEqual(self.analytics.monthly_net_gst(out, inp), {"2026-01": 140.0})

	def test_fit_residual_se(self):
		fit = self.analytics._closed_form_linear_fit
		self.assertAlmostEqual(fit([1.0, 2.0, 3.0, 4.0])["residual_se"], 0.0)
		self.assertGreater(fit([1.0, 5.0, 2.0, 6.0])["residual_se"], 0.0)
		self.assertIsNone(fit([1.0, 2.0])["residual_se"])

	def test_shift_year_handles_leap_day(self):
		self.assertEqual(self.model._shift_year(date(2024, 2, 29)), date(2023, 2, 28))
		self.assertEqual(self.model._shift_year(date(2026, 3, 1)), date(2025, 3, 1))

	def test_prior_year_is_none_without_rows(self):
		self.assertEqual(self.model._prior_year("2026-05", {}, {}), {"py_net_gst": None, "py_revenue": None})
		got = self.model._prior_year(
			"2026-05",
			{"2025-05": {"cgst": 50, "sgst": 50, "igst": 0, "total_revenue": 1000}},
			{"2025-05": {"cgst": 10, "sgst": 10, "igst": 0}},
		)
		self.assertEqual(got, {"py_net_gst": 80.0, "py_revenue": 1000.0})

	def test_group_matrix_keeps_one_unit_per_group_and_null_cells(self):
		rows = [
			{
				"area": "GST",
				"reconciliation": {"value": 49.0, "note": "n", "unit": "percent"},
				"filing": {"value": None, "note": "", "unit": "percent"},
				"evidence": {"value": "3/12", "note": "", "unit": "text"},
				"escalation": {"value": 7, "note": "", "unit": "count"},
			}
		]
		groups = self.control.group_compliance_matrix(rows)
		units = [g["unit"] for g in groups]
		self.assertEqual(len(units), len(set(units)))
		percent = next(g for g in groups if g["unit"] == "percent")
		self.assertEqual({r["measure"]: r["value"] for r in percent["rows"]}, {"reconciliation": 49.0, "filing": None})

	def test_matrix_counts_supplier_credit_once_and_says_when_no_owner_exists(self):
		itc = {"at_risk_supplier_unfiled": 2400.0, "recon_unactioned": 3, "utilization_pct": 50, "utilised": 10}
		queue = {"rows": [{"area": "tax.missing_irn", "owner_role": "Tax Accountant"}]}
		rows = self.control.get_compliance_matrix(
			None, filing={}, recon={"match_rate_pct": 49}, einvoice={}, ewaybill={"pending": 1},
			itc=itc, tds={}, pan={}, customs={}, legal={}, queue=queue,
		)
		by_area = {r["area"]: r for r in rows}
		self.assertEqual([r["exposure"] for r in rows if r["area"] in ("GST", "ITC")], [None, 2400.0])
		self.assertEqual(by_area["GST"]["escalation"]["value"], "Tax Accountant")
		self.assertEqual(by_area["e-Waybill"]["escalation"]["value"], "No open actions")
		self.assertIsNone(by_area["Customs / Import"]["escalation"]["value"])
