# DuckDB engine for the intelligence dashboards

Optional. Off by default (`Nakhoda Intelligence Settings` → *Query Engine* = `MariaDB`).

## What it does
With *Query Engine* = `DuckDB`, `ibis_source.connection()` opens a read-only DuckDB file instead of
MariaDB. The file is a full copy of the tables the dashboards read, rebuilt by
`nakhoda.intelligence.warehouse.sync` and swapped in atomically (`wh-<epoch>.duckdb` under
`<site>/private/nakhoda_warehouse/`). Only the ibis queries move. Everything that goes through
`frappe.qb` / `frappe.db` (strategic finance, the PyPika collectors) still reads MariaDB.

MariaDB is the fallback: the engine is used only when it is enabled, the file exists, it is younger
than *Warehouse Max Age (hours)* (default 26) and the dashboard code has not changed since the sync
(`warehouse_fingerprint`). Otherwise the request reads MariaDB, so a dead sync job degrades speed,
not correctness.

## Moving parts
| Piece | Where |
|---|---|
| Table list (`registry()`) | AST scan of `t("<DocType>")` calls under `intelligence/**` and `api/intelligence/**`, plus `permissions.permission_tables()` (tables the row-permission SQL reads, e.g. `tabCompany Restriction`). Nothing hand-kept. |
| Sync | `warehouse_sync.py`, run as a **subprocess** (`python -I`, credentials on stdin). DuckDB's `mysql` extension aborts inside a process that also loads MySQLdb. `ssl_mode=disabled` only for localhost DB hosts. |
| Completeness | The new file must hold every registry table (or list it as skipped) before the swap; otherwise the previous file stays. |
| Schedule | daily cron (`0 0 * * *`, scheduler timezone) `warehouse.refresh` → enqueues `sync` on the `long` queue. No-op unless DuckDB is enabled. |
| Cache | `utils._scoped` appends `warehouse.cache_token()` (`mysql` or `duckdb:<synced_at>`), so payloads never cross engines or survive a resync. |
| Permissions | on DuckDB `permitted()` transpiles the MariaDB permission SQL with sqlglot (`mysql` → `duckdb`); an untranslatable query raises, it never returns unfiltered rows. |
| Dialect | `gl_ledger()` uses `CREATE OR REPLACE TEMP TABLE`; the weekly series uses `sales_intelligence.iso_week_label` (same string on both engines). |
| Collation | the DuckDB connection is opened with `default_collation="nocase"` to match MariaDB's case-insensitive `=`. |

## Rules for dashboard code
- Every `order_by(...).limit(n)`, `nlargest`, `ntile`/`qcut`, `rank`, `first()` and model-training input
  needs a **unique final sort key**. DuckDB does not return ties in a stable order; MariaDB happened to.
  `tests/test_determinism.py` shows the shuffle-invariance pattern.
- Do not catch broad exceptions around ibis queries: a missing warehouse table then shows up as zeros
  (India tax did this; `engine_gap` re-raises DuckDB catalog errors there).
- A new `t("<DocType>")` is picked up by the next sync automatically; until then the fingerprint check
  keeps requests on MariaDB.

## Limits
- Full rebuild every sync (`shortcut:` in `warehouse.py`): 51 tables / 304k rows took 77–190 s on the
  scratch copy under load, ~20 s on a quiet machine. `permission_tables()` is part of that cost.
- Data is as fresh as the last sync (rebuilt daily at 00:00) on top of the existing dashboard cache.
- Any edit to a file under `intelligence/**` or `api/intelligence/**` drops requests to MariaDB until
  the midnight rebuild.
- Rows deleted at the source vanish only at the next full rebuild.
- Memory: each reader is capped (`memory_limit` 2 GB, 4 threads, spill to `nakhoda_warehouse/spill`).
