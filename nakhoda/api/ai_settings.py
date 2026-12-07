# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Endpoints behind the Intelligence AI settings page: subscription login and provider status.

The Coale fork exposed these from `ai/openrouter_client.py`, `ai/kimi_code_auth.py` and
`ai/openai_codex_auth.py`. They are whitelisted here instead, so every endpoint sits under a prefix
the endpoint-guard test checks, and the `intelligence/ai/*` modules stay plain helpers.

Logging in or out replaces one site-wide credential on `Nakhoda Intelligence Settings`, so those
calls need write permission on it. Status reads need read. `get_ai_status` and `test_connection`
need System Manager: the second makes this site send an authenticated request to a third party.

The SPA does not call the login and `test_connection` endpoints here; it uses
`nakhoda.agent.*_subscription_auth` and `nakhoda.api.ai.test_connection` (docs/p5b-unify.md,
pairs 3-5). They stay until the user decides P5b C/D, because these write the fork's
`openai_oauth_*` storage that the ported OpenAI and Moonshot clients read.
"""

from typing import Any

import frappe
from frappe.utils import cint

from nakhoda.intelligence.ai import kimi_code_auth, openai_codex_auth

SETTINGS = "Nakhoda Intelligence Settings"
PROVIDERS = ("openrouter", "ollama", "ollama_cloud", "moonshot", "openai", "nvidia")


@frappe.whitelist(methods=["POST"])
def start_kimi_login() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	return kimi_code_auth.start_kimi_login()


@frappe.whitelist(methods=["POST"])
def poll_kimi_login() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	return kimi_code_auth.poll_kimi_login()


@frappe.whitelist(methods=["POST"])
def disconnect_kimi() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	return kimi_code_auth.disconnect_kimi()


@frappe.whitelist()
def kimi_auth_status() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "read", throw=True)
	return kimi_code_auth.kimi_auth_status()


@frappe.whitelist(methods=["POST"])
def start_chatgpt_login() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	return openai_codex_auth.start_chatgpt_login()


@frappe.whitelist(methods=["POST"])
def poll_chatgpt_login() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	return openai_codex_auth.poll_chatgpt_login()


@frappe.whitelist(methods=["POST"])
def disconnect_chatgpt() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	return openai_codex_auth.disconnect_chatgpt()


@frappe.whitelist()
def chatgpt_auth_status() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "read", throw=True)
	return openai_codex_auth.chatgpt_auth_status()


@frappe.whitelist()
def get_ai_status() -> dict[str, Any]:
	"""Get AI analytics status and quota information."""
	frappe.only_for("System Manager")
	frappe.has_permission(SETTINGS, "read", throw=True)

	settings = frappe.get_single(SETTINGS)
	provider = getattr(settings, "ai_provider", "openrouter")

	configured = False
	primary_model = ""
	fallback_model = ""

	if provider == "openrouter":
		configured = bool(settings.openrouter_api_key)
		primary_model = settings.ai_model
		fallback_model = settings.ai_model_fallback
	elif provider in ("ollama", "ollama_cloud"):
		configured = bool(getattr(settings, "ollama_base_url", ""))
		primary_model = getattr(settings, "ollama_model", "")
	elif provider == "moonshot":
		configured = bool(getattr(settings, "moonshot_api_key", ""))
		primary_model = getattr(settings, "moonshot_model", "")
	elif provider == "openai":
		configured = bool(getattr(settings, "openai_api_key", ""))
		primary_model = getattr(settings, "openai_model", "")
	elif provider == "nvidia":
		configured = bool(getattr(settings, "nvidia_api_key", ""))
		primary_model = getattr(settings, "nvidia_model", "")

	daily_quota = cint(settings.daily_ai_quota) or 100
	quota_used = cint(settings.ai_quota_used) or 0
	return {
		"enabled": bool(settings.enable_ai_analytics),
		"configured": configured,
		"provider": provider,
		"primary_model": primary_model,
		"fallback_model": fallback_model,
		"daily_quota": daily_quota,
		"quota_used": quota_used,
		"quota_remaining": max(0, daily_quota - quota_used),
		"last_refresh": settings.last_ai_refresh,
		"refresh_schedule": settings.refresh_schedule,
	}


@frappe.whitelist(methods=["POST"])
def test_connection(provider: str | None = None) -> dict[str, Any]:
	"""Test AI provider connection. Pass provider to test a specific one without saving settings first."""
	frappe.only_for("System Manager")
	frappe.has_permission(SETTINGS, "write", throw=True)

	try:
		from nakhoda.intelligence.ai.provider_factory import AIProviderFactory

		if provider in PROVIDERS:
			client = AIProviderFactory.get_provider(provider)
		else:
			client = AIProviderFactory.get_client()
		return client.test_connection()
	except Exception as e:
		return {"success": False, "error": f"Connection test failed: {e}"}
