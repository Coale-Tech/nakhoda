# Hooks and non-ML api port inventory

Source: Coale fork `apps/insights/insights/hooks.py` (branch jkm, working tree). Stock reference: `/tmp/ups/insights/insights/hooks.py` (v3.2.0). Target: `nakhoda/hooks.py`, which the parent edits; nothing here edits it.

Rule used for every row: Nakhoda adds only what neither stock Insights nor the Nakhoda app already has (SPEC D7/D8). Stock Insights ships its own copy of every hook on a stock doctype, so a fork hook on a stock doctype is dropped, not ported.

## 1. Every hook in the fork, and its fate

| Fork hook (line) | Value | Fate | Why |
|---|---|---|---|
| `add_to_apps_screen` (13) | Insights tile, `insights.permissions.check_app_permission` | **Dropped** | Stock Insights has its own tile; Nakhoda already declares its own (`hooks.py:24`). |
| `export_python_type_annotations` (10) | True | Dropped | Fork dev setting. |
| `setup_wizard_requires` / `setup_wizard_stages` (79-80) | `insights.setup.setup_wizard.get_setup_stages` | **Dropped** | Stock ships a newer wizard (`check_demo_data_exists`, `setup_demo_data`). The fork's version only loads demo data, grants the first user Insights roles and writes `Installed Application.is_setup_complete` for `insights`. Nakhoda has no wizard; it installs onto a site where Insights is already set up. |
| `after_install`, `after_migrate` (86-87) | `insights.migrate.after_migrate` (creates the "Admin" Insights Team) | **Dropped** | Stock's `migrate.after_migrate` does this and more (standard workbooks, desk custom fields). Nakhoda keeps its own `after_migrate` list (`hooks.py:186`). |
| `before_request` / `after_request` (89-90) | `insights_data_source_v3.before_request/after_request` (closes cached DB connections) | **Dropped** | Stock replaced them with `request_cleanup.after_request`. They act on `frappe.local.insights_db_connections`, which only stock Insights code fills. Nakhoda's intelligence reader holds its own connection in `ibis_source.py`. |
| `fixtures` (92-98) `Insights Data Source v3` "Site DB" | | **Dropped** | Stock fixture (`fixtures/insights_data_source_v3.json`). |
| `fixtures` `"Custom Field"` (97) -> `fixtures/custom_field_customer_intelligence.json` | 11 Customer fields (`custom_clv_tier`, `custom_clv_score`, `custom_churn_risk`, `custom_churn_score`, `custom_health_score`, `custom_health_status`, `custom_last_ml_update` plus 4 layout breaks) | **Dropped (decision for Main)** | Nothing reads or writes them: no hit for any of these field names in the fork's `insights/` or `src2/` outside the fixture, and in Nakhoda only a docstring (`semantic/retrieval.py:273`) names `custom_health_score` (checked with grep), and D7 says no stored score tables. Rows already on a site's `tabCustom Field` survive the app swap, so no data is lost. Cheap to reverse: copy the JSON to `nakhoda/fixtures/`. |
| `fixtures/role.json` (not in `fixtures` hook, but `import_fixtures` loads every `fixtures/*.json`) | Roles `Insights Admin`, `Insights User` | **Dropped** | Stock roles. |
| `fixtures/insights_notebook.json` | One `Insights Notebook` row "Uncategorized" | Not in hooks; owned by the Doctypes agent (moved doctype). Noted only. |
| `permission_query_conditions` (116-125), `has_permission` (127-136) | 8 stock doctypes -> `insights.permissions.*` | **Dropped** | All 8 are stock doctypes; stock registers the same 8 plus `Insights Folder`, with a rewritten `insights.permissions`. The fork's `insights.permissions` module is gone after the swap. None of the 15 moved doctypes has a scripted permission hook in the fork; their access is DocPerm rows only (SPEC permission matrix). So Nakhoda adds none. |
| `doc_events` User.on_change (150-154) -> `update_admin_team` | | **Dropped** | Stock has it, plus `on_trash` and DocShare/child-table validators. |
| `scheduler_events.all` `insights_alert.send_alerts` | | **Dropped** | Stock hook. `Insights Alert` is a stock doctype. |
| `scheduler_events.daily` `api.data_store.sync_tables` | | **Dropped** | Stock runs it under `all`. |
| `scheduler_events.hourly` `api.data_store.update_failed_sync_status` | | **Dropped** | Stock hook. |
| `scheduler_events.daily` `analytics.ml_engine.refresh_all_dashboards` | | **Dropped** (SPEC D7, Q9c) | Warmed one Administrator-keyed payload for everyone (leak C2). |
| `scheduler_events.daily` `analytics.ml_engine.reset_ai_quota` | | **Ported** | Resets `ai_quota_used`; reads one single field. |
| `scheduler_events.daily` `reports.executive_reports.generate_daily_executive_report` | | **Dropped** (Q9a) | Auto-computed as Administrator (C3). |
| `scheduler_events.weekly` `...generate_weekly_executive_report` | | **Dropped** (Q9a) | Same. |
| `scheduler_events.monthly` `...generate_monthly_executive_report` | | **Dropped** (Q9a) | Same. |
| `scheduler_events.cron` `0 6,13 * * *` `api.ml.utils.refresh_dashboard_caches` | | **Ported, per user** | The foundation `utils.refresh_dashboard_caches` recomputes only entries in the demand registry, each as its own user (`compute_dashboard` sets and restores the session user), and drops disabled users (`_user_enabled`). It warms no Administrator payload. |
| `before_tests` (192) | `insights.tests.utils.before_tests` | Dropped | Fork test helper. |
| `override_whitelisted_methods` (197-199) | see section 3 | **Dropped** | See section 3. |
| `page_renderer` (237) | `insights.utils.InsightsPageRenderer` | Dropped | Stock Insights serves `/insights`. |
| `website_route_rules` (239-242) | `/insights/<path>`, `/insights_v2/<path>` | Dropped | Stock owns `/insights`; `/insights_v2` is a legacy fork route. Nakhoda keeps its own `/nakhoda` rules. |
| boot hooks (`boot_session`, `extend_bootinfo`) | none in the fork | n/a | The fork has none. Stock adds `extend_bootinfo` only inside `if desk_islands()`; stock owns it. |
| `app_include_*`, `doctype_js`, `jinja`, `on_session_creation`, `auth_hooks` | all commented out in the fork | n/a | Nothing to port. |

Net result: two scheduler entries are added to Nakhoda, one fixture, no `doc_events`, no `permission_query_conditions`, no `has_permission`, no `override_whitelisted_methods`, no boot hooks.

## 2. Lines for the parent to add to `nakhoda/hooks.py`

Current `scheduler_events` (`hooks.py:163`) holds `nakhoda.agent.quota.reset_quota` and `nakhoda.semantic.profile.refresh` under `daily`. Keep both until P5b replaces the Nakhoda quota. Add:

```python
scheduler_events = {
	"daily": [
		"nakhoda.agent.quota.reset_quota",        # existing; replaced in P5b
		"nakhoda.semantic.profile.refresh",       # existing
		"nakhoda.intelligence.analytics.ml_engine.reset_ai_quota",
	],
	# Two runs a day keep every opened payload warm inside the 24 h cache TTL (as the fork did).
	# Per-user: each recompute runs as the user who opened it; disabled users are skipped.
	"cron": {
		"0 6,13 * * *": ["nakhoda.intelligence.utils.refresh_dashboard_caches"],
	},
}

# Role used by Dashboard Chat Session and Insights AI Query permission rows.
# Frappe imports every fixtures/*.json at migrate (frappe/utils/fixtures.py:import_fixtures).
fixtures = [{"dt": "Role", "filters": [["name", "=", "Insights Viewer"]]}]   # export side
```

And create `nakhoda/fixtures/role.json` (import side; Ask-first in SPEC Boundaries, default of open question 2):

```json
[{"doctype": "Role", "name": "Insights Viewer", "role_name": "Insights Viewer", "desk_access": 0}]
```

Notes for the parent:
- `reset_ai_quota` as copied today still writes `"Insights Settings"` (`nakhoda/intelligence/analytics/ml_engine.py:617`). Wire it only after its owner retargets it to `Nakhoda Intelligence Settings` (the static test bans the old name).
- `ml_engine.refresh_all_dashboards` (module function at `ml_engine.py:593` plus the method at `:576`) must not be hooked. Its owner should delete it, since SPEC says it is not ported.
- `Insights Viewer` already gets created on migrate with `desk_access = 1`, because `dashboard_chat_session.json` and `insights_ai_query.json` list it in `permissions` (`frappe/core/doctype/doctype/doctype.py:make_module_and_roles`). The fixture only makes it explicit. Importing a fixture over an existing role overwrites its fields, so check the cutover site's current `desk_access` before choosing 0 or 1. I used 0, the same as `Insights User`.
- Do not add `permission_query_conditions`/`has_permission` for the moved doctypes: the fork has none and the SPEC matrix is DocPerm only.
- Do not add a `User` `doc_events` hook; stock's already runs.
- `before_install = "nakhoda.install.check_insights_version"` (already at `hooks.py:106`) stays.

## 3. `override_whitelisted_methods`: what it overrides, and the permission consequence

```
"frappe.desk.doctype.dashboard_chart.dashboard_chart.get" -> "insights.overrides.dashboard_chart.get"
```

**What it does.** `frappe.override_whitelisted_method` (`frappe/__init__.py:1581`, called from `handler.py:70` and `api/v2.py:38`) swaps this core method for every caller on the site, all apps and all users, and the last registered override wins. The override re-wraps `get` in `cache_source`. If `chart_type == "Custom"` and the chart has a `source`, it loads the `Dashboard Chart Source`, builds `<app>.<module>.dashboard_chart_source.<name>.<name>.get_data`, and calls it. Every other chart type goes to the original `get` unchanged. It was added in fork commit `03cab740`; stock v3.2.0 has `override_whitelisted_methods` commented out.

**Who uses it.** No fork or Nakhoda code calls it. Frappe's own chart widget never sends a Custom chart to this method: it runs the source's JS `method` or `get_config` (`chart_widget.js:1073-1094`), and only non-Custom, non-Report charts reach `dashboard_chart.get`. The only `Dashboard Chart Source` records are ERPNext's and HRMS's (account balance timeline, stock value by item group, warehouse wise stock value, employees by age, hiring vs attrition). The fork's intelligence dashboards do not use Frappe Dashboard Charts.

**Permission consequence.**
1. It adds a server route to Custom chart data that stock Frappe does not have. The override performs no `Dashboard Chart` read check of its own. `cache_source` and the override both call `frappe.get_doc("Dashboard Chart", name)` without `check_permission`. Any logged-in user can therefore trigger any Custom source's `get_data`. Whether the data is protected depends on each source. ERPNext's `account_balance_timeline.get` calls `get_doc(..., check_permission="read")`, so it is safe; a source that does not would leak.
2. `chart_doc.source` and the filters come from the caller when a `chart` JSON is passed. The source name must still match an existing `Dashboard Chart Source`, but the caller chooses which one.
3. The cache is `chart-data:<chart name>` with no user in the key (`frappe/utils/dashboard.py:25`). That is how stock Frappe behaves too, so the override does not make it worse, but Custom sources that narrow rows per user would hand the first reader's rows to everyone.
4. A site with the fork swapped for stock loses nothing user-visible: Desk Custom charts keep working through their JS source methods.

**Decision: dropped.** It is a site-wide change to a core method, not an intelligence feature. It violates the SPEC rule that every ported entry point checks a permission and every cache key carries the user. Nakhoda must also not override core methods, because a second app registering the same override would silently replace it. If a Custom-chart server route is ever needed, add a Nakhoda endpoint that runs `frappe.has_permission("Dashboard Chart", "read", doc=name, throw=True)` first, instead of overriding core.

## 4. Non-ML `api/` modules: what is ported and what is dropped

None is ported. PortAi owns `dashboard_chat`, `ai_insights` and `knowledge_base`. The foundation already ported `response.py` and `serialization.py`.

| Fork module | Whitelisted | Fate | Reason (checked against stock v3.2.0 and the frontends) |
|---|---|---|---|
| `alerts.py` | `get_alerts(query)` | **Dropped** | Identical to stock `api/alerts.py`, apart from an unused import and a type-check decorator. Reads only the stock `Insights Alert` doctype. Only the Insights SPA calls it (`src2/query/alert.ts:35`); the Nakhoda SPA never does. |
| `dashboards.py` | `get_dashboards`, `update_dashboard_preview` | **Dropped** | Stock's `api/dashboards.py` is a strict superset: favourites, last-opened ordering, chart and source filters, and preview security checks. It reads only `Insights Dashboard v3` and `View Log`. The fork copy is the older one and would read a stock doctype by name outside the bridge, which the static test bans. Nakhoda's own `nakhoda.api.dashboards` (panel data and patches) is unrelated and stays. |
| `setup.py` | `setup_complete`, `update_erpnext_source_title`, `setup_sample_data`, `submit_survey_responses`, `complete_setup` | **Dropped** | No caller in the fork frontend, the built assets or Nakhoda. `setup_complete` and `complete_setup` read and write stock `Insights Settings`. `update_erpnext_source_title` writes `Insights Data Source v3`. `setup_sample_data` loads stock demo data. `submit_survey_responses` posts to `frappeinsights.com`, which is outbound telemetry; SPEC already drops telemetry. |
| `permissions.py` | 3 sharing endpoints | Dropped | Stock owns it (assignment). The fork's `insights.permissions` is replaced by stock's. |
| `app.py`, `subscription.py` | `get_app_version`, `get_user_info`, `update_default_version`, `contact_team`, `trial_expired` | Dropped | Stock-derived Insights shell endpoints. |
| `files.py`, `data_sources.py`, `data_store.py`, `workbooks.py` | | Dropped | Stock owns them. SPEC "Removed". Their schedulers (`sync_tables`, `update_failed_sync_status`) are stock's. |
| `documents.py`, `shared.py`, `telemetry.py`, `translations.py`, `user.py` | guest endpoints | Dropped | SPEC open question 9b. |
| `ai_insights.py`, `dashboard_chat.py`, `knowledge_base.py` | | PortAi | n/a |
| `analytics/collectors/api.py` (2), `analytics/ml_engine.get_dashboard` (1) | | Not in `api/`; already under `nakhoda/intelligence/analytics/` | Their owner must add the permission checks. |
