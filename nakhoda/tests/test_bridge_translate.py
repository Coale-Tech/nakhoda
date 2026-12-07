# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""`insights_bridge.translate`: Nakhoda's closed grammar as stock Insights operations.

`Translation`, `Expressions` and `Refusals` run on a bare interpreter (ibis, no
site). `GoldThroughStock` runs the forty gold pipelines, translated, through
stock Insights' own query builder over the DuckDB fixture and compares them with
the gold SQL, so it needs a site with Insights installed and the fixture
(`semantic_bench/build.py`); each skips when its prerequisite is absent.
`bench --site <site> run-tests --app nakhoda --module nakhoda.tests.test_bridge_translate`
"""

from __future__ import annotations

import datetime
import unittest
from unittest import mock

from nakhoda.insights_bridge import MAX_LIMIT, TRANSLATED_FUNCTIONS, TranslateError, translate
from nakhoda.tests.test_bridge_permissions import (
	HAS_INSIGHTS,
	SiteTestCase,
	_make_user,
	commit_fixtures,
	drop_fixtures,
)
from nakhoda.tests.test_engine import FIXTURE, _available, _rows


def col(name):
	return {"col": name}


def lit(value):
	return {"lit": value}


def fn(name, *args):
	return {"fn": name, "args": list(args)}


def named(**items):
	return [{"name": name, "expr": expr} for name, expr in items.items()]


SOURCE = {"type": "source", "table": "tabToDo"}
NO_COLUMNS = lambda spec: None  # noqa: E731 - a resolver that knows nothing


def run(*ops, **kwargs):
	return translate([SOURCE, *ops], **kwargs)


def expression_of(operation):
	return operation["expression"]["expression"]


def evaluate(text: str, table):
	"""What Insights does with an expression: run the lines before the last, evaluate the last."""
	import ibis

	*statements, last = text.split("\n")
	scope = {}
	env = {"__builtins__": {}, "q": table, "ibis": ibis}
	exec("\n".join(statements), env, scope)
	return eval(last, env, scope)


class Translation(unittest.TestCase):
	def test_source_names_the_table_on_the_site_or_on_the_given_data_source(self):
		self.assertEqual(
			translate([SOURCE]),
			[
				{
					"type": "source",
					"table": {"type": "table", "data_source": "Site DB", "table_name": "tabToDo"},
				}
			],
		)
		(source,) = translate([SOURCE], "Warehouse")
		self.assertEqual(source["table"]["data_source"], "Warehouse")

	def test_a_query_reference_is_a_stock_query_reference(self):
		ref = {"type": "query", "query_name": "q-1"}
		(source,) = translate([{"type": "source", "table": ref}])
		self.assertEqual(source["table"], {"type": "query", "workbook": "", "query_name": "q-1"})

	def test_filter_is_one_expression_filter(self):
		(_, flt) = run(
			{"type": "filter", "where": fn("and", fn("eq", col("status"), lit("Open")), lit(True))}
		)
		self.assertEqual(flt["type"], "filter")
		self.assertEqual(expression_of(flt), "((q['status'] == ibis.literal('Open')) & ibis.literal(True))")

	def test_select_of_plain_columns_is_one_select(self):
		(_, select) = run({"type": "select", "columns": named(name=col("name"), status=col("status"))})
		self.assertEqual(select, {"type": "select", "column_names": ["name", "status"]})

	def test_select_computes_then_selects_then_renames(self):
		ops = run(
			{
				"type": "select",
				"columns": named(
					name=col("name"), double_idx=fn("mul", col("idx"), lit(2)), other=col("status")
				),
			}
		)
		kinds = [op["type"] for op in ops[1:]]
		self.assertEqual(kinds, ["mutate", "mutate", "select", "rename", "rename"])
		keep = ops[3]["column_names"]
		self.assertEqual(keep[0], "name")
		self.assertEqual(
			[ops[4]["column"]["column_name"], ops[5]["column"]["column_name"]], [keep[1], keep[2]]
		)
		self.assertEqual([ops[4]["new_name"], ops[5]["new_name"]], ["double_idx", "other"])

	def test_summarize_plain_aggregates_use_stock_aggregations(self):
		ops = run(
			{
				"type": "summarize",
				"by": named(who=col("allocated_to")),
				"measures": named(
					s=fn("sum", col("idx")),
					lo=fn("min", col("idx")),
					hi=fn("max", col("idx")),
					d=fn("count_distinct", col("priority")),
				),
			}
		)
		self.assertEqual(len(ops), 2)
		self.assertEqual(
			ops[1],
			{
				"type": "summarize",
				"dimensions": [{"column_name": "allocated_to", "dimension_name": "who"}],
				"measures": [
					{"measure_name": "s", "column_name": "idx", "aggregation": "sum"},
					{"measure_name": "lo", "column_name": "idx", "aggregation": "min"},
					{"measure_name": "hi", "column_name": "idx", "aggregation": "max"},
					{"measure_name": "d", "column_name": "priority", "aggregation": "count_distinct"},
				],
			},
		)

	def test_count_counts_rows_and_avg_is_real(self):
		(_, summary) = run(
			{
				"type": "summarize",
				"by": [],
				"measures": named(n=fn("count"), c=fn("count", col("x")), a=fn("avg", col("amount"))),
			}
		)
		n, c, a = summary["measures"]
		self.assertEqual((expression_of(n), n["data_type"]), ("q.count()", "Integer"))
		self.assertEqual((expression_of(c), c["data_type"]), ("(q['x']).count()", "Integer"))
		self.assertEqual((expression_of(a), a["data_type"]), ("(q['amount']).mean()", "Decimal"))

	def test_computed_groups_and_aggregate_arguments_go_through_a_scratch_column(self):
		ops = run(
			{
				"type": "summarize",
				"by": named(month=fn("date_trunc", lit("month"), col("creation"))),
				"measures": named(t=fn("sum", fn("mul", col("a"), col("b")))),
			}
		)
		mutates = [op for op in ops if op["type"] == "mutate"]
		self.assertEqual(len(mutates), 2)
		summary = ops[-1]
		self.assertEqual(summary["dimensions"][0]["column_name"], mutates[0]["new_name"])
		self.assertEqual(summary["dimensions"][0]["dimension_name"], "month")
		self.assertEqual(summary["measures"][0]["column_name"], mutates[1]["new_name"])

	def test_div_of_aggregates_is_a_measure_per_aggregate_then_a_real_division(self):
		ops = run(
			{
				"type": "summarize",
				"by": named(who=col("allocated_to")),
				"measures": named(n=fn("count"), ratio=fn("div", fn("sum", col("idx")), fn("count"))),
			}
		)
		summary = ops[1]
		self.assertEqual([m["measure_name"] for m in summary["measures"]][0], "n")
		self.assertEqual(len(summary["measures"]), 3)
		self.assertEqual([op["type"] for op in ops[2:]], ["mutate", "select"])
		self.assertEqual(ops[2]["new_name"], "ratio")
		self.assertTrue(expression_of(ops[2]).endswith(".cast('float64')"))
		self.assertEqual(ops[3]["column_names"], ["who", "n", "ratio"])

	def test_div_and_avg_are_never_integer_or_decimal_valued(self):
		(_, flt) = run({"type": "filter", "where": fn("gt", fn("div", col("a"), col("b")), lit(1))})
		self.assertIn("(q['a'] / q['b']).cast('float64')", expression_of(flt))

	def test_arithmetic_promotes_to_real_by_operand_type(self):
		"""Where either side is floating the result is, decided when the query is built, not guessed here."""
		for name in ("add", "sub", "mul"):
			(_, flt) = run({"type": "filter", "where": fn("gt", fn(name, col("a"), col("b")), lit(1))})
			self.assertIn("is_floating()", expression_of(flt))
			self.assertIn(".cast('float64')", expression_of(flt))

	def test_order_by_makes_the_first_key_the_leading_one_and_is_the_last_step(self):
		ops = run(
			{
				"type": "order_by",
				"keys": [{"expr": col("a"), "desc": False}, {"expr": col("b"), "desc": True}],
			}
		)
		self.assertEqual(
			[op["type"] for op in ops[1:]], ["mutate", "mutate", "remove", "order_by", "order_by"]
		)
		(first, second, remove, order_second, order_first) = ops[1:]
		# the scratch reads raise on a missing column, then go before the sort
		self.assertEqual(remove["column_names"], [first["new_name"], second["new_name"]])
		# stock puts the last order_by first, so the last key is written first
		self.assertEqual((order_second["column"]["column_name"], order_second["direction"]), ("b", "desc"))
		self.assertEqual((order_first["column"]["column_name"], order_first["direction"]), ("a", "asc"))

	def test_order_by_a_computed_key_is_refused(self):
		with self.assertRaises(TranslateError):
			run({"type": "order_by", "keys": [{"expr": fn("abs", col("a")), "desc": False}]})

	def test_limit(self):
		self.assertEqual(run({"type": "limit", "n": 5})[1], {"type": "limit", "limit": 5})
		with self.assertRaises(TranslateError):
			run({"type": "limit", "n": MAX_LIMIT + 1})
		for n in (0, -1, True, "5", 1.5):
			with self.assertRaises(TranslateError):
				run({"type": "limit", "n": n})


def join_op(**over):
	op = {
		"type": "join",
		"table": "tabUser",
		"how": "left",
		"left_on": col("allocated_to"),
		"right_on": col("name"),
		"select": named(user_owner=col("owner"), full=col("full_name")),
	}
	return {**op, **over}


class Joins(unittest.TestCase):
	columns = staticmethod(lambda spec: ["name", "owner", "allocated_to", "status"])

	def test_a_join_without_the_left_columns_is_refused(self):
		with self.assertRaises(TranslateError) as caught:
			run(join_op(), columns_of=NO_COLUMNS)
		self.assertIn("columns", str(caught.exception))

	def test_clashing_left_columns_step_aside_for_the_join_and_return_after_it(self):
		ops = run(join_op(), columns_of=self.columns)[1:]
		kinds = [op["type"] for op in ops]
		self.assertEqual(
			kinds,
			[
				"mutate",
				"rename",
				"rename",
				"join",
				"mutate",
				"mutate",
				"remove",
				"rename",
				"rename",
				"rename",
				"rename",
			],
		)
		aside = {ops[1]["column"]["column_name"], ops[2]["column"]["column_name"]}
		self.assertEqual(aside, {"name", "owner"})  # the right side reads `name` and `owner`
		join = ops[3]
		self.assertEqual(join["join_type"], "left")
		self.assertEqual([c["column_name"] for c in join["select_columns"]], ["name", "owner", "full_name"])
		self.assertEqual(join["table"]["table_name"], "tabUser")
		restored = {(o["column"]["column_name"], o["new_name"]) for o in ops[7:9]}
		self.assertEqual({new for _, new in restored}, {"name", "owner"})
		self.assertEqual([o["new_name"] for o in ops[9:]], ["user_owner", "full"])

	def test_a_selected_name_that_is_already_a_column_is_refused(self):
		with self.assertRaises(TranslateError):
			run(join_op(select=named(owner=col("owner"))), columns_of=self.columns)

	def test_only_inner_and_left_joins(self):
		with self.assertRaises(TranslateError):
			run(join_op(how="full"), columns_of=self.columns)

	def test_the_scope_after_a_join_has_the_selected_names(self):
		ops = run(
			join_op(),
			{"type": "select", "columns": named(user_owner=col("user_owner"))},
			columns_of=self.columns,
		)
		self.assertEqual(ops[-1], {"type": "select", "column_names": ["user_owner"]})


class Expressions(unittest.TestCase):
	"""Each expression as text evaluates, under plain ibis, to the very expression the grammar compiles."""

	@classmethod
	def setUpClass(cls):
		import ibis

		cls.ibis = ibis
		cls.table = ibis.table(
			{
				"a": "int64",
				"b": "decimal(18, 6)",
				"c": "float64",
				"s": "string",
				"d": "date",
				"ts": "timestamp",
				"flag": "boolean",
			},
			name="t",
		)

	def check(self, node):
		import ibis

		from nakhoda.engine.expression import compile_expr, validate

		validate(node)
		text = expression_of(self._mutate(node))
		mine = evaluate(text, self.table)
		theirs = compile_expr(node, self.table)
		self.assertEqual(
			ibis.to_sql(self.table.select(x=mine)),
			ibis.to_sql(self.table.select(x=theirs)),
			f"{node}",
		)

	def _mutate(self, node):
		ops = run({"type": "select", "columns": named(x=node)})
		return next(op for op in ops if op["type"] == "mutate")

	def test_every_scalar_function_agrees_with_the_grammar(self):
		a, b, c, s, d, flag = col("a"), col("b"), col("c"), col("s"), col("d"), col("flag")
		cases = [
			fn("add", a, lit(1)),
			fn("sub", a, b),
			fn("mul", b, c),
			fn("mul", b, lit(1.5)),
			fn("div", a, b),
			fn("div", a, lit(2)),
			fn("eq", s, lit("x")),
			fn("ne", s, lit("x")),
			fn("gt", a, lit(3)),
			fn("gte", a, lit(3)),
			fn("lt", a, lit(3)),
			fn("lte", a, lit(3)),
			fn("in", s, lit("x"), lit("y")),
			fn("is_null", s),
			fn("is_not_null", s),
			fn("and", flag, fn("gt", a, lit(1)), fn("lt", a, lit(9))),
			fn("or", flag, fn("gt", a, lit(1))),
			fn("not", flag),
			fn("abs", fn("sub", a, lit(5))),
			fn("coalesce", s, lit("none")),
			fn("date", col("ts")),
			fn("date_trunc", lit("month"), d),
			fn("eq", s, lit(None)),
			fn("gt", a, lit(2.5)),
			fn("eq", flag, lit(True)),
			fn("eq", s, lit('it\'s "quoted"')),
			fn("gt", col("ts"), lit(datetime.datetime(2025, 1, 2, 3, 4, 5))),
		]
		for node in cases:
			with self.subTest(node=node):
				self.check(node)

	def test_a_date_literal(self):
		"""`ibis.date(...)` against the grammar's literal date: same value, maybe a different spelling."""
		import ibis

		ops = run({"type": "select", "columns": named(x=fn("gt", col("d"), lit(datetime.date(2025, 1, 2))))})
		text = expression_of(next(op for op in ops if op["type"] == "mutate"))
		mine = evaluate(text, self.table)
		self.assertTrue(mine.type().is_boolean())
		self.assertIn("MAKE_DATE(2025, 1, 2)", ibis.to_sql(self.table.select(x=mine)))

	def test_the_aggregate_texts_agree_with_the_grammar(self):
		import ibis

		from nakhoda.engine.expression import compile_expr

		t = self.table
		(_, summary) = run(
			{
				"type": "summarize",
				"by": [],
				"measures": named(n=fn("count"), c=fn("count", col("s")), m=fn("avg", col("b"))),
			}
		)
		n, c, m = summary["measures"]
		for measure, node in ((n, fn("count")), (c, fn("count", col("s"))), (m, fn("avg", col("b")))):
			mine = evaluate(expression_of(measure), t)
			mine = mine.cast({"Integer": "int64", "Decimal": "float64"}[measure["data_type"]])
			self.assertEqual(
				ibis.to_sql(t.aggregate(x=mine)), ibis.to_sql(t.aggregate(x=compile_expr(node, t))), node
			)


class Refusals(unittest.TestCase):
	def test_the_translator_writes_every_function_the_grammar_admits_and_nothing_else(self):
		from nakhoda.engine.expression import FUNCTIONS

		self.assertEqual(set(TRANSLATED_FUNCTIONS), set(FUNCTIONS))

	def test_insights_only_functions_are_refused_before_anything_is_translated(self):
		for name in ("if_else", "sum_if", "year", "distinct_count", "is_set", "to_usd", "now", "median"):
			with self.subTest(name=name):
				ops = [
					SOURCE,
					{"type": "filter", "where": fn("eq", col("a"), lit(1))},
					{"type": "select", "columns": named(x=fn(name, col("a")))},
				]
				with self.assertRaises(TranslateError) as caught:
					translate(ops)
				self.assertIn(name, str(caught.exception))
				self.assertIn("closed grammar", str(caught.exception))

	def test_a_function_hidden_in_an_argument_or_a_join_is_found(self):
		with self.assertRaises(TranslateError):
			run({"type": "filter", "where": fn("eq", col("a"), fn("year", col("d")))})
		with self.assertRaises(TranslateError):
			run(join_op(right_on=fn("lower", col("name"))), columns_of=lambda s: ["a"])

	def test_unknown_nodes_are_refused(self):
		bad_expressions = [
			{"and": [col("a"), col("b")]},
			{"col": 1},
			{"col": ""},
			{"col": "a", "lit": 1},
			{"lit": [1, 2]},
			{"lit": float("nan")},
			{},
			"a",
			fn("add", col("a")),
			fn("date_trunc", col("a"), col("b")),
			fn("date_trunc", lit("fortnight"), col("b")),
			fn("sum", col("a")),
		]
		for node in bad_expressions:
			with self.subTest(node=node), self.assertRaises(TranslateError):
				run({"type": "filter", "where": node})

	def test_unknown_operations_are_refused(self):
		for op in (
			{"type": "pivot"},
			{"type": "custom"},
			{"type": "sql"},
			{},
			{"type": ["x"]},
			"limit",
			None,
		):
			with self.subTest(op=op), self.assertRaises(TranslateError):
				run(op)

	def test_the_ml_operations_are_not_translated(self):
		for kind in ("forecast", "detect_anomalies", "segment", "score"):
			with self.subTest(kind=kind), self.assertRaises(TranslateError) as caught:
				run({"type": kind})
			self.assertIn(kind, str(caught.exception))

	def test_source_is_first_and_only(self):
		for ops in ([], [{"type": "limit", "n": 1}], [SOURCE, SOURCE], "x", None):
			with self.subTest(ops=ops), self.assertRaises(TranslateError):
				translate(ops)

	def test_a_filter_must_be_boolean_and_a_measure_must_aggregate(self):
		with self.assertRaises(TranslateError):
			run({"type": "filter", "where": fn("add", col("a"), lit(1))})
		with self.assertRaises(TranslateError):
			run({"type": "summarize", "by": [], "measures": named(x=col("a"))})
		with self.assertRaises(TranslateError):
			run({"type": "summarize", "by": [], "measures": named(x=fn("sum", fn("count")))})

	def test_names_stock_would_rewrite_are_refused(self):
		with self.assertRaises(TranslateError) as caught:
			run({"type": "select", "columns": named(**{"Total Sales": fn("add", col("a"), lit(1))})})
		self.assertIn("total_sales", str(caught.exception))
		# a measure's name is written by stock as given, so spaces and capitals are fine there
		run({"type": "summarize", "by": [], "measures": named(**{"Total Sales": fn("sum", col("a"))})})


@unittest.skipUnless(
	HAS_INSIGHTS and _available(), f"needs stock Insights and the DuckDB fixture at {FIXTURE}"
)
class GoldThroughStock(SiteTestCase):
	"""The forty gold questions: translated, built by stock Insights' own builder, run on DuckDB.

	Only the table lookup is replaced: `get_table_or_query` reads the fixture's
	tables instead of a data source, so every operation is stock's own code.
	"""

	@classmethod
	def setUpClass(cls):
		import duckdb
		import ibis

		from nakhoda.tests.gold_pipelines import PIPELINES
		from nakhoda.tests.semantic_bench.questions import Q

		super().setUpClass()
		cls.duck = duckdb.connect(str(FIXTURE), read_only=True)
		cls.con = ibis.duckdb.connect(str(FIXTURE), read_only=True)
		cls.pipelines = PIPELINES
		cls.questions = {q["id"]: q for q in Q}

	@classmethod
	def tearDownClass(cls):
		cls.duck.close()
		super().tearDownClass()

	def build(self, translated):
		from insights.insights.doctype.insights_data_source_v3.ibis_utils import IbisQueryBuilder

		from nakhoda.insights_bridge import _unsaved_query

		def tables(builder, table_args):
			self.assertEqual(table_args.type, "table")
			return self.con.table(table_args.table_name), set()

		query = _unsaved_query(translated, False)
		with (
			mock.patch.object(IbisQueryBuilder, "get_table_or_query", tables),
			mock.patch.object(IbisQueryBuilder, "check_trusted_code", lambda builder: None),
		):
			return IbisQueryBuilder(query).build()

	def test_translated_pipelines_match_the_gold_sql(self):
		failures = []
		for qid in sorted(self.questions):
			gold_sql = self.questions[qid]["sql"]
			gold = self.duck.execute(gold_sql).df()
			try:
				translated = translate(
					self.pipelines[qid], columns_of=lambda spec: list(self.con.table(spec).columns)
				)
				got = self.build(translated).to_pandas()
			except Exception as e:  # report every pipeline, not the first
				failures.append(f"{qid}: {type(e).__name__}: {e}")
				continue
			if list(gold.columns) != list(got.columns):
				failures.append(f"{qid}: columns {list(got.columns)} != gold {list(gold.columns)}")
				continue
			gold_rows, got_rows = _rows(gold), _rows(got)
			if "order by" not in gold_sql.lower():
				gold_rows, got_rows = sorted(gold_rows, key=repr), sorted(got_rows, key=repr)
			if gold_rows != got_rows:
				failures.append(f"{qid}: rows differ: {got_rows[:2]!r} != {gold_rows[:2]!r}")
		self.assertEqual(failures, [], "\n" + "\n".join(failures))


@unittest.skipUnless(HAS_INSIGHTS, "stock Frappe Insights is not importable")
class TranslatedRun(SiteTestCase):
	"""translate -> `run` on the site's own tables: ToDo (left) joined onto User, whose `owner` column clashes."""

	USERS = ["translate-one@example.com", "translate-two@example.com"]

	@classmethod
	def setUpClass(cls):
		import frappe

		super().setUpClass()
		for user in cls.USERS:
			_make_user(user, ["System Manager"])
		plan = [
			(0, "Open", "High"),
			(0, "Closed", "Low"),
			(0, "Open", "Medium"),
			(1, "Open", "High"),
			(1, "Closed", "High"),
		]
		for n, (who, status, priority) in enumerate(plan, start=1):
			todo = frappe.get_doc(
				{
					"doctype": "ToDo",
					"description": f"translate {n}",
					"allocated_to": cls.USERS[who],
					"status": status,
					"priority": priority,
				}
			).insert(ignore_permissions=True)
			# the row's owner is the assignee, not the Administrator who inserted it: User.owner is not
			frappe.db.set_value("ToDo", todo.name, {"owner": cls.USERS[who], "idx": n}, update_modified=False)
		commit_fixtures()

	@classmethod
	def tearDownClass(cls):
		drop_fixtures(cls.USERS)
		super().tearDownClass()

	def mine(self):
		return {"type": "filter", "where": fn("in", col("allocated_to"), *[lit(u) for u in self.USERS])}

	def todos(self):
		import frappe

		return frappe.get_all(
			"ToDo",
			filters={"allocated_to": ["in", self.USERS]},
			fields=["name", "owner", "allocated_to", "status", "priority", "idx"],
			order_by="idx asc",
		)

	def rows(self, *ops, **kwargs):
		import frappe

		from nakhoda import insights_bridge

		translated = translate([SOURCE, *ops], **kwargs)
		frame, _ = insights_bridge.run(translated, frappe.session.user)
		self.assertIsInstance(insights_bridge.narrowed(translated, frappe.session.user), bool)
		return frame

	def test_filter_select_order_limit(self):
		frame = self.rows(
			self.mine(),
			{"type": "filter", "where": fn("eq", col("status"), lit("Open"))},
			{
				"type": "select",
				"columns": named(name=col("name"), who=col("allocated_to"), priority=col("priority")),
			},
			{
				"type": "order_by",
				"keys": [{"expr": col("who"), "desc": True}, {"expr": col("name"), "desc": False}],
			},
			{"type": "limit", "n": 2},
		)
		expected = sorted((t for t in self.todos() if t.status == "Open"), key=lambda t: t.name)
		expected = sorted(expected, key=lambda t: t.allocated_to, reverse=True)[:2]
		self.assertEqual(list(frame.columns), ["name", "who", "priority"])
		self.assertEqual(
			frame.to_dict("records"),
			[{"name": t.name, "who": t.allocated_to, "priority": t.priority} for t in expected],
		)

	def test_summarize_with_count_avg_and_a_real_division(self):
		frame = self.rows(
			self.mine(),
			{
				"type": "summarize",
				"by": named(who=col("allocated_to")),
				"measures": named(
					n=fn("count"),
					kinds=fn("count_distinct", col("priority")),
					total=fn("sum", col("idx")),
					mean=fn("avg", col("idx")),
					per=fn("div", fn("sum", col("idx")), fn("count")),
				),
			},
			{"type": "order_by", "keys": [{"expr": col("who"), "desc": False}]},
		)
		self.assertEqual(list(frame.columns), ["who", "n", "kinds", "total", "mean", "per"])
		todos = self.todos()
		for row, user in zip(frame.to_dict("records"), sorted(self.USERS), strict=True):
			mine = [t for t in todos if t.allocated_to == user]
			self.assertEqual(row["who"], user)
			self.assertEqual(row["n"], len(mine))
			self.assertEqual(row["kinds"], len({t.priority for t in mine}))
			self.assertEqual(row["total"], sum(t.idx for t in mine))
			self.assertAlmostEqual(row["mean"], sum(t.idx for t in mine) / len(mine))
			self.assertAlmostEqual(row["per"], sum(t.idx for t in mine) / len(mine))

	def test_join_keeps_the_left_columns_the_right_side_shares_a_name_with(self):
		"""ToDo and User both have `name` and `owner`: the left ones survive, the right ones arrive under new names."""
		frame = self.rows(
			self.mine(),
			{
				"type": "join",
				"table": "tabUser",
				"how": "left",
				"left_on": col("allocated_to"),
				"right_on": col("name"),
				"select": named(user_owner=col("owner"), user_name=col("name"), full=col("full_name")),
			},
			{"type": "order_by", "keys": [{"expr": col("idx"), "desc": False}]},
		)
		self.assertEqual(list(frame.columns[-3:]), ["user_owner", "user_name", "full"])
		self.assertNotIn("nkx_k", " ".join(frame.columns))
		self.assertFalse([c for c in frame.columns if c.startswith("nkx_")])
		todos = self.todos()
		self.assertEqual(list(frame["name"]), [t.name for t in todos])
		self.assertEqual(
			list(frame["owner"]), [t.owner for t in todos], "the left owner must not be the right one"
		)
		self.assertEqual(list(frame["user_owner"]), ["Administrator"] * len(todos))
		self.assertEqual(list(frame["user_name"]), [t.allocated_to for t in todos])

	def test_list_queries_is_for_the_session_user_and_names_only(self):
		import frappe

		from nakhoda import insights_bridge

		for data_source in (None, "Site DB"):
			listed = insights_bridge.list_queries(frappe.session.user, data_source)
			self.assertIsInstance(listed, list)
			self.assertTrue(all(set(entry) == {"name", "title"} for entry in listed), listed)
		with self.assertRaises(frappe.PermissionError):
			insights_bridge.list_queries(self.USERS[0])


class QueriesListed(unittest.TestCase):
	def test_list_queries_signature(self):
		import inspect

		from nakhoda import insights_bridge

		params = inspect.signature(insights_bridge.list_queries).parameters
		self.assertEqual(list(params), ["user", "data_source", "limit"])
		self.assertEqual((params["data_source"].default, params["limit"].default), (None, 50))
