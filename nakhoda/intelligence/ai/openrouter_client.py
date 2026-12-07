# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
OpenRouter API Client for AI Analytics
Supports model fallback
"""

import time
import os
import frappe
import requests
from frappe.utils import cint
from typing import Optional, Dict, Any, List
from nakhoda.intelligence.ai import safe_log_error as _safe_log_error
from nakhoda.intelligence.ai.base_provider import BaseAIProvider


class OpenRouterClient(BaseAIProvider):
    """OpenRouter API client with model fallback."""

    BASE_URL = "https://openrouter.ai/api/v1"

    provider_name = "OpenRouter"
    
    # Verified live against GET https://openrouter.ai/api/v1/models (Aug 2026).
    # The previous Jul-2025 list was almost entirely delisted upstream.
    FREE_MODELS = [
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
    ]

    # Paid models (fallback)
    PAID_MODELS = [
        "openai/gpt-5.6-terra",
        "openai/gpt-5.6-luna",
        "openai/gpt-5.6-sol",
        "anthropic/claude-sonnet-5",
        "anthropic/claude-haiku-4.5",
        "google/gemini-3.5-flash",
        "moonshotai/kimi-k3",
        "deepseek/deepseek-v4-pro",
    ]
    
    def __init__(self, provider: Optional[str] = None):
        self.settings = frappe.get_single("Nakhoda Intelligence Settings")
        self.api_key = (
            self.settings.get_password("openrouter_api_key") if self.settings.openrouter_api_key
            else os.environ.get("OPENROUTER_API_KEY")
        )
        self.primary_model = self.settings.ai_model or self.FREE_MODELS[0]
        self.fallback_model = self.settings.ai_model_fallback or self.FREE_MODELS[1]
        self.rate_limit_reset = None
        
    def is_enabled(self) -> bool:
        """Check if AI analytics is enabled and configured"""
        return bool(self.settings.enable_ai_analytics and self.api_key)
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers"""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": frappe.utils.get_url(),
            "X-Title": "Frappe Insights AI Analytics"
        }
    
    def _make_request(self, messages: List[Dict], model: str, temperature: float = 0.7) -> Optional[Dict]:
        """Make API request to OpenRouter.

        Returns response dict with 'choices' on success, or dict with
        'request_error' key on failure.  Rate-limit (429) errors are
        returned immediately so the caller's model-fallback loop can
        move on to the next model without blocking.
        """
        try:
            response = requests.post(
                f"{self.BASE_URL}/chat/completions",
                headers=self._get_headers(),
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": 2000
                },
                timeout=30
            )

            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 10))
                self.rate_limit_reset = time.time() + retry_after
                return {"request_error": f"Rate limited on {model.split('/')[-1]}. Retry after {retry_after}s.",
                        "rate_limited": True}

            if response.status_code != 200:
                error_text = response.text[:500] if response.text else "No response"
                _safe_log_error(f"API Error {response.status_code}: {error_text}", "AI API Error")
                return {"request_error": f"OpenRouter API error (HTTP {response.status_code}): {error_text[:200]}"}

            result = response.json()

            if "error" in result:
                error_msg = result.get('error', {})
                if isinstance(error_msg, dict):
                    code = error_msg.get('code')
                    error_msg = error_msg.get('message', str(error_msg))
                    # Upstream 429 returned as JSON error
                    if code == 429:
                        return {"request_error": f"Upstream rate limit on {model.split('/')[-1]}.",
                                "rate_limited": True}
                error_msg = str(error_msg)[:500]
                _safe_log_error(f"API returned error: {error_msg}", "AI API Error")
                return {"request_error": f"OpenRouter error: {error_msg[:200]}"}

            choices = result.get("choices", [])
            if choices:
                content = (choices[0].get("message") or {}).get("content", "")
                if not content or not content.strip():
                    return {"request_error": f"Empty response from {model.split('/')[-1]}"}

            return result

        except requests.exceptions.Timeout:
            return {"request_error": f"Timeout calling {model.split('/')[-1]}"}
        except requests.exceptions.RequestException as e:
            _safe_log_error(f"Request Error: {str(e)[:300]}", "AI Request Error")
            return {"request_error": f"Network error: {str(e)[:200]}"}
        except Exception as e:
            _safe_log_error(f"Unexpected Error: {str(e)[:300]}", "AI Error")
            return {"request_error": f"Unexpected error: {str(e)[:200]}"}
    
    def chat(self, prompt: str, context: Optional[str] = None) -> Dict[str, Any]:
        """
        Send a chat request with automatic model fallback
        
        Args:
            prompt: The user prompt
            context: Optional context data (dashboard data, metrics, etc.)
            
        Returns:
            Dict with 'response', 'model_used', 'cached', 'error' keys
        """
        if not self.is_enabled():
            return {
                "response": None,
                "model_used": None,
                "cached": False,
                "error": "AI Analytics is not enabled or API key is missing"
            }
        
        if not self.check_quota():
            return {
                "response": None,
                "model_used": None,
                "cached": False,
                "error": "Daily AI quota exceeded"
            }
        
        # Check rate limit — wait it out if short, otherwise return error
        if self.rate_limit_reset and time.time() < self.rate_limit_reset:
            wait_secs = int(self.rate_limit_reset - time.time())
            if wait_secs <= 15:
                time.sleep(wait_secs + 1)
                self.rate_limit_reset = None
            else:
                return {
                    "response": None,
                    "model_used": None,
                    "cached": False,
                    "error": f"Rate limited. Please retry in {wait_secs} seconds."
                }
        
        messages = []
        if context:
            messages.append({
                "role": "system",
                "content": f"""You are an AI analytics assistant for business intelligence. 
Analyze the following data and provide actionable insights.
Be concise, specific, and focus on business value.
Format your response with clear sections using markdown.

Context Data:
{context}"""
            })
        else:
            messages.append({
                "role": "system",
                "content": """You are an AI analytics assistant for business intelligence.
Provide concise, actionable insights focused on business value.
Format your response with clear sections using markdown."""
            })
        
        messages.append({"role": "user", "content": prompt})
        
        models_to_try = [self.primary_model, self.fallback_model]
        
        for model in self.FREE_MODELS + self.PAID_MODELS:
            if model not in models_to_try:
                models_to_try.append(model)
        
        consecutive_rate_limits = 0
        last_error = None
        for model in models_to_try:
            result = self._make_request(messages, model)
            if result and "choices" in result:
                response_text = result["choices"][0]["message"]["content"]
                self.increment_quota()
                
                return {
                    "response": response_text,
                    "model_used": model,
                    "cached": False,
                    "error": None
                }
            elif isinstance(result, dict):
                last_error = result.get("request_error")
                if result.get("rate_limited"):
                    consecutive_rate_limits += 1
                    # If 3+ consecutive rate limits, likely a global account limit
                    if consecutive_rate_limits >= 3:
                        return {
                            "response": None,
                            "model_used": None,
                            "cached": False,
                            "error": "All free AI models are currently rate-limited. Please wait a few minutes and try again."
                        }
                else:
                    consecutive_rate_limits = 0
        
        return {
            "response": None,
            "model_used": None,
            "cached": False,
            "error": last_error or "All models failed to respond. Please try again shortly."
        }
    
    def chat_completion(self, messages: List[Dict], complexity: str = "Medium", **kwargs) -> str:
        """
        Generate a chat completion from a list of messages.
        Compatibility method used by standalone agents (HR, Executive, etc.).
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            complexity: Query complexity hint (unused, kept for API compat)
            
        Returns:
            The AI response text, or an error description string
        """
        if not self.is_enabled():
            return "AI Analytics is not enabled. Please configure your OpenRouter API key."
        
        if not self.check_quota():
            return "Daily AI quota exceeded. Please try again tomorrow."

        models_to_try = [self.primary_model, self.fallback_model]
        for m in self.FREE_MODELS:
            if m not in models_to_try:
                models_to_try.append(m)

        consecutive_rate_limits = 0
        last_error = None
        for model in models_to_try:
            result = self._make_request(messages, model)
            if result and "choices" in result:
                self.increment_quota()
                return result["choices"][0]["message"]["content"]
            elif isinstance(result, dict):
                last_error = result.get("request_error")
                if result.get("rate_limited"):
                    consecutive_rate_limits += 1
                    if consecutive_rate_limits >= 3:
                        return "All free AI models are currently rate-limited. Please wait a few minutes and try again."
                else:
                    consecutive_rate_limits = 0

        return last_error or "All AI models are temporarily unavailable. Please try again later."

    def get_available_models(self) -> List[str]:
        """Get ordered list of models to try (BaseAIProvider interface)"""
        models = [self.primary_model, self.fallback_model]
        for m in self.FREE_MODELS + self.PAID_MODELS:
            if m not in models:
                models.append(m)
        return models

    def make_request(self, messages: List[Dict], model: str,
                     temperature: float = 0.7, max_tokens: int = 2000) -> Optional[Dict]:
        """BaseAIProvider interface - delegates to _make_request"""
        return self._make_request(messages, model, temperature)

    def test_connection(self) -> Dict[str, Any]:
        """Test the OpenRouter API connection"""
        try:
            if not self.api_key:
                return {"success": False, "error": "OpenRouter API key not configured"}

            response = requests.get(
                f"{self.BASE_URL}/auth/key",
                headers=self._get_headers(),
                timeout=10
            )

            if response.status_code == 200:
                data = response.json()
                return {
                    "success": True,
                    "message": "OpenRouter connection successful",
                    "data": {
                        "credits": data.get("data", {}).get("credits", 0),
                        "usage": data.get("data", {}).get("usage", 0)
                    }
                }
            else:
                return {"success": False, "error": f"API returned status {response.status_code}"}
        except requests.exceptions.Timeout:
            return {"success": False, "error": "Connection timed out"}
        except Exception as e:
            return {"success": False, "error": f"Connection failed: {str(e)[:200]}"}
