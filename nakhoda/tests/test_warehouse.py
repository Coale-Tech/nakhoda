# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt

"""The optional DuckDB warehouse: what it copies, when it is used, and that a failed
rebuild cannot hurt. Independent of the live warehouse and of any site: settings, clock
and directories are patched, the DuckDB files are tiny ones built here."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import duckdb
import frappe

from nakhoda.intelligence import ibis_source, utils, warehouse

NOW = datetime(2026, 12, 1, 12, 0, 0)
_LOCALS = (
	"nakhoda_warehouse",
	"nakhoda_warehouse_fingerprint",
	"nakhoda_ml_ibis_conn",
	"nakhoda_ml_tables",
	"nakhoda_gl_ledger",
)


def _tiny_warehouse(path: Path) -> None:
	db = duckdb.connect(str(path))
	db.execute('CREATE TABLE "tabGL Entry" AS SELECT 1 AS x')
	db.close()


class WarehouseCase(unittest.TestCase):
	def setUp(self):
		self.dir = Path(tempfile.mkdtemp())
		self.settings = {}
		for name in _LOCALS:
			setattr(frappe.local, name, None)
		frappe.local.session = frappe._dict(user="u@example.com")
		frappe.local.conf = frappe._dict(db_name="x")
		for patcher in (
			mock.patch.object(warehouse, "_fingerprint", lambda: "fp-now"),
			mock.patch.object(warehouse, "_setting", lambda field: self.settings.get(field)),
			mock.patch.object(warehouse, "warehouse_dir", lambda: self.dir),
			mock.patch.object(warehouse, "now_datetime", lambda: NOW),
			mock.patch.object(utils, "_permission_hash", lambda user: "p"),
		):
			patcher.start()
			self.addCleanup(patcher.stop)
		self.addCleanup(lambda: [setattr(frappe.local, n, None) for n in _LOCALS])

	def configure(self, engine="DuckDB", age_hours=1, file="wh-1.duckdb", build=True, fingerprint="fp-now"):
		self.settings = {
			"query_engine": engine,
			"warehouse_max_age_hours": 26,
			"warehouse_synced_at": NOW - timedelta(hours=age_hours),
			"warehouse_file": file,
			"warehouse_fingerprint": fingerprint,
		}
		for old in self.dir.glob("wh-*"):
			old.unlink()
		if build and file:
			_tiny_warehouse(self.dir / file)

	def fresh_request(self):
		for name in _LOCALS:
			setattr(frappe.local, name, None)


class TestRegistry(WarehouseCase):
	def test_scan_finds_the_tables_the_dashboards_read(self):
		tables = warehouse.scanned_tables()
		for expected in ("tabGL Entry", "tabSales Invoice", "tabSales Invoice Item", "tabAccount", "tabBin"):
			self.assertIn(expected, tables)

	def test_registry_adds_the_permission_query_tables(self):
		seen = []

		def fake(doctypes):
			seen.extend(doctypes)
			return {"tabCompany Restriction"}

		with mock.patch("nakhoda.intelligence.permissions.permission_tables", fake):
			tables = warehouse.registry()
		self.assertIn("tabCompany Restriction", tables)
		self.assertIn("tabGL Entry", tables)
		self.assertIn("GL Entry", seen)  # DocTypes, not physical names, go to permission_tables


class TestRouting(WarehouseCase):
	def engine(self):
		self.fresh_request()
		return ibis_source.engine()

	def test_fresh_enabled_warehouse_is_used(self):
		self.configure()
		self.assertEqual(self.engine(), "duckdb")
		conn = ibis_source.connection()
		self.assertEqual(conn.name, "duckdb")
		self.assertEqual(conn.list_tables(), ["tabGL Entry"])
		self.assertEqual(ibis_source.engine(), "duckdb")

	def test_warehouse_is_read_only(self):
		self.configure()
		self.fresh_request()
		with self.assertRaises(Exception):
			ibis_source.connection().raw_sql('CREATE TABLE "nope" AS SELECT 1')

	def test_falls_back_to_mariadb(self):
		cases = {
			"disabled": dict(engine="MariaDB"),
			"stale": dict(age_hours=27),
			"file missing on disk": dict(build=False),
			"never built": dict(file=""),
		}
		for label, kwargs in cases.items():
			with self.subTest(label):
				self.configure(**kwargs)
				self.assertEqual(self.engine(), "mysql")
				self.assertEqual(warehouse.cache_token(), "mysql")

	def test_unopenable_file_falls_back_to_mariadb(self):
		self.configure(build=False)
		(self.dir / "wh-1.duckdb").write_bytes(b"not a duckdb file")
		self.fresh_request()
		fake = mock.MagicMock()
		fake.name = "mysql"
		with (
			mock.patch("ibis.mysql.connect", return_value=fake),
			mock.patch.object(frappe, "log_error"),
		):
			self.assertEqual(ibis_source.connection().name, "mysql")
		self.assertEqual(ibis_source.engine(), "mysql")

	def test_mysql_branch_still_tunes_the_session(self):
		self.configure(engine="MariaDB")
		self.fresh_request()
		fake = mock.MagicMock()
		fake.name = "mysql"
		with mock.patch("ibis.mysql.connect", return_value=fake):
			ibis_source.connection()
		fake.raw_sql.assert_called_once()
		self.assertIn("split_materialized=off", fake.raw_sql.call_args.args[0])


class TestCacheKey(WarehouseCase):
	def key(self):
		self.fresh_request()
		return utils._scoped("probe")

	def test_key_differs_by_engine(self):
		self.configure(engine="MariaDB")
		mariadb = self.key()
		self.configure(engine="DuckDB")
		duckdb_key = self.key()
		self.assertNotEqual(mariadb, duckdb_key)
		self.assertIn("mysql", mariadb)
		self.assertIn("duckdb", duckdb_key)

	def test_key_changes_after_a_resync(self):
		self.configure()
		before = self.key()
		self.settings["warehouse_synced_at"] = NOW - timedelta(minutes=1)
		self.assertNotEqual(before, self.key())

	def test_key_falls_back_to_mariadb_key_when_stale(self):
		self.configure(engine="MariaDB")
		mariadb = self.key()
		self.configure(age_hours=27)
		self.assertEqual(self.key(), mariadb)


class TestSync(WarehouseCase):
	def run_sync(self, copy):
		self.stored = {}
		frappe.local.db = mock.MagicMock()
		frappe.local.db.set_single_value.side_effect = lambda doctype, values, **kw: self.stored.update(
			values
		)
		self.addCleanup(setattr, frappe.local, "db", None)
		with (
			mock.patch.object(warehouse, "registry", lambda: ["tabGL Entry", "tabAccount"]),
			mock.patch.object(warehouse, "_source", lambda: {"password": "s3cret", "ssl_mode": "disabled"}),
			mock.patch.object(warehouse, "_run_copy", copy),
			mock.patch.object(frappe, "get_site_path", lambda *parts: str(self.dir.joinpath(*parts))),
			mock.patch.object(frappe, "log_error"),
			mock.patch.object(warehouse, "now", lambda: str(NOW)),
		):
			return warehouse.sync(), self.stored

	def test_failed_copy_keeps_the_previous_warehouse(self):
		self.configure()
		previous = self.dir / "wh-1.duckdb"

		def boom(job, password):
			Path(job["out"]).write_bytes(b"half a file")
			raise RuntimeError("Warehouse sync failed: boom")

		with self.assertRaisesRegex(RuntimeError, "boom"):
			self.run_sync(boom)
		self.assertTrue(previous.is_file())
		self.assertEqual([p.name for p in self.dir.glob("*.tmp")], [])
		self.assertEqual(self.stored, {})

	def test_incomplete_file_keeps_the_previous_warehouse(self):
		self.configure()

		def forgot_account(job, password):
			_tiny_warehouse(Path(job["out"]))  # holds tabGL Entry only
			return {"tables": ["tabGL Entry"], "skipped": [], "rows": 1}

		with self.assertRaisesRegex(RuntimeError, "left out tables.*tabAccount"):
			self.run_sync(forgot_account)
		self.assertEqual([p.name for p in self.dir.glob("wh-*")], ["wh-1.duckdb"])
		self.assertEqual(self.stored, {})

	def test_successful_sync_records_the_code_fingerprint(self):
		self.configure(fingerprint="old-code")

		def copy(job, password):
			_tiny_warehouse(Path(job["out"]))
			return {"tables": ["tabGL Entry"], "skipped": ["tabAccount"], "rows": 1}

		_, stored = self.run_sync(copy)
		self.assertEqual(stored["warehouse_fingerprint"], "fp-now")

	def test_missing_gl_entry_fails_loudly(self):
		self.configure()

		def no_gl(job, password):
			Path(job["out"]).write_bytes(b"x")
			return {"tables": ["tabAccount"], "skipped": [], "rows": 1}

		with self.assertRaisesRegex(RuntimeError, "GL Entry"):
			self.run_sync(no_gl)
		self.assertTrue((self.dir / "wh-1.duckdb").is_file())

	def test_subprocess_error_never_leaks_the_password(self):
		failed = mock.Mock(returncode=1, stderr="cannot log in with s3cret", stdout="")
		with mock.patch.object(warehouse.subprocess, "run", return_value=failed):
			with self.assertRaises(RuntimeError) as raised:
				warehouse._run_copy({}, "s3cret")
		self.assertNotIn("s3cret", str(raised.exception))

	def test_successful_copy_swaps_and_drops_old_files(self):
		self.configure()

		def copy(job, password):
			_tiny_warehouse(Path(job["out"]))
			return {"tables": ["tabGL Entry"], "skipped": ["tabAccount"], "rows": 1}

		result, stored = self.run_sync(copy)
		files = sorted(p.name for p in self.dir.glob("wh-*"))
		self.assertEqual(files, [stored["warehouse_file"]])
		self.assertNotEqual(files, ["wh-1.duckdb"])
		self.assertEqual((result["tables"], result["rows"], result["skipped"]), (1, 1, ["tabAccount"]))

	def test_concurrent_sync_is_a_no_op(self):
		from filelock import FileLock

		self.configure()
		(self.dir / "locks").mkdir()
		with (
			FileLock(str(self.dir / "locks" / "nakhoda_warehouse_sync.lock")),
			mock.patch.object(frappe, "get_site_path", lambda *parts: str(self.dir.joinpath(*parts))),
			mock.patch.object(warehouse, "_sync", side_effect=AssertionError("must not run")),
		):
			self.assertEqual(warehouse.sync(), {"running": True})

	def test_refresh_only_enqueues_when_enabled(self):
		cases = [
			(dict(engine="MariaDB", age_hours=9), False),
			(dict(age_hours=1), True),  # the midnight tick always rebuilds
		]
		for kwargs, enqueued in cases:
			with self.subTest(**kwargs), mock.patch.object(frappe, "enqueue") as enqueue:
				self.configure(**kwargs)
				warehouse.refresh()
				self.assertEqual(enqueue.called, enqueued)
				if enqueued:
					self.assertEqual(enqueue.call_args.kwargs["queue"], "long")


class TestStatus(WarehouseCase):
	def status(self, **kwargs):
		self.configure(**kwargs)
		self.fresh_request()
		with mock.patch("frappe.utils.background_jobs.is_job_enqueued", return_value=False):
			return warehouse.status()

	def test_reason_names_why_mariadb_is_read_while_duckdb_is_chosen(self):
		cases = [
			(dict(), "DuckDB", None),
			(dict(engine="MariaDB"), "MariaDB", None),
			(dict(build=False), "MariaDB", "no_copy"),
			(dict(age_hours=30), "MariaDB", "too_old"),
			(dict(fingerprint="fp-old"), "MariaDB", "code_changed"),
		]
		for kwargs, active, reason in cases:
			with self.subTest(**kwargs):
				got = self.status(**kwargs)
				self.assertEqual((got["active"], got["reason"]), (active, reason))

	def test_reports_the_copy_age_and_limit(self):
		got = self.status(age_hours=3)
		self.assertEqual((got["age_hours"], got["max_age_hours"], got["building"]), (3.0, 26, False))
