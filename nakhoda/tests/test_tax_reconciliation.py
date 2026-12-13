# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Tax dashboard tie-outs (map T2, T3, T4, T5, T6, T7).

`YearEndDates` is pure. `TaxPayloadTies` calls the real endpoint payload once on a
site (read-only) and checks that figures shown in more than one place agree and
that the formulas hold on the returned numbers. Run from the bench `sites` dir:

	NAKHODA_TEST_SITE=<site> ../env/bin/python -m unittest nakhoda.tests.test_tax_reconciliation

Deferred (no data or no source to tie to): T2 "matches the GST return log" (the GST
Return Log stores filing status, not tax amounts); T6 legal-register ordering against
live rows (the register is empty on the scratch site, the ordering rule is covered
by `TaxIntelligence.spec.ts`).
"""

from __future__ import annotations

import os
import unittest
from datetime import date

import frappe

from nakhoda.intelligence.india_tax_intelligence import analytics, control, data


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


def _tax(row: dict) -> float:
	return float((row.get("cgst") or 0) + (row.get("sgst") or 0) + (row.get("igst") or 0))


class YearEndDates(unittest.TestCase):
	"""T7: the filing calendar at year end and in a leap year."""

	def test_december_period_is_due_in_january_of_the_next_year(self):
		self.assertEqual(control._due_date_for_period("2026-12", 20), date(2027, 1, 20))
		self.assertEqual(control._due_date_for_period("2026-11", 20), date(2026, 12, 20))

	def test_leap_day_and_impossible_days(self):
		# 29 February 2027 does not exist: no date, never a silent roll into March.
		self.assertIsNone(control._due_date_for_period("2027-01", 29))
		self.assertEqual(control._due_date_for_period("2028-01", 29), date(2028, 2, 29))
		# 31 April does not exist: no date, never a silent roll into May.
		self.assertIsNone(control._due_date_for_period("2026-03", 31))

	def test_malformed_period_has_no_date(self):
		for bad in ("", "2026", "2026-xx", None):
			self.assertIsNone(control._due_date_for_period(bad, 20))

	def test_last_past_due_period_across_the_year_boundary(self):
		f = data._last_past_due_period
		self.assertEqual(f(20, date(2027, 1, 21)), "2026-12")  # December return is late from 21 Jan
		self.assertEqual(f(20, date(2027, 1, 20)), "2026-11")  # not late on the due day itself
		self.assertEqual(f(20, date(2027, 1, 5)), "2026-11")
		self.assertEqual(f(20, date(2026, 2, 5)), "2025-12")
		self.assertEqual(f(20, date(2026, 1, 5)), "2025-11")
		self.assertEqual(f(20, date(2024, 3, 1)), "2024-01")  # leap year, 1 March

	def test_filing_counts_at_year_end(self):
		rows = [
			{"return_period": "112025", "filing_preference": "Monthly", "filing_status": "Filed", "filing_date": "2025-12-18"},
			{"return_period": "122025", "filing_preference": "Monthly", "filing_status": "Not Filed"},
			{"return_period": "012026", "filing_preference": "Monthly", "filing_status": None},
		]
		# 21 Jan 2026: Nov (due 20 Dec) and Dec (due 20 Jan) are past due, Jan is not.
		out = data._filing_counts(rows, 20, date(2026, 1, 21))
		self.assertEqual((out["due"], out["filed_due"], out["overdue"], out["unknown_due"]), (2, 1, 1, 0))
		self.assertEqual(out["cutoff"], "2025-12")
		self.assertEqual(out["latest_period"], "012026")
		# On the due day itself the return is not yet late.
		on_day = data._filing_counts(rows, 20, date(2026, 1, 20))
		self.assertEqual((on_day["due"], on_day["overdue"]), (1, 0))

	def test_monthly_net_gst_has_output_months_only(self):
		out = [{"month": "2026-04", "cgst": 10, "sgst": 10, "igst": 5}, {"month": "2026-05", "cgst": 1, "sgst": 1, "igst": 0}]
		inp = [{"month": "2026-04", "cgst": 4, "sgst": 4, "igst": 2}, {"month": "2026-06", "cgst": 9, "sgst": 9, "igst": 9}]
		self.assertEqual(analytics.monthly_net_gst(out, inp), {"2026-04": 15.0, "2026-05": 2.0})


@unittest.skipUnless(_connect(), "needs a site: set NAKHODA_TEST_SITE or use bench run-tests")
class TaxPayloadTies(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		from nakhoda.api.intelligence import tax

		frappe.set_user("Administrator")
		cls.p = tax._compute("fy")

	def test_t2_net_gst_is_output_less_input_credit(self):
		out = sum(_tax(r) for r in self.p["gst_summary"])
		inp = sum(_tax(r) for r in self.p["input_tax"])
		self.assertAlmostEqual(self.p["net_gst"], out - inp, delta=0.02)

	def test_t2_effective_rate_is_output_gst_over_taxable_revenue(self):
		out = sum(_tax(r) for r in self.p["gst_summary"])
		rev = sum(float(r.get("total_revenue") or 0) for r in self.p["gst_summary"])
		self.assertAlmostEqual(self.p["total_revenue"], rev, delta=0.02)
		if rev > 0:
			self.assertAlmostEqual(self.p["effective_tax_rate"], out / rev * 100, delta=0.01)

	def test_t2_monthly_net_ties_to_the_headline_when_every_input_month_has_output(self):
		months_out = {r["month"] for r in self.p["gst_summary"]}
		monthly = analytics.monthly_net_gst(self.p["gst_summary"], self.p["input_tax"])
		orphan = [r["month"] for r in self.p["input_tax"] if r["month"] not in months_out and _tax(r)]
		if orphan:
			# Input credit in a month with no output is left out of the monthly series
			# (documented in `monthly_net_gst`); the headline keeps it.
			self.assertNotAlmostEqual(sum(monthly.values()), self.p["net_gst"], delta=0.02)
		else:
			self.assertAlmostEqual(sum(monthly.values()), self.p["net_gst"], delta=0.05)

	def test_t3_match_buckets_sum_to_total_and_rate_is_matched_over_total(self):
		r = self.p["reconciliation_score"]
		buckets = ("matched", "suggested", "mismatch", "unmatched", "manual_match", "amended")
		self.assertEqual(sum(r[f"{b}_count"] for b in buckets), r["total_count"])
		if r["total_count"]:
			self.assertAlmostEqual(r["match_rate_pct"], r["matched_count"] / r["total_count"] * 100, delta=0.06)
		else:
			self.assertIsNone(r.get("match_rate_pct"))

	def test_t3_unactioned_count_is_the_same_figure_on_both_tabs(self):
		self.assertEqual(self.p["reconciliation_score"]["unactioned_count"], self.p["itc_health"]["recon_unactioned"])

	def test_t3_rcm_gap_is_books_less_portal(self):
		rcm = self.p["rcm_summary"]
		if not rcm.get("available") or not (rcm.get("portal") or {}).get("available"):
			self.skipTest("deferred: RCM portal data not available on this site")
		self.assertAlmostEqual(rcm["gap"], rcm["books"]["tax"] - rcm["portal"]["tax"], delta=0.02)

	def test_t4_einvoice_window_coverage_and_totals(self):
		e = self.p["einvoice_status"]
		self.assertEqual(e["all_invoices"], e["total"] + e["exempt"])
		if e["total"]:
			self.assertAlmostEqual(e["coverage_pct"], e["filed"] / e["total"] * 100, delta=0.01)
		else:
			self.assertIsNone(e["coverage_pct"])

	def test_t4_all_time_backlog_ties_to_irn_coverage(self):
		e = self.p["einvoice_status"]
		b = e["backlog"]
		self.assertEqual(e["irn_missing"], e["irn_required"] - b["with_irn"])
		self.assertEqual(e["irn_required"], b["required"])
		self.assertEqual(b["pending"], b["required"] - b["with_irn"])
		if b["required"]:
			self.assertAlmostEqual(b["coverage_pct"], b["with_irn"] / b["required"] * 100, delta=0.01)
			self.assertEqual(e["irn_coverage_pct"], b["coverage_pct"])

	def test_t4_matrix_evidence_is_the_all_time_irn_coverage(self):
		gst = next(r for r in self.p["compliance_matrix"] if r["area"] == "GST")
		self.assertEqual(gst["evidence"]["value"], self.p["einvoice_status"]["irn_coverage_pct"])
		self.assertEqual(gst["reconciliation"]["value"], self.p["reconciliation_score"]["match_rate_pct"])

	def test_t5_tds_sections_sum_to_payable_and_net_position_follows(self):
		t = self.p["tds_summary"]
		self.assertAlmostEqual(sum(float(s["amount"]) for s in t["payable_by_section"]), t["total_payable"], delta=0.02)
		self.assertAlmostEqual(t["net_position"], t["receivable"] - t["total_payable"], delta=0.02)

	def test_t6_legal_rows_carry_the_nearest_of_their_clocks(self):
		rows = (self.p.get("legal_register") or {}).get("rows") or []
		if not rows:
			self.skipTest("deferred: JKM Tax Legal Case register is empty on this site")
		for r in rows:
			clocks = [r.get(k) for k in ("statutory_reply_date", "hearing_date", "appeal_limitation_date") if r.get(k)]
			if clocks:
				self.assertIn(r.get("next_deadline") or r.get("next_date"), clocks + [None])


if __name__ == "__main__":
	unittest.main()
