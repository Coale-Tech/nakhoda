# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Procurement dashboard tie-outs (map P1, P2, P3, P4, P5, P6) against a real site.

Read-only: every figure in the payload is recomputed from the documents with
`frappe.qb` and compared. Run from the bench `sites` directory:

	NAKHODA_TEST_SITE=<site> ../env/bin/python -m unittest nakhoda.tests.test_procurement_reconciliation

Without a site (no bound `frappe.db`, no NAKHODA_TEST_SITE) the whole module skips.
"""

from __future__ import annotations

import os
import unittest
from collections import defaultdict
from datetime import date

import frappe
from frappe.query_builder.functions import Coalesce, Count, Sum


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


@unittest.skipUnless(_connect(), "needs a site: set NAKHODA_TEST_SITE or use bench run-tests")
class ProcurementReconciliation(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		frappe.set_user("Administrator")
		from nakhoda.intelligence.procurement_intelligence import ProcurementIntelligence

		cls.data = ProcurementIntelligence("12m").train()
		cls.start = cls.data["period"]["start"]
		cls.end = cls.data["period"]["end"]

	# -- P1: spend and its splits -----------------------------------------

	def test_p1_total_spend_is_submitted_invoice_grand_total_in_window(self):
		pi = frappe.qb.DocType("Purchase Invoice")
		row = (
			frappe.qb.from_(pi)
			.select(Sum(pi.base_grand_total))
			.where((pi.docstatus == 1) & (pi.posting_date >= self.start) & (pi.posting_date <= self.end))
		).run()
		self.assertAlmostEqual(self.data["spend_overview"]["total_spend"], float(row[0][0]), delta=1.0)

	def test_p1_categories_sum_to_their_own_total_and_shares_to_100(self):
		so = self.data["spend_overview"]
		self.assertAlmostEqual(sum(c["spend"] for c in so["by_category"]), so["category_total"], delta=1.0)
		self.assertAlmostEqual(sum(c["pct_of_total"] for c in so["by_category"]), 100.0, delta=0.5)

	def test_p1_category_total_is_item_net_amount_and_the_basis_is_declared(self):
		# Categories use line net amounts, the headline uses invoice gross totals, so
		# the two differ by tax and charges. The payload must say which basis is which.
		so = self.data["spend_overview"]
		self.assertEqual(so["category_spend_basis"], "base_amount")
		self.assertLessEqual(so["category_total"], so["total_spend"] * 1.0001)
		pi, pii = frappe.qb.DocType("Purchase Invoice"), frappe.qb.DocType("Purchase Invoice Item")
		row = (
			frappe.qb.from_(pii)
			.inner_join(pi)
			.on(pii.parent == pi.name)
			.select(Sum(pii.base_amount))
			.where((pi.docstatus == 1) & (pi.posting_date >= self.start) & (pi.posting_date <= self.end))
		).run()
		self.assertAlmostEqual(so["category_total"], float(row[0][0]), delta=1.0)

	def test_p1_top_suppliers_share_is_spend_over_total_and_within_total(self):
		so = self.data["spend_overview"]
		for s in so["top_suppliers"]:
			self.assertAlmostEqual(s["pct_of_total"], s["spend"] / so["total_spend"] * 100, delta=0.06)
		self.assertLessEqual(sum(s["spend"] for s in so["top_suppliers"]), so["total_spend"])
		spends = [s["spend"] for s in so["top_suppliers"]]
		self.assertEqual(spends, sorted(spends, reverse=True))

	# -- P2: delivery and lead time ---------------------------------------

	def test_p2_on_time_rate_recomputed_from_orders_and_receipts(self):
		po, pri, pr = (frappe.qb.DocType(d) for d in ("Purchase Order", "Purchase Receipt Item", "Purchase Receipt"))
		orders = (
			frappe.qb.from_(po)
			.select(po.name, po.supplier, po.schedule_date)
			.where(
				(po.docstatus == 1)
				& (po.transaction_date >= self.start)
				& (po.transaction_date <= self.end)
				& po.schedule_date.isnotnull()
			)
		).run()
		receipts = (
			frappe.qb.from_(po)
			.inner_join(pri)
			.on(pri.purchase_order == po.name)
			.inner_join(pr)
			.on((pri.parent == pr.name) & (pr.docstatus == 1))
			.select(po.name, pr.posting_date)
			.where(
				(po.docstatus == 1)
				& (po.transaction_date >= self.start)
				& (po.transaction_date <= self.end)
				& po.schedule_date.isnotnull()
			)
			.distinct()
		).run()
		received, on_time = set(), set()
		schedule = {name: sched for name, _s, sched in orders}
		for name, posted in receipts:
			received.add(name)
			if posted <= schedule[name]:
				on_time.add(name)
		today = date.today()
		counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
		for name, supplier, sched in orders:
			if name in received or sched < today:
				counts[supplier][0] += 1
				counts[supplier][1] += name in on_time
		checked = 0
		for s in self.data["supplier_performance"]["all_suppliers"]:
			total, ok = counts.get(s["supplier"], [0, 0])
			if total == 0:
				self.assertIsNone(s["on_time_rate"], s["supplier"])
				continue
			self.assertAlmostEqual(s["on_time_rate"], ok / total * 100, delta=0.1, msg=s["supplier"])
			checked += 1
		self.assertGreater(checked, 0)

	def test_p2_average_on_time_rate_is_mean_of_supplier_rates_and_in_range(self):
		sp = self.data["supplier_performance"]
		rates = [s["on_time_rate"] for s in sp["all_suppliers"] if s["on_time_rate"] is not None]
		for r in rates:
			self.assertTrue(0 <= r <= 100)
		self.assertAlmostEqual(sp["avg_on_time_rate"], sum(rates) / len(rates), delta=0.1)

	def test_p2_lead_times_are_never_negative(self):
		sp = self.data["supplier_performance"]
		for s in sp["all_suppliers"]:
			if s["avg_lead_time"] is not None:
				self.assertGreaterEqual(s["avg_lead_time"], 0)
		for v in (sp["avg_lead_time"], self.data["purchase_analytics"]["avg_po_to_grn_days"]):
			if v is not None:
				self.assertGreaterEqual(v, 0)

	# -- P3: scores ----------------------------------------------------------

	def test_p3_scores_are_0_to_100_and_only_suppliers_with_two_orders_are_scored(self):
		sp = self.data["supplier_performance"]
		for s in sp["all_suppliers"]:
			self.assertTrue(0 <= s["overall_score"] <= 100, s["supplier"])
			self.assertGreaterEqual(s["po_count"], 2, s["supplier"])
		self.assertAlmostEqual(sp["avg_score"], sum(s["overall_score"] for s in sp["all_suppliers"]) / len(sp["all_suppliers"]), delta=0.1)

	def test_p3_excluded_and_eligible_counts_match_orders_per_supplier(self):
		po = frappe.qb.DocType("Purchase Order")
		per_supplier = (
			frappe.qb.from_(po)
			.select(po.supplier, Count(po.name))
			.where((po.docstatus == 1) & (po.transaction_date >= self.start) & (po.transaction_date <= self.end))
			.groupby(po.supplier)
		).run()
		sp = self.data["supplier_performance"]
		self.assertEqual(sp["excluded_suppliers"], sum(1 for _s, n in per_supplier if n < 2))
		self.assertEqual(sp["eligible_suppliers"], sum(1 for _s, n in per_supplier if n >= 2))
		self.assertEqual(sp["total_suppliers"], min(50, sp["eligible_suppliers"]))

	# -- P4: price change -----------------------------------------------------

	def test_p4_last_and_previous_rate_are_the_two_latest_purchases_per_stock_uom(self):
		pi, pii = frappe.qb.DocType("Purchase Invoice"), frappe.qb.DocType("Purchase Invoice Item")
		items = [r for r in self.data["price_intelligence"]["price_variance_items"] if r["previous_rate"] is not None][:5]
		self.assertTrue(items)
		for r in items:
			lines = (
				frappe.qb.from_(pii)
				.inner_join(pi)
				.on(pii.parent == pi.name)
				.select(pi.name, pii.base_rate, pii.conversion_factor)
				.where(
					(pii.item_code == r["item_code"])
					& (pi.docstatus == 1)
					& (pi.is_return == 0)
					& (pi.posting_date >= self.start)
					& (pi.posting_date <= self.end)
				)
				.orderby(pi.posting_date, order=frappe.qb.desc)
				.orderby(pi.name, order=frappe.qb.desc)
				.orderby(pii.idx, order=frappe.qb.desc)
			).run()
			unit = lambda base, cf: float(base) / (float(cf) if cf and cf > 0 else 1)  # noqa: E731
			last_name, last_rate = lines[0][0], unit(lines[0][1], lines[0][2])
			prev = next(l for l in lines if l[0] != last_name)
			self.assertAlmostEqual(r["last_rate"], last_rate, places=4, msg=r["item_code"])
			self.assertAlmostEqual(r["previous_rate"], unit(prev[1], prev[2]), places=4, msg=r["item_code"])
			self.assertAlmostEqual(
				r["change_vs_previous_pct"], (r["last_rate"] - r["previous_rate"]) / r["previous_rate"] * 100, delta=0.06
			)

	def test_p4_last_vs_average_formula_and_missing_previous_is_null_not_zero(self):
		for r in self.data["price_intelligence"]["price_variance_items"]:
			self.assertAlmostEqual(r["price_variance_pct"], (r["last_rate"] - r["avg_rate"]) / r["avg_rate"] * 100, delta=0.06)
			if r["previous_rate"] is None:
				self.assertIsNone(r["change_vs_previous_pct"])

	# -- P5: concentration ----------------------------------------------------

	def test_p5_concentration_matches_spend_overview(self):
		top = self.data["spend_overview"]["top_suppliers"][0]
		conc = self.data["risk_analysis"]["supplier_concentration"][0]
		self.assertEqual(conc["supplier"], top["supplier"])
		self.assertEqual(conc["concentration_pct"], top["pct_of_total"])

	def test_p5_top_supplier_share_agrees_with_the_risk_dashboard(self):
		from nakhoda.intelligence.risk_intelligence import _top_supplier_share

		top = self.data["spend_overview"]["top_suppliers"][0]["pct_of_total"]
		self.assertAlmostEqual(top, _top_supplier_share(), delta=0.1)

	# -- P6: open commitments -----------------------------------------------

	def test_p6_pending_is_submitted_not_closed_and_not_fully_received(self):
		po = frappe.qb.DocType("Purchase Order")
		where = (
			(po.docstatus == 1)
			& po.status.notin(["Completed", "Closed", "Cancelled"])
			& (Coalesce(po.per_received, 0) < 100)
		)
		count, value = frappe.qb.from_(po).select(Count(po.name), Sum(po.base_grand_total)).where(where).run()[0]
		pa = self.data["purchase_analytics"]
		self.assertEqual(pa["pending_count"], int(count))
		self.assertAlmostEqual(pa["pending_value"], float(value or 0), delta=1.0)

	def test_p6_no_fully_received_order_is_listed_as_pending(self):
		po = frappe.qb.DocType("Purchase Order")
		listed = [p["name"] for p in self.data["purchase_analytics"]["pending_pos"]]
		self.assertTrue(listed)
		rows = frappe.qb.from_(po).select(po.name, po.per_received, po.docstatus).where(po.name.isin(listed)).run()
		for name, per_received, docstatus in rows:
			self.assertEqual(docstatus, 1, name)
			self.assertLess(per_received or 0, 100, name)
		days = [p["days_pending"] for p in self.data["purchase_analytics"]["pending_pos"]]
		self.assertEqual(days, sorted(days, reverse=True))


if __name__ == "__main__":
	unittest.main()
