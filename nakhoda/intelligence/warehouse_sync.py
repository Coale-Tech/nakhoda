# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt

"""Copy MariaDB tables into a DuckDB file. Run as a SUBPROCESS by `warehouse.sync`.

DuckDB's `mysql` extension must never load inside a process that also holds a
MySQLdb connection (every Frappe worker): it aborts in `SSL_free`. This script
therefore imports nothing but the standard library and duckdb, and is started with
`python -I` so the sibling modules of `nakhoda/intelligence` cannot shadow anything.

The job arrives as JSON on stdin, never argv, so the DB password is not visible in
the process list::

    {"out": ".../wh-1.duckdb.tmp", "tables": ["tabGL Entry", ...], "temp_directory": "...",
     "host", "port", "socket", "user", "password", "database", "ssl_mode", "ssl_ca"}

Prints one JSON line on success: {"tables": [copied], "skipped": [missing], "rows": n}.
Any failure copying a table that exists exits non-zero: a half-filled warehouse would
silently answer dashboards with partial numbers.
"""

import json
import sys

import duckdb


def _q(value: str) -> str:
	return "'" + str(value).replace("'", "''") + "'"


def _ident(name: str) -> str:
	return '"' + name.replace('"', '""') + '"'


def main() -> None:
	job = json.load(sys.stdin)
	db = duckdb.connect(job["out"], config={"temp_directory": job["temp_directory"]})
	db.execute("LOAD mysql")

	# A secret, not a connection string: a password with a space or quote cannot break it.
	fields = [f"HOST {_q(job['host'])}", f"PORT {int(job['port'])}", f"USER {_q(job['user'])}"]
	fields += [f"PASSWORD {_q(job['password'])}", f"DATABASE {_q(job['database'])}"]
	if job.get("socket"):
		fields.append(f"SOCKET {_q(job['socket'])}")
	db.execute(f"CREATE TEMPORARY SECRET nakhoda_src (TYPE mysql, {', '.join(fields)})")

	dsn = f"ssl_mode={job['ssl_mode']}"
	if job.get("ssl_ca"):
		dsn += f" ssl_ca={job['ssl_ca']}"
	db.execute(f"ATTACH {_q(dsn)} AS src (TYPE mysql, SECRET nakhoda_src, READ_ONLY)")

	listing = db.execute("SELECT table_name FROM duckdb_tables() WHERE database_name = 'src'")
	existing = {row[0] for row in listing.fetchall()}
	copied, skipped, rows = [], [], 0
	for name in job["tables"]:
		if name not in existing:
			skipped.append(name)
			continue
		db.execute(f"CREATE TABLE {_ident(name)} AS SELECT * FROM src.{_ident(name)}")
		rows += db.execute(f"SELECT count(*) FROM {_ident(name)}").fetchone()[0]
		copied.append(name)

	db.execute("DETACH src")
	db.execute("CHECKPOINT")
	db.close()
	print(json.dumps({"tables": copied, "skipped": skipped, "rows": rows}))


if __name__ == "__main__":
	main()
