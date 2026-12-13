"""`full_names`: user ids on a payload row become display names.

The logic classes patch the one query; `TestAgainstTheSite` runs the real query on the scratch site
and counts the statements. Run from the bench's `sites` directory:
`NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_user_names`.
"""

import os
import unittest
from unittest import mock

import frappe

from nakhoda.intelligence import user_names

SITE = os.environ.get("NAKHODA_TEST_SITE", "nkjn.localhost")


def _connect() -> bool:
	if getattr(frappe, "db", None):
		return True
	try:
		frappe.init(site=SITE, sites_path=os.environ.get("NAKHODA_SITES_PATH", "."))
		frappe.connect()
		frappe.set_user("Administrator")
	except Exception:
		return False
	return True


def _users(rows):
	return mock.patch.object(user_names, "_fetch", side_effect=lambda ids: [r for r in rows if r[0] in ids])


class TestFullNames(unittest.TestCase):
	def test_a_user_shows_the_full_name(self):
		with _users([("asha@x.com", "Asha Rao")]):
			self.assertEqual(user_names.full_names(["asha@x.com"]), {"asha@x.com": "Asha Rao"})

	def test_no_full_name_or_not_a_user_keeps_the_id_as_given(self):
		rows = [("blank@x.com", None), ("spaces@x.com", "  ")]
		with _users(rows):
			out = user_names.full_names(["blank@x.com", "spaces@x.com", "gone@x.com"])
		self.assertEqual(out, {"blank@x.com": "blank@x.com", "spaces@x.com": "spaces@x.com", "gone@x.com": "gone@x.com"})

	def test_labels_that_are_not_users_pass_through(self):
		with _users([]):
			self.assertEqual(user_names.full_names(["Unassigned"]), {"Unassigned": "Unassigned"})

	def test_empty_ids_are_skipped_and_nothing_is_queried_for_none(self):
		with mock.patch.object(user_names, "_fetch") as fetch:
			self.assertEqual(user_names.full_names([None, ""]), {})
			fetch.assert_not_called()

	def test_two_users_with_one_name_are_told_apart(self):
		rows = [("a.rao@x.com", "Asha Rao"), ("asha@y.com", "Asha Rao"), ("b@x.com", "Bo Li")]
		with _users(rows):
			out = user_names.full_names(["a.rao@x.com", "asha@y.com", "b@x.com"])
		self.assertEqual(out, {"a.rao@x.com": "Asha Rao (a.rao)", "asha@y.com": "Asha Rao (asha)", "b@x.com": "Bo Li"})
		self.assertEqual(len(set(out.values())), 3)

	def test_one_query_for_many_ids_even_when_repeated(self):
		with _users([("a@x.com", "A")]) as fetch:
			user_names.full_names(["a@x.com", "a@x.com", "b@x.com", "Unassigned"])
		self.assertEqual(fetch.call_count, 1)
		self.assertEqual(fetch.call_args.args[0], ["Unassigned", "a@x.com", "b@x.com"])


@unittest.skipUnless(_connect(), "needs a site: run from the bench sites dir, or set NAKHODA_TEST_SITE")
class TestAgainstTheSite(unittest.TestCase):
	def test_real_users_resolve_in_one_statement(self):
		rows = frappe.qb.from_(frappe.qb.DocType("User")).select("name", "full_name").limit(3).run(as_dict=False)
		ids = [r[0] for r in rows] + ["Unassigned"]
		with mock.patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			out = user_names.full_names(ids)
		self.assertEqual(sql.call_count, 1)
		self.assertEqual(out["Unassigned"], "Unassigned")
		for name, full in rows:
			if full and full.strip() and sum(1 for r in rows if r[1] == full) == 1:
				self.assertEqual(out[name], full.strip())

	def test_model_ops_data_volume_drill_shows_the_owner_name(self):
		from nakhoda.api.intelligence import model_ops

		rows = model_ops.get_ml_detail("data_volume", '{"doctype": "Lead"}')["rows"]
		self.assertTrue(rows)
		self.assertTrue(any(r["owner"] != r["owner_id"] for r in rows if r["owner_id"]))


class TestCustomerAccountManager(unittest.TestCase):
	def test_the_360_row_shows_the_manager_by_name_and_keeps_the_id(self):
		from types import SimpleNamespace

		from nakhoda.intelligence import customer

		cust = SimpleNamespace(name="C", customer_name="C", customer_group=None, territory=None, account_manager="m@x.com", creation=None)
		with _users([("m@x.com", "Mona Shah")]):
			row = customer._blank_customer_row(cust)
		self.assertEqual((row["account_manager"], row["account_manager_id"]), ("Mona Shah", "m@x.com"))
		cust.account_manager = None
		self.assertEqual(customer._blank_customer_row(cust)["account_manager"], "")


if __name__ == "__main__":
	unittest.main()
