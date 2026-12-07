# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The bridge's permission contract (SPEC D1, D5, D6-B and its correction).

`StaticBoundary` is a tree-shape check and runs on a bare interpreter. The rest
needs a site with stock Insights installed:
`bench --site <site> run-tests --app nakhoda --module nakhoda.tests.test_bridge_permissions`.
The site tests skip only when `insights` cannot be imported.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

PACKAGE = Path(__file__).resolve().parent.parent
BRIDGE = PACKAGE / "insights_bridge.py"

# stock v3 doctypes and the settings doctype are reached only through the bridge
STOCK_DOCTYPE = re.compile(r"^Insights .* v3$")
STOCK_SETTINGS = "Insights Settings"

HAS_INSIGHTS = importlib.util.find_spec("insights") is not None

try:  # frappe >=16
	from frappe.tests import IntegrationTestCase as SiteTestCase
except ImportError:  # frappe 15
	from frappe.tests.utils import FrappeTestCase as SiteTestCase


def _scanned_files() -> list[Path]:
	"""Nakhoda's own code: tests and the bridge are the doors, patches may name stock doctypes."""
	return [
		path
		for path in PACKAGE.rglob("*.py")
		if path != BRIDGE and "tests" not in path.parts and "patches" not in path.parts
	]


def _offences(path: Path) -> list[str]:
	tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
	found = []
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			found += [
				f"{node.lineno}: import {a.name}" for a in node.names if a.name.split(".")[0] == "insights"
			]
		elif isinstance(node, ast.ImportFrom):
			if node.level == 0 and (node.module or "").split(".")[0] == "insights":
				found.append(f"{node.lineno}: from {node.module} import ...")
		elif isinstance(node, ast.Constant) and isinstance(node.value, str):
			if STOCK_DOCTYPE.match(node.value) or node.value == STOCK_SETTINGS:
				found.append(f"{node.lineno}: doctype name {node.value!r}")
	return found


class StaticBoundary(unittest.TestCase):
	def test_only_bridge_imports_insights(self):
		"""No module but `insights_bridge` imports `insights.*` or names a stock v3 doctype."""
		files = _scanned_files()
		self.assertTrue(files, "the scan found no Nakhoda source")
		offenders = {str(p.relative_to(PACKAGE)): o for p in files if (o := _offences(p))}
		self.assertEqual(offenders, {}, "route these through nakhoda/insights_bridge.py")

	def test_bridge_has_no_result_cache(self):
		"""The bridge never reads a cached result, so no cache key can omit the permission user.

		Every `execute_ibis_query` call in the bridge must pass `cache=False`;
		a bridge cache would have to be keyed on the permission user as well.
		"""
		tree = ast.parse(BRIDGE.read_text(encoding="utf-8"))
		calls = [
			n
			for n in ast.walk(tree)
			if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "execute_ibis_query"
		]
		self.assertTrue(calls, "the bridge no longer executes through stock Insights")
		for call in calls:
			cache = {k.arg: k.value for k in call.keywords}.get("cache")
			self.assertTrue(
				isinstance(cache, ast.Constant) and cache.value is False,
				f"line {call.lineno}: pass cache=False or key the cache on the permission user",
			)

	def test_bridge_catches_only_not_permitted(self):
		"""D5: the one handler catches `NotPermitted`, never its parent `PermissionError` or a bare except."""
		tree = ast.parse(BRIDGE.read_text(encoding="utf-8"))
		handlers = [n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler)]
		self.assertEqual([getattr(h.type, "id", None) for h in handlers], ["NotPermitted"])


def _make_user(email: str, roles: list[str]):
	import frappe

	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True)
	user = frappe.new_doc("User")
	user.email = email
	user.first_name = email.split("@")[0]
	user.send_welcome_email = 0
	for role in roles:
		user.append("roles", {"role": role})
	user.insert(ignore_permissions=True)


def commit_fixtures() -> None:
	"""Stock's live Site DB connection is its own `ibis.mysql.connect`; it cannot see this transaction."""
	import frappe

	frappe.db.commit()  # nosemgrep - the fixture must be visible to the data source's connection


def drop_fixtures(users: list[str]) -> None:
	"""Undo `commit_fixtures`: the runner's rollback cannot remove committed rows."""
	import frappe

	for user in users:
		for doctype, field in (("ToDo", "allocated_to"), ("User Permission", "user")):
			for name in frappe.get_all(doctype, filters={field: user}, pluck="name"):
				frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
		frappe.delete_doc("User", user, force=True, ignore_permissions=True)
	frappe.db.commit()  # nosemgrep


@contextmanager
def as_user(email: str):
	import frappe

	previous = frappe.session.user
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user(previous)


def site_db_operations(table_name: str) -> list[dict]:
	return [
		{
			"type": "source",
			"table": {"type": "table", "data_source": "Site DB", "table_name": table_name},
		}
	]


@unittest.skipUnless(HAS_INSIGHTS, "stock Frappe Insights is not importable")
class BridgePermissions(SiteTestCase):
	"""Needs a site. `Error Log` is System Manager only; `ToDo` has `if_owner` for All and a query hook."""

	DENIED = "bridge-denied@example.com"  # Insights User only
	SCOPED = "bridge-scoped@example.com"  # System Manager with a User Permission
	ROLE_ONLY = "bridge-owner-only@example.com"  # Insights User: ToDo through `if_owner`

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		import frappe

		_make_user(cls.DENIED, ["Insights User"])
		_make_user(cls.ROLE_ONLY, ["Insights User"])
		_make_user(cls.SCOPED, ["Insights User", "System Manager"])
		# `ToDo`'s own Link fields to User ignore user permissions, so the narrowing is on the doctype itself
		todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "bridge scoped", "allocated_to": cls.SCOPED}
		).insert(ignore_permissions=True)
		cls.todo = todo.name
		frappe.get_doc(
			{"doctype": "User Permission", "user": cls.SCOPED, "allow": "ToDo", "for_value": todo.name}
		).insert(ignore_permissions=True)
		commit_fixtures()

	@classmethod
	def tearDownClass(cls):
		drop_fixtures([cls.DENIED, cls.ROLE_ONLY, cls.SCOPED])
		super().tearDownClass()

	def test_refused_table_raises_not_an_empty_frame(self):
		"""D5: a table the user may not read raises Insights' refusal; no frame, so no false zero."""
		import frappe
		from insights.not_permitted import NotPermitted

		from nakhoda import insights_bridge

		with as_user(self.DENIED), self.assertRaises(NotPermitted) as refused:
			insights_bridge.run(site_db_operations("tabError Log"), self.DENIED)
		self.assertIn("Error Log", refused.exception.doctypes)
		# `forget_refusal` took the refusal's own message out of the log
		self.assertFalse(
			[m for m in frappe.local.message_log if "Error Log" in str(m.get("message", ""))],
			"the refusal's message must reach the caller once, through the exception",
		)

	def test_other_permission_errors_are_not_swallowed_or_scrubbed(self):
		"""Only `NotPermitted` is handled; a bare `PermissionError` passes through untouched."""
		import frappe
		from insights.insights.doctype.insights_query_v3.insights_query_v3 import InsightsQueryv3

		from nakhoda import insights_bridge

		with (
			as_user(self.DENIED),
			mock.patch.object(InsightsQueryv3, "build", side_effect=frappe.PermissionError("x")),
			self.assertRaises(frappe.PermissionError),
		):
			insights_bridge.run(site_db_operations("tabToDo"), self.DENIED)

	def test_scope_comes_from_the_one_build_and_has_no_count(self):
		"""D6-B correction: one build per run, scope read from it, nothing numeric about hidden rows."""
		from insights.insights.doctype.insights_query_v3.insights_query_v3 import InsightsQueryv3

		from nakhoda import insights_bridge

		with (
			as_user(self.SCOPED),
			mock.patch.object(
				InsightsQueryv3, "build", autospec=True, side_effect=InsightsQueryv3.build
			) as build,
		):
			_, scope = insights_bridge.run(site_db_operations("tabToDo"), self.SCOPED)
		self.assertEqual(build.call_count, 1, "a second build would be a second, hidden run")
		self.assertEqual(
			[entry["doctype"] for entry in scope.get("user_permissions", [])],
			["ToDo"],
			"the scope must name the User Permission that narrowed the rows",
		)
		self.assertEqual(scope["user_permissions"][0]["documents"], [self.todo])
		self.assertFalse(
			{k for k in scope if "count" in k or "removed" in k or "hidden" in k},
			"D6-B: no count of removed rows",
		)

	def test_user_must_be_the_session_user(self):
		import frappe

		from nakhoda import insights_bridge

		with as_user(self.DENIED), self.assertRaises(frappe.PermissionError):
			insights_bridge.run(site_db_operations("tabToDo"), self.SCOPED)

	def test_narrowed_by_role_for_if_owner_and_hook_users(self):
		"""Stock never marks role narrowing, so the bridge reports it: `if_owner` or a query hook applies."""
		from nakhoda import insights_bridge

		operations = site_db_operations("tabToDo")
		self.assertTrue(insights_bridge.narrowed(operations, self.ROLE_ONLY))
		self.assertFalse(insights_bridge.narrowed(operations, "Administrator"))
		self.assertFalse(insights_bridge.narrowed(operations, self.SCOPED))
