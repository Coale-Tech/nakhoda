# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The intelligence permission filter and the weekly series on a DuckDB backend.

In-memory DuckDB only; no site, no MariaDB. `frappe.get_list(run=False)` emits
MariaDB SQL (backticks, `ifnull`), so `permitted` must transpile it for DuckDB and
must never hand back an unfiltered table when it cannot.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from unittest import mock

import ibis
import pandas as pd
import sqlglot

from nakhoda.intelligence import permissions
from nakhoda.intelligence.sales_intelligence import iso_week_label

#: Shape `frappe.get_list(fields=["name"], run=False)` emits: a user-permission
#: fragment, then a Company Restriction subquery behind the child-table UNION ALL.
COMPANY_ONLY = (
	"SELECT `tabSales Invoice`.`name` FROM `tabSales Invoice` WHERE "
	"(((ifnull(`tabSales Invoice`.`company`, '')='' or `tabSales Invoice`.`company` in ('JKM Chemtrade'))))"
)
WITH_RESTRICTION = (
	COMPANY_ONLY + " AND EXISTS (SELECT `tabCompany Restriction`.`name` FROM `tabCompany Restriction` "
	"WHERE `tabCompany Restriction`.`company` = `tabSales Invoice`.`company`)"
)


def _backend() -> ibis.BaseBackend:
	con = ibis.duckdb.connect()
	con.create_table(
		"tabSales Invoice",
		pd.DataFrame(
			{
				"name": ["A", "B", "C"],
				"company": ["JKM Chemtrade", "Other Co", ""],
				"grand_total": [1.0, 2.0, 3.0],
			}
		),
	)
	con.create_table("tabCompany Restriction", pd.DataFrame({"name": ["R1"], "company": ["JKM Chemtrade"]}))
	return con


class TestPermissionTranspile(unittest.TestCase):
	def test_mysql_permission_sql_parses_in_duckdb(self):
		con = _backend()
		for mysql in (COMPANY_ONLY, WITH_RESTRICTION):
			duck = sqlglot.transpile(mysql, read="mysql", write="duckdb")[0]
			self.assertNotIn("`", duck)
			con.raw_sql(duck)  # raises on a parse/bind error

	def _permitted(self, query: str):
		con = _backend()
		columns = {"name", "company", "grand_total"}
		with mock.patch.object(permissions, "_resolve", return_value=(columns, query)):
			return permissions.permitted(con.table("tabSales Invoice"), "Sales Invoice")

	def test_row_filter_applies_on_duckdb(self):
		out = self._permitted(COMPANY_ONLY).execute()
		# the ifnull(...)='' branch keeps the company-less row, as MariaDB does
		self.assertEqual(sorted(out["name"]), ["A", "C"])

	def test_untranslatable_permission_sql_never_returns_all_rows(self):
		# Not provably unrestricted (no parse), so the filter must run, and the
		# transpile error has to surface instead of the table being returned.
		with self.assertRaises(sqlglot.errors.SqlglotError):
			self._permitted("SELECT `tabSales Invoice`.`name` FROM `tabSales Invoice` WHERE ((")

	def test_unreadable_doctype_is_empty_on_duckdb(self):
		con = _backend()
		with mock.patch.object(permissions, "_resolve", return_value=(None, None)):
			out = permissions.permitted(con.table("tabSales Invoice"), "Sales Invoice").execute()
		self.assertEqual(len(out), 0)


class TestPermissionTables(unittest.TestCase):
	def _run(self, queries: dict[tuple[str, str], str | None], boom: bool = False):
		current = {"user": "Administrator"}

		def set_user(user):
			current["user"] = user

		def query(doctype):
			if boom:
				raise RuntimeError("boom")
			return queries.get((current["user"], doctype))

		fake = mock.MagicMock()
		fake.qb.from_.return_value.select.return_value.where.return_value.run.return_value = [
			"Administrator",
			"restricted@example.com",
		]
		fake.session.user = "Administrator"
		fake.set_user.side_effect = set_user
		with (
			mock.patch.object(permissions, "frappe", fake),
			mock.patch.object(permissions, "_permission_query", side_effect=query),
		):
			try:
				return permissions.permission_tables(["Sales Invoice"]), fake, current
			finally:
				self.assertEqual(current["user"], "Administrator")

	def test_collects_every_user_table_incl_restriction(self):
		tables, fake, _ = self._run(
			{
				(
					"Administrator",
					"Sales Invoice",
				): "SELECT `tabSales Invoice`.`name` FROM `tabSales Invoice`",
				("restricted@example.com", "Sales Invoice"): WITH_RESTRICTION,
			}
		)
		self.assertEqual(tables, {"tabSales Invoice", "tabCompany Restriction"})
		fake.qb.from_.assert_called_once()

	def test_unreadable_doctype_contributes_nothing(self):
		tables, *_ = self._run({})
		self.assertEqual(tables, set())

	def test_user_restored_when_a_query_fails(self):
		with self.assertRaises(RuntimeError):
			self._run({}, boom=True)


class TestIsoWeekLabel(unittest.TestCase):
	def test_matches_iso_calendar_across_year_boundaries(self):
		days = [date(2015, 12, 20) + timedelta(i) for i in range(4200)]
		frame = pd.DataFrame({"d": pd.to_datetime(days).date})
		out = ibis.duckdb.connect().execute(ibis.memtable(frame).mutate(w=lambda t: iso_week_label(t.d)))
		got = {pd.Timestamp(d).date(): w for d, w in zip(out["d"], out["w"])}
		for d in days:
			iso = d.isocalendar()
			self.assertEqual(got[d], f"{iso.year}-W{iso.week:02d}", d)
		# the three boundaries the dashboard has to get right
		self.assertEqual(got[date(2026, 12, 28)], "2026-W53")
		self.assertEqual(got[date(2027, 1, 3)], "2026-W53")
		self.assertEqual(got[date(2024, 12, 30)], "2025-W01")
		self.assertEqual(got[date(2021, 1, 3)], "2020-W53")


if __name__ == "__main__":
	unittest.main()
