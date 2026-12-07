"""Phase 0: the whitelisted surface, against a real site.

What is specific to this layer, and therefore what is tested here: that the
closed grammar is enforced at the endpoint rather than somewhere behind it, and
that the row cap applies. Who may read which rows is Insights' own check now
(`insights_bridge`, `test_bridge_permissions.py`), so it is not repeated here.

The engine's permission behaviour itself is proved elsewhere and deterministically
- `test_permissions.py` drives it from recorded Frappe output against a fixed
DuckDB fixture, because a development site's permissions are whatever they
happen to be today. What this file adds is that the *endpoint* is wired to that
machinery and not around it.

Writes are records, never schema. Everything inserted here rolls back; an
earlier test in this app added a Custom Field, `ALTER TABLE` committed
implicitly, and the column outlived the run on a site with real data.
"""

from __future__ import annotations

import unittest

import frappe

from nakhoda import api

INVOICES = "tabSales Invoice"

#: A pipeline that is valid, cheap and returns rows on any ERPNext site.
COUNT_INVOICES = [
	{"type": "source", "table": INVOICES},
	{"type": "summarize", "measures": [{"name": "n", "expr": {"fn": "count", "args": []}}]},
]

#: The three operations the grammar refuses by design, not by omission.
REFUSED = ["sql", "code", "custom_operation"]


def connected() -> bool:
	return bool(getattr(frappe, "db", None))


@unittest.skipUnless(connected(), "needs a site: bench --site <site> run-tests --app nakhoda")
class Endpoints(unittest.TestCase):
	def setUp(self) -> None:
		frappe.set_user("Administrator")

	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.rollback()

	# -- the grammar, at the boundary ---------------------------------------

	def test_refused_operations_never_reach_a_database(self):
		"""`sql`, `code` and `custom_operation` are a standing refusal.

		Insights has all three, which is why its equivalent surface needs a
		trusted caller. Their absence is what lets this endpoint accept a
		pipeline from anyone - including, later, from a model.
		"""
		for kind in REFUSED:
			with self.subTest(kind):
				pipeline = [{"type": "source", "table": INVOICES}, {"type": kind, "raw": "SELECT 1"}]
				report = api.validate(pipeline)
				self.assertFalse(report["valid"])
				self.assertIn(kind, report["error"])
				with self.assertRaises(frappe.ValidationError):
					api.run(pipeline)

	def test_validate_reports_a_refusal_instead_of_raising_it(self):
		"""So an editor - or a model correcting itself - can see the reason."""
		report = api.validate([{"type": "summarize", "measures": []}])
		self.assertFalse(report["valid"])
		self.assertTrue(report["error"])
		self.assertEqual(api.validate(COUNT_INVOICES), {"valid": True, "error": None})

	def test_a_refusal_the_schema_only_reveals_at_compile_time_is_still_a_refusal(self):
		"""2026-08-16, from a live model answering "total invoiced per customer":
		it joined `tabCustomer` and named the joined column `customer_name`,
		which `tabSales Invoice` already has. `_join` refuses a namespace merge
		(`engine/operations.py:503`) - but only while *compiling*, because the
		clash is invisible until both schemas are resolved.

		`validate` therefore passes and `run` refuses, and that refusal has to
		arrive as a `frappe.ValidationError` like every other one. It escaped as
		a 500 until the guard covered the whole engine interaction, and a 500 is
		the one answer `manager._try_tier` cannot escalate.
		"""
		collision = [
			{"type": "source", "table": INVOICES},
			{
				"type": "join",
				"table": "tabCustomer",
				"left_on": {"col": "customer"},
				"right_on": {"col": "name"},
				"select": [{"name": "customer_name", "expr": {"col": "customer_name"}}],
			},
		]
		self.assertEqual(api.validate(collision), {"valid": True, "error": None})
		with self.assertRaises(frappe.ValidationError) as caught:
			api.run(collision)
		self.assertIn("already in scope", str(caught.exception))

	# -- execution ----------------------------------------------------------

	def test_ad_hoc_pipeline_returns_rows(self):
		result = api.run(COUNT_INVOICES)
		self.assertEqual(result["columns"], ["n"])
		self.assertEqual(result["row_count"], 1)
		self.assertGreater(int(result["rows"][0]["n"]), 0)

	def test_the_row_cap_truncates_and_says_so(self):
		listing = [
			{"type": "source", "table": INVOICES},
			{"type": "select", "columns": [{"name": "name", "expr": {"col": "name"}}]},
		]
		result = api.run(listing, limit=5)
		self.assertEqual(result["row_count"], 5)
		self.assertTrue(result["truncated"])


if __name__ == "__main__":
	unittest.main()
