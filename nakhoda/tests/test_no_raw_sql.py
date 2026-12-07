# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""`frappe.db.sql` appears nowhere in Nakhoda; raw SQL through ibis only where listed.

SPEC success criterion and CONSTRAINTS: no raw SQL. The one approved exception is the
ibis path the ported intelligence code runs on (`intelligence/ibis_source.py`): ibis
expressions compile to in-DB SQL, and three statements go through the ibis connection
(a session setting and a temporary table). `permissions._permission_query` builds the
permission SQL string that `permissions.permitted` hands to `Table.sql`. Both are
listed below by module and function; a new site fails here until it is reviewed and
added on purpose.

Tree-shape check: bare interpreter, no bench. `nakhoda/api/intelligence` does not exist
until the domains are ported; a missing directory scans as empty.
"""

from __future__ import annotations

import unittest
from collections import Counter
from pathlib import Path

from nakhoda.tests import source_scan as scan

#: Frappe's raw statement entry points. `frappe.db.sql` is the one the spec names; the
#: others are the same door under another name.
FRAPPE_RAW = {"sql", "sql_list", "sql_ddl", "multisql"}

#: (module, function qualname) -> how many ibis-side raw statements it may hold.
#: `ibis_source`: `connection` sets the session's optimizer_switch, `gl_ledger` drops and
#: creates one temporary table (3 sites in all, SPEC success criteria).
#: `permissions.permitted` runs the permission-query string via `Table.sql`;
#: `permissions._permission_query` is the function that produces that string and holds
#: no statement of its own, so it is allowed none, but it is named here as the SPEC does.
IBIS_ALLOWED: dict[tuple[str, str], int] = {
	("nakhoda.intelligence.ibis_source", "connection"): 1,
	("nakhoda.intelligence.ibis_source", "gl_ledger"): 2,
	("nakhoda.intelligence.permissions", "permitted"): 1,
	("nakhoda.intelligence.permissions", "_permission_query"): 0,
}


def _frappe_raw(calls) -> list[str]:
	return [
		c.where for c in calls if c.name.split(".")[-1] in FRAPPE_RAW and c.name.split(".")[-2:-1] == ["db"]
	]


def _ibis_raw(calls) -> list[scan.Call]:
	return [
		c
		for c in calls
		if c.name.split(".")[-1] == "raw_sql"
		or (c.name.split(".")[-1] == "sql" and c.name.split(".")[-2:-1] != ["db"])
	]


def frappe_raw_sites(path: Path) -> list[str]:
	"""`frappe.db.sql(...)` and its siblings in `path`, as `module:line (function)`."""
	return _frappe_raw(scan.calls(path))


def ibis_raw_sites(path: Path) -> list[scan.Call]:
	"""`<anything>.raw_sql(...)` and `<ibis table>.sql(...)`, excluding Frappe's own `db.sql`."""
	return _ibis_raw(scan.calls(path))


class NoFrappeSql(unittest.TestCase):
	def test_no_frappe_db_sql_in_the_package(self):
		offences = [site for path in scan.package_files() for site in frappe_raw_sites(path)]
		self.assertEqual(offences, [], "frappe.db.sql is banned; use frappe.qb or the ORM")

	def test_the_scan_sees_the_package(self):
		# Guards against the scan silently matching nothing (a moved package root).
		files = scan.package_files()
		self.assertGreater(len(files), 50)
		self.assertTrue(any(p.name == "profile.py" for p in files))

	def test_the_scanner_flags_a_raw_statement(self):
		source = (
			"import frappe\n"
			"def f():\n"
			"    return frappe.db.sql('select 1')\n"
			"def g(conn, t):\n"
			"    conn.raw_sql('select 2')\n"
			"    t.sql('select 3')\n"
			"    frappe.qb.from_('x').run()\n"
		)
		calls = list(scan.calls_in(source, Path("snippet.py"), "snippet"))
		self.assertEqual(_frappe_raw(calls), ["snippet:3 (f)"])
		self.assertEqual([c.qualname for c in _ibis_raw(calls)], ["g", "g"])


class IbisRawSqlIsListed(unittest.TestCase):
	def sites(self) -> list[scan.Call]:
		return [c for path in scan.python_files(*scan.INTELLIGENCE_DIRS) for c in ibis_raw_sites(path)]

	def test_raw_statements_only_where_listed(self):
		found = Counter((c.module, c.qualname) for c in self.sites())
		unlisted = {k: n for k, n in found.items() if k not in IBIS_ALLOWED}
		self.assertEqual(unlisted, {}, "raw_sql / Table.sql outside the reviewed list")
		over = {k: (n, IBIS_ALLOWED[k]) for k, n in found.items() if n > IBIS_ALLOWED[k]}
		self.assertEqual(over, {}, "more raw statements than reviewed (found, allowed)")

	def test_ibis_source_has_exactly_its_three_sites(self):
		found = [c for c in self.sites() if c.module == "nakhoda.intelligence.ibis_source"]
		self.assertEqual(len(found), 3, [c.where for c in found])

	def test_only_ibis_source_and_permissions_may_hold_one(self):
		modules = {c.module for c in self.sites()}
		self.assertLessEqual(
			modules, {"nakhoda.intelligence.ibis_source", "nakhoda.intelligence.permissions"}
		)

	def test_missing_api_directory_is_treated_as_empty(self):
		self.assertEqual(scan.python_files(scan.PACKAGE / "api" / "__does_not_exist__"), [])


if __name__ == "__main__":
	unittest.main()
