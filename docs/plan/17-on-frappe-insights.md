# Nakhoda on Frappe Insights: strip-down and Coale Insights port

Plan · audit date 2026-11 · re-verified against source · supersedes `00-REPORT.md` §0/§6.9 ("Nakhoda is a competitor, not an extension").

Evidence: Nakhoda at `9557e02`; Coale Insights fork `~/ERPNext/jkm/apps/insights` branch `jkm`;
upstream `frappe/insights` `version-3` (3.51.0) fetched as remote `frappe`. Line counts are
non-test and approximate. Nothing was built. Claims marked `[unverified]` become gates below.

---

## 0. Target architecture

```
Frappe 15/16 ── Insights 3.51 (stock, unmodified) ← data sources, tables, workbooks, queries,
   │               charts, dashboards, sharing, alerts, CSV upload, query cache, standard workbooks
   └── Nakhoda (required_apps = frappe, insights)
         ├─ semantic layer        (DocType metadata → business meaning)
         ├─ agent                 (closed-grammar operations → Insights Query v3)
         ├─ verified queries, MCP plugins, notebooks, quota/tiers
         ├─ ML operations         (forecast, detect_anomalies, segment, score)
         ├─ DashboardPatch        (Intelligence Template dashboards + patch/revert)
         └─ Coale intelligence    (ml/, strategic-finance, executive, tax, ... + SPA pages)
```

Rule: **one module (`nakhoda/insights_bridge.py`) is the only file that imports `insights.*`.**
Everything else talks to that. Insights upgrades then break one file, not forty.

## 1. Decisions needed before any code (D1–D7)

| # | Decision | Why it blocks | Default if unanswered |
|---|---|---|---|
| D1 | **Reverse the "not an extension" rule.** `pyproject.toml` says "Deliberately NOT insights"; `CONTRIBUTING.md` clean-room section says copy none of Insights. | Depending on Insights makes Nakhoda + Insights one deployed work; the dual-licence option the CLA protects narrows. Both are AGPL, so compliance is fine; optionality is the cost. | Accept: depend on Insights at runtime, still copy none of its source. |
| D2 | **Clean-room test vs porting Coale code.** `tests/clean_room.py` `discover_roots()` scans every `*/apps/insights` on the machine (17 benches, **including the Coale fork**). Porting fork code fails CI by design. | Measured (§1.1): the intelligence code itself is clean against upstream; the gate must be pointed at stock upstream only. | Set `NAKHODA_COPYLEFT_ROOTS` to stock upstream checkouts only (CI already sets roots explicitly); port only fork-only files that pass; re-header per CLA. |
| D3 | **Which Insights and Frappe versions.** Stock `version-3` (3.51). Upstream declares `frappe >=15,<18`. The Coale fork declares `>=16,<17` yet runs on Frappe-15 benches. | 7 of the 17 benches with Insights are on Frappe 15 (gardatest 15.123, genetest, hotel, hotelv15, kimzon, pitot, supermarket); 10 are on 16. gardatest is a Kenya-branch bench. Raising Nakhoda to `>=16` would cut it off. Desk islands and ERPNext/HRMS standard workbooks need Frappe ≥ 16.60 `[INFERENCE: degrade gracefully on 15]`. | Keep Nakhoda `frappe >=15,<18` (matches Insights). Insights bound is not expressible in `required_apps` (names an app, optional `@branch`, no version; `frappe/installer.py` `parse_required_app_name`), so: `before_install` hook reads `insights.__version__` and raises outside `>=3.50,<4`; bench pins branch `version-3` in `apps.json`. |
| D4 | **Agent-per-dashboard.** Coale has ~15 chat agents + 27 skills with free-form prompts; Nakhoda's agent is a closed grammar. | Two agent models cannot coexist. | Nakhoda's agent wins; each Coale agent becomes a Nakhoda `skill` (templates already carry a `skill` key). |
| D5 | **Permission semantics.** Insights refuses a site table the desk user cannot read: `InsightsTablev3.get_ibis_table` → `check_table_permission` raises Not Permitted. Nakhoda returns an empty table ("no permission means no rows"); `test_permissions_live.py:162` asserts `got == 0` on Nakhoda's own engine. | The bridge must pick one behaviour. Per repo test-protection rule no test is edited to pass. | Preserve Nakhoda's contract in the bridge: catch Insights' Not Permitted, return an empty frame + notice. Whether the engine-level test stays untouched depends on D6 (only under D6-A). Adopting Insights' refusal instead needs your approval. |
| D6 | **The "rows your permissions removed" notice and the permission tests.** `pipeline.notice` (`pipeline.py:158-202`) is not just `policy_for`: it calls `excluded_resolver` → `row_filter` (the sqlglot translator), `compile_pipeline` over the complement of permitted rows, and `connector.execute`. All three are on the §2.1 strip list, and Insights' `get_ibis_table` only filters or refuses, so the complement cannot come through it. Callers: `api/__init__.py:89`, `nakhoda_verified_query.py:107`. The permission tests (`test_permissions_live.py:157-166`, `GateB`, `ExcludedRows`, `Notice`) exercise Nakhoda's own `FrappePolicy`, `for_user`, `compile_pipeline` and `connector`, so they are **not** an oracle against Insights; they cannot "pass unchanged" once those are stripped. | Without a choice the P2 gate is unreachable and the strip size is wrong. Per the repo test-protection rule, no test is rewritten or deleted without your approval. | **C** (default, pending a spike): run the pipeline prefix twice through Insights, once as the caller and once under `insights.permission_user.permission_user("Administrator")` (a real context manager, `permission_user.py`); the count/sum difference is the removed rows. No translator, no second connector. Rows only, not columns. Server-side only. **A:** keep `engine/permissions.py` (543), the compile stack and a site connector for agent questions; strip shrinks by about 1k+ lines (recount); two execution paths can diverge; tests stay as they are. **B:** downgrade to `injected(operations, policy, queries)` (table and reason, no counts); loses the issue #919 answer in `14-frontend-design.md` §3; the 12 notice/excluded tests and the live oracle need rewriting. |
| D7 | **Phase 8 conflict.** `docs/plan/12-build-plan.md` Phase 8 gate: "no ML surface exists… if a reviewer can point at the ML part of the UI, the 147 `api/ml` endpoints were moved, not deleted." `tests/test_no_ml_surface.py` enforces it (no ML-named file, no `/ml`/`/forecast`/`/anomalies`/`/segment`/`/score` route, no `forecast`/`detect_anomalies`/`is_anomaly`/`anomaly_score` outside `Chart.vue`). Coale pages carry those terms (e.g. `intelligence/ManufacturingIntelligence.vue`, `TaxIntelligence.vue`), so a verbatim page port fails it. | P4/P5 as first drafted contradict Nakhoda's own gate. Retiring the test needs your approval. | **(b)** Coale domains become Intelligence Templates plus the four ML operations, rendered by `Chart.vue`; no ML page is ported; the test is untouched. This shrinks P4/P5. (a) reverse Phase 8 only on your explicit word. |

**D3 evidence** (re-fetched `git fetch frappe`; `git show <ref>:pyproject.toml`): both upstream refs carry the same block.

| Ref | `insights.__version__` | `[tool.bench.frappe-dependencies]` |
|---|---|---|
| `frappe/version-3` | 3.51.0 | `frappe = ">=15.0.0,<18.0.0"` |
| `frappe/develop` | 3.50.0-dev | `frappe = ">=15.0.0,<18.0.0"` |
| `nvumabaranda/apps/insights` (local `develop`, not the `frappe` remote) | 4.0.0-dev | `frappe = ">=17.0.0-dev,<18.0.0"` |

The third row is a different line (a 4.x checkout) and is not a target. The Coale fork's `jkm` branch is the only fork in scope.

### 1.1 D2 measurement

Method: `python -m nakhoda.tests.clean_room --audit` over a copy of every fork-only non-test `.py`, `.vue`, `.ts`, `.js` file (305 files, 41,853 windows), with `NAKHODA_COPYLEFT_ROOTS` set to (a) stock `version-3` 3.51 and (b) the older `nvumabaranda/apps/insights` baseline. Same result both ways.

| Result | Value |
|---|---|
| Copied windows | 193 of 41,853 (0.5%) |
| Files with hits | 6: `query/ChartSectionEmptySvg.vue` (80), `components/Controls/ColorPicker.vue` (51), `utils/colors.ts` (31), `query/components/NumberFilterPicker.vue` (28), `components/Controls/ColorInput.vue` (2), `api/files.py` (1) |
| Hits in intelligence code (`ml/`, `agents/`, `analytics/`, `ai/`, `ai_reasoning/`, `api/ml/`, `intelligence/`, strategic-finance, financial) | 0 |

The 6 hit files are generic UI controls and an upload helper, not intelligence. Do not port them.
Provenance note: 144 of 221 fork-only `.py` files carry a "Frappe Technologies" copyright header in their first 3 lines. That is scaffold boilerplate (the audit found no copied windows in those files), but it asserts Frappe's copyright. Re-header when porting, if you hold the copyright.
Shared frontend utilities the intelligence pages import: `utils/{format,status,chartTheme,dateRangePresets}`, `helpers/{api,toasts}`, `composables/{useCurrency,useQueryParam}` are fork-only (portable). `helpers/constants.ts` and `session.ts` are upstream and must be rewritten, not copied.

## 2. Audit: what Nakhoda keeps, strips, or merges

### 2.1 Strip: Insights/Frappe already provides it (~5k of ~15.1k Python, ~1.9k lines of pages)

| Nakhoda | Replaced by | Notes |
|---|---|---|
| Doctypes: Workbook, Query, Chart, Dashboard, Dashboard Chart, Folder, Data Source, Table, Table Import Log (~1.3k) | `Insights Workbook / Query v3 / Chart v3 / Dashboard v3 / Data Source v3 / Table v3 / Table Import Job+Log` | Both hold `operations` JSON. |
| **Split, not delete:** `engine/operations.py`, `expression.py`, `pipeline.py`, `cache.py` (~0.4k goes) | Insights `ibis_utils` + `Insights Query v3.execute` | **Goes to the bridge:** `compile_pipeline`, `_compile`, `_table`, `_boolean`, `_apply`, `_join`; `expression.compile_expr`/`_compile` and the Ibis builders; `pipeline.run`/`_compute`; `cache.py` (Insights caches results: `execute_ibis_query(cache=True)`, 10-minute expiry). **Stays:** the closed-grammar validator (`validate_pipeline`, `_validate_one`, `split_pipeline`, `source_tables`, `query_reference`, `expression.validate`/`is_aggregate` and the admitted-function registry) and `pipeline.notice`/`injected`. |
| `connectors/` (658) | Insights data source connectors | Insights also covers BigQuery and ClickHouse. |
| `permissions.py` (179), workbook share rules | Insights permission + 3.50 role sharing | |
| `api/workbooks, data_sources, data_store, files, query` (~2.3k) | Insights `api/*` | `files` verified: 3.51 has CSV/Excel upload (`api/__init__.py` `create_uploads_if_not_exists`, `_read_uploaded_table`; `UploadCSVFileDialog.vue`; `tests/test_file_uploads.py`). It writes to a separate `insights_file_uploads` DuckDB source, not one shared warehouse as Nakhoda's did. |
| `engine/permissions.py` (543) | Insights "site data follows desk only" (ADR `docs/adr/site-data-follows-desk-only.md`, applied inside `get_ibis_table`) | **Depends on D6.** Under C or B it goes once the replacement tests pass (rewrite needs your approval). Under A it stays whole with `compile_pipeline` and a site connector. `policy_for` alone does not support the notice. |
| Frontend pages: Workbooks, WorkbookBuilder, Queries, QueryBuilder, DataSources*, DataStore (~1.9k lines) + WorkbookSidebarSection, ShareDialog, ConnectSource, UploadTable, QueryBuilder components, matching composables/stores | Deep links into the Insights SPA (`/insights/workbook/...`) | |

### 2.2 Keep: nothing in Insights does this

`semantic/` (1.5k), `agent/` (3.1k: manager, thread, providers, tiers, quota, router, verified, plugins/MCP, charts, subscription auth), `engine/ml.py` (330), `engine/notebook*.py` (Docker kernel), **the DashboardPatch stack**: `engine/dashboard.py` (302, closed `add_chart`/`set_filter`/`remove_item` grammar over Intelligence Template `panels[]`), `api/dashboards.py` (187, `panel_data`, `apply_dashboard_patch`, `revert_dashboard_patch`), the `Nakhoda Dashboard Version` doctype (revert store; `dashboard` is a Link to `Nakhoda Intelligence Template`; `prior_panels` read by `NakhodaIntelligenceTemplate.revert`) and the **`DashboardsPage` / `DashboardBuilderPage` UI**, which call `templates.list_dashboards` and the patch APIs (confirmed in `composables/useDashboard.js`). Also: the grammar validator and notice from §2.1, doctypes Semantic Model/Field, Metric, Verified Query, Agent Run, Thread Turn, MCP Server, Space, Settings (AI), Intelligence Template/Metric/ML Operation, the Ask/correction UI (AskPage, AskPanel, DashboardAskPanel, Inspector, ReportView, TemplateGallery), AI/Semantic settings pages, `bench/` eval harness, all 31 test files except those for stripped parts.

**Open:** DashboardPatch targets Template `panels[]`. If §2.3 moves panels into Insights standard workbooks, retarget the patch grammar to `Insights Dashboard v3` items, or keep panels in the Nakhoda doctype. Decide in P3.

### 2.3 Merge: overlap, pick one

| Area | Decision |
|---|---|
| Intelligence Template shipping (`api/templates.py`, 617 lines) | Pure-aggregate panels → Insights **standard workbooks** (`<module>/insights_workbook/<name>/<name>.json`; `migrate.py` runs `standard.import_shipped()` and `standard.delete_unshipped()`). ML/skill metadata stays as a thin Nakhoda doctype pointing at the workbook. Caution: `delete_unshipped` removes a standard workbook no app ships any more. |
| Charts in answers (`VegaChart`, `agent/charts.py`) | Agent emits `Insights Chart v3` configs; render with Insights charts where saved, keep Vega only for transient answers. |
| AI provider code | Nakhoda's (providers, tiers, quota). Drop the Coale equivalents. |

### 2.4 Kept modules that reference stripped parts (rewire list)

| Where | Reference | Change |
|---|---|---|
| `agent/thread.py:213` | lists `Nakhoda Query` rows on a data source for DashboardPatch `normalise` | list `Insights Query v3` through the bridge |
| `api/dashboards.py:148,164`; `api/templates.py:462` | panels name a `Nakhoda Query` and a `Nakhoda Data Source` | panels store `Insights Query v3` names (or inline operations); data source maps to `Insights Data Source v3` (Site DB) |
| `nakhoda_verified_query.py:91` | `Nakhoda Data Source` link | Link to `Insights Data Source v3` |
| `api/templates.py:39-41`, `api/dashboards.py:29-31` | import `pipeline`, `cache`, `for_connector` | route through the bridge |
| `semantic/curation.py:142` | comment about `Nakhoda Query` in retrieval | update vocabulary |
| `Nakhoda Intelligence Template` (6 shipped templates, `source_query`, `panels`) | query references | re-point to Insights queries |

### 2.5 Agent integration surface Insights ships (3.50+)

Upstream `insights/api/ai/`: `search.py` (business-vocabulary search with usage counts), `lineage.py` (what reads a query), `verify.py` (run a workbook end to end). All use `frappe.get_list`, so they honour permissions. These are the agent's tools; Nakhoda does not rebuild them. Endpoints need the `Insights User` role (`insights_whitelist`), so Nakhoda users must hold it.

### 2.6 Translating the grammar (P2 risk)

Operation *types* are a subset: Nakhoda's `source, join, filter, select, summarize, order_by, limit` ⊂ Insights' 17 (`source, join, union, filter, filter_group, select, rename, remove, cast, mutate, sql_column, summarize, order_by, limit, pivot, sql, code`). Argument *shapes* differ:

| | Nakhoda | Insights |
|---|---|---|
| Expression | closed JSON AST: `{col}`, `{lit}`, `{fn,args}` | filter takes `{column, operator, value}` or `{expression: {expression: "<string>"}}`; mutate takes a string expression |
| Measures | `{name, expr}` with aggregate AST | `measures` / `dimensions` with column + aggregate |

A nested AST (e.g. `sum(mul(a,b))`) must be emitted as an Insights string expression via `mutate` then `summarize`. The Nakhoda validator runs first, so Insights' wider expression language is never reachable from the agent. Semantic fidelity (`div` is always real-valued, `avg` is real) is a gate, not an assumption.

Ad-hoc runs: `Insights Query v3.workbook` is mandatory, but `execute()` runs unsaved documents ("A chart runs through a query document that is never saved"; `execution_reference`). The bridge should use unsaved documents; verify in the P2 spike `[unverified]`.

## 3. Coale Insights → Nakhoda port map

| Coale (fork) | Nakhoda destination | Conflict / action |
|---|---|---|
| `ml/` (59 files), `analytics/`, `api/ml/`, `reports/executive_reports` | `nakhoda/intelligence/…` | Permission state re-measured (§3.1): better than the 2026-08-11 dossier, not clean. Port routes reads through the bridge's permission gate. |
| `agents/`, `ai/`, `ai_reasoning/`, `api/dashboard_chat.py`, `api/ai_insights.py` | Nakhoda `agent/` skills; delete the Coale provider code | See D4. |
| 15 fork-only doctypes (AI Insight Alert/Feedback/Share, AI Knowledge Base/Document, AI Usage Log, Dashboard AI Agent Config, Insights AI Query, Insights Financial Action, Insights Territory Geo Map, Search Activity Log/Favorite, Dashboard Chat Session, Executive Report, Insights Notebook) | Nakhoda module | Keep names so data stays. Patch reassigns `tabDocType.module`. Never have two apps own the same doctype at once. |
| `Insights Settings` (+650 lines of AI, breakeven, tax fields) | Nakhoda Settings (AI part already ported) + new `Nakhoda Intelligence Settings` | Copy stored values **before** stock Insights replaces the fork; stock `Insights Settings` drops the fields and orphans the values in `tabSingles`. |
| Scheduler: `ml_engine.refresh_all_dashboards`, `reset_ai_quota`, `executive_reports.*`, cron 06:00/13:00 `refresh_dashboard_caches` | Nakhoda `hooks.py` | |
| Override `dashboard_chart.get` | Drop or re-check against 3.50 desk islands (`insights/desk.py` hooks `Dashboard Chart`) | `[unverified]` |
| Frontend: `intelligence/` (38 files, 13.5k lines), `components/strategic-finance`, `components/financial`, IntelligenceChart, DashboardChatButton, 11 routes | Nakhoda SPA | Gap measured in §3.2. |
| Tests (47 Coale backend test files; 9 frontend vitest files) | Nakhoda `tests/` | Ported with the code they cover. |

### 3.1 Permission state of the intelligence layer (re-measured)

| Measure | 2026-08-11 dossier | Now (fork `jkm`) |
|---|---|---|
| Raw SQL call sites (`frappe.db.sql` / `.sql(`) in `ml/`, `analytics/`, `api/ml/`, `agents/` | 222 | 31 |
| References to `permitted_company` / `authorize_dashboard` / `apply_user_permissions` | none | 34 |
| Whitelisted functions with no guard token (185 scanned across `api/`, `analytics/`, `agents/`, `ai/`, `ml/`) | 17 unauthenticated | 41 (**upper bound**) |

The 41 include non-intelligence endpoints (telemetry, user, subscription) and false positives (`send_message` is `allow_guest=False`; `territory_performance` delegates to a guarded function). It needs a manual triage in P4, not an assumption either way.

### 3.2 Frontend gap

| | Coale | Nakhoda |
|---|---|---|
| frappe-ui | 0.1.142 | 1.0.0-beta.29 |
| Used components | Badge (25), Button (15), Tabs (9), Select, ListView, Dialog, Breadcrumbs, FormControl, Textarea, LoadingIndicator, `ECharts` | all present in beta.29 |
| Deep imports | `frappe-ui/src/components/Charts/{types,axisChartOptions,donutChartOptions}` | files exist in beta.29; signatures `[unverified]` |
| Missing in Nakhoda | `echarts`, `lucide-vue-next` (27 imports), `vitest` (9 test files), the palette/token lint scripts | Nakhoda charts are Vega |

## 4. Environment

| Item | Now | Needed |
|---|---|---|
| duckdb | env 1.3.2; Frappe 16.61, Insights 3.51 and Nakhoda require `~=1.4.3` | 1.4.x |
| sql_metadata | env 2.20; Frappe requires `~=3.0.1` | 3.0.x (needs sqlglot ≥ 30.12) |
| sqlglot | env 27.29; fork and Nakhoda pin `<28`; Insights 3.51 pins `~=30.22` | drop both `<28` pins |
| sqlparse | env 0.5.5; Frappe requires `~=0.6.0` | 0.6.x |
| ibis | env 11.0.0 | stays `~=11.0.0` |
| `uv pip check` | 6 incompatibilities | 0 |

`uv pip install --dry-run` of the Frappe/Insights pins into the jkm env proves **resolution only**: duckdb 1.4.5, sql-metadata 3.0.1, sqlglot 30.22.0, sqlparse 0.6.1, ibis unchanged. It says nothing about runtime. Measured below. Not applied to the env.
Nakhoda's `pyproject.toml` comment about "ibis 10.5 held by insights" is obsolete; remove it.

**Pin-bump runtime check (measured).** Overlay of `sqlglot==30.22.0` (and separately + `duckdb==1.4.5`) onto the jkm env via `PYTHONPATH`, same tests, fixture built with `python -m nakhoda.tests.semantic_bench.build` (3 min):

| Module | sqlglot 27.29 (now) | sqlglot 30.22 | + duckdb 1.4.5 |
|---|---|---|---|
| `test_permissions` (31) | OK | OK | OK |
| `test_engine` (9) | OK | **1 error**: `Composition.test_a_join_may_read_a_stored_query` → `ValueError: schema names don't match input data columns` at `to_pandas()` | same error |
| `test_bench` (25), `test_ml` (15), `test_operations` (24) | OK | OK | OK |

So the bump breaks Nakhoda's own compiled join over a stored (aggregated) query; duckdb is not the cause. Cause not isolated further `[unverified]`; upstream's `pyproject.toml` comment says ibis 11 needs `connectors/compilers.py` and `_hide_ctes_from_ibis` shims for sqlglot's `except_`/`with_` until ibis 12. `engine/permissions.py:143,407,465` call `sqlglot.parse_one(...)` inside `except Exception` that fails closed (empty table / no notice, never unfiltered), so a sqlglot API break there would be silent; the fixture-backed permission tests pass on 30.22, which covers those paths for the recorded fragments.

Baseline (jkm env, today). **No-site, no-fixture:** `test_operations` 24, `test_ml` 15, `test_dashboard` 25, `test_semantic` 5, `test_router` 8 pass. **Skipped without the DuckDB fixture** (`/tmp/semantic-bench/erp.duckdb`; the skip reason is the missing fixture, not a missing site): `test_permissions` 20 of 31, `test_engine` 9 of 9, `test_bench`. With the fixture built, all of `test_permissions` (31), `test_engine` (9), `test_bench` (25) pass on sqlglot 27.29. No site has Nakhoda installed (no `tabNakhoda*` tables on `gardatest.local`; not installed on `jkm`), so `test_permissions_live` (site oracle) and the gold pipelines have not been run `[unverified]`.

## 5. Phases and gates

Each gate is a command, as in `12-build-plan.md`.

| Phase | Work | Gate |
|---|---|---|
| P0 | Resolve D1–D7. Create branch. Work on a scratch bench/site, not the live `jkm` site. | Decisions recorded as ADRs in `.agentic-os/decisions/`. |
| P1 Install | `hooks.required_apps = ["frappe","insights"]`; `before_install` version check (D3); align pins (§4); install stock `version-3` + Nakhoda on a clean scratch site. | `uv pip check` clean. Insights in the bench but not on the site: `bench install-app nakhoda` auto-installs it (`frappe/installer.py` recurses over `required_apps` **before** `before_install`). Insights absent from the bench: fails. Insights outside `>=3.50,<4`: `before_install` raises (it must raise; returning False aborts silently), but Insights is already installed on the site by then (no rollback); the gate asserts the raise. |
| P1b Pin bump, before any bridge | Apply the §4 pins. Build the fixture. Fix the `test_a_join_may_read_a_stored_query` break, or prove it moves to the bridge. | After the bump, on the scratch site and with the fixture: `test_engine`, `test_permissions` (incl. `test_permissions_live`), `test_bench`, `test_ml`, `test_operations`, `test_dashboard`, and the gold pipelines all pass. Any red here is pin breakage, not P2 translation breakage; P2 does not start until this is green. |
| P2 Bridge | Add `insights_bridge.py`; agent emits grammar → Insights `operations` (§2.6) → unsaved `Insights Query v3.execute`; ML ops run on the result frame; D5 and D6 handling. | Gold pipelines (`tests/gold_pipelines.py`) give identical frames; `bench_baseline.jsonl` accuracy gate still ≥ the stored baseline with PREMIUM disabled; a denied user reads zero rows **through the bridge** (the §D6 replacement for the engine-level `test_permissions_live` check, once approved); the notice reports removed rows by the D6 method, or is explicitly dropped under B. |
| P3 Strip | Delete the §2.1 Strip rows; rewire §2.4; DashboardPatch stack stays. Deep-link UI. No data-migration patch: Nakhoda is not installed on any site. | `grep -r "Nakhoda Workbook"` empty; `test_dashboard*` green; Nakhoda tests green; SPA builds. |
| P4 Backend port | Move Coale backend + doctypes + settings per §3, one domain at a time (sales, customer, inventory, procurement, financial, risk, tax, executive). Each domain behind the permission gate. | Per domain: ported Coale tests pass; every `@frappe.whitelist` function has a permission check or a documented delegate (§3.1 triage closed). |
| P5 Frontend port | Per D7(b): each Coale domain becomes an Intelligence Template rendered by the kept DashboardsPage; port only non-ML shell UI. Under D7(a) only: ECharts pages, `lucide-vue-next`, `vitest`. | `test_no_ml_surface` green and unmodified; template renders on the scratch site against the same data as the fork. |
| P6 Cutover | On a copy of the jkm DB: install Nakhoda with the moved doctypes, copy Insights Settings values, swap `apps/insights` to stock, migrate. Then the Kenya benches: `afrodrill` (Frappe 16.61) and `gardatest` (**Frappe 15.123**); the Tax agent stays Kenya-specific. Other benches that carry Insights are out of scope. | Row counts of all 15 fork-only doctypes equal before/after; dashboards render identical numbers on a fixed date range; gardatest passes on Frappe 15. |
| P7 Retire | Archive the fork branches. Keep `frappe` as the only upstream remote. | |

## 6. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Clean-room gate scans the Coale fork (D2) | High | `NAKHODA_COPYLEFT_ROOTS` = stock upstream only; ported files re-audited per phase. |
| Permission contract differs: Insights refuses, Nakhoda returns empty (D5) | High | Bridge preserves Nakhoda's contract; verified through the bridge by the P2 gate (D6). |
| Notice needs the strip-listed compile stack and an unfiltered handle (D6) | High | Decide D6; spike the two-run method (C) against a restricted user before P2. |
| Grammar translation changes numeric semantics | High | Gold-pipeline frame equality gate (P2). |
| Intelligence endpoints without permission checks (§3.1) | High | Manual triage of the 41; audit is a P4 gate. |
| Stock Insights wipes fork settings fields on migrate | High | Copy values first (P6); dry-run on a DB copy. |
| Kenya cutover on Frappe 15 (gardatest) | Medium | Keep `frappe >=15`; run P6 there before declaring done; `/api/v2` exists on 15.123. |
| Bad Insights version already installed when `before_install` refuses | Medium | Bench pins branch; gate asserts the raise; document manual `uninstall-app`. |
| `delete_unshipped` removes standard workbooks an app stops shipping | Medium | Ship workbooks under stable names. |
| Insights 3.50 breaking changes (POST-only endpoints, Insights User becomes System User, v2 removed) | Medium | Bridge module only; jkm has no v2 data and 0 workbooks. |
| Frontend library gap (§3.2) | Medium | Component audit at the start of P5. |
| Nakhoda is "Early, Phase 0"; installed nowhere | Medium | Eval harness is the regression net through P2–P3. |
| Insights `version-3` and `develop` diverge | Low | Pin `>=3.50,<4`. |

## 7. Not checked

Whether `execute()` runs an unsaved query end to end (§2.6); fidelity of every grammar translation; the 41 endpoints individually; `frappe-ui` beta.29 chart-option signatures against the Coale pages; `Insights User` role behaviour for non-System users in Nakhoda; Docker availability for notebooks; whether Frappe-15 benches can take Insights 3.51's desk-island features; the Nakhoda live tests (no site).

---

> **Update 2026-12-02 (see `docs/SPEC.md`, authoritative).** D7 = full port: Phase 8 ("no ML surface") is reversed by an ADR; all 186 Coale intelligence endpoints and the `src2/intelligence` frontend are ported, computed on demand under the caller's permissions, no stored scores. D8: Nakhoda keeps only what neither Coale nor stock Insights has; duplicates (providers/quota/OAuth, 6 templates) are removed in P5b behind the `bench_baseline` gate. Anything above that says otherwise is superseded.
