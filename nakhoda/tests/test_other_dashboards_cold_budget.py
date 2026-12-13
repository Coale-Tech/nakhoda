"""Cold first load of the sales, customer, inventory, procurement, risk, tax, marketing, HR,
price, manufacturing and model-health pages stays inside 25 s on a real site.

Run: bench --site <site> run-tests --module nakhoda.tests.test_other_dashboards_cold_budget

Measured on the scratch site (nkjn.localhost, load 6-9, fresh process, so the one-off
pandas/pyarrow imports are included): 0.3-13 s each. Before `ibis_source.t()` handed out
column-pruned `NarrowedTable` leaves the same runs took 6-35 s: ibis spent 0.4 s compiling
each query over the 266-column Sales Invoice table. `test_wide_table_query_names_only_its_columns`
pins that cause directly, so a regression shows up even on a quiet machine.
"""

import time
import unittest

import frappe

COLD_BUDGET_SECONDS = 25.0

ENDPOINTS = (
	"nakhoda.api.intelligence.sales.sales_intelligence",
	"nakhoda.api.intelligence.customer.customer_intelligence",
	"nakhoda.api.intelligence.inventory.inventory_intelligence",
	"nakhoda.api.intelligence.procurement.procurement_intelligence",
	"nakhoda.api.intelligence.risk.risk_intelligence",
	"nakhoda.api.intelligence.tax.tax_intelligence",
	"nakhoda.api.intelligence.marketing.get_marketing_overview",
	"nakhoda.api.intelligence.hr.get_hr_overview",
	"nakhoda.api.intelligence.price.get_selling_price_intelligence",
	"nakhoda.api.intelligence.manufacturing.get_manufacturing_overview",
	"nakhoda.api.intelligence.manufacturing.get_production_forecast",
	"nakhoda.api.intelligence.model_ops.model_health",
)


@unittest.skipUnless(getattr(frappe, "db", None), "needs a site: bench --site <site> run-tests --module nakhoda.tests.test_other_dashboards_cold_budget")
class TestOtherDashboardsColdBudget(unittest.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_wide_table_query_names_only_its_columns(self):
		from nakhoda.intelligence.ibis_source import connection, t
		from nakhoda.intelligence.narrowed import prune_columns

		si = t("Sales Invoice")
		if len(si.columns) < 100:
			self.skipTest("Sales Invoice is not wide on this site")
		m = si.mutate(period=si.posting_date.strftime("%Y-%m"))
		q = m.group_by("period").aggregate(revenue=m.base_net_total.sum())

		start = time.perf_counter()
		sql = connection().compile(prune_columns(q))
		took = time.perf_counter() - start

		self.assertLess(len(sql), 1500, f"the query still names most of the table: {sql[:300]}")
		self.assertLess(took, 3.0, f"compiling one aggregate took {took:.1f}s")

	def test_every_page_loads_cold_inside_the_budget(self):
		slow = {}
		for dotted in ENDPOINTS:
			frappe.local.nakhoda_ml_refresh = True  # compute inline, never read or enqueue the cache
			try:
				start = time.perf_counter()
				payload = frappe.get_attr(dotted)()
				took = time.perf_counter() - start
			finally:
				frappe.local.nakhoda_ml_refresh = False
			self.assertIsInstance(payload, dict, dotted)
			if took > COLD_BUDGET_SECONDS:
				slow[dotted] = round(took, 1)
		self.assertEqual(slow, {}, f"cold compute over {COLD_BUDGET_SECONDS}s")
