# Constraints

Last reviewed: 2026-12-02 (agent draft, pending owner approval)
App: `nakhoda`
Frappe version: v16.61.0 (read from `apps/frappe/frappe/__init__.py`); Nakhoda declares `frappe >=15`

> Quality bar for `nakhoda`. Read it before writing code. Do not weaken it to make a change pass; open an exception row instead.

## Floor (always enforced)

- No new `# noqa` or `# type: ignore` in `nakhoda/` without an exception row below
- No `frappe.db.sql` anywhere in `nakhoda/` (app code, jobs, patches, moved controllers): use the ORM or `frappe.qb`. No exception rows; a ported raw-SQL site is rewritten
- No skipped or deleted tests without a reason in the commit message; existing tests are not edited to pass (repo rule: ask first)
- No secrets in source
- Patches use the ORM or `frappe.qb` only (`frappe.db.set_value`, `frappe.qb.update`), never `frappe.db.sql`
- `nakhoda/` code outside `insights_bridge.py` never imports `insights.*`
- This file is not weakened to make a failing change pass

## Enforced with numbers

| Dimension | Rule | Command | Runs at |
|---|---|---|---|
| Ruff lint | Zero errors | `ruff check nakhoda/` | pre-commit (config: `pyproject.toml`, line-length 110, tabs) |
| Ruff format | Zero errors | `ruff format --check nakhoda/` | pre-commit |
| No-site tests | All pass | `python -m unittest nakhoda.tests.<module>` with `NAKHODA_CACHE` set | every change |
| Fixture tests | All pass | build `/tmp/semantic-bench/erp.duckdb` once (`python -m nakhoda.tests.semantic_bench.build`), then run `test_permissions`, `test_engine`, `test_bench` | every pin or engine change |
| Site tests | Suite exits 0 | `bench --site <scratch> run-tests --app nakhoda` | CI, scratch site only (`allow_tests 1`) |
| Migration | Exits 0 on a fresh site | `bench --site <scratch> migrate` | pre-release |
| Dependencies | Zero incompatibilities | `uv pip check` | after any pin change |
| Clean room | Passes | `NAKHODA_COPYLEFT_ROOTS=<stock upstream> python -m unittest nakhoda.tests.test_clean_room` | every port batch |
| Endpoint guard | Every `@frappe.whitelist` in `nakhoda/api` has a permission check or documented delegate | `nakhoda.tests.test_endpoint_guard` (to be written, P4) | CI |
| Frontend | Build and vitest pass | `yarn build`, `yarn test` in `frontend/` | CI |

## Measured, not yet enforced

| Metric | Today | Direction |
|---|---|---|
| No-site tests (sqlglot 27.29, jkm env) | operations 24, ml 15, dashboard 25, semantic 5, router 8 pass | must not fall |
| Fixture tests (sqlglot 27.29) | permissions 31, engine 9, bench 25 pass | must not fall |
| Fixture tests (sqlglot 30.22) | engine: 1 error (`test_a_join_may_read_a_stored_query`) | must reach 0 in P1b |
| Line coverage | not measured (no site has Nakhoda) | set the baseline on the scratch site, then hold it |

## Exceptions

| ID | Rule | Path | Reason | Owner | Expires |
|----|------|------|--------|-------|---------|
| none open | | | | | |

Maximum lifetime 90 days; an exception with no owner and expiry is invalid.
