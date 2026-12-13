# Cold-load performance log

Format: `Dashboard | Idea | Before | After | Verdict | Why`. Times are cold wall seconds on the scratch
site (`nkjn.localhost`, Administrator, copy of JKM data) from a harness that forces a recompute; the
load average was 4-10 for the runs below, so compare within a row, not across rows. Payloads were
compared with golden JSON saved before any change (volatile keys such as `cache_expires` dropped):
every kept change is IDENTICAL.

## Finance group

Quiet-machine baseline at HEAD (load 3-4): financial 6.4-7.2 s, strategic finance 6.2-6.9 s,
period 4.1-4.7 s. The 165 s / 87 s / 34 s in the brief were measured at load 30-95; compile and
pandas work is CPU-bound, so it scales with load.

| Dashboard | Idea | Before | After | Verdict | Why |
|---|---|---|---|---|---|
| strategic_finance_intelligence | Batch the 13-week scheduled-tax lookups: one ranged GST-output, one GST-input and one monthly TDS query for the horizon (`strategic_finance/data.py` `prefetch_scheduled_taxes`, `_load_scheduled_tax_months`; called from `forecast.py`) | HEAD: 6.2-6.9 s, cpu 4.4 s, 73 statements (21 s of a 33-42 s run at load 5-11) | 4.2-4.8 s, cpu 2.3 s, 47 statements; at load 9: 21.0 s -> 13.4 s | Kept | It issued GST output + input + TDS (about 21 ibis compiles, 17 executes) once per due date per week. GST rows group by month, so a wide window returns the same per-month rows; payload IDENTICAL |
| strategic_finance_intelligence, strategic_finance_period, financial_intelligence | Memoise `permissions._permitted_readers` per (user, doctype) in the existing `insights_ml_permissions` per-request dict | 6-18 resolutions per dashboard, each doing two DocField/Custom Field lookups per child doctype | one per (user, doctype) | Kept | `_permitted_columns`, `_permission_query` and `authorize_dashboard` all resolve the same readers. Keyed by user and cleared by the same reset as the rest of the permission memo; payloads IDENTICAL |
| all three | Memoise the readable-company list (`permissions.readable_companies`, used by `permitted_company`, `permitted_companies`, `ibis_source.default_company`) | `SELECT name FROM tabCompany` 17x (period), 10x (financial), 4x (strategic) | once per (user) per request | Kept | Same `get_list("Company")` result, so user permissions still apply; payloads IDENTICAL. Financial statements 44 -> 27, period 59 -> 39 |
| strategic_finance_period | `calculate_ratio_trends` calls `gross_margin_totals` 18x, each copying and filtering the cached gross-profit frame | 17 of the 18 calls are cache hits (the first pays the one-off fetch) | not changed | Rejected | The filter is a few ms per call at this size; the cost is the single `_gp_lines_all` fetch, which is shared with the sales dashboards |
| financial_intelligence | Merge `_cash_movement_rows` current and prior-year windows into one scan | two scans of about 0.35 s each | not changed | Rejected for now | Saves at most 0.35 s and needs a year-bucket rewrite of two sections; the remaining cost is 41 ibis compiles (about 0.15 s each quiet) and 35 executes, none repeated |
| all three | Cross-process cache of compiled ibis SQL | n/a | not built | Rejected | The compile memo is per process and RQ forks per job, but an expression has no stable key; a collision would return another query's SQL, which `ibis_source` warns against |
| Executive (`get_executive_summary`) | Why it is slow with "warm" domain caches: it never reads them. Each of the nine loaders calls the pure compute (custom window, not the endpoints' 12m default) in a forked child, so the parent's CPU (1.6 s) is only the parent; wall is the slowest child plus the serial parent work | 27.5-37.6 s at load 8-15 (HEAD); children: financial 16.7-28.6 s, risk 12.4-27.5 s, the rest 8-13 s | see rows below | Diagnosis | Domain caches use other keys and periods, so reusing them would change the payload; the fix is less work per child, not cache sharing |
| Executive | `_trend_sparklines(period)` ran serially after the children (it builds its own GL ledger temp table) | 2-4 s after fork_map returned | runs as a 10th forked child | Kept | It reads only `period`; payload IDENTICAL. Wall 20.8 -> 16.3 s (load 10 -> 8) on its own |
| Executive | Warm the per-request memos in the parent before forking (`_resolve_date_filter` -> fiscal year, default company, readable-company list) | each of 8 children paid about 0.8 s for the first `get_list("Company")` and fiscal-year lookup (0.8-1.7 s under load) | paid once, inherited | Kept | Reduces total CPU across children; wall about equal. Best effort: a failure resurfaces in the loader that needs it |
| Executive / financial | `FinancialIntelligence.executive_view()`: the rollup reads only `overview.period.{revenue,profit}` and `cash_flow.{liquid_cash,runway_months,runway_basis}`, but ran all of `train()` (breakdowns, prior periods, gross margin and its whole-history gross-profit fetch, cash movement x2, fixed deposits, receivables, payables, forex) | financial child 13-17 s wall, 6.3-6.5 s cpu | 4.3-4.6 s wall, 0.9-1.0 s cpu | Kept | `light` paths in `_calculate_financial_overview`, `_period_pnl`, `_calculate_cash_flow` stop after the figures the rollup reads, using the same code (`_runway` extracted, shared with the full path). `train()` and the Finance dashboard are unchanged (fin check IDENTICAL) |
| Executive / risk | `run_risk_headline()`: the rollup reads only `overview.aggregate_risk_score` and each `risk_components[...].score`, but ran all of `run_risk_intelligence()` (customer scoring, five tab analyses, predictive) | risk child 10-14 s wall (6-8 s cpu) | 4.7 s wall (1.7 s cpu) | Kept | The four component scores and `_weighted_components` (extracted from `_overview`, used by both) are the same code; `risk_intelligence` page unchanged |
| Executive | Result at load 8-10, whole rollup, cold, all children forked | HEAD 27.5 s / 30.5 s | 13.6 s / 14.5 s (10.5 s best) | Kept | Payload IDENTICAL to HEAD's (only `generated_at` dropped). Slowest child is now sales/procurement/inventory/customer (7-8 s wall), which `PerfOthers` owns |
| Executive | Share the whole-history gross-profit frame (sales, customer, financial all fetch it) by fetching once in the parent | 2-2.3 s per child | not built | Rejected | The prefetch is serial in the parent (about the same 2-3 s on the critical path) and financial no longer needs it |
| Executive | Per-doctype permission resolution warmed in the parent (`_resolve` for the 17 doctypes two or more children use) | 0.1-0.2 s each per child | not built | Rejected | Parent cost (17 x 0.15 s serial) exceeds what the critical-path child saves |
| financial_intelligence (first call in a fresh process) | What the first call pays | first call 11.9 s wall / 5.1 s cpu, repeat 8.4 s / 1.7 s (same process, same load) | not changed | Not avoidable here | About 3.4 s cpu is the per-process ibis compile memo (an RQ job forks fresh, cross-process caching is rejected above), 2.4 s is importing frappe/pandas/pyarrow/ibis, 0.4 s the first `get_list("Company")` (now once per request), 0.4 s the ibis connection. Preloading the libraries would have to happen in the worker start-up, not in a dashboard |

Guards: `nakhoda/tests/test_finance_cold_budget.py` (60 s cold bound for all three, plus: each tax
source queried once for the horizon, range equals month-by-month, monthly TDS equals
`get_tds_summary`, readers and companies resolved once per request).

## Other dashboards

Scope: sales, customer, inventory, procurement, risk, tax, marketing, HR, selling price, manufacturing
(overview + production forecast, the two calls the page makes on mount), ESG (stub, `not_implemented`
in 0.0 s) and model health (the ML page). Executive is not in this group.

Measured with a harness that computes each endpoint inline in a fresh process (`nakhoda_ml_refresh`,
which is what the background job does) and compares the payload with a golden file taken from a pristine
`git archive HEAD` copy. CPU seconds are the comparator: the work is CPU-bound Python and the machine
was shared (load 6-14), and each fresh process pays about 3-5 s of one-off imports (frappe, pandas,
pyarrow) that a warm worker does not. Last HEAD/new pair, run back to back (load 8-14, CPU s, includes
the import overhead): sales 30.4 -> 14.5, customer 17.3 -> 12.1, inventory 23.4 -> 16.0, procurement
34.4 -> 15.3, risk 26.9 -> 14.1, tax 29.9 -> 17.0, marketing 10.1 -> 8.8, HR 11.7 -> 8.8, price 15.6 -> 11.4,
manufacturing 4.5/4.7 -> 4.9/4.3 (no ibis), model health 24.4 -> 23.8 (DB-bound, see below). Quiet machine
(load 6-8), new code, wall s: sales 12.9, customer 9.4, inventory 14.1, procurement 11.4, risk 14.0, tax 14.1,
marketing 4.3, HR 4.4, price 8.2, manufacturing 0.9 + 1.4, model health 17-22.

| Dashboard | Idea | Before | After | Verdict | Why |
|---|---|---|---|---|---|
| all ibis dashboards | Root cause: compile cost scales with table width. `t("Sales Invoice")` is 266 columns and ibis plans every relation as a `Select` naming every parent column, so one `filter -> group_by -> aggregate` compiled in 0.41 s and shipped 5.7 KB of SQL (12 KB for joins/mutates). 25-35 such queries per dashboard = most of the cold time | 0.35-0.47 s compile per query, 8.4 s compile in sales | 0.03-0.05 s per query (0.41 -> 0.047 s micro-bench, same result rows), 3.8 s compile in sales | Kept | `permitted()` made the column boundary with `table.select(keep)` (266 values re-planned in every query). Now `ibis_source.t()` returns one `NarrowedTable` leaf (the readable columns, `narrowed.py`), and `prune_columns` (called inside the compile memo in `ibis_source._cache_compiled_sql`) cuts each leaf to the columns the query reaches, also dropping the pass-through columns of a `mutate`. Output schema is re-checked after the rewrite; unknown relation types (Distinct, Union, DropColumns...), subquery relations and any error fall back to the unpruned expression. Payloads IDENTICAL on all 12 endpoints |
| all | First cut: narrow only the permitted columns by rebuilding a plain `DatabaseTable` in `permissions.permitted` | procurement 17 -> 12.5 s CPU, price 13.5 -> 9.9 | n/a | Rejected | Broke payloads: a bare/filter-only plain `DatabaseTable` compiles to `SELECT *`, which returns the physical columns the schema does not list (`33 columns passed, passed data had 34 columns` on GST Return Log), swallowed by callers as 0/0. `NarrowedTable` compiles to an explicit column list so it cannot |
| all | `ibis.options.sql.fuse_selects=False` | modest compile gain | n/a | Rejected | Changes the SQL shape of every query; the root cause above removes the cost without it |
| all | Parallel sections with fork_map | n/a | not built | Rejected | Does not reduce CPU; the cause was repeated planning of wide projections, not serial waiting |
| sales, customer, inventory, procurement, risk, tax, marketing, HR, price | Process start-up: first query of a fresh process costs 1.5-2.5 s (pandas/pyarrow import) | 2.0-2.6 s on the first query of each run | unchanged | Not a dashboard cost | Paid once per RQ worker, not per dashboard; it is inside every number above and the cold-budget test |
| tax | `get_gst_output_tax` / `get_gst_input_tax` join of the invoice and tax tables | 0.55-2.1 s per call incl. start-up | 0.3-0.6 s | Kept (via the root cause) | The join of two 250+/40-column tables is now pruned to name, posting_date, base_net_total, parent, account_head, gst_tax_type, base_tax_amount |
| model health (ML page) | `gl_anomaly._rank_entries`: single-scan window-function rewrite of the three CTE references | 3.0 s quiet, 5-8 s under DB contention | window variant did not finish in 300 s on a loaded DB [INFERENCE: slower, not verified] | Rejected | MariaDB evaluates the CTE once per reference (3 scans of GL Entry); a window rewrite is a different float accumulation and was slower. Left as the floor of this page: the 17 ibis queries the seven trainers run, this one the largest |
| model health | Share `get_sales_forecast`/`DemandForecasting` between page sections | 2.0-3.5 s (first heavy query) | not changed | Not done | The page runs every trainer live by design (`_describe`: "trained now" must be true); a memo across trainers would show a model as trained without running it |
| model health (ML page) | Row cache: each model's health row is stored per user + permission set + engine (`utils._scoped`) with a version of the tables its trainer reads (count + newest `modified` of the rows the user may read, via `t()`), today's date, language and default company; reused while the version is unchanged, 1 h TTL backstop, never for error rows, bypassed by Refresh, dropped by Retrain (`model_ops._describe_cached`, `_TRAINER_TABLES`) | warm open 9-12 s (every open retrained all 7 models) | warm open 0.3-0.9 s in a worker that has run a query; 3.4 s in a brand-new process (first query pays the pandas/pyarrow import) | Kept | A trainer is deterministic over its data, so rerunning it on an unchanged ledger reproduces the same row; `trained_at` now says when it really ran. Tables per trainer come from tracing every trainer's compiled SQL; `test_declared_tables_cover_what_trainers_read` fails if one starts reading another table. Payload IDENTICAL except `trained_at` |
| model health | `ensure_dependencies()` imports sklearn, scipy, statsmodels on every open to report versions: 4-9 s in a worker that has not loaded them (13 s under cProfile) | 4-9 s on the first open per worker | 0 s on a hit (shared entry per `sys.executable`, 1 h, Refresh bypasses) | Kept | The answer is the same for every user and every worker of that interpreter; not user data |
| model health / Ledger Anomalies | `gl_anomaly._rank_entries`: join the (few hundred row) per-account stats to the global aggregate first, then join entries to that once, instead of joining the global aggregate to every entry then the per-account stats | 4.3-6.1 s | 3.3-3.8 s (same load) | Kept | EXPLAIN: the old shape re-ran the CTE and nested-looped; output compared with HEAD byte for byte (`gl_head.json` == `gl_new.json`) |
| model health | Single-scan variants of the rank: scalar subqueries for the global mean/std (4.7-5.1 s, a third scan per scalar), window functions (did not finish in 300 s), narrow stage-1 then fetch details (-0.25 s only) | | | Rejected | Slower or negligible; DB floor for the cold rank is about 2.5 s for 35k of 84k GL rows |
| manufacturing overview, production forecast | Why they print 0.0 s cold | | | Not a cache hit, not a stub | The scratch site has 0 Work Orders, 0 BOMs, 0 Job Cards, 0 Production Plans: with the cache bypassed (`nakhoda_ml_refresh`) the overview computes live in 0.2 s with 0 ibis compiles and a payload of zeros, and the forecast returns "Insufficient data for production forecasting" in 0.01 s. Cost with real work orders is not measured here [INFERENCE: it reads through frappe.qb, not ibis, so the pruning does not apply] |
| ESG | Endpoint is a stub (`not_implemented`) | 0.0 s | 0.0 s | n/a | Nothing to measure |

Guards: `nakhoda/tests/test_model_health_cache.py` (row reuse, version change, refresh, errors, per-user key, declared tables, second open under 3 s), `nakhoda/tests/test_column_pruning.py` (pure DuckDB: pruned results equal unpruned for filter/group,
mutate, join, semi-join, count, subquery; bare tables, Distinct and plain tables are left alone) and
`nakhoda/tests/test_other_dashboards_cold_budget.py` (site: one mutate+aggregate over the 266-column
Sales Invoice names fewer than 1500 SQL characters and compiles in under 3 s; each of the 12 first-load
endpoints computes cold in under 25 s; the whole module ran in 92 s).

Remaining cost: model health cold (7 trainers, first open of the day or after a data change) is 8 s in a
worker that already imported its libraries and 20 s in a brand-new process at load 10-12, of which
`_rank_entries` is 3-4 s (35k of 84k GL entries, MariaDB floor about 2.5 s), the first query's one-off
pandas/pyarrow import about 2 s, and the six other trainers 0.1-1.7 s each (product recommendations runs four
scans of the invoice-item join, 1.7 s). Not changed: rewriting those queries changes the float/Decimal path of
the payload.
