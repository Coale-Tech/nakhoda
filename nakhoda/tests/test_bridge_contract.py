# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The shape `insights_bridge` promises its callers (SPEC "API surface", D5, D6-B).

`Signature` runs on a bare interpreter (the bridge imports `insights` only
inside its functions). `RunContract` needs a site with stock Insights:
`bench --site <site> run-tests --app nakhoda --module nakhoda.tests.test_bridge_contract`.
It skips only when `insights` cannot be imported.
"""

from __future__ import annotations

import inspect
import unittest
from unittest import mock

from nakhoda.tests.test_bridge_permissions import (
	HAS_INSIGHTS,
	SiteTestCase,
	_make_user,
	as_user,
	commit_fixtures,
	drop_fixtures,
	site_db_operations,
)


class Signature(unittest.TestCase):
	def test_run_and_narrowed_signatures(self):
		from nakhoda import insights_bridge

		params = inspect.signature(insights_bridge.run).parameters
		self.assertEqual(list(params), ["query_or_operations", "user", "cap", "use_live_connection"])
		self.assertIsNone(params["cap"].default)
		self.assertEqual(params["use_live_connection"].kind, inspect.Parameter.KEYWORD_ONLY)
		self.assertEqual(
			list(inspect.signature(insights_bridge.narrowed).parameters), ["query_or_operations", "user"]
		)

	def test_importing_the_bridge_does_not_import_insights(self):
		"""Nakhoda must load where Insights is absent; the install check is what refuses there."""
		import ast

		from nakhoda import insights_bridge

		tree = ast.parse(inspect.getsource(insights_bridge))
		top_level = [n for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)]
		for node in top_level:
			names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module]
			self.assertFalse([n for n in names if n.split(".")[0] == "insights"], names)


@unittest.skipUnless(HAS_INSIGHTS, "stock Frappe Insights is not importable")
class RunContract(SiteTestCase):
	USER = "bridge-contract@example.com"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		import frappe

		_make_user(cls.USER, ["Insights User", "System Manager"])
		for i in range(3):
			frappe.get_doc(
				{"doctype": "ToDo", "description": f"bridge contract {i}", "allocated_to": cls.USER}
			).insert(ignore_permissions=True)
		commit_fixtures()

	@classmethod
	def tearDownClass(cls):
		drop_fixtures([cls.USER])
		super().tearDownClass()

	def test_unsaved_operations_return_a_frame_and_a_scope(self):
		"""An unsaved `Insights Query v3` executes and answers `(DataFrame, dict)`."""
		import pandas as pd

		from nakhoda import insights_bridge

		with as_user(self.USER):
			frame, scope = insights_bridge.run(site_db_operations("tabToDo"), self.USER)
		self.assertIsInstance(frame, pd.DataFrame)
		self.assertIn("name", frame.columns)
		self.assertGreaterEqual(len(frame), 3)
		self.assertIsInstance(scope, dict)

	def test_cap_bounds_the_rows(self):
		from nakhoda import insights_bridge

		with as_user(self.USER):
			frame, _ = insights_bridge.run(site_db_operations("tabToDo"), self.USER, cap=2)
		self.assertEqual(len(frame), 2)

	def test_the_bridge_asks_stock_for_no_cached_result(self):
		"""No bridge cache: a cached frame could be read by a different permission user."""
		from insights.insights.doctype.insights_data_source_v3 import ibis_utils

		from nakhoda import insights_bridge

		with (
			as_user(self.USER),
			mock.patch.object(
				ibis_utils, "execute_ibis_query", wraps=ibis_utils.execute_ibis_query
			) as execute,
		):
			insights_bridge.run(site_db_operations("tabToDo"), self.USER)
			insights_bridge.run(site_db_operations("tabToDo"), self.USER)
		self.assertEqual(execute.call_count, 2)
		for call in execute.call_args_list:
			self.assertIs(call.kwargs["cache"], False)

	def test_an_unsaved_query_is_never_inserted(self):
		import frappe

		from nakhoda import insights_bridge

		before = frappe.db.count("Insights Query v3")
		with as_user(self.USER):
			insights_bridge.run(site_db_operations("tabToDo"), self.USER)
		self.assertEqual(frappe.db.count("Insights Query v3"), before)
		self.assertFalse(frappe.db.exists("Insights Query v3", insights_bridge.UNSAVED_QUERY_NAME))

	def test_a_saved_query_runs_by_name(self):
		"""The `str` branch of `run`: a stored query the user may read answers a frame; one they may not raises."""
		import frappe

		from nakhoda import insights_bridge

		workbook = frappe.get_doc({"doctype": "Insights Workbook", "title": "bridge saved"}).insert(
			ignore_permissions=True
		)
		query = frappe.get_doc(
			{
				"doctype": "Insights Query v3",
				"title": "bridge saved todo",
				"workbook": workbook.name,
				"is_builder_query": 1,
				"use_live_connection": 1,
				"operations": frappe.as_json(site_db_operations("tabToDo")),
			}
		).insert(ignore_permissions=True)
		with as_user(self.USER):
			frame, _ = insights_bridge.run(query.name, self.USER)
		self.assertGreaterEqual(len(frame), 3)
		self.assertIn("name", frame.columns)

		stranger = "bridge-contract-stranger@example.com"
		_make_user(stranger, ["Insights User"])
		try:
			with as_user(stranger), self.assertRaises(frappe.PermissionError):
				insights_bridge.run(query.name, stranger)
		finally:
			frappe.delete_doc("User", stranger, force=True, ignore_permissions=True)
