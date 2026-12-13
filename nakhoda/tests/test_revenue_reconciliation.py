"""Revenue and Customer dashboards tie out on a real site (checks R1, R3, R4, R5, R6, R7, R9).

Calls the real endpoints and reads the ledger; it never writes. Needs a site with invoices:
run it from a bench `sites/` folder, `python -m unittest nakhoda.tests.test_revenue_reconciliation`.
Set NAKHODA_RECON_SITE to use a site other than nkjn.localhost.
"""

import os
import unittest

import frappe

SITE = os.environ.get("NAKHODA_RECON_SITE", "nkjn.localhost")
TOL = 0.01


def _connect() -> bool:
	if getattr(frappe.local, "db", None):
		return True
	try:
		frappe.init(site=SITE, sites_path=".")
		frappe.connect()
		frappe.set_user("Administrator")
		return True
	except Exception:
		return False


@unittest.skipUnless(_connect(), "needs a site: run from a bench sites/ folder")
class RevenueCustomerReconciliation(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		from nakhoda.api.intelligence import customer, sales
		from nakhoda.intelligence.ibis_source import default_company
		from nakhoda.intelligence.utils import parse_date_filter

		cls.company = default_company()
		cls.start, cls.end = parse_date_filter("12m")
		cls.sales = sales.sales_intelligence(date_filter="12m")["data"]
		cls.cust = customer.customer_intelligence(date_filter="12m")["data"]
		cls.mix = sales.payment_mix(date_filter="12m")["data"]
		cls.sources = sales.source_attributed_sales(date_filter="12m")["data"]
		if not cls.sales["summary"]["total_revenue"]:
			raise unittest.SkipTest("deferred: the site has no invoices in the window")

	def ledger(self, is_return: int) -> float:
		(row,) = frappe.db.sql(
			"""select coalesce(sum(base_net_total), 0) from `tabSales Invoice`
			where docstatus = 1 and is_return = %s and company = %s and posting_date between %s and %s""",
			(is_return, self.company, self.start.date(), self.end.date()),
		)
		return float(row[0])

	# R1 -----------------------------------------------------------------
	def test_r1_net_sales_is_invoiced_less_returns(self):
		net = self.sales["summary"]["total_revenue"]
		self.assertAlmostEqual(net, self.ledger(0) + self.ledger(1), delta=TOL)

	def test_r1_net_sales_equals_sum_of_monthly_trend(self):
		trend = self.sales["comparisons"]["monthly_trend"]
		self.assertAlmostEqual(sum(m["revenue"] for m in trend), self.sales["summary"]["total_revenue"], delta=TOL)

	def test_r1_every_breakdown_sums_to_net_sales(self):
		net = self.sales["summary"]["total_revenue"]
		for key in ("by_product_group", "by_customer_segment", "by_territory"):
			rows = self.sales["dimensions"][key]
			self.assertAlmostEqual(sum(r["revenue"] for r in rows), net, delta=TOL, msg=key)

	def test_r1_same_figure_agrees_across_sections(self):
		net = self.sales["summary"]["total_revenue"]
		for where, value in (
			("revenue_metrics", self.sales["revenue_metrics"]["total_revenue"]),
			("margins", self.sales["margins"]["total_revenue"]),
			("sales_reps", self.sales["sales_reps"]["total_revenue"]),
		):
			self.assertAlmostEqual(value, net, delta=TOL, msg=where)

	# R3 -----------------------------------------------------------------
	def test_r3_cash_and_credit_add_to_net_sales(self):
		mix = self.mix
		self.assertAlmostEqual(mix["cash_total"] + mix["credit_total"], self.sales["summary"]["total_revenue"], delta=TOL)
		self.assertLessEqual(mix["returns_total"], 0)

	def test_r3_shares_add_to_100(self):
		self.assertAlmostEqual(self.mix["cash_ratio"] + self.mix["credit_ratio"], 100.0, delta=0.11)
		self.assertEqual(self.mix["cash_ratio"], self.sales["summary"]["cash_ratio"])

	# R4 -----------------------------------------------------------------
	def test_r4_margin_is_profit_over_revenue(self):
		m = self.sales["margins"]
		self.assertAlmostEqual(m["overall_margin"], m["total_profit"] / m["total_revenue"] * 100, delta=0.1)
		for g in m["by_product_group"]:
			if g["revenue"]:
				self.assertAlmostEqual(g["margin_pct"], g["gross_profit"] / g["revenue"] * 100, delta=0.1, msg=g["item_group"])

	def test_r4_margin_sits_beside_revenue_and_loss_makers_are_flagged(self):
		groups = self.sales["margins"]["by_product_group"]
		self.assertTrue(all("revenue" in g and "margin_pct" in g for g in groups))
		losers = [g for g in groups if g["margin_pct"] is not None and g["margin_pct"] < 0]
		brief = self.sales["tab_briefs"].get("rev-margins")
		if losers:
			self.assertIn(brief["severity"], ("medium", "high"))
		else:
			self.assertIsNotNone(brief)  # deferred: no loss-making group on this site, rule is in test_revenue_brief_rules

	# R5 -----------------------------------------------------------------
	def test_r5_customers_sum_to_pareto_total_and_to_net_sales_before_returns(self):
		pareto = self.cust["pareto_analysis"]
		self.assertAlmostEqual(sum(c["historical_clv"] for c in self.cust["customers"]), pareto["total_revenue"], delta=TOL)
		# Customer revenue leaves credit notes out (stated in the strip label), so it is net sales less returns.
		self.assertAlmostEqual(
			pareto["total_revenue"], self.sales["summary"]["total_revenue"] - self.mix["returns_total"], delta=TOL
		)

	def test_r5_top_n_shares_accumulate_to_the_listed_total(self):
		pareto = self.cust["pareto_analysis"]
		running = 0.0
		for c in pareto["top_customers"]:
			running += c["historical_clv"]
			self.assertAlmostEqual(c["cumulative_percent"], running / pareto["total_revenue"] * 100, delta=TOL)
		self.assertLessEqual(pareto["top_10_percent_contribute"], pareto["top_20_percent_contribute"])
		self.assertLessEqual(pareto["top_20_percent_contribute"], 100.0)

	def test_r5_top_customer_share_equals_risk_concentration_figure(self):
		from nakhoda.intelligence import risk_intelligence

		risk = risk_intelligence._customer_concentration(self.company)[0]
		top = self.cust["pareto_analysis"]["top_customers"][0]
		self.assertEqual(risk["customer"], top["customer"])
		share = top["historical_clv"] / self.cust["pareto_analysis"]["total_revenue"] * 100
		self.assertAlmostEqual(risk["revenue_share"], share, delta=0.05)

	# R6 -----------------------------------------------------------------
	def test_r6_month_zero_is_cohort_size_and_matches_first_purchases(self):
		rows = frappe.db.sql(
			"""select date_format(first, '%%Y-%%m'), count(*) from (
				select customer, min(posting_date) first from `tabSales Invoice`
				where docstatus = 1 and is_return = 0 and company = %s and ifnull(customer, '') != ''
				group by customer) f
			where first between %s and %s group by 1""",
			(self.company, self.start.date(), self.end.date()),
		)
		sizes = {month: n for month, n in rows}
		cohorts = self.cust["cohort_analysis"]["cohort_retention"]
		self.assertTrue(cohorts)
		for c in cohorts:
			self.assertEqual(c["retention"]["0"], 100.0, c["cohort"])
			self.assertEqual(c["size"], sizes.get(c["cohort"]), c["cohort"])

	def test_r6_retention_is_a_share_and_months_are_contiguous(self):
		for c in self.cust["cohort_analysis"]["cohort_retention"]:
			months = sorted(int(m) for m in c["retention"])
			self.assertEqual(months, list(range(len(months))), c["cohort"])
			self.assertTrue(all(0 <= v <= 100 for v in c["retention"].values()), c["cohort"])

	# R7 -----------------------------------------------------------------
	def test_r7_sales_territories_tie_and_blank_is_unassigned(self):
		rows = self.sales["dimensions"]["by_territory"]
		self.assertAlmostEqual(sum(r["revenue"] for r in rows), self.sales["summary"]["total_revenue"], delta=TOL)
		self.assertTrue(all(r["territory"] for r in rows))
		(blank,) = frappe.db.sql(
			"""select count(*) from `tabSales Invoice` where docstatus = 1 and is_return = 0 and company = %s
			and ifnull(territory, '') = '' and posting_date between %s and %s""",
			(self.company, self.start.date(), self.end.date()),
		)
		if blank[0]:
			self.assertIn("Unassigned", [r["territory"] for r in rows])

	def test_r7_customer_geography_ties_to_customer_total_with_no_blank_names(self):
		geo = self.cust["geographic_analysis"]
		total = self.cust["pareto_analysis"]["total_revenue"]
		self.assertAlmostEqual(sum(r["total_revenue"] for r in geo["map_data"]), total, delta=TOL)
		self.assertAlmostEqual(geo["coverage"]["total_revenue"], total, delta=TOL)
		self.assertAlmostEqual(sum(g["total_revenue"] for g in geo["customer_group_analysis"]), total, delta=TOL)
		for r in geo["map_data"] + geo["territory_analysis"]:
			self.assertTrue(r["territory"])
		for g in geo["customer_group_analysis"]:
			self.assertTrue(g["customer_group"])

	def test_r7_territory_cap_is_the_top_of_the_full_list(self):
		geo = self.cust["geographic_analysis"]
		shown = geo["territory_analysis"]
		self.assertEqual([r["territory"] for r in shown], [r["territory"] for r in geo["map_data"]][: len(shown)])
		self.assertEqual(geo["coverage"]["territories_covered"], len(geo["map_data"]))

	# R9 -----------------------------------------------------------------
	def test_r9_sources_add_to_net_sales_profit_and_orders(self):
		s = self.sales
		self.assertAlmostEqual(sum(x["revenue"] for x in self.sources), s["summary"]["total_revenue"], delta=TOL)
		self.assertAlmostEqual(sum(x["gross_profit"] for x in self.sources), s["margins"]["total_profit"], delta=TOL)
		self.assertEqual(sum(x["order_count"] for x in self.sources), s["summary"]["total_transactions"])

	def test_r9_unknown_source_is_shown_not_dropped(self):
		self.assertIn("Unattributed", [x["source"] for x in self.sources])
