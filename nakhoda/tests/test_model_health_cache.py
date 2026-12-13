"""Model health reuses a model's row while the data it reads is unchanged.

Run: bench --site <site> run-tests --module nakhoda.tests.test_model_health_cache
"""

import re
import time
import unittest
from unittest.mock import patch

import frappe

from nakhoda.api.intelligence import model_ops as M
from nakhoda.intelligence.utils import _scoped


def _row(state="trained"):
	return {"key": "gl_anomaly", "state": state, "trained_at": "t"}


@unittest.skipUnless(getattr(frappe, "db", None), "needs a site: bench --site <site> run-tests --module nakhoda.tests.test_model_health_cache")
class TestModelHealthCache(unittest.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.local.nakhoda_ml_refresh = False
		self.spec = next(s for s in M.MODELS if s["key"] == "gl_anomaly")
		frappe.cache.delete_value(_scoped("nakhoda_model_health_row::gl_anomaly"))

	def tearDown(self):
		frappe.cache.delete_value(_scoped("nakhoda_model_health_row::gl_anomaly"))

	def test_unchanged_data_serves_the_stored_row_without_training(self):
		with patch.object(M, "_row_version", return_value="v1"), patch.object(M, "_describe", return_value=_row()) as trainer:
			M._describe_cached(self.spec)
			again = M._describe_cached(self.spec)
		self.assertEqual(trainer.call_count, 1)
		self.assertEqual(again, _row())

	def test_changed_data_trains_again(self):
		with patch.object(M, "_describe", return_value=_row()) as trainer:
			with patch.object(M, "_row_version", return_value="v1"):
				M._describe_cached(self.spec)
			with patch.object(M, "_row_version", return_value="v2"):
				M._describe_cached(self.spec)
		self.assertEqual(trainer.call_count, 2)

	def test_refresh_always_trains(self):
		with patch.object(M, "_row_version", return_value="v1"), patch.object(M, "_describe", return_value=_row()) as trainer:
			M._describe_cached(self.spec)
			frappe.local.nakhoda_ml_refresh = True
			M._describe_cached(self.spec)
		self.assertEqual(trainer.call_count, 2)

	def test_errors_are_never_stored(self):
		with patch.object(M, "_row_version", return_value="v1"), patch.object(M, "_describe", return_value=_row("error")) as trainer:
			M._describe_cached(self.spec)
			M._describe_cached(self.spec)
		self.assertEqual(trainer.call_count, 2)

	def test_unreadable_version_computes_live(self):
		with patch.object(M, "_row_version", return_value=None), patch.object(M, "_describe", return_value=_row()) as trainer:
			M._describe_cached(self.spec)
			M._describe_cached(self.spec)
		self.assertEqual(trainer.call_count, 2)

	def test_the_row_is_stored_per_user(self):
		admin_key = _scoped("nakhoda_model_health_row::gl_anomaly")
		frappe.set_user("Guest")
		try:
			self.assertNotEqual(admin_key, _scoped("nakhoda_model_health_row::gl_anomaly"))
		finally:
			frappe.set_user("Administrator")

	def test_version_is_count_and_newest_modified(self):
		from nakhoda.intelligence.ibis_source import t

		self.assertEqual(len(M._table_version("GL Entry")), 2)
		self.assertIn("modified", t("GL Entry").columns)

	def test_declared_tables_cover_what_trainers_read(self):
		from nakhoda.intelligence import ibis_source

		conn = ibis_source.connection()
		cls = type(conn)
		original = cls.compile
		seen = []

		def compile_and_record(self, *args, **kwargs):
			result = original(self, *args, **kwargs)
			seen.append(str(result))
			return result

		frappe.local.nakhoda_ml_refresh = True
		missing = {}
		with patch.object(cls, "compile", compile_and_record):
			for spec in M.MODELS:
				seen.clear()
				frappe.local.nakhoda_ml_executed = None
				M._describe(spec)
				read = {m for sql in seen for m in re.findall(r"`tab([^`]+)`", sql)}
				absent = read - set(M._TRAINER_TABLES[spec["key"]])
				if absent:
					missing[spec["key"]] = sorted(absent)
		self.assertEqual(missing, {}, "a trainer reads a table `_TRAINER_TABLES` does not version")

	def test_second_open_of_the_page_is_quick_and_identical(self):
		frappe.local.nakhoda_ml_executed = None
		first = M.model_health()
		frappe.local.nakhoda_ml_executed = None
		start = time.perf_counter()
		second = M.model_health()
		took = time.perf_counter() - start
		self.assertEqual(first, second)
		self.assertLess(took, 3.0, f"second open took {took:.1f}s")
