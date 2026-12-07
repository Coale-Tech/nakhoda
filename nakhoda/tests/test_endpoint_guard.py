# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Smoke test for the ported endpoint surface (SPEC test table, `test_endpoint_guard`).

Smoke only: it shows a guard exists and that a denied caller is refused with Frappe's
`PermissionError`; the exhaustive per-endpoint permission matrix is `test_restricted_reader`.

Static half (bare interpreter):
- no `allow_guest` anywhere under `nakhoda/`;
- every `@frappe.whitelist` function in the ported surface (`nakhoda.api.intelligence`,
  `nakhoda.api.ai_settings`) calls a permission check that names the doctype whose data it
  returns (`frappe.has_permission("X", ...)`, `authorize_dashboard("x")`, `frappe.get_list("X")`,
  `check_permission`, or `frappe.only_for`), or is listed in `DELEGATES` with the reason.
Neither surface exists until the domains are ported: a missing module contributes nothing.

Site half (scratch site): every whitelisted function enumerated at runtime through
`frappe.whitelisted` is one the static scan saw and passed; a user with no roles gets
`PermissionError` from each; `send_executive_report` cannot be given a client `recipients`.
"""

from __future__ import annotations

import ast
import importlib
import importlib.util
import inspect
import pkgutil
import re
import unittest
from pathlib import Path
from unittest import mock

from nakhoda.tests import restricted_fixture as fx
from nakhoda.tests import source_scan as scan
from nakhoda.tests.restricted_reader_registry import NEEDS_ARGS

try:  # frappe >=16
	from frappe.tests import IntegrationTestCase as SiteTestCase
except ImportError:  # frappe 15
	from frappe.tests.utils import FrappeTestCase as SiteTestCase

#: Module prefixes whose whitelisted functions must carry a doctype-naming guard.
GUARDED_PREFIXES = ("nakhoda.api.intelligence", "nakhoda.api.ai_settings")

#: (module, function) -> why no direct check is needed. Empty today; add with the reason in
#: the same change as the endpoint, e.g. "delegates to authorize_dashboard through _dispatch".
DELEGATES: dict[tuple[str, str], str] = {}

#: Callees that count as a permission check, and which argument names the doctype
#: (None: the callee carries its own subject, e.g. `doc.check_permission`).
GUARD_CALLS: dict[str, int | None] = {
	"frappe.has_permission": 0,
	"frappe.get_list": 0,
	"frappe.only_for": None,
	"authorize_dashboard": 0,
	"permissions.authorize_dashboard": 0,
	"authorize": 0,
	"frappe.permissions.has_permission": 0,
	"frappe.permissions.check_doctype_permission": 0,
}

ALLOW_GUEST_TEXT = re.compile(r"""allow_guest["']?\s*[:=]\s*(True|1|true)\b""")


def _is_whitelisted(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
	for dec in fn.decorator_list:
		target = dec.func if isinstance(dec, ast.Call) else dec
		name = scan.dotted(target) or ""
		if name.split(".")[-1] == "whitelist":
			return True
	return False


def guard_findings(source: str, module: str) -> list[str]:
	"""Whitelisted functions in `source` with no doctype-naming permission check, and any `allow_guest`."""
	tree = ast.parse(source)
	findings = []
	for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)):
		if not _is_whitelisted(fn):
			continue
		for dec in fn.decorator_list:
			if isinstance(dec, ast.Call):
				for kw in dec.keywords:
					if kw.arg == "allow_guest" and not (
						isinstance(kw.value, ast.Constant) and kw.value.value is False
					):
						findings.append(f"{module}.{fn.name}: allow_guest")
		if (module, fn.name) in DELEGATES:
			continue
		if not _has_guard(fn):
			findings.append(f"{module}.{fn.name}: no permission check naming a doctype")
	return findings


def _has_guard(fn: ast.AST) -> bool:
	for node in ast.walk(fn):
		if not isinstance(node, ast.Call):
			continue
		callee = scan.dotted(node.func) or ""
		if callee in GUARD_CALLS:
			position = GUARD_CALLS[callee]
			if position is None:
				return True
			arg = node.args[position] if len(node.args) > position else None
			keyword = next((k.value for k in node.keywords if k.arg in {"doctype", "dt"}), None)
			named = arg if arg is not None else keyword
			if isinstance(named, ast.Constant) and isinstance(named.value, str):
				return True
			if isinstance(named, ast.Name | ast.Attribute | ast.Subscript):
				return True  # a doctype held in a variable still names one at run time
		if isinstance(node.func, ast.Attribute) and node.func.attr in {"check_permission", "has_permission"}:
			if callee not in GUARD_CALLS:  # `doc.check_permission("read")`, `doc.has_permission(...)`
				return True
	return False


def _guarded_files() -> list[Path]:
	files = []
	for prefix in GUARDED_PREFIXES:
		rel = Path(*prefix.split(".")[1:])  # drop the leading `nakhoda`
		base = scan.PACKAGE / rel
		files += scan.python_files(base)
		single = base.with_suffix(".py")
		if single.exists():
			files.append(single)
	return sorted(set(files))


class NoAllowGuest(unittest.TestCase):
	def test_no_allow_guest_anywhere_under_nakhoda(self):
		offences = []
		for path in scan.package_files():
			text = path.read_text(encoding="utf-8")
			if "allow_guest" not in text:
				continue
			for node in ast.walk(ast.parse(text)):
				if isinstance(node, ast.keyword) and node.arg == "allow_guest":
					if not (isinstance(node.value, ast.Constant) and node.value.value is False):
						offences.append(f"{scan.module_name(path)}:{node.value.lineno}")
		self.assertEqual(sorted(set(offences)), [], "no endpoint under nakhoda/ may be guest-callable")

	def test_non_python_files_do_not_open_a_guest_route_either(self):
		hits = []
		for path in scan.PACKAGE.rglob("*"):
			if path.suffix in {".json", ".html", ".js", ".yml", ".yaml"} and "node_modules" not in path.parts:
				if "tests" in path.parts:
					continue
				try:
					text = path.read_text(encoding="utf-8")
				except (UnicodeDecodeError, OSError):
					continue
				if ALLOW_GUEST_TEXT.search(text):
					hits.append(str(path.relative_to(scan.PACKAGE)))
		self.assertEqual(hits, [])

	def test_the_scanner_flags_allow_guest(self):
		bad = "import frappe\n@frappe.whitelist(allow_guest=True)\ndef f():\n    frappe.has_permission('X', throw=True)\n"
		self.assertEqual(guard_findings(bad, "m"), ["m.f: allow_guest"])


class EveryEndpointHasAGuard(unittest.TestCase):
	def test_ported_endpoints_name_the_doctype_they_return(self):
		findings = []
		for path in _guarded_files():
			findings += guard_findings(path.read_text(encoding="utf-8"), scan.module_name(path))
		self.assertEqual(findings, [])

	def test_the_checker_accepts_and_rejects(self):
		ok = (
			"import frappe\n"
			"@frappe.whitelist()\n"
			"def a(company=None):\n"
			"    frappe.has_permission('Sales Invoice', throw=True)\n"
			"    return 1\n"
			"@frappe.whitelist()\n"
			"def b(d):\n"
			"    authorize_dashboard('sales')\n"
			"@frappe.whitelist()\n"
			"def c(name):\n"
			"    frappe.get_doc('Insights Notebook', name).check_permission('read')\n"
			"def helper():\n"
			"    return 2\n"
		)
		self.assertEqual(guard_findings(ok, "m"), [])
		bad = "import frappe\n@frappe.whitelist()\ndef d():\n    return frappe.db.count('Sales Invoice')\n"
		self.assertEqual(guard_findings(bad, "m"), ["m.d: no permission check naming a doctype"])

	def test_a_missing_ported_surface_is_not_a_failure(self):
		# Before the domains land the directory does not exist; it scans as empty.
		self.assertEqual(scan.python_files(scan.PACKAGE / "api" / "__not_ported__"), [])
		for path in _guarded_files():
			self.assertTrue(path.exists())


def _ported_endpoints() -> dict[tuple[str, str], object]:
	"""Whitelisted functions under the guarded prefixes, found the way Frappe finds them."""
	import frappe

	for prefix in GUARDED_PREFIXES:
		spec = importlib.util.find_spec(prefix)
		if spec is None:
			continue
		module = importlib.import_module(prefix)
		for info in pkgutil.walk_packages(getattr(module, "__path__", []), prefix + "."):
			importlib.import_module(info.name)
	return {
		(fn.__module__, fn.__name__): fn
		for fn in frappe.whitelisted
		if fn.__module__.startswith(GUARDED_PREFIXES)
	}


@unittest.skipUnless(fx.on_a_site(), fx.SKIP_REASON)
class SiteGuard(SiteTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		fx.create()
		cls.endpoints = _ported_endpoints()

	@classmethod
	def tearDownClass(cls):
		try:
			fx.destroy()
		finally:
			super().tearDownClass()

	def tearDown(self):
		import frappe

		frappe.set_user("Administrator")

	def test_runtime_enumeration_agrees_with_the_static_scan(self):
		if not self.endpoints:
			self.skipTest("no endpoint is ported yet under " + ", ".join(GUARDED_PREFIXES))
		static = set()
		for path in _guarded_files():
			module = scan.module_name(path)
			for fn in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
				if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef) and _is_whitelisted(fn):
					static.add((module, fn.name))
		self.assertEqual(set(self.endpoints) - static, set(), "whitelisted at runtime but unseen statically")

	def test_a_denied_user_gets_permission_error_from_every_endpoint(self):
		"""Needs a database with no "everyone" DocShare rows: Frappe grants read on a shared document to
		any user, so a no-role user then passes the doctype-level gate (and sees only that document)."""
		import frappe

		if not self.endpoints:
			self.skipTest("no endpoint is ported yet under " + ", ".join(GUARDED_PREFIXES))
		frappe.set_user(fx.DENIED_USER)
		wrong = []
		for (module, name), fn in sorted(self.endpoints.items()):
			args = {
				p.name: "x"
				for p in inspect.signature(fn).parameters.values()
				if p.default is inspect.Parameter.empty
				and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
			}
			args.update(
				NEEDS_ARGS.get(f"{module}.{name}", {})
			)  # real arguments, so the call reaches its gate
			try:
				result = fn(**args)
			except frappe.PermissionError:
				continue
			except Exception as exc:
				wrong.append(f"{module}.{name}: raised {type(exc).__name__}, not PermissionError")
			else:
				wrong.append(f"{module}.{name}: returned {str(result)[:60]!r} to a denied user")
		self.assertEqual(wrong, [])

	def test_send_executive_report_takes_no_client_recipients(self):
		import frappe

		candidates = [fn for (_, name), fn in self.endpoints.items() if name == "send_executive_report"]
		if not candidates:
			self.skipTest("send_executive_report is not ported yet")
		fn = candidates[0]
		params = inspect.signature(fn).parameters
		takes_kwargs = any(p.kind is p.VAR_KEYWORD for p in params.values())
		if "recipients" not in params and not takes_kwargs:
			return  # a client-supplied value has nowhere to go
		frappe.set_user("Administrator")
		required = {
			p.name: "x"
			for p in params.values()
			if p.default is inspect.Parameter.empty and p.name != "recipients"
		}
		with mock.patch("frappe.sendmail") as sendmail:
			with self.assertRaises(Exception):
				fn(**required, recipients=["someone.else@example.com"])
		sendmail.assert_not_called()


if __name__ == "__main__":
	unittest.main()
