# Nakhoda Intelligence Settings: fields and where the fork reads them

`Nakhoda Intelligence Settings` (single, module Nakhoda) takes 60 data fields (plus layout breaks) from the Coale fork's `Insights Settings`. Names, types, defaults and Select options are copied unchanged, so ported code needs no renames. Only fields read by the intelligence/AI code are kept; the rest stay on stock `Insights Settings`.

Grep basis: `"Insights Settings"` in `agents/ ai/ ai_reasoning/ analytics/ api/ml/ ml/` of the fork (`apps/insights/insights`, branch jkm): 71 textual hits in 22 files (code, error strings and docstrings; the "51 in 21" figure counts a narrower pattern). Per file (line numbers in the fork):

| File | Lines | Reads/writes |
|---|---|---|
| `agents/base.py` | 275, 284 | messages only (enable_ai_analytics, daily_ai_quota) |
| `ai/base_provider.py` | 35, 95, 111, 221 | ai_quota_used, ai_provider |
| `ai/kimi_code_auth.py` | 53, 58, 63, 85-89, 93, 182-183, 192, 232 | kimi_* , moonshot_auth_mode; `has_permission("Insights Settings","write")` |
| `ai/knowledge_base.py` | 7, 52 | docstring (provider choice) |
| `ai/moonshot_client.py` | 42 | moonshot_* |
| `ai/nvidia_client.py` | 41 | nvidia_* |
| `ai/ollama_client.py` | 47 | ollama_* |
| `ai/openai_client.py` | 58, 123, 127, 243, 266 | openai_* |
| `ai/openai_codex_auth.py` | 66, 100, 105, 109, 130-140, 286-287, 303, 357, 371 | openai_oauth_*, openai_auth_mode; write permission check |
| `ai/openrouter_client.py` | 54, 69, 336 | openrouter_api_key, ai_model, ai_model_fallback, ai_quota_used, refresh_schedule, last_ai_refresh |
| `ai/provider_factory.py` | 6, 28 | ai_provider, enable_ai_analytics |
| `ai_reasoning/model_router.py` | 60, 176 | daily_ai_quota |
| `analytics/ml_engine.py` | 587, 599, 617 | last_ai_refresh, enable_ai_analytics, refresh_schedule, ai_quota_used |
| `api/ml/model_ops.py` | 244, 273 | `has_permission("Insights Settings", read/write)` |
| `api/ml/permissions.py` | 17 | docstring (apply_user_permissions, not kept) |
| `ml/breakeven_engine.py` | 62, 64, 76 | fixed_cost_centers, variable_cost_centers, corporate_tax_rate, roce_target |
| `ml/strategic_finance/analysis.py` | 825-826 | roce_target |
| `ml/strategic_finance/cost_ratios.py` | 11, 76, 283 | fixed_cost_centers, 14 threshold fields, 6 keyword fields |
| `ml/strategic_finance/model.py` | 60, 92, 94 | corporate_tax_rate |
| `ml/strategic_finance/scenarios.py` | 118 | cost_ratios settings doc |
| `ml/tab_briefs/inventory.py` | 202 | message only |
| `ml/territory_geo_mapper.py` | 57, 59 | territory_geo_mapping (child rows) |

## Fields kept (60)

AI provider and credentials
- `enable_ai_analytics` Check, `ai_provider` Select
- OpenRouter: `openrouter_api_key` **Password**, `ai_model`, `ai_model_fallback` Select
- OpenAI: `openai_api_key` **Password**, `openai_base_url`, `openai_auth_mode`, `openai_model`, `openai_oauth_access_token` **Password**, `openai_oauth_refresh_token` **Password**, `openai_oauth_account_id`, `openai_oauth_account_label`, `openai_oauth_expires_at`
- NVIDIA: `nvidia_api_key` **Password**, `nvidia_model`
- Ollama: `ollama_base_url`, `ollama_api_key` **Password**, `ollama_model`
- Moonshot/Kimi: `moonshot_api_key` **Password**, `moonshot_auth_mode`, `moonshot_model`, `kimi_oauth_access_token` **Password**, `kimi_oauth_refresh_token` **Password**, `kimi_oauth_account_label`, `kimi_oauth_expires_at`, `kimi_device_id`
- Schedule and quota: `refresh_schedule`, `last_ai_refresh`, `daily_ai_quota`, `ai_quota_used`

Territory: `territory_geo_mapping` (Table, `Insights Territory Geo Map`)

Break-even and ROCE: `fixed_cost_centers`, `variable_cost_centers`, `corporate_tax_rate`, `roce_target`

Cost-structure thresholds (Float/Percent): `gp_salary_ideal/risky`, `np_salary_ideal/risky`, `fixed_cost_np_ideal/risky`, `fixed_cost_gp_ideal/risky`, `marketing_pct_ideal/risky`, `training_pct_ideal/risky`, `incentive_pct_ideal/risky`, `rent_pct_ideal/risky`, `electricity_pct_ideal/risky`

Cost-structure keywords (Small Text): `salary_cost_keywords`, `marketing_cost_keywords`, `training_cost_keywords`, `incentive_cost_keywords`, `rent_cost_keywords`, `electricity_cost_keywords`

Password fields kept as Password: 9 (the fork has 10; `telegram_api_token` is read by stock `Insights Alert`, so it stays on `Insights Settings`).

## Fields not kept (stay on stock Insights Settings, or unread)

- Stock/query-builder: `setup_complete`, `onboarding_complete`, `enable_permissions`, `apply_user_permissions`, `auto_execute_query`, `allow_subquery`, `query_result_expiry`, `query_result_limit`, `allowed_origins`, `max_records_to_sync`, `max_memory_usage`, `max_execution_time`, `enable_data_store`, `fiscal_year_start`, `week_starts_on`, `telegram_api_token`.
- Unread anywhere in the fork (no Python, Vue or TS reader): `active_customer_cutoff_months`, `breakeven_period`. Their values are not copied; stock Insights Settings has no such column, so they are dropped at the stock swap.
