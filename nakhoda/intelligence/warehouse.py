# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt

"""Optional DuckDB warehouse behind the intelligence dashboards.

The dashboards read through ibis (`ibis_source.connection`). With
`Nakhoda Intelligence Settings.query_engine = DuckDB` a periodically rebuilt DuckDB file
holds the tables they read, and `connection()` opens it read-only instead of MariaDB. The
file is a full copy that is swapped in atomically (`sync`), so a reader sees either the
old complete file or the new complete one. Everything that goes through `frappe.qb` /
`frappe.db` stays on MariaDB, and so does every request when the warehouse is disabled,
stale or missing: MariaDB is the default and the fallback.

shortcut: full rebuild every `sync`, no incremental sync (rows deleted at source would
need change tracking the stock Frappe tables do not have); upgrade when a rebuild no
longer fits the `long` queue timeout.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

import frappe
from frappe.utils import cint, get_datetime, now, now_datetime

SETTINGS = "Nakhoda Intelligence Settings"
DEFAULT_MAX_AGE_HOURS = 26  # one daily rebuild plus slack for a slow sync
# Must stay under the `long` queue's own timeout; the subprocess is killed past it.
SYNC_TIMEOUT = 1200
REQUIRED = "tabGL Entry"

_PACKAGE = Path(__file__).resolve().parent.parent  # .../nakhoda/nakhoda
_SCAN_DIRS = (_PACKAGE / "intelligence", _PACKAGE / "api" / "intelligence")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


# -- what to copy -----------------------------------------------------------------------


def scanned_tables() -> frozenset[str]:
	"""Physical tables named by literal ``t("<DocType>")`` / ``.table("tab...")`` calls.

	Read from the source so the list cannot drift from what the dashboards query. A
	DocType passed as a variable would be missed; ``inventory_intelligence._t`` is the
	only such wrapper and every one of its callers passes a literal.
	"""
	found: set[str] = set()
	for root in _SCAN_DIRS:
		for path in sorted(root.rglob("*.py")) if root.exists() else ():
			for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
				if not (isinstance(node, ast.Call) and node.args):
					continue
				arg = node.args[0]
				if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
					continue
				func = node.func
				name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
				if name in ("t", "_t"):
					found.add(f"tab{arg.value}")
				elif name == "table" and arg.value.startswith("tab"):
					found.add(arg.value)
	return frozenset(found)


def registry() -> list[str]:
	"""Physical tables the warehouse holds: what the dashboards read plus what the
	row-permission queries of those DocTypes reference."""
	from nakhoda.intelligence import permissions

	doctypes = sorted(name.removeprefix("tab") for name in scanned_tables())
	return sorted(scanned_tables() | set(permissions.permission_tables(doctypes)))


# -- state ------------------------------------------------------------------------------


def _setting(field: str):
	return frappe.db.get_single_value(SETTINGS, field)


def warehouse_dir() -> Path:
	# Next to, not inside, `private/files`: a `backup --with-files` would otherwise tar the
	# whole warehouse, and it is rebuilt from the database anyway.
	return Path(frappe.get_site_path("private", "nakhoda_warehouse")).resolve()


def enabled() -> bool:
	return _setting("query_engine") == "DuckDB"


def _max_age_hours() -> int:
	return cint(_setting("warehouse_max_age_hours")) or DEFAULT_MAX_AGE_HOURS


def _age() -> timedelta | None:
	synced = _setting("warehouse_synced_at")
	return now_datetime() - get_datetime(synced) if synced else None


def _fingerprint() -> str:
	"""sha1 over (relative path, mtime, size) of the dashboard code: stat only, no parsing."""
	digest = hashlib.sha1()
	for root in _SCAN_DIRS:
		for path in sorted(root.rglob("*.py")) if root.exists() else ():
			stat = path.stat()
			digest.update(f"{path.relative_to(_PACKAGE)}:{stat.st_mtime_ns}:{stat.st_size}\n".encode())
	return digest.hexdigest()


def fingerprint() -> str:
	"""`_fingerprint()`, computed once per request."""
	value = getattr(frappe.local, "nakhoda_warehouse_fingerprint", None)
	if value is None:
		value = frappe.local.nakhoda_warehouse_fingerprint = _fingerprint()
	return value


def is_fresh() -> bool:
	"""Young enough, and built from the dashboard code that is deployed now: after a
	deploy the file may lack a table the new code reads, so requests use MariaDB until
	the next sync."""
	age = _age()
	return (
		age is not None
		and age <= timedelta(hours=_max_age_hours())
		and _setting("warehouse_fingerprint") == fingerprint()
	)


def warehouse_path() -> str | None:
	"""The current warehouse file, or None when none was built or it is gone from disk."""
	name = _setting("warehouse_file")
	path = warehouse_dir() / name if name else None
	return str(path) if path and path.is_file() else None


def active_path() -> str | None:
	"""The file this request reads, or None for MariaDB. Decided once per request, so
	the connection and the cache key (`cache_token`) cannot disagree if a sync lands
	mid-request."""
	state = getattr(frappe.local, "nakhoda_warehouse", None)
	if state is None:
		path = warehouse_path() if enabled() and is_fresh() else None
		state = frappe.local.nakhoda_warehouse = (path, str(_setting("warehouse_synced_at")) if path else "")
	return state[0]


def use_mysql() -> None:
	"""Pin the rest of this request to MariaDB (the warehouse file could not be opened)."""
	frappe.local.nakhoda_warehouse = (None, "")


def cache_token() -> str:
	"""Part of every dashboard cache key: a MariaDB payload is never served as a DuckDB
	one, and a payload built on one warehouse is dead once the next sync lands."""
	return f"duckdb:{frappe.local.nakhoda_warehouse[1]}" if active_path() else "mysql"


# -- sync -------------------------------------------------------------------------------


def _assert_complete(path: Path, tables: list[str], skipped: list[str]) -> None:
	import duckdb

	db = duckdb.connect(str(path), read_only=True)
	try:
		held = {row[0] for row in db.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
	finally:
		db.close()
	missing = sorted(set(tables) - held - set(skipped))
	if missing:
		raise RuntimeError("Warehouse sync left out tables the dashboards read: " + ", ".join(missing))


JOB_ID = "nakhoda_warehouse_sync"


def enqueue_sync() -> None:
	frappe.enqueue(
		"nakhoda.intelligence.warehouse.sync",
		queue="long",
		timeout=SYNC_TIMEOUT + 300,
		deduplicate=True,
		job_id=JOB_ID,
	)


def refresh() -> None:
	"""Scheduler entry (daily, 00:00). No-op unless the DuckDB engine is on."""
	if enabled():
		enqueue_sync()


def status() -> dict:
	"""What the Settings page shows. `reason` says why the dashboards read MariaDB while
	DuckDB is selected: `no_copy`, `too_old` or `code_changed` (None when it is in use)."""
	from frappe.utils.background_jobs import is_job_enqueued

	age = _age()
	reason = None
	if enabled():
		if not warehouse_path():
			reason = "no_copy"
		elif age is None or age > timedelta(hours=_max_age_hours()):
			reason = "too_old"
		elif _setting("warehouse_fingerprint") != fingerprint():
			reason = "code_changed"
	return {
		"engine": _setting("query_engine") or "MariaDB",
		"active": "DuckDB" if active_path() else "MariaDB",
		"reason": reason,
		"synced_at": _setting("warehouse_synced_at"),
		"age_hours": round(age.total_seconds() / 3600, 1) if age is not None else None,
		"max_age_hours": _max_age_hours(),
		"building": is_job_enqueued(JOB_ID),
	}


def _source() -> dict:
	"""Credentials and TLS mode for the subprocess. TLS is only switched off for a
	local socket / loopback host (the extension aborts beside MySQLdb with it on); any
	other host must negotiate TLS or the sync fails."""
	conf = frappe.conf
	host = conf.get("db_host") or "127.0.0.1"
	local = bool(conf.get("db_socket")) or host in _LOCAL_HOSTS
	ca = conf.get("db_ssl_ca")
	if local:
		mode = "disabled"
	elif ca:
		mode = "verify_identity" if conf.get("db_ssl_check_hostname") else "verify_ca"
	else:
		mode = "required"
	return {
		"host": host,
		"port": int(conf.get("db_port") or 3306),
		"socket": conf.get("db_socket"),
		"user": conf.get("db_user") or conf.get("db_name"),
		"password": conf.get("db_password"),
		"database": conf.get("db_name"),
		"ssl_mode": mode,
		"ssl_ca": None if local else ca,
	}


def sync() -> dict:
	"""Rebuild the warehouse and swap it in. Returns ``{tables, rows, seconds, size_mb,
	skipped}``, or ``{"running": True}`` when another sync holds the lock.

	The copy is written to ``wh-<epoch>.duckdb.tmp`` and renamed only when complete, so a
	failed or killed run leaves the previous file and the settings untouched. Readers
	holding the old file open keep working after it is unlinked (POSIX).

	Costly: `registry()` runs `permissions.permission_tables`, which loads DocType meta
	without Redis (~90-200 s on a loaded machine) before the copy (~20 s on a quiet one) starts.
	It runs once per sync. The `long` queue's job timeout has to cover both.

	A table the code reads that is neither in the new file nor reported missing fails the
	sync before the swap (some dashboards swallow a missing-table error into zeros), and the
	stored code fingerprint ties the file to the dashboard code that was deployed when it
	was built.
	"""
	from filelock import FileLock, Timeout

	locks = Path(frappe.get_site_path("locks"))
	locks.mkdir(parents=True, exist_ok=True)
	try:
		with FileLock(str(locks / "nakhoda_warehouse_sync.lock"), timeout=0):
			return _sync()
	except Timeout:
		return {"running": True}


def _sync() -> dict:
	started = time.monotonic()
	code_fingerprint = _fingerprint()  # before the copy: code deployed mid-sync leaves a mismatch
	tables = registry()
	folder = warehouse_dir()
	folder.mkdir(parents=True, exist_ok=True)
	stamp = int(time.time())
	tmp, final = folder / f"wh-{stamp}.duckdb.tmp", folder / f"wh-{stamp}.duckdb"

	source = _source()
	job = {**source, "out": str(tmp), "tables": tables, "temp_directory": str(folder / "spill")}
	try:
		result = _run_copy(job, source["password"])
		if not result["tables"]:
			raise RuntimeError("Warehouse sync copied no tables")
		if REQUIRED not in result["tables"]:
			raise RuntimeError(f"Warehouse sync did not copy {REQUIRED}; the dashboards cannot run without it")
		_assert_complete(tmp, tables, result["skipped"])
		os.replace(tmp, final)
	finally:
		tmp.unlink(missing_ok=True)

	frappe.db.set_single_value(
		SETTINGS,
		{"warehouse_file": final.name, "warehouse_synced_at": now(), "warehouse_fingerprint": code_fingerprint},
		update_modified=False,
	)
	# Committed here, not left to the caller: other workers must see the new file now, and
	# this runs in its own background job.
	frappe.db.commit()

	for old in folder.glob("wh-*.duckdb*"):
		if old != final:
			old.unlink(missing_ok=True)

	if result["skipped"]:
		frappe.log_error(
			title="Nakhoda warehouse: tables missing on this site",
			message="Not copied (no such table): " + ", ".join(result["skipped"]),
		)
	return {
		"tables": len(result["tables"]),
		"rows": result["rows"],
		"seconds": round(time.monotonic() - started, 1),
		"size_mb": round(final.stat().st_size / 1_048_576, 1),
		"skipped": result["skipped"],
	}


def _run_copy(job: dict, password: str | None) -> dict:
	script = Path(__file__).with_name("warehouse_sync.py")
	# `-I`: no script-dir on sys.path (this package has modules named like stdlib ones).
	# The job, password included, goes over stdin so it never shows in `ps`.
	proc = subprocess.run(
		[sys.executable, "-I", str(script)],
		input=json.dumps(job),
		capture_output=True,
		text=True,
		timeout=SYNC_TIMEOUT,
		check=False,
	)
	if proc.returncode:
		tail = (proc.stderr or proc.stdout)[-2000:]
		raise RuntimeError("Warehouse sync failed: " + (tail.replace(password, "***") if password else tail))
	return json.loads(proc.stdout.strip().splitlines()[-1])
