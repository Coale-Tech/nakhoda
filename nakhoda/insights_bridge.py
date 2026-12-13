# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The one door into stock Frappe Insights (ADR 0001, SPEC D1/D5/D6-B).

This is the only module in Nakhoda that imports `insights.*`; every import is
inside a function so Nakhoda still loads on a bench where Insights is absent
(`install.check_insights_version` is what refuses to install there).
`test_bridge_permissions.test_only_bridge_imports_insights` enforces both the
single door and that no other module names a stock v3 doctype.

`run` builds a query once through stock Insights and returns the rows with the
scope that same build recorded. It never builds twice and never runs as
anyone but the session user, so the answer is what Insights itself would show
that user.

Stock APIs used (stock Insights 3.51 export, `/tmp/ups/insights/insights`):

- `not_permitted.NotPermitted`, `not_permitted.forget_refusal`
- `permission_user.permission_user`
- `user_permissions.scope`
- `insights.doctype.insights_query_v3` document: `build`
- `insights.doctype.insights_data_source_v3.ibis_utils.execute_ibis_query`
- `insights.query_utils.source_tables`
- `insights.__version__`
"""

from __future__ import annotations

import datetime
import math

import frappe
from frappe.model.db_query import requires_owner_constraint

from nakhoda.engine.errors import GrammarError

QUERY = "Insights Query v3"
# Names a query nobody saved. Stock keys its in-flight set on `doc.name`, so it
# must be non-empty and must not collide with a stored query's name.
UNSAVED_QUERY_NAME = "nakhoda-bridge-unsaved"


def installed_version() -> str:
	"""The stock Insights app's own `__version__` (not pip metadata, which a switched checkout leaves stale)."""
	from insights import __version__

	return __version__


def _unsaved_query(operations: list, use_live_connection: bool):
	"""A query document made to run and thrown away, as `insights_chart_v3.get_query` makes one.

	Never inserted: the operations are the only copy, so there is nothing to
	share, rename or clean up, and no stored `run_as_owner` can apply to it.
	"""
	query = frappe.new_doc(QUERY)
	query.name = UNSAVED_QUERY_NAME
	query.title = UNSAVED_QUERY_NAME
	query.operations = frappe.as_json(operations)
	query.use_live_connection = int(use_live_connection)
	query.is_builder_query = 1
	return query


def _saved_query(name: str):
	query = frappe.get_doc(QUERY, name)
	query.check_permission("read")
	return query


def run(
	query_or_operations,
	user: str,
	cap: int | None = None,
	*,
	use_live_connection: bool = True,
):
	"""Run a query as `user`. Returns `(frame, scope)`.

	`query_or_operations` is a list of Insights operations (run unsaved) or the
	name of a stored `Insights Query v3` the user may read.

	`use_live_connection` defaults to True: the agent asks about the site's own
	tables, and a data-store read of one is empty until an import has run.

	`frame` is the pandas DataFrame stock Insights read, with at most `cap` rows
	(`None` reads all). `scope` is `user_permissions.scope(user)` read straight
	after the build that produced `frame`: `user_permissions` (which User
	Permissions narrowed it, with their documents) and `narrowed_by_permissions`,
	both absent when nothing narrowed it. It carries no count (D6-B).

	A table or permlevel column the user may not read raises Insights'
	`NotPermitted` (D5), never an empty frame, because a count over an empty
	frame would read as a false zero. Its message is taken out of the message
	log, so the caller shows the refusal (`.doctypes`, `.run_as`) itself. Any
	other error passes through untouched.

	The user must be the session user: rows follow `user` while Insights' table
	checks follow the session, so a mismatch would answer one user's question
	under another's authority. Never pass a client-supplied name.
	"""
	from insights.insights.doctype.insights_data_source_v3.ibis_utils import execute_ibis_query
	from insights.not_permitted import NotPermitted, forget_refusal
	from insights.permission_user import permission_user
	from insights.user_permissions import scope

	if not user or user != frappe.session.user:
		frappe.throw(frappe._("The bridge runs only as the signed-in user."), frappe.PermissionError)

	query = (
		_saved_query(query_or_operations)
		if isinstance(query_or_operations, str)
		else _unsaved_query(query_or_operations, use_live_connection)
	)

	try:
		with permission_user(user):
			# `build` clears the last build's scope record, then records this one's
			ibis_query = query.build()
			if cap is not None:
				ibis_query = ibis_query.limit(int(cap))
			# The scope is read after the rows, as stock's `api/authoring.py:132` does.
			# cache=False: the bridge keeps no result cache, so no key can omit the
			# permission user. Stock's own key is the compiled SQL, which holds the
			# row filter, but the bridge does not rely on that.
			frame, _ = execute_ibis_query(
				ibis_query,
				paginate=False,
				cache=False,
				# an unsaved query has no row to log against
				reference_name=query_or_operations if isinstance(query_or_operations, str) else None,
			)
			narrowing = scope(user)
	except NotPermitted as refusal:
		forget_refusal(refusal)
		raise
	return frame, narrowing


def _doctypes_read(query) -> set[str]:
	"""The site doctypes a query reads, through the queries it references."""
	from insights.insights.query_utils import source_tables

	doctypes: set[str] = set()
	for ref in source_tables(query.name, frappe.parse_json(query.operations)):
		doctype = (ref.get("table_name") or "").removeprefix("tab")
		if doctype and frappe.db.exists("DocType", doctype):
			doctypes.add(doctype)
	return doctypes


def _read_doctypes(doctype: str) -> list[str]:
	"""Where frappe checks read for `doctype`: its parents for a child table, itself otherwise."""
	if not frappe.get_meta(doctype).istable:
		return [doctype]
	from insights.insights.doctype.insights_table_v3.insights_table_v3 import get_parents

	return sorted(get_parents(doctype)) or [doctype]


def _role_narrows(doctype: str, user: str) -> bool:
	"""Whether the user's roles narrow `doctype` by owner, or a hook adds a row filter.

	shortcut: Server Script permission queries are not consulted (frappe's
	`get_server_script_map`), upgrade if a site relies on them.
	"""
	if requires_owner_constraint(frappe.permissions.get_role_permissions(doctype, user=user)):
		return True
	hooks = frappe.get_hooks("permission_query_conditions", {})
	for method in hooks.get(doctype, []) + hooks.get("*", []):
		if frappe.call(frappe.get_attr(method), user, doctype=doctype):
			return True
	return False


def narrowed(query_or_operations, user: str) -> bool:
	"""Whether `user`'s role may narrow the rows `run` returns, for the UI's "may be narrowed by your role".

	Stock marks a narrowing only for User Permissions and Table Restrictions,
	never for a role's `if_owner` or a `permission_query_conditions` hook, so the
	bridge reports those itself. It says "may": it reads the permission setup of
	the doctypes the query reads, not the rows, so it carries no count (D6-B)
	and runs no query.
	"""
	query = (
		_saved_query(query_or_operations)
		if isinstance(query_or_operations, str)
		else _unsaved_query(query_or_operations, False)
	)
	return any(
		_role_narrows(read, user) for doctype in _doctypes_read(query) for read in _read_doctypes(doctype)
	)


def list_queries(user: str, data_source: str | None = None, limit: int = 50) -> list[dict]:
	"""The stored Insights queries `user` may read, newest first: `[{"name", "title"}]`.

	`frappe.get_list` as `user`, so stock's permission query for the doctype
	decides which rows exist for them. `data_source` keeps the queries that read
	that source (directly or through another query, as `source_tables` follows).
	Like `run`, only for the signed-in user.
	"""
	if not user or user != frappe.session.user:
		frappe.throw(frappe._("The bridge runs only as the signed-in user."), frappe.PermissionError)

	limit = max(1, int(limit))
	if not data_source:
		rows = frappe.get_list(
			QUERY, fields=["name", "title"], order_by="modified desc", limit=limit, user=user
		)
		return [{"name": row.name, "title": row.title} for row in rows]

	from insights.insights.query_utils import source_tables

	found = []
	start = 0
	page = 200
	while len(found) < limit:
		rows = frappe.get_list(
			QUERY,
			fields=["name", "title", "operations"],
			order_by="modified desc",
			limit_start=start,
			limit=page,
			user=user,
		)
		for row in rows:
			operations = frappe.parse_json(row.operations or "[]")
			if any(ref.get("data_source") == data_source for ref in source_tables(row.name, operations)):
				found.append({"name": row.name, "title": row.title})
				if len(found) == limit:
					break
		if len(rows) < page:
			break
		start += page
	return found


# ----------------------------------------------------------------------------
# translate: Nakhoda's closed grammar -> stock Insights Query v3 operations
# ----------------------------------------------------------------------------

SITE_DB = "Site DB"
# A stock `limit` is clamped to this (`ibis_utils.apply_limit`); a larger Nakhoda
# limit would silently return fewer rows, so it is refused instead.
MAX_LIMIT = 1_000_000
HIDDEN = "nkx_"

_AGGREGATES = frozenset({"count", "count_distinct", "sum", "avg", "min", "max"})
_BINARY = {
	"add": "+",
	"sub": "-",
	"mul": "*",
	"eq": "==",
	"ne": "!=",
	"gt": ">",
	"gte": ">=",
	"lt": "<",
	"lte": "<=",
}
_BOOLEAN = frozenset(
	{"eq", "ne", "gt", "gte", "lt", "lte", "in", "is_null", "is_not_null", "and", "or", "not"}
)
_TRUNC_UNITS = ("year", "quarter", "month", "week", "day", "hour", "minute", "second")
#: every function this translator can write. A test pins it to the grammar's
#: registry, so a function added to the grammar cannot ship untranslated.
TRANSLATED_FUNCTIONS = (
	_AGGREGATES
	| set(_BINARY)
	| {"div", "in", "is_null", "is_not_null", "and", "or", "not", "abs", "coalesce", "date", "date_trunc"}
)
_ML_OPERATIONS = frozenset({"forecast", "detect_anomalies", "segment", "score"})


class TranslateError(GrammarError):
	"""The operations are not something stock Insights operations can express (or are malformed)."""


def _sanitize(name: str) -> str:
	"""`ibis_utils.sanitize_name`: what stock does to the name of a mutated or renamed column."""
	table = str.maketrans({" ": "_", "-": "_", ".": "_", "/": "_", "(": "_", ")": "_"})
	return name.strip().translate(table).lower()


def _keep_name(name: str, path: str) -> str:
	if _sanitize(name) != name:
		raise TranslateError(
			f"{path}: column name {name!r} cannot be kept, stock Insights would write it "
			f"{_sanitize(name)!r} (it lowercases and replaces spaces and punctuation). Use a name like that."
		)
	return name


def _literal(value, path: str) -> str:
	if isinstance(value, datetime.datetime):
		return f"ibis.timestamp({value.isoformat()!r})"
	if isinstance(value, datetime.date):
		return f"ibis.date({value.isoformat()!r})"
	if isinstance(value, float) and not math.isfinite(value):
		raise TranslateError(f"{path}: {value!r} is not a value stock Insights can read")
	if value is None or isinstance(value, str | int | float | bool):
		return f"ibis.literal({value!r})"
	raise TranslateError(f"{path}: lit must be a JSON scalar, got {type(value).__name__}")


def _arity(name: str, count: int, path: str) -> None:
	from nakhoda.engine.expression import FUNCTIONS

	fn = FUNCTIONS[name]
	if count < fn.min_args or (fn.max_args is not None and count > fn.max_args):
		raise TranslateError(f"{path}: {name}() does not take {count} argument(s)")


#: promoted arithmetic reads each operand more than once, so nesting grows the text quickly
_MAX_EXPRESSION = 20_000


def _scalar(node, table: str, path: str = "expr", before: str = "", after: str = "") -> str:
	"""An expression node as one Insights expression, between `before` and `after`.

	`table` is the name the column is read from: `q` for the query being built,
	`t2` for the right side of a join. Every compound is parenthesised, so the
	text never depends on Python's precedence. Insights' sandbox allows neither
	`lambda` nor, without server scripts, statements, so it is always one expression.
	"""
	text = before + _emit(node, table, path) + after
	if len(text) > _MAX_EXPRESSION:
		raise TranslateError(
			f"{path}: the expression is {len(text)} characters once arithmetic is promoted to real; "
			"nest fewer additions, subtractions and multiplications"
		)
	return text


def _emit(node, table: str, path: str) -> str:
	if not isinstance(node, dict):
		raise TranslateError(f"{path}: expected an object, got {type(node).__name__}")
	kinds = {"col", "lit", "fn"} & set(node)
	if len(kinds) != 1:
		raise TranslateError(f"{path}: expected exactly one of col/lit/fn, got {sorted(node) or 'nothing'}")

	if "col" in node:
		if not isinstance(node["col"], str) or not node["col"]:
			raise TranslateError(f"{path}: col must be a non-empty string")
		return f"{table}[{node['col']!r}]"
	if "lit" in node:
		return _literal(node["lit"], path)

	name = node["fn"]
	if name not in TRANSLATED_FUNCTIONS:
		raise TranslateError(f"{path}: unknown function {name!r}; it is not in the closed grammar")
	if name in _AGGREGATES:
		raise TranslateError(f"{path}: {name}() collapses rows, it is only a summarize measure")
	args = node.get("args") or []
	if not isinstance(args, list):
		raise TranslateError(f"{path}: args must be a list")
	_arity(name, len(args), path)

	texts = [_emit(arg, table, f"{path}.args[{i}]") for i, arg in enumerate(args)]

	if name in ("add", "sub", "mul"):
		# the grammar's numeric promotion, decided by the operand types when the query is built:
		# where either side is floating, so is the result (ibis calls decimal x float a decimal)
		x, y = texts
		out = f"({x} {_BINARY[name]} {y})"
		return (
			f"({out}.cast('float64') if ({x}.type().is_floating() or {y}.type().is_floating()) "
			f"and not {out}.type().is_floating() else {out})"
		)
	if name in _BINARY:
		return f"({texts[0]} {_BINARY[name]} {texts[1]})"
	if name == "div":
		return f"({texts[0]} / {texts[1]}).cast('float64')"
	if name == "in":
		return f"({texts[0]}).isin([{', '.join(texts[1:])}])"
	if name == "is_null":
		return f"({texts[0]}).isnull()"
	if name == "is_not_null":
		return f"({texts[0]}).notnull()"
	if name in ("and", "or"):
		return "(" + f" {'&' if name == 'and' else '|'} ".join(texts) + ")"
	if name == "not":
		return f"(~{texts[0]})"
	if name == "abs":
		return f"({texts[0]}).abs()"
	if name == "coalesce":
		return f"ibis.coalesce({', '.join(texts)})"
	if name == "date":
		return f"({texts[0]}).cast('date')"
	# date_trunc(unit, value): the unit is a literal
	unit = args[0].get("lit") if isinstance(args[0], dict) else None
	if unit not in _TRUNC_UNITS:
		raise TranslateError(f"{path}: date_trunc() unit must be a literal, one of {list(_TRUNC_UNITS)}")
	return f"({texts[1]}).truncate({unit!r})"


def _has_aggregate(node) -> bool:
	if not isinstance(node, dict) or "fn" not in node:
		return False
	return node["fn"] in _AGGREGATES or any(_has_aggregate(arg) for arg in node.get("args") or [])


def _columns_in(node, found: list[str]) -> list[str]:
	if isinstance(node, dict):
		if isinstance(node.get("col"), str) and node["col"] not in found:
			found.append(node["col"])
		for arg in node.get("args") or []:
			_columns_in(arg, found)
	return found


def _refuse_unknown_functions(node, path: str = "operations") -> None:
	"""Before anything is translated: every function named anywhere is one the grammar admits.

	Stock Insights' own functions (`if_else`, `sum_if`, `year`, ...) would run
	if passed through, which is how a closed grammar stops being closed.
	"""
	if isinstance(node, dict):
		if "fn" in node and node["fn"] not in TRANSLATED_FUNCTIONS:
			raise TranslateError(
				f"{path}: function {node['fn']!r} is not in the closed grammar "
				f"(Insights-only functions are not admitted); admitted: {sorted(TRANSLATED_FUNCTIONS)}"
			)
		for key, value in node.items():
			_refuse_unknown_functions(value, f"{path}.{key}")
	elif isinstance(node, list):
		for i, value in enumerate(node):
			_refuse_unknown_functions(value, f"{path}[{i}]")


def _site_columns(spec) -> list[str] | None:
	"""The columns of a site DocType's table, or None where they cannot be known here."""
	if not isinstance(spec, str) or not spec.startswith("tab"):
		return None
	if not getattr(frappe.local, "db", None) or not frappe.db.exists("DocType", spec[3:]):
		return None
	return list(frappe.get_meta(spec[3:]).get_valid_columns())


def _expression(text: str) -> dict:
	return {"type": "expression", "expression": text}


def _mutate(name: str, text: str) -> dict:
	return {"type": "mutate", "new_name": name, "expression": _expression(text), "data_type": "Auto"}


def _rename(old: str, new: str) -> dict:
	return {"type": "rename", "column": {"column_name": old}, "new_name": new}


def _remove(names: list[str]) -> dict:
	return {"type": "remove", "column_names": list(names)}


class _Pipeline:
	"""One translation: the operations written so far and the columns in scope.

	`columns` is the scope after the last operation, or None where it cannot be
	known (a stored query, a table the site has no DocType for). Only a join
	needs it.
	"""

	def __init__(self, data_source: str | None, columns_of):
		self.data_source = data_source or SITE_DB
		self.columns_of = columns_of
		self.out: list[dict] = []
		self.columns: list[str] | None = None
		self._n = 0

	def hidden(self, kind: str) -> str:
		"""A scratch column name: lowercase, so stock keeps it as written, and not in scope."""
		while True:
			self._n += 1
			name = f"{HIDDEN}{kind}{self._n}"
			if not self.columns or name not in self.columns:
				return name

	def table(self, spec, path: str) -> dict:
		if isinstance(spec, str) and spec:
			return {"type": "table", "data_source": self.data_source, "table_name": spec}
		if isinstance(spec, dict) and spec.get("type") == "query" and spec.get("query_name"):
			return {"type": "query", "workbook": "", "query_name": spec["query_name"]}
		raise TranslateError(f"{path}: a table is a name or {{'type': 'query', 'query_name': ...}}")

	def named(self, entry, path: str) -> tuple[str, dict]:
		if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
			raise TranslateError(f"{path}: expected {{'name': ..., 'expr': ...}}")
		return entry["name"], entry.get("expr")

	def apply(self, index: int, op) -> None:
		path = f"operations[{index}]"
		kind = op.get("type") if isinstance(op, dict) else None
		if not isinstance(kind, str):
			raise TranslateError(f"{path}: an operation is an object with a `type`")
		if (kind == "source") != (index == 0):
			raise TranslateError(f"{path}: `source` must be the first operation, and the only one")
		if kind in _ML_OPERATIONS:
			raise TranslateError(
				f"{path}: {kind} is not a query operation; run it on the rows the earlier operations return"
			)
		handler = getattr(self, f"_{kind}", None) if kind in _HANDLED else None
		if handler is None:
			raise TranslateError(f"{path}: unknown operation {kind!r}")
		handler(op, path)

	def _source(self, op, path):
		spec = op.get("table")
		self.out.append({"type": "source", "table": self.table(spec, f"{path}.table")})
		if isinstance(spec, str) and self.data_source != SITE_DB:
			self.columns = None
		else:
			self.columns = self.columns_of(spec) if self.columns_of else None

	def _filter(self, op, path):
		where = op.get("where")
		text = _scalar(where, "q", f"{path}.where")
		boolean = "col" in where or isinstance(where.get("lit"), bool) or where.get("fn") in _BOOLEAN
		if not boolean:
			raise TranslateError(f"{path}.where: a filter takes a boolean expression")
		self.out.append({"type": "filter", "expression": _expression(text)})

	def _select(self, op, path):
		columns = [self.named(c, f"{path}.columns[{i}]") for i, c in enumerate(op.get("columns") or [])]
		if not columns:
			raise TranslateError(f"{path}: select takes at least one column")
		keep, renames = [], []
		for i, (name, expr) in enumerate(columns):
			if isinstance(expr, dict) and expr.get("col") == name:
				keep.append(name)
				continue
			text = _scalar(expr, "q", f"{path}.columns[{i}].expr")
			scratch = self.hidden("c")
			self.out.append(_mutate(scratch, text))
			keep.append(scratch)
			renames.append((scratch, _keep_name(name, f"{path}.columns[{i}]")))
		self.out.append({"type": "select", "column_names": keep})
		self.out.extend(_rename(scratch, name) for scratch, name in renames)
		self.columns = [name for name, _ in columns]

	def _summarize(self, op, path):
		before, dimensions, measures, composites = [], [], [], []
		for i, entry in enumerate(op.get("by") or []):
			name, expr = self.named(entry, f"{path}.by[{i}]")
			if isinstance(expr, dict) and isinstance(expr.get("col"), str):
				dimensions.append({"column_name": expr["col"], "dimension_name": name})
				continue
			text = _scalar(expr, "q", f"{path}.by[{i}].expr")
			scratch = self.hidden("d")
			before.append(_mutate(scratch, text))
			dimensions.append({"column_name": scratch, "dimension_name": name})

		listed = op.get("measures") or []
		if not listed:
			raise TranslateError(f"{path}: summarize takes at least one measure")
		for i, entry in enumerate(listed):
			name, expr = self.named(entry, f"{path}.measures[{i}]")
			where = f"{path}.measures[{i}].expr"
			if isinstance(expr, dict) and expr.get("fn") in _AGGREGATES:
				measures.append(self.measure(name, expr, before, where))
			elif _has_aggregate(expr):
				# an expression over aggregates: each aggregate is a measure of its own, the
				# expression is written over their results afterwards
				lifted = self.lift(expr, measures, before, where)
				text = _scalar(lifted, "q", where)
				composites.append((_keep_name(name, where), text))
			else:
				raise TranslateError(f"{where}: a measure must aggregate")

		self.out.extend(before)
		self.out.append({"type": "summarize", "measures": measures, "dimensions": dimensions})
		names = [d["dimension_name"] for d in dimensions] + [
			entry["name"] for entry in listed if isinstance(entry, dict)
		]
		if composites:
			self.out.extend(_mutate(name, text) for name, text in composites)
			self.out.append({"type": "select", "column_names": names})
		self.columns = names

	def lift(self, node, measures: list, before: list, path: str):
		if not isinstance(node, dict) or "fn" not in node:
			return node
		if node["fn"] in _AGGREGATES:
			scratch = self.hidden("m")
			measures.append(self.measure(scratch, node, before, path))
			return {"col": scratch}
		return {
			"fn": node["fn"],
			"args": [self.lift(a, measures, before, path) for a in node.get("args") or []],
		}

	def measure(self, name: str, node: dict, before: list, path: str) -> dict:
		"""One aggregate as a stock measure.

		A plain column goes through stock's own aggregation where that keeps the
		grammar's types. `count()` counts rows (stock's would count the first
		column's non-nulls) and `avg` is cast real, so those two are expressions.
		"""
		fn = node["fn"]
		args = node.get("args") or []
		_arity(fn, len(args), path)
		if fn == "count" and not args:
			return {"measure_name": name, "expression": _expression("q.count()"), "data_type": "Integer"}
		if _has_aggregate(args[0]):
			raise TranslateError(f"{path}: {fn}() cannot take another aggregate")
		if fn in ("count", "avg"):
			call = ".count()" if fn == "count" else ".mean()"
			text = _scalar(args[0], "q", f"{path}.args[0]", "(", f"){call}")
			return {
				"measure_name": name,
				"expression": _expression(text),
				"data_type": "Integer" if fn == "count" else "Decimal",
			}
		if isinstance(args[0], dict) and isinstance(args[0].get("col"), str):
			column = args[0]["col"]
		else:
			text = _scalar(args[0], "q", f"{path}.args[0]")
			column = self.hidden("a")
			before.append(_mutate(column, text))
		return {"measure_name": name, "column_name": column, "aggregation": fn}

	def _order_by(self, op, path):
		keys = op.get("keys") or []
		if not keys:
			raise TranslateError(f"{path}: order_by takes at least one key")
		names: list[tuple[str, bool]] = []
		for i, key in enumerate(keys):
			if not isinstance(key, dict):
				raise TranslateError(f"{path}.keys[{i}]: expected {{'expr': ..., 'desc': ...}}")
			expr = key.get("expr")
			if not isinstance(expr, dict) or set(expr) != {"col"} or not isinstance(expr["col"], str):
				# an ORDER BY in a derived table is dropped by MariaDB, and a scratch column needs a
				# projection after the sort to take it away, so the sort would not be the last step
				raise TranslateError(
					f"{path}.keys[{i}]: stock Insights can order only by a column, "
					"so select the computed key as a column first"
				)
			names.append((expr["col"], bool(key.get("desc"))))
		# stock skips an order by a column that is not there. Reading each one into a scratch
		# column first raises instead, and the scratch columns are gone before the sort.
		scratch = []
		for name, _ in names:
			hidden = self.hidden("o")
			self.out.append(_mutate(hidden, f"q[{name!r}]"))
			scratch.append(hidden)
		self.out.append(_remove(scratch))
		# a later stock order_by becomes the leading key and the earlier ones follow it
		for name, desc in reversed(names):
			self.out.append(
				{"type": "order_by", "column": {"column_name": name}, "direction": "desc" if desc else "asc"}
			)

	def _limit(self, op, path):
		n = op.get("n")
		if isinstance(n, bool) or not isinstance(n, int) or n < 1:
			raise TranslateError(f"{path}: limit must be a positive integer")
		if n > MAX_LIMIT:
			raise TranslateError(f"{path}: stock Insights returns at most {MAX_LIMIT} rows, not {n}")
		self.out.append({"type": "limit", "limit": n})

	def _join(self, op, path):
		if self.columns is None:
			raise TranslateError(
				f"{path}: a join needs the columns of what it joins onto, and they are not known here. "
				"Pass `columns_of` to `translate`."
			)
		how = op.get("how", "inner")
		if how not in ("inner", "left"):
			raise TranslateError(f"{path}: join `how` is inner or left, not {how!r}")
		table = self.table(op.get("table"), f"{path}.table")
		selected = [self.named(c, f"{path}.select[{i}]") for i, c in enumerate(op.get("select") or [])]
		names = [name for name, _ in selected]
		clash = {name for name in names if name in set(self.columns)} | {
			n for n in names if names.count(n) > 1
		}
		if clash:
			# the engine's own refusal, so a caller that handles it handles this one
			raise TranslateError(
				f"{path}: {sorted(clash)} already in scope. Name the joined column something else - "
				"this pipeline does not merge namespaces."
			)
		for name in names:
			_keep_name(name, path)

		right_on = op.get("right_on")
		needed = _columns_in(right_on, [])
		for _, expr in selected:
			_columns_in(expr, needed)
		if not needed:
			raise TranslateError(f"{path}: a join reads at least one column of its right table")

		# stock prefixes a right column that shares a name with a left one, under a name that
		# depends on the table. Moving the left column aside for the join keeps every name
		# the grammar's expressions use, and puts the left column back afterwards.
		left_text = _scalar(op.get("left_on"), "q", f"{path}.left_on")
		key = self.hidden("k")
		self.out.append(_mutate(key, left_text))
		aside = []
		for column in self.columns:
			if column in needed:
				_keep_name(column, f"{path} (left column)")
				moved = self.hidden("l")
				self.out.append(_rename(column, moved))
				aside.append((moved, column))
		self.out.append(
			{
				"type": "join",
				"table": table,
				"join_type": how,
				"select_columns": [{"column_name": column} for column in needed],
				"join_condition": {
					"join_expression": _expression(
						_scalar(right_on, "t2", f"{path}.right_on", f"(t1[{key!r}] == ", ")")
					)
				},
			}
		)
		scratch = []
		for i, (name, expr) in enumerate(selected):
			text = _scalar(expr, "q", f"{path}.select[{i}].expr")
			column = self.hidden("s")
			self.out.append(_mutate(column, text))
			scratch.append((column, name))
		self.out.append(_remove([key, *needed]))
		self.out.extend(_rename(moved, column) for moved, column in aside)
		self.out.extend(_rename(column, name) for column, name in scratch)
		self.columns = [*self.columns, *(name for name, _ in selected)]


_HANDLED = frozenset({"source", "filter", "select", "summarize", "order_by", "limit", "join"})


def translate(operations: list, data_source: str | None = None, *, columns_of=_site_columns) -> list[dict]:
	"""Nakhoda's operations as stock Insights Query v3 operations, for `run` and `narrowed`.

	Pure text-to-text: nothing is built or read (except a site's DocType columns,
	for a join). A function outside the grammar, an unknown node, an operation
	that is not SQL (forecast, detect_anomalies, segment, score) or anything
	the stock format cannot express raises `TranslateError`, before any
	operation is written. `data_source` names the Insights data source of table
	sources (default: the site). `columns_of(table) -> list[str] | None` tells a
	join which columns the left side has.

	`avg` and `div` stay real-valued (cast to float64) and `count()` counts rows.
	"""
	if not isinstance(operations, list) or not operations:
		raise TranslateError("operations: expected a non-empty list")
	_refuse_unknown_functions(operations)
	pipeline = _Pipeline(data_source, columns_of)
	for index, op in enumerate(operations):
		pipeline.apply(index, op)
	return pipeline.out
