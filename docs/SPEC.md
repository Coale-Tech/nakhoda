# Spec: Nakhoda on Frappe Insights (strip-down + Coale Insights port)

> Written before any code. Approved explicitly before implementation starts.
> Detail and evidence: `docs/plan/17-on-frappe-insights.md` (the "plan"). This spec is the contract; the plan is the audit behind it.

---

## Objective

**What we're building:** Nakhoda becomes an add-on app that requires Frappe and stock Frappe Insights (3.51), keeps only what neither provides, and absorbs every Coale Insights intelligence feature so the Coale fork of Insights can be retired.

**Why now:** the fork has no shared git history with upstream and carries pins that conflict with Frappe 16.61 (`uv pip check`: 6 incompatibilities). Upstream Insights 3.50+ already ships workbooks, query v3, charts, dashboards, sharing, CSV upload, query cache and standard workbooks.

**Primary users:** Nakhoda User / Nakhoda Admin (ask questions, template dashboards), Insights User / Admin (Insights UI), System Manager (settings, install).

**Success looks like:**
1. `bench install-app nakhoda` on a clean scratch site installs stock Insights, then Nakhoda, and refuses an out-of-range Insights.
2. An Ask question runs through Nakhoda's closed grammar into stock Insights, returns the same frames as today's engine on the gold pipelines, and a restricted user sees only permitted rows plus a "narrowed by your permissions" flag (no count, D6-B).
3. **Nothing from the Coale intelligence dashboards is lost (your directive, D7 = (a)).** Every domain dashboard, chart, score, verdict, ML result, chat and setting that Coale Insights has today is reachable in Nakhoda on a copy of the jkm database with the same numbers as the fork for the same user, company and date range. The ML endpoints, pages and scores are ported, not dropped.
4. `apps/insights` can be swapped from the fork to stock `version-3` with no loss of the 15 fork-only doctypes' data or of `Insights Settings` values.

**Alternatives considered:**

| Option | Why it lost |
|---|---|
| Upgrade the Coale fork to upstream 3.50 | Fork and upstream share no history; every upgrade is a hand-merge; pins stay in conflict. |
| Stock Insights + a separate add-on app (new app) | The user chose Nakhoda as that app. |
| Keep Nakhoda standalone (status quo) | Duplicates workbooks, queries, charts, dashboards, connectors, upload and cache that Insights ships. |
| Keep Nakhoda's engine for agent questions and use Insights only for saved objects (D6-A) | Allowed as a fallback; two execution paths can diverge. |

---

## Assumptions surfaced

1. Frappe 16.61.0, ERPNext 16.61.0, HRMS 16.60.1 on bench `~/ERPNext/jkm`, default site `jkm` (read from `__init__.py` and `common_site_config.json`).
2. Nakhoda is installed on no site (no `tabNakhoda*` tables on `jkm` or `gardatest.local`), so there is no Nakhoda data to migrate.
3. Work happens on a scratch bench/site, not the live `jkm` site. Redis for the jkm bench is down; MariaDB is up.
4. Upstream `version-3` declares `frappe >=15,<18`. **Superseded (user, 2026-12):** Nakhoda requires Frappe 16.60+ (Frappe Flow runs the AI layer, starting with the executive-report schedule). `install.check_frappe_version` and `pyproject.toml` enforce it, so Kenya's `gardatest` (Frappe 15.123, no Flow) cannot install Nakhoda until it is upgraded.
5. The Coale fork's intelligence code is original relative to upstream (193 of 41,853 shingle windows matched, none in intelligence code); the 6 matching UI/upload files are not ported.
6. No commits, pushes or deploys are made without being asked. The Insights fork and mkaguzi trees are not touched.
7. Decisions D1-D7 take the defaults below unless you change them.

| # | Decision | Default |
|---|---|---|
| D1 | Reverse "Nakhoda is not an extension" | Depend on Insights at runtime; copy none of its source |
| D2 | Clean-room gate | `NAKHODA_COPYLEFT_ROOTS` = stock upstream only; port fork-only files that pass; keep existing file headers unchanged (re-heading is a copyright call for you) |
| D3 | Versions | Nakhoda `frappe >=15,<18`; `before_install` raises outside Insights `>=3.50,<4`; bench pins `version-3` |
| D4 | Agents | Nakhoda's closed-grammar agent wins; each Coale agent becomes a skill |
| D5 | Permission semantics on the agent's bridge | **Changed by doubt cycle 1:** pass Insights' `NotPermitted` refusal up (catch only `insights.not_permitted.NotPermitted`, then `forget_refusal`); no empty frame, because a count over it becomes a false 0. Nakhoda's "zero rows" contract stays for Nakhoda's own tables. Needs your OK (Ask-first) |
| D6 | Notice and permission tests | **Changed by doubt cycle 1: D6-B.** The two-run "N rows removed" count is withdrawn (it is a binary-search oracle over hidden rows and refused doctypes). Show Insights' own "narrowed by your permissions" flag with no count. Replacing the `Notice`/`ExcludedRows` tests needs your OK |
| D7 | Phase 8 gate ("no ML surface exists", `docs/plan/12-build-plan.md` Phase 8, `nakhoda/tests/test_no_ml_surface.py`) | **(a) full port, chosen by your directive "I don't want to lose anything".** Phase 8 is reversed by an ADR (P0). All fork functions are ported under `nakhoda.api.intelligence.<domain>` (and `nakhoda.api.ai_settings` etc.), computed on demand under the caller's permissions, **copied as is except a named exception list**: the Redis compiled-SQL tier, the `ml_engine` dashboard cache and its warm-up, Executive Report schedulers and recipients, guest endpoints, `permitted_company` None semantics, tax company choice, `frappe.get_all` in search, and the 2 `frappe.db.sql` sites (see Permission rules). **No stored score tables.** `test_no_ml_surface` is retired and replaced by the guard and parity tests; deleting that test needs your explicit OK at Gate B |
| D8 | What Nakhoda keeps of itself | **Only what neither Coale Insights nor stock Insights has** (your directive). Removed now: the 9 workbook-family doctypes (stock). **Duplicates removed in phase P5b, not now, because kept code imports them** (`manager.py:32`, `thread.py:51`, `tiers.py:79`, `plugins.py:318/477/504`, `api/ai.py:25`, `hooks.py:199`, `operations.py`, `pipeline.py:108`, `engine/dashboard.py:4,19`): Nakhoda's `agent/providers.py`, `quota.py`, subscription OAuth (replaced by Coale `ai/provider_factory`, `ai_reasoning`, AI Usage Log); the 6 Intelligence Templates (replaced by the Coale dashboards). **Kept as unique:** closed-grammar pipeline and validator, semantic layer, structure router, Verified Query, Agent Run/Thread Turn, MCP, notebook sandbox, Space, dashboard patch/revert, gold pipelines, and the ML grammar ops (`engine/ml.py`, 4 of the 11 ops, agent-callable, which Coale's Python ML is not). Intelligence Template, Metric and ML Operation doctypes stay only as the patch target of DashboardPatch until its target is re-pointed in P5b. Until P5b the app has two provider stacks, two kimi/chatgpt OAuth logins, two quota systems, two AI settings singles, and 6 templates beside the Coale dashboards |

---

## Terms and phases

| Term | Meaning |
|---|---|
| Coale fork | `~/ERPNext/jkm/apps/insights`: the CoaleTech copy of Frappe Insights with extra intelligence code (branches `jkm`, `kenya`) |
| jkm, afrodrill, gardatest | Benches/sites that run Insights: `jkm` (Frappe 16, live, default), `afrodrill` (Kenya, Frappe 16.61), `gardatest` (Kenya, Frappe 15.123) |
| Closed grammar | Nakhoda's 7-operation pipeline JSON that the agent emits; validated before execution so it cannot reach arbitrary SQL |
| Gold pipelines | `nakhoda/tests/gold_pipelines.py`: forty questions as grammar pipelines, each compared row for row with its gold SQL in `semantic_bench/questions.py` |
| `PREMIUM` | The top model tier in `nakhoda/agent/router.py`; reached only by escalation after a validation failure. "Disabled" = no premium model configured (the free-first default) |
| `NAKHODA_COPYLEFT_ROOTS` | Env var: colon-separated list of Insights roots the clean-room test compares against. Default scans every `*/apps/insights`, including the fork |
| Notice | Nakhoda's "N rows were removed by your permissions" message (`pipeline.notice`); `ExcludedRows`/`Notice` are its test classes |
| DashboardPatch | The kept stack that lets the agent patch a template dashboard and revert it (`engine/dashboard.py`, `Nakhoda Dashboard Version`) |
| Semantic Model / Field / Metric, MCP Server | Kept: the business-meaning layer the agent reads, and the MCP plugins that expose Nakhoda tools |
| Verified Query vs Query | Query (removed) = a saved ad-hoc query; Verified Query (kept, submittable) = a reviewed question/pipeline the agent may reuse |
| `permission_user(user)` | Context manager in `insights/permission_user.py` that runs Insights code as a given user (e.g. Administrator) |
| sqlglot, duckdb, ibis, sql-metadata, sqlparse | Libraries Nakhoda's engine and stock Insights both use; pins must resolve together |
| `bench_baseline.jsonl` | `nakhoda/tests/bench_baseline.jsonl`: recorded per-question accuracy of the agent on the forty questions |
| `frappe-doubt-driven-development` | A skill the builder agent runs before an irreversible step (the two patches); its doubts and checks go to `tasks/retro.md` |

| Phase | Content | Depends on | Gate |
|---|---|---|---|
| P0 | Branch, ADRs for D1-D8 (the D7 ADR reverses Phase 8) | Gate A | scratch bench exists |
| P1 | `required_apps`, `before_install`, aligned pins | P0 | `test_install` |
| P1b | Pin bump to sqlglot 30.22 / duckdb 1.4 | P1 | all P1b tests green |
| P2 | `insights_bridge.py` translator and tests | P1b | bridge tests + gold pipelines |
| P3 | Strip the 9 DocTypes, rewire callers | P2 | `grep` clean, dashboard tests |
| P4 | Port the intelligence backend by domain: `ml/` (28k lines), 186 endpoints, schedulers, agents, settings, doctypes; rewrite the 2 `frappe.db.sql` sites (`api/ml/utils.py:771,802`) and `semantic/profile.py` with `frappe.qb`; ibis stays (approved rule); inventory the 239 direct `frappe.qb`/`get_all`/`db.count` sites in 43 files and record each one's scoping | P2 (parallel with P3 on disjoint files); shared foundation first (`ml/base.py`, `api/ml/ibis_source.py`, `api/ml/permissions.py`, `api/ml/utils.py`, `api/response.py`) | `test_intelligence_parity` per domain; `test_endpoint_guard`; `test_no_raw_sql` |
| P5 | Port the intelligence frontend (`src2/intelligence/`, 32 `.vue`, about 10k lines) into the Nakhoda SPA as routes, with echarts and vitest; Vega `Chart.vue` stays for the agent | P4 per domain | every dashboard tab renders on the fixture; vitest; build; browser journeys |
| P5b | Unify duplicates: an adapter puts the kept agent loop on Coale's `ai/provider_factory` and AI Usage Log quota, drops Nakhoda's providers/quota/subscription auth, re-points DashboardPatch at the Coale dashboard definition (or keeps Template as the only target), then removes the 6 templates | P4, P5 | `bench_baseline.jsonl` accuracy not below recorded; `test_router`, `test_dashboard`, gold pipelines green; no kept module imports a removed one |
| P6 | Cutover on a copy of the jkm DB, then Kenya benches | P3-P5b | row counts, numbers match |
| P7 | Retire fork branches | P6 | your go |

The scratch environment starts empty (fresh site, Frappe 16 + Insights `version-3` + Nakhoda), then is loaded with the jkm copy only in P6. A Frappe 15 site is a second scratch site in P6 (open question 7).

---

## DocType model

No new submittable or naming-series DocTypes. Naming for every moved DocType is unchanged.

| Change | DocTypes | Rule |
|---|---|---|
| **Removed** (9, stock duplicates) | Workbook, Query, Chart, Dashboard, Dashboard Chart (child), Folder, Data Source, Table, Table Import Log | No data to migrate (assumption 2). Deleted in P3 after the bridge passes. |
| **Retained, unique to Nakhoda or depended on by it** (14) | Semantic Model, Semantic Field (child), Metric, Agent Run, Thread Turn, MCP Server, Space, Settings (single), Notebook Run, Dashboard Version, Verified Query, Intelligence Template, Intelligence Metric (child), Intelligence ML Operation (child) | Semantic layer, MCP, dashboard revert and verified queries exist in neither Coale nor stock (name search of files and doctypes). Intelligence Template stays because DashboardPatch patches `Template.panels` |
| **Retained, link changed** | Verified Query (submittable): `data_source` Link `Nakhoda Data Source` → `Insights Data Source v3` | A patch is unnecessary: no installed rows. |
| **Moved in from the fork** (15) | AI Insight Alert, AI Insight Feedback, AI Insight Share, AI Knowledge Base, AI Knowledge Document, AI Usage Log, Dashboard AI Agent Config, Dashboard Chat Session, Executive Report, Insights AI Query, Insights Financial Action, Insights Notebook, Insights Territory Geo Map, Search Activity Log, Search Favorite | Names and fields kept so data survives. Module changes by re-import of the Nakhoda JSON in the single cutover migrate (see Patches). Never two apps owning one DocType JSON at once. |
| **New** (1) | Nakhoda Intelligence Settings (single) | Receives the fork's `Insights Settings` AI, breakeven and tax fields. Values copied after the stock swap, by the post_model_sync patch and `after_install` (see Patches). |

Hook rules for moved DocTypes: unchanged controllers; any `frappe.db.sql` inside them is rewritten to the Frappe ORM or `frappe.qb`. No exceptions.

---

## Permission matrix

Roles as they exist in the source DocType JSON (read from disk).

| DocType | Nakhoda Admin | Nakhoda User | Insights Admin | Insights User | Insights Viewer | System Manager |
|---|---|---|---|---|---|---|
| Agent Run, Thread Turn | rwcd | rc own | - | - | - | rwcd |
| Semantic Model, Metric, Space, Intelligence Template | rwcd | r | - | - | - | rwcd |
| Verified Query (submit) | rwcds | rwc | - | - | - | rwcds |
| Dashboard Version | rwcd | r | - | - | - | rwcd |
| MCP Server, Notebook Run | rwcd | - | - | - | - | rwcd |
| Settings, Intelligence Settings (single) | rw | - | - | - | - | rw |
| AI Insight Alert, AI Knowledge Base, AI Usage Log, Dashboard AI Agent Config, Executive Report, Search Activity Log | - | - | - | r | - | rwcd |
| AI Insight Feedback, AI Insight Share | - | - | - | rc | - | rwcd |
| Dashboard Chat Session | - | - | - | rwcd | rwc | rwcd |
| Insights AI Query | - | - | - | rwc | rc | rwcd |
| Insights Financial Action | - | - | rwcd | rwc | - | rwcd |
| Search Favorite | - | - | - | rcd | - | rwcd |
| AI Knowledge Document, Insights Territory Geo Map | no permission rows today | | | | | |

`Insights Viewer` does not exist in stock Insights (stock roles: Insights Admin, Insights User). It is a fork-only role: see Open questions. Moved DocTypes keep their roles unchanged. No new `if_owner` or `match` conditions are added by this spec. Row-level data access for agent and intelligence queries follows Frappe desk permissions (Insights `check_table_permission`, `apply_user_permissions`), with D5/D6 for behaviour and notice.

---

## Workflow

None. Verified Query keeps its `docstatus` submit/cancel behaviour. No Frappe Workflow DocType is added.

---

## Controller / hook behaviour

`hooks.py` changes:

```python
required_apps = ["frappe", "insights"]
before_install = [check_frappe_version, check_insights_version]   # raise outside Frappe >=16.60 / Insights >=3.50,<4
# added: flow_agents / flow_triggers (executive-report schedule on Flow Triggers, nakhoda/ai/executive.py)
# kept: nakhoda_intelligence_templates, add_to_apps_screen, website_route_rules, permission hooks
# removed: _WORKBOOK_FAMILY permission_query_conditions / has_permission
# added from fork: scheduler reset_ai_quota and per-user refresh_dashboard_caches only (skips disabled users).
#   NOT ported: ml_engine.refresh_all_dashboards (C2). executive_reports.* schedulers replaced by Flow Triggers (C3).
```

Rules:
- `before_install` must `frappe.throw`, never return False (returning False aborts silently). Insights is already installed when it runs; that is documented, not hidden.
- `nakhoda/insights_bridge.py` is the only module that imports `insights.*`.
- The closed-grammar validator (`validate_pipeline`, `source_tables`, `query_reference`, function registry) runs before any translation. The agent can never reach Insights' wider expression language.
- A kept module may not import `nakhoda.engine.pipeline.run`, `cache`, `connectors`, or `engine.permissions.for_connector` after P3.
- All ported user-facing strings are wrapped in `_()` (frontend: `__()`).

---

## API surface

Internal (not whitelisted): `insights_bridge.run(operations, user, cap) -> DataFrame`, `insights_bridge.narrowed(operations, user) -> bool` (D6-B: Insights' own "narrowed by your permissions" marker, no count), `insights_bridge.list_queries(...)`. Server-side only; never callable with a client-supplied user. Line numbers for `ibis_source.py`/`permissions.py` in this spec refer to the fork files being ported.

Kept whitelisted (`/api/v2/method/nakhoda.api.*`): ask/agent, templates, dashboards (`panel_data`, `apply_dashboard_patch`, `revert_dashboard_patch`), semantic, notebooks, ai settings. Each keeps its current permission check.

Removed: `nakhoda.api.workbooks`, `data_sources`, `data_store`, `files`, `query` (the UI deep-links to Insights).

**Under D7 = (a):** the fork's whitelisted functions are all ported, so nothing is lost. Counted by `@frappe.whitelist` decorator in the fork (186 in `api/`, `ai/`, `analytics/`):

| Package | Count | Target module |
|---|---|---|
| `api/ml/` domain files: breakeven 7, customer 21, esg 3, executive 16, financial 8, hr 9, inventory 12, manufacturing 6, marketing 5, price 2, procurement 10, risk 2, sales 15, strategic_finance 3, tax 5 | 124 | `nakhoda.api.intelligence.<domain>` |
| `api/ml/` `search` 8, `general` 15, `model_ops` 5, `__init__` 1 | 29 | `nakhoda.api.intelligence.{search,general,model_ops}` |
| `ai/` (`kimi_code_auth` 4, `openai_codex_auth` 4, `openrouter_client` 2) | 10 | `nakhoda.api.ai_settings` |
| `api/` non-ML (`dashboard_chat` 7, `telemetry` 3, `documents` 2, `shared` 2, `ai_insights`, `app`, `knowledge_base`, `subscription`, `translations`, `user` 1 each) | 20 | `nakhoda.api.*` by feature |
| `analytics/` (`collectors/api.py` 2, `ml_engine.py` 1) | 3 | `nakhoda.api.intelligence` |

**Permission rules for the port** (doubt cycle 1, applied to on-demand compute):
- Every ported endpoint calls `frappe.has_permission(..., throw=True)` or documents the delegate it relies on; the crude scan flagged 41 as unguarded and each is triaged in P4. `allow_guest` is never set.
- **Two scoping models in the fork; the port corrects the unsafe parts (DoubtFullPort, verified against fork source).** (1) Ibis path: `ibis_source.t()` → `permissions.permitted()` fails closed on rows and columns. (2) Direct `frappe.qb`/`get_all`/`db.get_value` sites (239 sites, 43 files) apply **no row permission**, and the earlier claim that they are gated by `authorize_dashboard`/`permitted_company` is **false**: only 4 modules call `permitted_company` (`breakeven_engine.py:50`, `budget_variance_intelligence.py:83`, `strategic_finance/model.py:75`, `collectors/base.py:26`); tax uses the site-wide default company (`india_tax_intelligence/model.py:84-107`). In the fork `permitted_company` returns None meaning "every company this user may see" (`permissions.py:327-341`), correct for a multi-company reader and safe on the ibis path, but on a direct read None becomes "no company filter". **Port rule:** `permitted_company` keeps its contract (None stays valid on the ibis path, so consolidated multi-company views and Administrator parity survive). Direct-read sites use a new `permitted_companies()` (`frappe.get_list("Company", pluck="name")`, which applies User Permissions) and filter with `company.isin(allowed)`, or the single chosen company; they raise `PermissionError` only when the allowed list is empty or a requested company is outside it. Tax stops using the site default. Sites that cannot be company-scoped are listed in `docs/path2.md` (keyed by module + function qualname + doctype) with your sign-off. `frappe.get_all` is banned in ported code (AST test) except fixed metadata reads; use `frappe.get_list` or `t()`. Endpoints that take a document name run `frappe.has_permission(doctype, "read", doc=name, throw=True)` first (e.g. `customer_360_detail`). Row-limiting by territory on path 2 stays out of scope (open question 8), but wrong-company reads are fixed.
- **Caches and scheduled jobs (three Critical findings).** (a) The fork's Redis compiled-SQL cache key uses `str(expr)`, which ibis truncates at 80 characters, so two restricted users can share a key and read each other's rows (reproduced on ibis 11.0.0, `ibis_source.py:101-145`). The port drops the Redis tier; the in-process tier is keyed on `expr.op()`; any persistent cache is keyed on the full compiled text plus the permission user; `utils._compute` stops enabling pyarrow materialisation unconditionally. (b) `ml_engine` dashboard cache key has no user and is warmed daily as Administrator, so a restricted user receives the Administrator payload (`ml_engine.py:75-110`): the key includes `frappe.session.user` and `refresh_all_dashboards` is not ported; no scheduled job may warm a cache that a whitelisted function reads. (c) Executive Report: the daily/weekly/monthly schedulers compute as Administrator and store `report_data` readable by every Insights User, and `send_executive_report` emails to client-supplied recipients with hardcoded fallback addresses. The port computes reports only on request, as the requester; `report_data` and the PDF are readable by the owner and System Manager only; recipients come only from stored settings, never request parameters; no hardcoded addresses; PDFs use `tempfile` under the site's private folder. Cached payloads store the user's permission-set hash in the key and the cache read re-runs `authorize_dashboard`; refresh skips disabled users.
- **Endpoints dropped or gated (needs your OK, Ask-first).** Seven `allow_guest` endpoints (`documents 2, shared 2, telemetry 3 minus any not guest, translations 1, user 1`) are not ported: stock Insights provides `view.py`, `translations.py`, `user.py`, and the ported guest `run_doc_method` would bypass stock's `runs_as` model and resurface un-shared dashboards. The "186" count is recounted at runtime with `frappe.whitelisted` (it misses `@insights_whitelist()` functions) in P4. Chat endpoints require the Nakhoda Intelligence role and read on the dashboard doctypes; knowledge-base retrieval filters chunks through `frappe.get_list`, and AI Knowledge Base/Document get DocPerm rows. `get_ai_status`/`test_connection` require System Manager. `api/ai_insights.py` re-raises `frappe.PermissionError`. AI answer cache key includes the user. Every `Insights Settings` read in the 21 ported files (51 references) is retargeted to `Nakhoda Intelligence Settings`, enforced by a static test; the import test also flags string doctype names matching `^Insights .* v3$` outside `insights_bridge.py`.
- **Clean-room scope (measured).** Audit with `NAKHODA_COPYLEFT_ROOTS=/tmp/ups/insights:<stock v3.2.0 checkout, the closest tag to the fork's 3.2.0-dev; the fork's git history is fork-only, so no merge-base exists>`: `ml/`, `api/ml/`, `analytics/`, `ai/`, `ai_reasoning/`, `reports/`, `agents/` have **0 copied windows**. The fork's top-level `api/` fails (365 windows) in `app.py`, `shared.py`, `subscription.py`, `telemetry.py`, `translations.py`, `user.py` (plus `data_sources`, `data_store`, `files`, `permissions`, `workbooks`, which are not ported): these are old stock files, **not copied**; `shared`, `telemetry`, `translations`, `user` are already dropped, and `app.py` and `subscription.py` are rewritten or dropped in P4. The 15 moved doctype folders and `src2/intelligence` are audited in P4/P5, and any failing window is rewritten (the fork's `insights/doctype` as a whole fails at 612 windows only because it also holds stock doctypes). The other 144 files with a "Frappe Technologies" header outside these trees are unmeasured.
- **D6-B correction.** `insights_bridge.run` returns `(frame, scope)` from the same build (never a second build), reading `user_permissions.scope(user)`. Stock never marks narrowing by role conditions (`if_owner`, `permission_query_conditions`), so the UI says "may be narrowed by your role" when such a condition applies; `test_bridge_permissions` adds an `if_owner` user.
- A denied user's request returns Frappe's permission error, not a silent zero.
- `insights_bridge.py` (D5/D6) serves the agent's closed-grammar path only; intelligence code keeps the fork's behaviour except the exception list in D7. `narrowed`/scope reads `user_permissions.scope(user)` (stock `api/authoring.py:132` and `insights_chart_v3.py:282` call it the same way, independent of the query run).
- Any read of stock Insights tables goes through the bridge (the only importer of `insights.*`) or the ORM/`frappe.qb`; no `frappe.db.sql`.

**Why this is Python and not templates.** The grammar has 7 operations, 4 named ML operations and a small function set (no `case`, `round`, conditional aggregates). Spike (code read only): `calculate_revenue_metrics` is partial, `customer._composite_health_score` and `risk_intelligence._risk_verdict` are not expressible. So the 28k lines are ported as Python and the closed grammar stays for the agent only.

---

## Reports & prints

No new Report or Print Format.

### UI surface

| Screen | Surface | Roles | Journey step |
|---|---|---|---|
| Ask, Inspector, ReportView, AskPanel | Vue SPA `/nakhoda` (kept) | Nakhoda User | Ask a question, correct it |
| DashboardsPage, DashboardBuilderPage | Vue SPA (kept) | Nakhoda User/Admin | Open a template dashboard, patch it by chat, revert |
| Intelligence dashboards, one tab set per Coale domain (`src2/intelligence/`, 32 `.vue`) | Nakhoda SPA routes, ported as is (ML-named routes and components return; Phase 8 reversed) | Insights User, Nakhoda User | Domain dashboards, drill-down, chat |
| Workbooks, Queries, Data Sources, Data Store, Builders | **Removed**; deep link into Insights SPA | Insights User | Author and browse |

Frontend stack: frappe-ui 1.0.0-beta.29, Vue 3, vite 5, tailwind 3, `echarts` and `vitest` (added for the ported intelligence components), Nakhoda's Vega `Chart.vue` for the agent. Design tokens only; no hardcoded colours.

---

## Patches & fixtures

| Patch | Purpose | Idempotent | Dry-run on copy |
|---|---|---|---|
| ~~`adopt_coale_doctypes`~~ | **Removed after doubt cycle 2.** Ownership is the app folder holding the JSON, not a column; `bench migrate` re-imports the 15 JSONs under module Nakhoda and keeps the data tables. A hand-set module adds risk and no gain | n/a | n/a |
| `nakhoda.patches.v1_1.copy_insights_settings` in `[post_model_sync]`, and the same function called from `after_install` (`bench install-app` marks patches done without running them) | Guarded on the source (`Insights Settings` DocType and Singles exist, else no-op). Copies plain fields with `frappe.db.get_singles_dict` / `set_single_value`, only where the destination is empty. Copies the 10 Password fields via `get_decrypted_password` / `set_encrypted_password` (not `tabSingles`, which holds a mask). Re-parents `Insights Territory Geo Map` rows (`parent="Insights Settings"`) with `frappe.db.set_value` | required | required (P6) |

Cutover order (one `bench migrate`, never two apps with one DocType JSON): stock Insights code swapped in, Nakhoda installed with the 15 JSONs and the Settings DocType, then migrate. No save of stock `Insights Settings` before the copy (it deletes fork-only Singles). Stock Insights' own 54 patches also run in that migrate; the P6 copy dry-run counts rows of the 15 doctypes, Singles and `__Auth` before and after, and diffs each Nakhoda JSON against its fork JSON ignoring `module`.

Rehearsal on a jkm DB copy (P6): stock's `check_legacy_v2_data_before_upgrade` counts `tabInsights Query`, a table the fork's 3.2 lineage never had, and aborts the migrate with error 1146. Nakhoda's `before_migrate` hook (`nakhoda.install.mark_legacy_v2_check_done`) records that guard as run when the table is absent; a site that has the table runs the real check. `install-app` also needs the other installed apps' own Python dependencies (e.g. india_compliance's `titlecase`), because their `after_app_install` hooks run.

Fixtures: Intelligence Templates ship as app files (no fixtures). Pure-aggregate panels ship as Insights standard workbooks under `<module>/insights_workbook/<name>/<name>.json`, imported on migrate; `delete_unshipped` removes a standard workbook no app ships, so names stay stable. `frappe-doubt-driven-development` is invoked before these patches run on any copy (irreversible data move).

---

## Test plan

| Test | Scenario | Type |
|---|---|---|
| `test_install` | Insights in bench, not on site: install pulls it in; Insights absent: fails; Insights out of range: `before_install` raises | Integration (scratch site) |
| Pin-bump gate (P1b) | `test_engine`, `test_permissions` (incl. live), `test_bench`, `test_ml`, `test_operations`, `test_dashboard`, gold pipelines green on sqlglot 30.22 / duckdb 1.4 before any bridge. Today `test_engine::test_a_join_may_read_a_stored_query` fails on 30.22 | Integration |
| `test_bridge_translate` | AST → Insights operations for each of the 7 operation types; `div` and `avg` stay real-valued; Insights-only functions rejected before translation | Unit |
| `test_bridge_run` | Gold pipelines return identical frames through the bridge; unsaved `Insights Query v3` executes | Integration |
| `test_bridge_permissions` | Denied user reads zero rows from Nakhoda tables and gets Insights' refusal (not an empty frame) for refused Insights tables (D5); the narrowed flag carries no count and no second Administrator run exists (D6-B); a test fails on any `import insights` outside `insights_bridge.py` and on a bridge cache key without the permission user | Integration |
| `test_intelligence_parity` | **Administrator:** per ported function, for `date_filter` in `12m, 3m, ytd, fy, custom:<range>`, the Nakhoda result equals the fork's (exact labels, rtol 1e-9). **Restricted user:** exact parity on ibis-path functions only; direct-read functions are checked against `docs/path2.md`'s recorded deviation list (file:line, old vs new scope), because the port deliberately changes them. Functions in the D7 exception list are excluded and listed. References are captured on the **fork** (see Parity capture rules) | Integration |
| Parity capture rules | References are captured with Redis flushed and a frozen date; LLM text, timestamps and cache-flag fields are normalised away; Monte Carlo seeds are fixed; write endpoints (chat, auth, telemetry, refresh) are excluded and listed; the restricted fixture holds out-of-scope canary rows so a dropped filter fails; parity never uses the fork's cached payloads (they carry the leaks) | Integration |
| `test_read_sites_reviewed` | AST: every `frappe.qb`/`get_all`/`db.get_value`/`raw_sql` site under `nakhoda/intelligence` is listed in `docs/path2.md`, **keyed by module + function qualname + doctype read** (the line number is a non-asserted hint, so unrelated edits do not fail it), with its scoping; `frappe.get_all` banned; string doctype names `^Insights .* v3$` and `"Insights Settings"` banned outside the bridge/migration patch | Unit (static) |
| `test_restricted_reader` | Fixture with two Company+Territory-narrowed users and canary rows outside each user's scope, Redis warm: every read endpoint called as each user; neither answer contains the other's canary; the restricted result differs from Administrator's for every row-sensitive function; a document-name endpoint refuses an out-of-scope name | Integration |
| `test_no_global_cache` | Every `frappe.cache` / Redis key in ported code includes the user (and permission hash); `test_compiled_sql_cache_isolated`: two users whose permission queries share an 80-character prefix get different rows with Redis warm | Unit + Integration |
| `test_endpoint_guard` | Smoke only: every `@frappe.whitelist` function (enumerated at runtime via `frappe.whitelisted`) has a permission check naming the doctype whose data it returns; no `allow_guest` anywhere under `nakhoda/`; a denied user gets PermissionError (not `{"success": false}`) from each domain; `send_executive_report` with a client `recipients` is rejected | Unit and integration |
| `test_clean_room` | Passes with `NAKHODA_COPYLEFT_ROOTS` = stock upstream; the 6 known UI/upload files are absent | Unit |
| Frontend | vitest per ported component; browser render of every intelligence dashboard tab on the fixture | Unit and E2E |
| Journeys | Nakhoda User asks a question and sees the narrowed flag; opens each intelligence domain dashboard, changes date filter and company, drills down, chats; a restricted user sees only their own data on ibis-path functions (direct-read functions are at most company-scoped, see Permission rules); dashboard patch and revert still work | E2E (browser, scratch site only) |

Existing permission tests (`test_permissions*`, `ExcludedRows`, `Notice`) are **not edited or deleted** without your approval (repo test-protection rule). D6-B changes what `Notice` asserts (no count); the replacement tests go through the bridge only after you approve them.

---

## Boundaries

**Always:**
- Work on a scratch bench/site; `bench --site <site> ...` always names the site.
- Read the installed Frappe/Insights source before relying on an API.
- Run `uv pip check` after any pin change.
- Keep `insights_bridge.py` the only importer of `insights.*`.

**Ask first:**
- Editing or deleting any existing test, including the permission tests.
- Retiring `test_no_ml_surface.py` (the Phase 8 reversal, D7) or editing any other existing test.
- Adopting Insights' refusal semantics instead of Nakhoda's empty-table contract (D5, changed by doubt cycle 1) and dropping the removed-rows count (D6-B).
- Re-heading ported files, or any copyright/licence change (D1/D2).
- Creating the `Insights Viewer` role or mapping it.
- Anything touching the live `jkm`, `gardatest`, or `afrodrill` sites, or swapping `apps/insights`.

**Never:**
- Edit `apps/frappe`, `apps/erpnext`, `apps/hrms`, or stock Insights.
- Copy upstream Insights source into Nakhoda.
- Commit, push or deploy unasked; touch the Insights fork's uncommitted changes or mkaguzi.
- Add `allow_guest=True` to a ported endpoint.
- Remove a test to turn a gate green.

---

## Success criteria

- [ ] `uv pip check` is clean on the scratch env (duckdb 1.4.x, sql-metadata 3.0.x, sqlglot 30.22, sqlparse 0.6.x, ibis 11.0).
- [ ] P1b: all listed test modules green after the pin bump, including `test_a_join_may_read_a_stored_query` (fixed, or shown to move to the bridge).
- [ ] `bench install-app nakhoda` behaves as in the install test on a Frappe 16 scratch site (and on a Frappe 15 scratch site in P6).
- [ ] All forty gold pipelines return frames equal to the gold SQL through the bridge (`pandas.testing.assert_frame_equal`, `check_exact=False`, rtol 1e-9, same column names and order); `bench_baseline.jsonl` per-question accuracy is not below the recorded value with no premium model configured.
- [ ] A denied user reads zero rows through the bridge for Nakhoda tables and gets Insights' refusal for refused Insights tables; the notice follows D6-B (flag, no count).
- [ ] `grep -r "Nakhoda Workbook" nakhoda/` is empty; `test_dashboard*` green; SPA builds.
- [ ] `test_no_raw_sql` (AST scan of `nakhoda/` excluding tests) passes: no `frappe.db.sql` anywhere. The fork has 2 such call sites (`api/ml/utils.py:771` Fiscal Year, `:802` first GL Entry posting_date; re-counted by grep excluding tests and patches), rewritten with `frappe.qb` as configuration lookups, plus `semantic/profile.py:89,144`. **Ibis rule (approved by you):** the fork's intelligence runs on ibis expressions compiled to in-DB SQL (`ibis_source.py:7-26`); ibis expression building is kept as a query builder. Raw statements through the ibis connection are allowed only in `ibis_source.py` (`raw_sql` lines 201, 404, 405: a session setting and a temporary table) and the SQL string `permissions._permission_query`, listed by file and function in the test; any other `.raw_sql(` fails. Rewriting the 43 modules to `frappe.qb` is not in this spec.
- [ ] `test_intelligence_parity`, `test_read_sites_reviewed`, `test_restricted_reader`, `test_no_global_cache` and `test_endpoint_guard` pass. On a copy of the jkm DB: each of the 15 moved DocTypes has the same row count before and after the cutover migrate; every field of `Insights Settings` (including the 10 password fields) equals its Nakhoda Intelligence Settings counterpart; every intelligence dashboard tab renders with the same numbers as the fork for Administrator. The only behaviour not ported is the list in open question 9 and the D7 exception list, as you approved. Each removal in D8 was confirmed against a Coale or stock feature before deletion. The clean-room audit against stock upstream is clean for `ml/`, `api/ml/`, `analytics/` (measured: 0 collisions in 15,267 + 3,520 + 1,093 windows); `src2/intelligence` is audited in P5.
- [ ] `ruff check` and `ruff format --check` clean on `nakhoda/`; `bench --site <scratch> migrate` exits 0 on a fresh site.
- [ ] `test_clean_room` passes against stock upstream only.
- [ ] All user-facing strings use `_()` / `__()`.

---

## Open questions

1. **D1-D8 defaults:** confirm or change each. D7 (full port, the main effort and the permission-audit surface), D8 (unique-only, with duplicates removed in P5b) and the D5/D6 changes each need your explicit approval at Gate B; silence is not approval.
8. **Path-2 row scoping:** APPROVED in principle, **reworded after DoubtFullPort**: wrong-company reads are fixed (`permitted_company` or raise); territory row-limiting of the 239 direct reads stays a later task. Today several sites are scoped to the wrong company (tax uses the site default), not "at most company-scoped".
9. **Dropped or changed behaviour: APPROVED by you 2026-12-02 ("drop automatic Executive Reports, guest endpoints and the dashboard warm-up").** (a) no daily/weekly/monthly auto-generated and auto-emailed Executive Reports (on-request only); (b) no ported `allow_guest` endpoints; (c) no precomputed `ml_engine` dashboard warm-up (first open per user is slower). These contradict "lose nothing" and are the price of closing the three Critical leaks; confirm or choose a safer alternative.
2. **`Insights Viewer` role:** fork-only (stock has Insights Admin and Insights User). Create it in Nakhoda via fixture, or map to `Insights User`? Default: create via fixture so permissions are unchanged.
3. **Scratch environment:** a new bench (Frappe 16 + Insights `version-3` + Nakhoda) needs MariaDB root access and network. Default: new bench `~/ERPNext/nakhoda_scratch`. Is root DB access available non-interactively?
4. **Insights Notebook (fork-only, 1 field) vs Nakhoda Notebook Run:** merge or keep both? Default: move as-is, revisit in P4.
5. **Copyright headers:** 144 of 221 fork-only `.py` files carry a "Frappe Technologies" header. Default: leave unchanged.
6. **Intelligence Template panels:** keep panels in the Nakhoda doctype or move to Insights standard workbooks wholesale (DashboardPatch retargeting)? Default: pure-aggregate panels to workbooks, panels metadata stays.
7. **Frappe 15 on Kenya (`gardatest`):** is P6 on a v15 bench in scope for this spec, or only `jkm` and `afrodrill` (v16)? Default: in scope, last.

---

*Spec approved by: user ("approve") Date: 2026-12-02. Amended the same day by your directives (D7 = (a) full port, D8 unique-only, no raw SQL); amendments are in tasks/retro.md and need your "go" at Gate B.*
*Implementation may start only after this line is filled.*
