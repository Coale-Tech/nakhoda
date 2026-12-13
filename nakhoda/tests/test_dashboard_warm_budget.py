"""X16 / L8: a dashboard endpoint answers a repeat call from cache inside a budget on a real site.

Run: bench --site <site> run-tests --module nakhoda.tests.test_dashboard_warm_budget
"""

import importlib
import time
import unittest

import frappe

from nakhoda.intelligence.utils import _DASHBOARD_ENDPOINTS

WARM_BUDGET_SECONDS = 3.0


@unittest.skipUnless(getattr(frappe, "db", None), "needs a site: bench --site <site> run-tests --module nakhoda.tests.test_dashboard_warm_budget")
class TestWarmBudget(unittest.TestCase):
	def test_second_call_of_every_dashboard_endpoint_is_inside_the_budget(self):
		frappe.set_user("Administrator")
		slow = {}
		for path in _DASHBOARD_ENDPOINTS:
			module, name = path.rsplit(".", 1)
			fn = getattr(importlib.import_module(module), name)
			fn()  # fills the cache when cold
			start = time.perf_counter()
			fn()
			took = time.perf_counter() - start
			if took > WARM_BUDGET_SECONDS:
				slow[path] = round(took, 2)
		self.assertEqual(slow, {}, f"warm calls over {WARM_BUDGET_SECONDS}s")
