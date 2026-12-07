# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""No cache in the intelligence code can hand one user another user's rows.

SPEC test table, `test_no_global_cache` (and the cache findings in the Permission rules).
The fork had two leaks: a Redis compiled-SQL key built from `str(expr)`, which ibis cuts at
80 characters, so two restricted users could share a key; and a dashboard cache with no user
in the key, warmed daily as Administrator.

Static half (bare interpreter): every `frappe.cache` call in `nakhoda/intelligence` and
`nakhoda/api/intelligence` is keyed by something derived from `utils._scoped` (user plus
permission hash) or `frappe.session.user`; the two registry hashes are the only fixed names
and their fields are scoped; the only `functools` cache and the only module-level dict are
the reviewed ones; in-process memos on `frappe.local` read the session user; the compiled-SQL
memo is keyed on `expr.op()`. A missing `nakhoda/api/intelligence` scans as empty.

Site half (scratch site, `bench --site nk.localhost run-tests --app nakhoda --module
nakhoda.tests.test_no_global_cache`): two Company+Territory users whose permission queries
share an 80-character prefix read different rows, with Redis warm.
"""

from __future__ import annotations

import ast
import unittest
from collections.abc import Iterator
from pathlib import Path

from nakhoda.tests import restricted_fixture as fx
from nakhoda.tests import source_scan as scan

try:  # frappe >=16
	from frappe.tests import IntegrationTestCase as SiteTestCase
except ImportError:  # frappe 15
	from frappe.tests.utils import FrappeTestCase as SiteTestCase

UTILS = "nakhoda.intelligence.utils"
IBIS = "nakhoda.intelligence.ibis_source"

#: Methods whose first argument is the key.
KEYED = {"get_value", "set_value", "delete_value", "get", "set", "delete", "exists", "expire", "incr", "ttl"}
#: Hash methods: first argument names the hash, second is the field.
HASH_FIELD = {"hget", "hset", "hdel", "hexists", "hincrby"}
#: Hash methods that touch the whole hash: only a registry name is acceptable.
HASH_WHOLE = {"hgetall", "hkeys", "hvals", "hlen"}
#: The fixed names. Both are registries whose every field is a `_scoped` key.
REGISTRY_NAMES = {"_DEMAND_KEY", "_ATTEMPT_KEY"}

#: Parameters that are scoped by construction, because every caller below is checked to pass a
#: scoped expression (see `test_callers_of_prescoped_functions_pass_scoped_keys`).
PRESCOPED: dict[tuple[str, str], set[str]] = {
	(UTILS, "_flag_recompute"): {"key"},
	(UTILS, "_ensure_compute"): {"key"},
	(UTILS, "_enqueue_current_request"): {"key"},
	(UTILS, "enqueue_dashboard_compute"): {"key"},
	(UTILS, "_record_demand"): {"key"},
	(UTILS, "_record_attempt"): {"key"},
	(UTILS, "_record_failure"): {"key"},
	(UTILS, "_clear_attempt"): {"key"},
	(UTILS, "compute_dashboard"): {"key"},
	# fields read back out of the demand registry, whose fields were written scoped
	(UTILS, "refresh_dashboard_caches"): {"field", "stale"},
	(UTILS, "warm_all"): {"field"},
}

#: Reviewed in-process memos that are not keyed by user, and why that is safe.
ALLOWED_FUNCTOOLS = {
	(IBIS, "_plain_equality_compiler"): "no arguments: one compiler class, no data",
}
ALLOWED_MODULE_DICTS = {
	(IBIS, "_SCHEMAS"): "table column schemas (names and types), never rows",
}

#: `frappe.local` memos that hold user-dependent data: their key must include the session user.
USER_KEYED_MEMOS = {
	"nakhoda_ml_tables",
	"nakhoda_gl_ledger",
	"nakhoda_gp_line_cache",
	"insights_ml_permissions",
}

FUNCTOOLS_CACHES = {"cache", "functools.cache", "lru_cache", "functools.lru_cache", "cached_property"}


# --- AST helpers ------------------------------------------------------------------------


def _functions(tree: ast.AST) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
	for node in ast.walk(tree):
		if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
			yield node


def _calls_in(fn: ast.AST) -> Iterator[ast.Call]:
	return (n for n in ast.walk(fn) if isinstance(n, ast.Call))


def _is_scoped(expr: ast.AST, fn, module: str, _seen: frozenset[str] = frozenset()) -> bool:
	"""Whether the value of `expr` carries the user: a `_scoped(...)` result, `frappe.session.user`,
	a `_permission_hash`, a local assigned from one of those, or a reviewed pre-scoped parameter."""
	for node in ast.walk(expr):
		if isinstance(node, ast.Call) and scan.dotted(node.func) in {"_scoped", "_permission_hash"}:
			return True
		if isinstance(node, ast.Attribute) and scan.dotted(node) == "frappe.session.user":
			return True
	if isinstance(expr, ast.Name):
		name = expr.id
		if name in _seen:
			return False
		if name in PRESCOPED.get((module, fn.name), set()):
			return True
		for stmt in ast.walk(fn):
			if isinstance(stmt, ast.Assign) and any(
				isinstance(t, ast.Name) and t.id == name for t in stmt.targets
			):
				if _is_scoped(stmt.value, fn, module, _seen | {name}):
					return True
	return False


def _cache_receiver(call: ast.Call) -> str | None:
	"""The cache method name if `call` is `frappe.cache.<m>(...)` or `frappe.cache().<m>(...)`."""
	func = call.func
	if not isinstance(func, ast.Attribute):
		return None
	owner = func.value
	if scan.dotted(owner) == "frappe.cache":
		return func.attr
	if isinstance(owner, ast.Call) and scan.dotted(owner.func) == "frappe.cache":
		return func.attr
	return None


def cache_findings(source: str, module: str) -> list[str]:
	"""Every `frappe.cache` call in `source` whose key is not provably per-user, as strings."""
	tree = ast.parse(source)
	findings = []
	for fn in _functions(tree):
		for call in _calls_in(fn):
			method = _cache_receiver(call)
			if method is None:
				continue
			where = f"{module}.{fn.name}:{call.lineno} frappe.cache.{method}"
			if method in HASH_WHOLE:
				arg = call.args[0] if call.args else None
				if not (isinstance(arg, ast.Name) and arg.id in REGISTRY_NAMES):
					findings.append(f"{where}: whole-hash read of an unreviewed hash")
			elif method in HASH_FIELD:
				name, field = (call.args + [None, None])[:2]
				if not (isinstance(name, ast.Name) and name.id in REGISTRY_NAMES):
					findings.append(f"{where}: hash is not a reviewed registry")
				if field is None or not _is_scoped(field, fn, module):
					findings.append(f"{where}: field does not carry the user")
			elif method in KEYED:
				key = call.args[0] if call.args else None
				if key is None or not _is_scoped(key, fn, module):
					findings.append(f"{where}: key does not carry the user")
			else:
				findings.append(f"{where}: unreviewed cache method")
	return findings


def _intelligence_files() -> list[Path]:
	return scan.python_files(*scan.INTELLIGENCE_DIRS)


# --- static half ------------------------------------------------------------------------


class CacheKeysCarryTheUser(unittest.TestCase):
	def test_every_cache_key_is_per_user(self):
		findings = []
		for path in _intelligence_files():
			findings += cache_findings(path.read_text(encoding="utf-8"), scan.module_name(path))
		self.assertEqual(findings, [])

	def test_the_registry_names_are_module_constants_in_utils(self):
		tree = ast.parse((scan.PACKAGE / "intelligence" / "utils.py").read_text(encoding="utf-8"))
		consts = {
			t.id: n.value.value
			for n in tree.body
			if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
			for t in n.targets
			if isinstance(t, ast.Name)
		}
		for name in REGISTRY_NAMES:
			self.assertIn(name, consts)
			self.assertTrue(str(consts[name]).startswith("nakhoda_ml_"), consts[name])

	def test_the_checker_flags_a_global_key(self):
		bad = (
			"import frappe\n"
			"def a(cache_key):\n"
			"    return frappe.cache.get_value(cache_key)\n"
			"def b(key, v):\n"
			"    frappe.cache().set_value('dash', v)\n"
			"def c():\n"
			"    frappe.cache.hset('other', 'f', 1)\n"
			"def d():\n"
			"    frappe.cache.keys('*')\n"
		)
		found = cache_findings(bad, "m")
		self.assertEqual(len(found), 5, found)  # a, b, c (hash + field), d

	def test_the_checker_accepts_user_scoped_keys(self):
		good = (
			"import frappe\n"
			"def a(cache_key):\n"
			"    key = _scoped(cache_key)\n"
			"    return frappe.cache.get_value(key)\n"
			"def b(v):\n"
			"    frappe.cache.set_value(f'x::{frappe.session.user}', v)\n"
			"def c(k):\n"
			"    frappe.cache.hset(_DEMAND_KEY, _scoped(k), 1)\n"
		)
		self.assertEqual(cache_findings(good, "m"), [])

	def test_callers_of_prescoped_functions_pass_scoped_keys(self):
		path = scan.PACKAGE / "intelligence" / "utils.py"
		tree = ast.parse(path.read_text(encoding="utf-8"))
		defs = {fn.name: fn for fn in _functions(tree)}
		prescoped = {name: params for (module, name), params in PRESCOPED.items() if module == UTILS}
		offences = []
		for fn in _functions(tree):
			for call in _calls_in(fn):
				callee = scan.dotted(call.func)
				if callee not in prescoped or callee not in defs:
					continue
				order = [a.arg for a in defs[callee].args.args]
				bound = dict(zip(order, call.args, strict=False))
				bound.update({k.arg: k.value for k in call.keywords if k.arg})
				for param in prescoped[callee]:
					value = bound.get(param)
					if value is not None and not _is_scoped(value, fn, UTILS):
						offences.append(f"{fn.name}:{call.lineno} passes an unscoped {param} to {callee}")
		self.assertEqual(offences, [])

	def test_the_enqueued_job_receives_the_scoped_key(self):
		# `compute_dashboard` is started by dotted name, which the caller check above cannot follow.
		path = scan.PACKAGE / "intelligence" / "utils.py"
		tree = ast.parse(path.read_text(encoding="utf-8"))
		fn = next(f for f in _functions(tree) if f.name == "enqueue_dashboard_compute")
		enqueue = next(c for c in _calls_in(fn) if scan.dotted(c.func) == "frappe.enqueue")
		passed = {k.arg: k.value for k in enqueue.keywords}
		self.assertIsInstance(passed["key"], ast.Name)
		self.assertEqual(passed["key"].id, "key")
		self.assertIsInstance(passed["user"], ast.Name)
		self.assertEqual(passed["user"].id, "user")


class InProcessMemosAreReviewed(unittest.TestCase):
	def test_only_the_reviewed_functools_cache_exists(self):
		found = {}
		for path in _intelligence_files():
			module = scan.module_name(path)
			for fn in _functions(ast.parse(path.read_text(encoding="utf-8"))):
				for dec in fn.decorator_list:
					target = dec.func if isinstance(dec, ast.Call) else dec
					if scan.dotted(target) in FUNCTOOLS_CACHES:
						found[(module, fn.name)] = fn
		self.assertEqual(set(found), set(ALLOWED_FUNCTOOLS))
		for (_, name), fn in found.items():
			self.assertEqual(len(fn.args.args) + len(fn.args.kwonlyargs), 0, f"{name} must take no arguments")

	def test_only_the_reviewed_module_level_caches_exist(self):
		found = set()
		for path in _intelligence_files():
			module = scan.module_name(path)
			for node in ast.parse(path.read_text(encoding="utf-8")).body:
				targets, value = [], None
				if isinstance(node, ast.Assign):
					targets, value = node.targets, node.value
				elif isinstance(node, ast.AnnAssign) and node.value is not None:
					targets, value = [node.target], node.value
				# An empty dict is a cache waiting to be filled; a populated literal is a constant table.
				mutable = (isinstance(value, ast.Dict) and not value.keys) or (
					isinstance(value, ast.Call)
					and scan.dotted(value.func) in {"dict", "defaultdict", "OrderedDict"}
				)
				if mutable:
					found |= {(module, t.id) for t in targets if isinstance(t, ast.Name)}
		self.assertEqual(found, set(ALLOWED_MODULE_DICTS))

	def test_user_dependent_request_memos_read_the_session_user(self):
		offences = []
		for path in _intelligence_files():
			module = scan.module_name(path)
			for fn in _functions(ast.parse(path.read_text(encoding="utf-8"))):
				reads = {
					c.args[1].value
					for c in _calls_in(fn)
					if scan.dotted(c.func) == "getattr"
					and len(c.args) >= 2
					and scan.dotted(c.args[0]) == "frappe.local"
					and isinstance(c.args[1], ast.Constant)
					and c.args[1].value in USER_KEYED_MEMOS
				}
				uses_user = any(
					isinstance(n, ast.Attribute) and scan.dotted(n) == "frappe.session.user"
					for n in ast.walk(fn)
				)
				if reads and not uses_user:
					offences.append(
						f"{module}.{fn.name} reads {sorted(reads)} without the session user in its key"
					)
		self.assertEqual(offences, [])

	def test_the_compiled_sql_memo_is_keyed_on_the_whole_expression(self):
		tree = ast.parse((scan.PACKAGE / "intelligence" / "ibis_source.py").read_text(encoding="utf-8"))
		outer = next(f for f in _functions(tree) if f.name == "_cache_compiled_sql")
		key_values = [
			n.value
			for n in ast.walk(outer)
			if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "key" for t in n.targets)
		]
		self.assertTrue(key_values, "the memo no longer has a `key`")
		for value in key_values:
			dotted_calls = {scan.dotted(c.func) for c in ast.walk(value) if isinstance(c, ast.Call)}
			self.assertIn("expr.op", dotted_calls)
			self.assertNotIn("str", dotted_calls, "str(expr) is truncated by ibis at 80 characters")


# --- site half --------------------------------------------------------------------------


@unittest.skipUnless(fx.on_a_site() and fx.has_ibis(), fx.SKIP_REASON)
class SiteCaches(SiteTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		fx.create()

	@classmethod
	def tearDownClass(cls):
		try:
			fx.destroy()
		finally:
			super().tearDownClass()

	def setUp(self):
		import frappe

		frappe.set_user("Administrator")
		fx.clear_request_memos()

	def tearDown(self):
		import frappe

		frappe.set_user("Administrator")

	def _rows(self, user: str) -> list[str]:
		import frappe

		from nakhoda.intelligence import ibis_source

		frappe.set_user(fx.USERS[user])
		fx.clear_request_memos()
		lead = ibis_source.t("Lead")
		frame = lead.filter(lead["name"].like(f"{fx.PREFIX}%")).execute()
		return sorted(frame["name"])

	def test_scoped_keys_differ_per_user_and_do_not_share_a_value(self):
		import frappe

		from nakhoda.intelligence import utils

		keys = {}
		for user in "ab":
			frappe.set_user(fx.USERS[user])
			fx.clear_request_memos()
			keys[user] = utils._scoped("nk_probe")
			frappe.cache.set_value(keys[user], {"who": user}, expires_in_sec=60)
		try:
			self.assertNotEqual(keys["a"], keys["b"])
			self.assertIn(fx.USERS["a"], keys["a"])
			self.assertEqual(frappe.cache.get_value(keys["a"]), {"who": "a"})
			self.assertEqual(frappe.cache.get_value(keys["b"]), {"who": "b"})
		finally:
			for key in keys.values():
				frappe.cache.delete_value(key)

	def test_permission_hash_differs_between_the_two_users(self):
		import frappe

		from nakhoda.intelligence import utils

		hashes = {}
		for user in "ab":
			frappe.set_user(fx.USERS[user])
			fx.clear_request_memos()
			hashes[user] = utils._permission_hash(fx.USERS[user])
		self.assertNotEqual(hashes["a"], hashes["b"])

	def test_cached_run_does_not_cross_users(self):
		import frappe

		from nakhoda.intelligence import utils

		try:
			import nakhoda.intelligence.tab_briefs
		except ImportError:
			self.skipTest("nakhoda.intelligence.tab_briefs is not ported yet (cached_run imports it)")

		keys = []
		try:
			for user in ("a", "b", "a", "b"):
				frappe.set_user(fx.USERS[user])
				fx.clear_request_memos()
				keys.append(utils._scoped("nk_probe_run"))
				got = utils.cached_run(lambda u=user: {"status": "success", "who": u}, "nk_probe_run")
				self.assertEqual(got["who"], user)
		finally:
			for key in keys:
				frappe.cache.delete_value(key)

	def test_compiled_sql_cache_isolated(self):
		"""Two users whose permission queries share an 80-character prefix get different rows, Redis warm."""
		import os

		import frappe

		from nakhoda.intelligence import ibis_source, permissions

		queries = {}
		for user in "ab":
			frappe.set_user(fx.USERS[user])
			fx.clear_request_memos()
			queries[user] = permissions._permission_query("Lead")
		self.assertGreaterEqual(
			len(os.path.commonprefix([queries["a"], queries["b"]])),
			80,
			"the fixture must make the two permission queries agree on their first 80 characters",
		)
		self.assertNotEqual(queries["a"], queries["b"])

		# Redis is warm: a value from each user is already in it before the reads start.
		for user in "ab":
			frappe.cache.set_value(f"nk_probe_warm::{user}", user, expires_in_sec=60)

		compiled = {}
		for user in ("a", "b", "a", "b", "b", "a"):  # warm, then interleave
			rows = self._rows(user)
			self.assertEqual(rows, [fx.in_scope(user)], f"user {user} must read exactly their own canary")
			for other in fx.out_of_scope(user):
				self.assertNotIn(other, rows)
			lead = ibis_source.t("Lead")
			compiled[user] = ibis_source.connection().compile(lead.filter(lead["name"].like(f"{fx.PREFIX}%")))
		self.assertNotEqual(
			compiled["a"], compiled["b"], "the compiled SQL must carry each user's row filter"
		)
		for user in "ab":
			frappe.cache.delete_value(f"nk_probe_warm::{user}")
		frappe.set_user("Administrator")
		fx.clear_request_memos()
		self.assertEqual(len(self._admin_rows()), 4, "Administrator still reads all four canaries")

	def _admin_rows(self) -> list[str]:
		import frappe

		from nakhoda.intelligence import ibis_source

		frappe.set_user("Administrator")
		fx.clear_request_memos()
		lead = ibis_source.t("Lead")
		return sorted(lead.filter(lead["name"].like(f"{fx.PREFIX}%")).execute()["name"])


if __name__ == "__main__":
	unittest.main()
