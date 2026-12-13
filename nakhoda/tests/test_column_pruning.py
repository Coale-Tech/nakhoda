"""`NarrowedTable` + `prune_columns`: wide DocType tables compile to only the columns a query reaches.

In-memory DuckDB, no site. Every case executes the original and the pruned expression and
demands identical rows; the compile-size asserts pin the saving, and the fallback cases pin
that anything not provably safe is left alone.
"""

from __future__ import annotations

import unittest

import ibis
import pandas as pd

from nakhoda.intelligence.narrowed import NarrowedTable, narrowing, prune_columns

WIDE = [f"c{i}" for i in range(60)]


def _tables():
	con = ibis.duckdb.connect()
	con.compiler = narrowing(type(con.compiler))
	inv = {"name": ["A", "B", "C", "D"], "customer": ["x", "x", "y", "z"], "amount": [1.0, 2.0, 3.0, 4.0], "docstatus": [1, 1, 1, 0]}
	inv.update({c: [0, 0, 0, 0] for c in WIDE})
	con.create_table("tabInv", pd.DataFrame(inv))
	con.create_table("tabTax", pd.DataFrame({"parent": ["A", "A", "B", "C"], "tax": [1.0, 2.0, 3.0, 4.0], "head": ["CGST", "SGST", "CGST", "IGST"]}))
	return con


def _narrowed(con, name):
	op = con.table(name).op()
	return NarrowedTable(name=op.name, schema=op.schema, source=op.source, namespace=op.namespace).to_expr()


def _rows(expr):
	df = expr.to_pandas()
	return df.sort_values(list(df.columns)).reset_index(drop=True)


class TestPruneColumns(unittest.TestCase):
	def setUp(self):
		self.con = _tables()
		self.inv = _narrowed(self.con, "tabInv")
		self.tax = _narrowed(self.con, "tabTax")

	def assertPruned(self, expr, *, absent=("c0", "c59"), present=()):
		pruned = prune_columns(expr)
		self.assertIsNot(pruned, expr, "expected the query to be pruned")
		sql = self.con.compile(pruned)
		for column in absent:
			self.assertNotIn(f'"{column}"', sql)
		for column in present:
			self.assertIn(f'"{column}"', sql)
		pd.testing.assert_frame_equal(_rows(expr), _rows(pruned))
		return sql

	def test_filter_group_aggregate_reads_only_its_columns(self):
		t = self.inv
		e = t.filter(t.docstatus == 1).group_by(t.customer).aggregate(total=t.amount.sum())
		sql = self.assertPruned(e, present=("customer", "amount", "docstatus"))
		self.assertNotIn('"name"', sql)

	def test_mutate_then_aggregate_drops_the_pass_through_columns(self):
		t = self.inv
		m = t.mutate(bucket=t.customer.upper())
		e = m.group_by("bucket").aggregate(total=m.amount.sum())
		self.assertPruned(e, present=("customer", "amount"))

	def test_join_reads_only_joined_and_used_columns(self):
		j = self.inv.join(self.tax, self.inv["name"] == self.tax["parent"])
		e = j.group_by(self.inv["customer"]).aggregate(tax=j["tax"].sum())
		self.assertPruned(e, present=("tax", "parent", "customer"))

	def test_semi_join_prunes_both_sides(self):
		e = self.inv.semi_join(self.tax.filter(self.tax.tax > 1), self.inv["name"] == self.tax["parent"]).select("name", "amount")
		self.assertPruned(e, present=("amount", "parent"))

	def test_scalar_count_keeps_one_column(self):
		self.assertPruned(self.inv.aggregate(n=self.inv.count()), absent=("c0", "c59", "customer"))

	def test_bare_table_and_filter_keep_every_column(self):
		t = self.inv
		for e in (t, t.filter(t.docstatus == 1), t.order_by("name").limit(2)):
			self.assertIs(prune_columns(e), e)
			self.assertEqual(list(e.to_pandas().columns), list(t.columns))

	def test_distinct_depends_on_every_column(self):
		t = self.inv
		e = t.distinct().select("customer")
		pruned = prune_columns(e)
		self.assertEqual(len(_rows(e)), len(_rows(pruned)))
		self.assertIn('"c0"', self.con.compile(pruned))

	def test_subquery_relation_is_read_whole(self):
		t = self.inv
		cheap = t.filter(t.amount < 3).select("name")
		f = t.filter(t.name.isin(cheap.name))
		e = f.group_by(f.customer).aggregate(n=f.count())
		pruned = prune_columns(e)
		pd.testing.assert_frame_equal(_rows(e), _rows(pruned))

	def test_non_narrowed_tables_are_untouched(self):
		plain = self.con.table("tabInv")
		e = plain.group_by("customer").aggregate(total=plain.amount.sum())
		self.assertIs(prune_columns(e), e)


if __name__ == "__main__":
	unittest.main()
