# P5b: duplicate unification record

Scope: SPEC D8 and phase P5b. Written by the `Unify` pass; nothing here was run against a bench or an LLM.

## 1. Drill-down counting (done)

One helper: `nakhoda.intelligence.drilldown.permitted_count(doctype, filters=None, or_filters=None) -> int`.
It calls `frappe.get_list(..., fields=[{"COUNT": "name", "as": "total"}], order_by=None, ignore_permissions=False)`.

Checked against frappe 16.61.0 (`frappe/database/query.py`): the dict form `{"COUNT": ...}` is the supported aggregate.
`_validate_select_field` rejects string functions such as `"count(name) as total"` with `ValidationError`.
`order_by=None` skips the default sort (`apply_order_by` is only reached when `order_by` is truthy).

Removed duplicates: `sales._permitted_count`, `executive._permitted_count`, `financial._total`, `risk_intelligence._scalar_count`'s inline count (the `has_permission -> 0` guard stays, it is not a count).
Migrated inline `len(frappe.get_list(..., pluck="name", page_length=0))`: esg (2), hr (1), manufacturing (3), procurement `_detail`, risk (2), plus the inline COUNT in `financial` (Account, `or_filters`) and `budget_variance_intelligence._assess_budget_completeness`.
`customer.py` and `marketing.py` already used the helper. `sales.py`, `executive.py`, `customer.py` and `marketing.py` import it as `_permitted_count`.

Numbers do not change, with two exceptions that were errors before:
- `executive._permitted_count` and `model_ops` `data_volume` used `"count(name) as total"`, which 16.61 rejects. They now work.
- `customer.py` `customer_revenue` is **left inline**: it counts `group_by="customer"` groups (distinct customers), which a plain COUNT does not return.

## 2. P5b pairs

SPEC D8/P5b names the survivor: **Coale** (`intelligence/ai/provider_factory`, AI Usage Log quota). Its gate is `bench_baseline.jsonl` accuracy not below recorded, with `test_router`, `test_dashboard` and gold pipelines green.
That gate needs a live model and a scratch bench, so it was not run. Each deletion below also changes what an admin sees or what the SQL-generation loop samples, so **none is applied** (rule: no user-visible change without a decision).

| # | Nakhoda-native | Ported Coale | SPEC survivor | Applied | Why not |
|---|---|---|---|---|---|
| 1 | `agent/providers.py` (`complete`, temp 0, `RateLimited`/`ModelError`) | `intelligence/ai/provider_factory.py` + `*_client.py` (`make_request`, default temp 0.7) | Coale | No | See open decision A |
| 2 | `agent/quota.py` (windowed, per answered question, `0` = uncapped) | `base_provider.check_quota/increment_quota` (per call) + `ml_engine.reset_ai_quota` (midnight) | Coale | No | See B |
| 3 | `agent/chatgpt_subscription_auth.py` | `intelligence/ai/openai_codex_auth.py` | Coale | No | See C |
| 4 | `agent/kimi_subscription_auth.py` | `intelligence/ai/kimi_code_auth.py` | Coale | No | See C |
| 5 | `api/ai.py` (`status`, `test_connection`) | `api/ai_settings.py` (`get_ai_status`, `test_connection`) | not named | No | See D |
| 6 | `Nakhoda Settings` AI/quota fields | `Nakhoda Intelligence Settings` AI/quota fields | not named | No | See E |
| 7 | `agent/tiers.py` | `ai_reasoning/model_router.py` (`ModelType`, Redis cache, AI Usage Log) | tiers kept (D8 lists `tiers.py:79` as kept code) | n/a | Different job: tiers maps settings to a FAST/BALANCED/PREMIUM ladder for the closed-grammar loop; `model_router` picks a model by task complexity for `ai_insights`. Only the tier names overlap |
| 8 | `agent/router.py` | none | kept | n/a | Structure router is on D8's "kept as unique" list |
| 9 | 6 Intelligence Templates + `engine/dashboard.py` DashboardPatch | Coale dashboards | SPEC: re-point or keep Template as only target | No | Out of the AI scope given; needs the DashboardPatch decision first (open question F) |
| 10 | dead `OpenRouterClient.reset_daily_quota` | `ml_engine.reset_ai_quota` | the module function (hooked) | **Yes** | Zero callers; same write. Deleted |

Scheduler (`hooks.py`): both `nakhoda.agent.quota.reset_quota` and `nakhoda.intelligence.analytics.ml_engine.reset_ai_quota` stay, because both quota stacks stay. When #2 is decided, edit `scheduler_events.daily` in the same change (SPEC `hooks-port.md` marks the Nakhoda one "replaced in P5b").

## 3. Open decisions

Callers of the Nakhoda stack that would have to move (from grep): `agent/manager.py:32,136,167,313,320,455`, `agent/thread.py:52`, `agent/tiers.py:79`, `agent/plugins.py:318,477,504`, `api/ai.py:25`, `patches/v1_0/migrate_ai_provider_settings.py`, `bench/driver.py` (comment), frontend `useDeviceLogin.js` (4 endpoint paths), `AISettings.vue` (`nakhoda.api.ai.status/test_connection`), `useSettings.js`, `Settings.vue`. (`engine/run.py` and `www/_nakhoda.py` read `Nakhoda Settings` only for `max_rows` and permissions, not the AI fields.)
Tests that exercise it and are protected from edits: `test_agent.py` (52 lines), `test_bench.py` (2), `test_router.py` (tier import), `test_agent_live.py`, `test_agentic_dashboards_live.py`. SPEC's test table lists none of them for deletion.

**A. Agent loop on `AIProviderFactory` (pair 1).**
- Differences: Nakhoda `complete` always samples at temperature 0 and raises a typed `RateLimited` that the manager's three-strikes breaker counts. Coale `make_request` defaults to 0.7, `moonshot_client` forces temperature 1 for Kimi, litellm retries 429/5xx itself, and errors come back as a `request_error` key in a dict. Credentials come from `Nakhoda Intelligence Settings`, not `Nakhoda Settings`.
- Option 1 (SPEC): write the adapter (`complete()` over `get_provider().make_request(temperature=0)`, map `request_error` 429 to `RateLimited`, keep `tiers.models()` reading the Coale fields), migrate the callers above, delete `providers.py`. Needs a settings-data migration (admins' keys move doctype), edited tests, and the `bench_baseline` run.
- Option 2: keep both stacks and document the split (agent loop on Nakhoda Settings, dashboards/chat on Intelligence Settings).
- Recommendation: Option 1, as its own change on the scratch bench, after A's temperature-0 requirement is confirmed to hold for every provider (Kimi's forced temperature 1 is the risk to bench accuracy).

**B. Quota (pair 2).**
- Nakhoda: counts answered questions, Daily/Weekly/Monthly/Disabled window evaluated on read, `0` = uncapped, default 100. Coale: counts calls, resets only at midnight, `daily_ai_quota or 100` so `0` cannot mean uncapped, and `AI Usage Log` is written only by `model_router`, not by the provider path.
- SPEC says "AI Usage Log quota", but the Coale code does not use that log as a quota source today. Choosing it changes the cap an admin sees.
- Option 1: keep `agent/quota.py` as the single quota (it fixes the Weekly/Monthly bug the Coale one has) and point the Coale `check_quota/increment_quota` at it. Option 2: SPEC literal, quota counted from AI Usage Log rows, windows lost.
- Recommendation: Option 1; it has the more complete behaviour and the `quota.py` docstring itself records the Coale reset as a bug (Weekly/Monthly do nothing). Needs your approval because it departs from "replaced by Coale".

**C. Subscription auth (pairs 3, 4).** Same device-login flows, different storage: `chatgpt_oauth_*` vs `openai_oauth_*`, Kimi fields likewise, on different doctypes. The frontend calls the Nakhoda modules (`useDeviceLogin.js`); the Coale copies are exposed under `nakhoda.api.ai_settings` and are unused by the frontend. Both store tokens in Password fields and both gate writes by permission, so neither is stronger. Moves with A and E: pick the settings doctype first, then delete the other login module and re-point `useDeviceLogin.js`. Recommendation: keep the pair that matches the chosen doctype; do not delete either before E.

**D. `api/ai.py` vs `api/ai_settings.py` (pair 5).** `ai_settings` is stricter (`only_for("System Manager")` plus write permission on probe; `api/ai.py` needs write only) and is under the endpoint-guard prefix. `AISettings.vue` uses `api/ai`; `AIInsights.vue` uses `ai_settings.get_ai_status`. Today the two screens can disagree about "configured". Resolve with E; keep the stricter permission model on whichever survives.

**E. One settings doctype (pair 6).** Both have Password fields for every secret; Intelligence Settings has no export/report permission. The fields differ in name (`chatgpt_*` vs `openai_oauth_*`, `enable_ai` vs `enable_ai_analytics`, Data vs Select models, quota window fields only on `Nakhoda Settings`). Merging is a schema change plus a data patch that moves encrypted values (`get_decrypted_password` / `set_encrypted_password`, never `tabSingles`). Recommendation: make `Nakhoda Intelligence Settings` the survivor for provider credentials (SPEC cutover already copies the fork's secrets there), add the quota window fields to it, retire the AI fields from `Nakhoda Settings` with a patch. Needs approval.

**F. Templates and DashboardPatch (pair 9).** SPEC allows "re-point at the Coale dashboard definition or keep Template as the only target". Decide which before removing the six templates; `test_templates*` and `test_dashboard` would change either way.
