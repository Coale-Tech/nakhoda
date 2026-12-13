# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The Settings page's business fields (`nakhoda.api.business_settings`): who may read and write
them, what is refused, and that a save changes those fields and nothing else.

Everything written here rolls back."""

from __future__ import annotations

import unittest

import frappe

from nakhoda.api import business_settings as bs

SETTINGS = bs.SETTINGS
NO_ROLES = "nkbs.noroles@example.com"


def connected() -> bool:
	return bool(getattr(frappe, "db", None))


class Parsing(unittest.TestCase):
	"""Bare interpreter: no site needed."""

	def test_blank_and_garbage_are_not_numbers_but_zero_is(self):
		for raw in (None, "", "  ", "abc", float("nan"), float("inf")):
			self.assertIsNone(bs._number(raw), raw)
		self.assertEqual(bs._number("0"), 0.0)
		self.assertEqual(bs._number(12.5), 12.5)

	def test_lines_trim_drop_blanks_and_dedupe_ignoring_case(self):
		self.assertEqual(bs._lines(" Rent \n\nrent\nLease "), ["Rent", "Lease"])
		self.assertEqual(bs._lines("a@x.com, b@x.com\nA@x.com", r"[,\n]"), ["a@x.com", "b@x.com"])

	def test_every_pair_names_real_fields(self):
		for ideal, risky, _ in bs.PAIRS:
			self.assertIn(ideal, bs.NUMBER_LABELS)
			self.assertIn(risky, bs.NUMBER_LABELS)

	@unittest.skipUnless(connected(), "needs the doctype meta")
	def test_the_field_list_is_in_the_doctype_and_holds_no_credential(self):
		meta = frappe.get_meta(SETTINGS)
		self.assertEqual({f for f in bs.FIELDS if not meta.has_field(f)}, set())
		self.assertEqual({f for f in bs.FIELDS if meta.get_field(f).fieldtype == "Password"}, set())


@unittest.skipUnless(
	connected(), "needs a site: bench --site <site> run-tests --module nakhoda.tests.test_business_settings"
)
class Endpoints(unittest.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", NO_ROLES):
			frappe.get_doc(
				doctype="User", email=NO_ROLES, first_name="NoRoles", send_welcome_email=0, roles=[]
			).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def stored(self, field):
		return frappe.db.get_single_value(SETTINGS, field, cache=False)

	def saved(self, **changes):
		return bs.save_settings({**bs.get_settings(), **changes})

	def refused(self, **changes) -> list[str]:
		"""The messages a refused save reported; also proves the save raised."""
		frappe.local.message_log = []
		with self.assertRaises(frappe.ValidationError):
			self.saved(**changes)
		return [
			m if isinstance(m, str) else frappe.parse_json(m).get("message", "")
			for m in frappe.local.message_log
		]

	def test_a_user_without_the_role_can_neither_read_nor_write(self):
		frappe.set_user(NO_ROLES)
		with self.assertRaises(frappe.PermissionError):
			bs.get_settings()
		with self.assertRaises(frappe.PermissionError):
			bs.save_settings({"roce_target": 20})
		frappe.set_user("Administrator")
		self.assertNotEqual(self.stored("roce_target"), 20)

	def test_round_trip(self):
		result = self.saved(
			executive_report_recipients="cfo@example.com, ceo@example.com\ncfo@example.com",
			corporate_tax_rate=30,
			roce_target=18.5,
			rent_pct_ideal=5,
			rent_pct_risky=12,
			gp_salary_ideal=4,
			gp_salary_risky=2,
			salary_cost_keywords="Salary\n\n Wages ",
			marketing_cost_keywords="",
		)
		self.assertEqual(result["executive_report_recipients"], "cfo@example.com\nceo@example.com")
		self.assertEqual(result["corporate_tax_rate"], 30.0)
		self.assertEqual(result["roce_target"], 18.5)
		self.assertEqual(result["salary_cost_keywords"], "Salary\nWages")
		self.assertEqual(result["marketing_cost_keywords"], "")
		self.assertEqual(bs.get_settings(), result)
		# the consumers read the cached doc: it must see the new values, not a stale copy
		self.assertEqual(frappe.get_cached_doc(SETTINGS).roce_target, 18.5)

	def test_a_cost_center_round_trips_and_may_not_be_both_fixed_and_variable(self):
		name = frappe.db.get_value("Cost Center", {"is_group": 0})
		if not name:
			self.skipTest("this site has no Cost Center")
		self.assertEqual(self.saved(fixed_cost_centers=f" {name} \n{name}")["fixed_cost_centers"], name)
		self.assertTrue(
			any(name in m for m in self.refused(fixed_cost_centers=name, variable_cost_centers=name))
		)

	def test_save_writes_only_these_fields(self):
		before = {
			f: self.stored(f) for f in ("ai_provider", "openai_model", "daily_ai_quota", "query_engine")
		}
		self.saved(roce_target=21)
		self.assertEqual({f: self.stored(f) for f in before}, before)

	def test_unknown_and_credential_fields_are_refused(self):
		for field in ("openai_api_key", "ai_provider", "daily_ai_quota", "nope"):
			with self.subTest(field), self.assertRaises(frappe.ValidationError):
				bs.save_settings({field: "x"})

	def test_every_problem_is_reported_and_nothing_is_stored(self):
		before = bs.get_settings()
		messages = self.refused(
			corporate_tax_rate=101,
			roce_target=-1,
			electricity_pct_ideal=9,  # above its risky 6: wrong way round
			gp_salary_ideal=1,  # below its risky 1.5: wrong way round
			np_salary_risky="abc",
			fixed_cost_gp_ideal="",
			executive_report_recipients="good@example.com, not-an-email",
			fixed_cost_centers="No Such Cost Center - ZZ",
		)
		text = "\n".join(messages)
		for needle in (
			"Corporate tax rate must be between 0 and 100",
			"ROCE target must be between 0 and 100",
			"Electricity % of revenue, ideal must not be above",
			"Gross profit / salary, ideal must not be below",
			"Net profit / salary, risky needs a number",
			"Fixed cost / gross profit, ideal needs a number",
			"Not an email address: not-an-email",
			"No Such Cost Center - ZZ",
		):
			self.assertIn(needle, text)
		self.assertNotIn("good@example.com", text)
		self.assertEqual(bs.get_settings(), before)

	def test_equal_ideal_and_risky_is_allowed_and_a_stored_zero_reads_as_zero(self):
		result = self.saved(rent_pct_ideal=0, rent_pct_risky=0)
		self.assertEqual((result["rent_pct_ideal"], result["rent_pct_risky"]), (0.0, 0.0))

	def test_a_field_with_no_stored_value_reads_blank_not_zero(self):
		frappe.db.delete("Singles", {"doctype": SETTINGS, "field": "roce_target"})
		frappe.clear_document_cache(SETTINGS, SETTINGS)
		self.assertIsNone(bs.get_settings()["roce_target"])
