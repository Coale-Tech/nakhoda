# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Settings for the intelligence (ML / AI) half of Nakhoda.

Field names and types are the fork's `Insights Settings` ones, restricted to the
fields the intelligence and AI code reads (see `docs/settings-fields.md`), so
that code ports without renaming a key. Stock Insights keeps its own
`Insights Settings` for the query builder; `nakhoda/patches/v1_1/
copy_insights_settings.py` copies the values across once.
"""

from frappe.model.document import Document


class NakhodaIntelligenceSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from nakhoda.nakhoda.doctype.insights_territory_geo_map.insights_territory_geo_map import (
			InsightsTerritoryGeoMap,
		)

		ai_model: DF.Literal[
			"nvidia/nemotron-3-super-120b-a12b:free",
			"nvidia/nemotron-3-ultra-550b-a55b:free",
			"google/gemma-4-31b-it:free",
			"google/gemma-4-26b-a4b-it:free",
			"nvidia/nemotron-3-nano-30b-a3b:free",
			"nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
			"inclusionai/ling-3.0-flash:free",
			"cohere/north-mini-code:free",
			"openai/gpt-oss-20b:free",
			"nvidia/nemotron-nano-9b-v2:free",
			"openai/gpt-5.6-terra",
			"openai/gpt-5.6-luna",
			"openai/gpt-5.6-sol",
			"anthropic/claude-sonnet-5",
			"anthropic/claude-haiku-4.5",
			"google/gemini-3.5-flash",
			"moonshotai/kimi-k3",
			"deepseek/deepseek-v4-pro",
		]
		ai_model_fallback: DF.Literal[
			"nvidia/nemotron-3-super-120b-a12b:free",
			"nvidia/nemotron-3-ultra-550b-a55b:free",
			"google/gemma-4-31b-it:free",
			"google/gemma-4-26b-a4b-it:free",
			"nvidia/nemotron-3-nano-30b-a3b:free",
			"nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
			"inclusionai/ling-3.0-flash:free",
			"cohere/north-mini-code:free",
			"openai/gpt-oss-20b:free",
			"nvidia/nemotron-nano-9b-v2:free",
			"openai/gpt-5.6-terra",
			"openai/gpt-5.6-luna",
			"openai/gpt-5.6-sol",
			"anthropic/claude-sonnet-5",
			"anthropic/claude-haiku-4.5",
			"google/gemini-3.5-flash",
			"moonshotai/kimi-k3",
			"deepseek/deepseek-v4-pro",
		]
		ai_provider: DF.Literal["openrouter", "openai", "nvidia", "ollama", "ollama_cloud", "moonshot"]
		ai_quota_used: DF.Int
		corporate_tax_rate: DF.Percent
		daily_ai_quota: DF.Int
		electricity_cost_keywords: DF.SmallText | None
		electricity_pct_ideal: DF.Percent
		electricity_pct_risky: DF.Percent
		enable_ai_analytics: DF.Check
		executive_report_recipients: DF.SmallText | None
		fixed_cost_centers: DF.SmallText | None
		fixed_cost_gp_ideal: DF.Float
		fixed_cost_gp_risky: DF.Float
		fixed_cost_np_ideal: DF.Float
		fixed_cost_np_risky: DF.Float
		gp_salary_ideal: DF.Float
		gp_salary_risky: DF.Float
		incentive_cost_keywords: DF.SmallText | None
		incentive_pct_ideal: DF.Percent
		incentive_pct_risky: DF.Percent
		kimi_device_id: DF.Data | None
		kimi_oauth_access_token: DF.Password | None
		kimi_oauth_account_label: DF.Data | None
		kimi_oauth_expires_at: DF.Int
		kimi_oauth_refresh_token: DF.Password | None
		last_ai_refresh: DF.Datetime | None
		marketing_cost_keywords: DF.SmallText | None
		marketing_pct_ideal: DF.Percent
		marketing_pct_risky: DF.Percent
		moonshot_api_key: DF.Password | None
		moonshot_auth_mode: DF.Literal["API Key", "Kimi Subscription"]
		moonshot_model: DF.Literal["kimi-k3", "kimi-k2.7-code", "kimi-k2.7-code-highspeed", "kimi-k2.6"]
		np_salary_ideal: DF.Float
		np_salary_risky: DF.Float
		nvidia_api_key: DF.Password | None
		nvidia_model: DF.Literal[
			"nvidia/nemotron-3-super-120b-a12b",
			"nvidia/nemotron-3-ultra-550b-a55b",
			"nvidia/nemotron-3-nano-30b-a3b",
			"nvidia/llama-3.3-nemotron-super-49b-v1.5",
			"meta/llama-3.3-70b-instruct",
			"deepseek-ai/deepseek-v4-pro",
			"minimaxai/minimax-m3",
			"moonshotai/kimi-k2.6",
			"openai/gpt-oss-120b",
			"mistralai/mistral-nemotron",
		]
		ollama_api_key: DF.Password | None
		ollama_base_url: DF.Data | None
		ollama_model: DF.Data | None
		openai_api_key: DF.Password | None
		openai_auth_mode: DF.Literal["API Key", "ChatGPT Subscription"]
		openai_base_url: DF.Data | None
		openai_model: DF.Literal[
			"gpt-5.6-terra",
			"gpt-5.6-sol",
			"gpt-5.6-luna",
			"gpt-5.5",
			"gpt-5.4",
			"gpt-5.4-mini",
			"gpt-5.4-nano",
			"gpt-4.1",
			"gpt-4.1-mini",
			"gpt-4o",
			"gpt-4o-mini",
		]
		openai_oauth_access_token: DF.Password | None
		openai_oauth_account_id: DF.Data | None
		openai_oauth_account_label: DF.Data | None
		openai_oauth_expires_at: DF.Int
		openai_oauth_refresh_token: DF.Password | None
		openrouter_api_key: DF.Password | None
		query_engine: DF.Literal["MariaDB", "DuckDB"]
		refresh_schedule: DF.Literal["Disabled", "Daily", "Weekly", "Monthly"]
		rent_cost_keywords: DF.SmallText | None
		rent_pct_ideal: DF.Percent
		rent_pct_risky: DF.Percent
		roce_target: DF.Percent
		salary_cost_keywords: DF.SmallText | None
		territory_geo_mapping: DF.Table[InsightsTerritoryGeoMap]
		training_cost_keywords: DF.SmallText | None
		training_pct_ideal: DF.Percent
		training_pct_risky: DF.Percent
		variable_cost_centers: DF.SmallText | None
		warehouse_file: DF.Data | None
		warehouse_fingerprint: DF.Data | None
		warehouse_max_age_hours: DF.Int
		warehouse_synced_at: DF.Datetime | None
	# end: auto-generated types
