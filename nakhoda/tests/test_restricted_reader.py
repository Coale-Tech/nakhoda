# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""A Company + Territory narrowed user reads only their own rows (SPEC `test_restricted_reader`).

Fixture (`restricted_fixture.py`): two users, each narrowed to one Company and one Territory,
and four canary Leads, one visible to each user and two visible to nobody. Redis is warm and
every read runs more than once, interleaved, so a cache that confused the two users would show.

Runs on the scratch site only:
    cd ~/ERPNext/nakhoda_scratch && bench --site nk.localhost run-tests --app nakhoda \\
        --module nakhoda.tests.test_restricted_reader

Two layers:

- Foundation reader (`ibis_source.t`, `permissions.*`): runs today. Each user reads exactly their
  own canary; the restricted result differs from Administrator's; a user with no roles reads zero
  rows; `permitted_company` refuses the other user's company; an out-of-scope document name is
  refused by `has_permission`.
- Ported endpoints (`nakhoda.api.intelligence`): every read endpoint is called as each user and
  neither answer may contain the other's canary tokens; each endpoint registered in
  `ROW_SENSITIVE` must differ from Administrator's; each endpoint in `DOCUMENT_ENDPOINTS` must
  refuse an out-of-scope name. These skip until the domains are ported (the module does not
  exist), and then every endpoint has to be classified in the registries below: an endpoint that
  is in none of them fails the test, so a new endpoint cannot ship unexamined.
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import json
import pkgutil
import unittest

from nakhoda.tests import restricted_fixture as fx
from nakhoda.tests.restricted_reader_registry import (
	DOCUMENT_ENDPOINTS,
	EMPTY_FOR_RESTRICTED,
	NEEDS_ARGS,
	NOT_READ_ENDPOINTS,
	ROW_INSENSITIVE,
	ROW_SENSITIVE,
)

try:  # frappe >=16
	from frappe.tests import IntegrationTestCase as SiteTestCase
except ImportError:  # frappe 15
	from frappe.tests.utils import FrappeTestCase as SiteTestCase

ENDPOINT_PACKAGE = "nakhoda.api.intelligence"

# The registries (`ROW_SENSITIVE`, `ROW_INSENSITIVE`, `DOCUMENT_ENDPOINTS`, `NEEDS_ARGS`,
# `NOT_READ_ENDPOINTS`) live in `restricted_reader_registry.py`; add each new endpoint there.


def _canary_tokens(user: str) -> list[str]:
	"""Strings that may appear in `user`'s answers only if the other user's data leaked in."""
	other = "b" if user == "a" else "a"
	return [fx.COMPANIES[other], fx.TERRITORIES[other], *fx.out_of_scope(user)]


def _ported_read_endpoints() -> dict[str, object]:
	import frappe

	if importlib.util.find_spec(ENDPOINT_PACKAGE) is None:
		return {}
	package = importlib.import_module(ENDPOINT_PACKAGE)
	for info in pkgutil.walk_packages(getattr(package, "__path__", []), ENDPOINT_PACKAGE + "."):
		importlib.import_module(info.name)
	return {
		f"{fn.__module__}.{fn.__name__}": fn
		for fn in frappe.whitelisted
		if fn.__module__.startswith(ENDPOINT_PACKAGE)
	}


@unittest.skipUnless(fx.on_a_site() and fx.has_ibis(), fx.SKIP_REASON)
class FoundationReader(SiteTestCase):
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

	def canaries_as(self, email: str) -> list[str]:
		import frappe

		from nakhoda.intelligence import ibis_source

		frappe.set_user(email)
		fx.clear_request_memos()
		lead = ibis_source.t("Lead")
		return sorted(lead.filter(lead["name"].like(f"{fx.PREFIX}%")).execute()["name"])

	def test_each_user_reads_exactly_their_own_canary(self):
		for _ in range(2):  # the second pass is the warm one
			for user in "abba":
				self.assertEqual(self.canaries_as(fx.USERS[user]), [fx.in_scope(user)])

	def test_neither_user_sees_the_others_canary(self):
		for user in "ab":
			rows = self.canaries_as(fx.USERS[user])
			for canary in fx.out_of_scope(user):
				self.assertNotIn(canary, rows)

	def test_the_restricted_result_differs_from_administrators(self):
		admin = self.canaries_as("Administrator")
		self.assertEqual(admin, sorted(fx.LEADS.values()), "Administrator reads every canary")
		for user in "ab":
			self.assertNotEqual(self.canaries_as(fx.USERS[user]), admin)

	def test_a_user_with_no_roles_reads_zero_rows(self):
		self.assertEqual(self.canaries_as(fx.DENIED_USER), [])

	def test_the_company_a_user_may_report_on_is_their_own(self):
		import frappe

		from nakhoda.intelligence import permissions

		for user in "ab":
			frappe.set_user(fx.USERS[user])
			fx.clear_request_memos()
			self.assertEqual(permissions.permitted_company({}), fx.COMPANIES[user])
			self.assertEqual(permissions.permitted_companies({}), [fx.COMPANIES[user]])
			other = "b" if user == "a" else "a"
			with self.assertRaises(frappe.PermissionError):
				permissions.permitted_company({"company": fx.COMPANIES[other]})
			with self.assertRaises(frappe.PermissionError):
				permissions.permitted_companies({"company": fx.COMPANIES[other]})

	def test_an_out_of_scope_document_name_is_refused(self):
		import frappe

		for user in "ab":
			for name in fx.out_of_scope(user):
				self.assertFalse(frappe.has_permission("Lead", "read", doc=name, user=fx.USERS[user]), name)
			self.assertTrue(frappe.has_permission("Lead", "read", doc=fx.in_scope(user), user=fx.USERS[user]))

	def test_the_dashboard_gate_follows_what_the_user_may_read(self):
		import frappe

		from nakhoda.intelligence import permissions

		for user in "ab":
			frappe.set_user(fx.USERS[user])
			fx.clear_request_memos()
			permissions.authorize_dashboard("customer")  # Customer, Lead and Sales Invoice: all readable
		frappe.set_user(fx.DENIED_USER)
		fx.clear_request_memos()
		with self.assertRaises(frappe.PermissionError):
			permissions.authorize_dashboard("customer")


@unittest.skipUnless(fx.on_a_site() and fx.has_ibis(), fx.SKIP_REASON)
class PortedEndpoints(SiteTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		fx.create()
		cls.endpoints = _ported_read_endpoints()

	@classmethod
	def tearDownClass(cls):
		try:
			fx.destroy()
		finally:
			super().tearDownClass()

	def setUp(self):
		import frappe

		frappe.set_user("Administrator")
		if not self.endpoints:
			self.skipTest(f"{ENDPOINT_PACKAGE} is not ported yet: no endpoint to call")

	def tearDown(self):
		import frappe

		frappe.set_user("Administrator")

	def _read_endpoints(self) -> dict[str, object]:
		return {k: v for k, v in self.endpoints.items() if k not in NOT_READ_ENDPOINTS}

	def _call(self, key: str, fn, email: str):
		import frappe

		frappe.set_user(email)
		fx.clear_request_memos()
		kwargs = NEEDS_ARGS.get(key, {})
		return json.dumps(fn(**kwargs), default=str, sort_keys=True)

	def test_every_endpoint_is_classified_and_callable(self):
		unclassified = []
		for key, fn in sorted(self._read_endpoints().items()):
			required = [
				p.name
				for p in inspect.signature(fn).parameters.values()
				if p.default is inspect.Parameter.empty
				and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
			]
			if required and key not in NEEDS_ARGS and key not in DOCUMENT_ENDPOINTS:
				unclassified.append(f"{key}: required {required}; add it to NEEDS_ARGS or DOCUMENT_ENDPOINTS")
			elif key not in ROW_SENSITIVE and key not in ROW_INSENSITIVE and key not in DOCUMENT_ENDPOINTS:
				unclassified.append(f"{key}: add it to ROW_SENSITIVE or ROW_INSENSITIVE (with the reason)")
		self.assertEqual(unclassified, [])

	def test_neither_answer_contains_the_others_canary(self):
		leaks = []
		for key, fn in sorted(self._read_endpoints().items()):
			if key in DOCUMENT_ENDPOINTS:
				continue
			for _ in range(2):  # Redis warm on the second pass
				for user in "abba":
					answer = self._call(key, fn, fx.USERS[user])
					leaks += [f"{key} as {user}: {t!r}" for t in _canary_tokens(user) if t in answer]
		self.assertEqual(sorted(set(leaks)), [])

	def test_row_sensitive_endpoints_differ_from_administrator(self):
		same = []
		for key in sorted(ROW_SENSITIVE):
			fn = self.endpoints.get(key)
			self.assertIsNotNone(fn, f"{key} is registered as row-sensitive but is not whitelisted")
			admin = self._call(key, fn, "Administrator")
			for user in "ab":
				if self._call(key, fn, fx.USERS[user]) == admin:
					same.append(f"{key} as {user}")
		self.assertEqual(same, [], "a row-sensitive endpoint answered a restricted user like Administrator")

	def test_row_sensitive_answers_are_not_error_envelopes(self):
		"""An error envelope carries a timestamp, so it "differs" from Administrator and leaks nothing:
		the difference test above would pass for an endpoint that simply failed."""
		errors = []
		for key in sorted(ROW_SENSITIVE):
			for email in ("Administrator", fx.USERS["a"], fx.USERS["b"]):
				answer = json.loads(self._call(key, self.endpoints[key], email))
				if not isinstance(answer, dict):
					continue
				message = str(answer.get("message") or answer.get("error"))
				if (answer.get("status") == "error" or answer.get("success") is False) and not (
					email != "Administrator" and EMPTY_FOR_RESTRICTED.get(key) == message
				):
					errors.append(f"{key} as {email}: {message[:80]}")
		self.assertEqual(errors, [])

	def test_document_name_endpoints_refuse_an_out_of_scope_name(self):
		import frappe

		if not DOCUMENT_ENDPOINTS:
			self.skipTest("no document-name endpoint is registered yet")
		for key, param in sorted(DOCUMENT_ENDPOINTS.items()):
			fn = self.endpoints[key]
			for user in "ab":
				frappe.set_user(fx.USERS[user])
				fx.clear_request_memos()
				for name in fx.out_of_scope(user):
					with self.assertRaises(frappe.PermissionError, msg=f"{key}({param}={name}) as {user}"):
						fn(**{param: name})


if __name__ == "__main__":
	unittest.main()
