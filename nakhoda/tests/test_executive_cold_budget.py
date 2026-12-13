"""X16 / L8: the Executive rollup computes cold inside a budget on a real site.

Run: bench --site <site> run-tests --module nakhoda.tests.test_executive_cold_budget

Measured on the scratch site (nkjn.localhost, 16 cores, load 8-11): the eight domain
pipelines forked in parallel take 43-48 s; run one after another (what `in_test` used to
force) they take 100 s unloaded and about 270 s under run-tests with other work running.
The budget is 90 s: about twice the forked time, below the serial one.
"""

import time
import unittest

import frappe

COLD_BUDGET_SECONDS = 90.0


@unittest.skipUnless(getattr(frappe, "db", None), "needs a site: bench --site <site> run-tests --module nakhoda.tests.test_executive_cold_budget")
class TestExecutiveColdBudget(unittest.TestCase):
	def test_cold_compute_is_inside_the_budget_and_every_domain_loads(self):
		from nakhoda.intelligence.executive_intelligence import get_executive_summary

		if frappe.db.transaction_writes:
			self.skipTest("uncommitted writes pending: fork_map would (rightly) run serially")
		frappe.set_user("Administrator")
		was, frappe.flags.in_test = frappe.flags.in_test, True  # the flag `run-tests` sets
		try:
			start = time.perf_counter()
			payload = get_executive_summary("YTD")  # the pure compute, never the cache
			took = time.perf_counter() - start
		finally:
			frappe.flags.in_test = was

		unavailable = [d for d, k in payload["kpis"].items() if k.get("status") == "unavailable"]
		# Manufacturing is legitimately empty on a site with no Work Orders.
		self.assertEqual(set(unavailable) - {"manufacturing"}, set(), "a domain failed to load, so the time says nothing")
		self.assertLess(took, COLD_BUDGET_SECONDS, f"cold compute took {took:.1f}s")
