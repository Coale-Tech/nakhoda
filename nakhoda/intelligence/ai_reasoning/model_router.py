# Copyright (c) 2023, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import now_datetime
import time
from enum import Enum
from typing import Dict, Any
from dataclasses import dataclass
from datetime import datetime
import json
import hashlib


class ModelType(Enum):
    """Routing tiers for OpenRouter task dispatch.

    Values are OpenRouter model ids verified live (Aug 2026); the previous
    llama-3.1 / claude-3.5 ids were delisted upstream. Tier names are
    deliberately model-agnostic so a catalog refresh is a one-line change.
    """
    FAST = "nvidia/nemotron-3-nano-30b-a3b:free"
    BALANCED = "nvidia/nemotron-3-super-120b-a12b:free"
    PREMIUM = "anthropic/claude-haiku-4.5"


class TaskComplexity(Enum):
    """Task complexity levels for model routing"""
    SIMPLE = "simple"        # Quick queries, summaries
    MEDIUM = "medium"        # Multi-table analysis 
    COMPLEX = "complex"      # Forecasting, ML analysis


@dataclass
class ModelQuota:
    """Model usage quota configuration"""
    model: ModelType
    daily_limit: int
    current_usage: int


@dataclass
class TaskRequest:
    """AI task request structure"""
    query: str
    complexity: TaskComplexity
    context: Dict[str, Any]
    user_id: str
    priority: int = 1
    timeout: int = 30


class AIModelRouter:
    """Intelligent AI model router with quota management and performance optimization"""
    
    def __init__(self):
        self.quotas = self._initialize_quotas()
    
    def _initialize_quotas(self) -> Dict[ModelType, ModelQuota]:
        """Initialize balanced model quotas - 70% 8B, 25% 70B, 5% Haiku"""
        daily_total = frappe.db.get_single_value("Nakhoda Intelligence Settings", "daily_ai_quota") or 1000
        
        return {
            ModelType.FAST: ModelQuota(
                model=ModelType.FAST,
                daily_limit=int(daily_total * 0.70),
                current_usage=self._get_current_usage(ModelType.FAST),
            ),
            ModelType.BALANCED: ModelQuota(
                model=ModelType.BALANCED, 
                daily_limit=int(daily_total * 0.25),
                current_usage=self._get_current_usage(ModelType.BALANCED),
            ),
            ModelType.PREMIUM: ModelQuota(
                model=ModelType.PREMIUM,
                daily_limit=int(daily_total * 0.05),
                current_usage=self._get_current_usage(ModelType.PREMIUM),
            )
        }
    
    def _get_current_usage(self, model: ModelType) -> int:
        """Today's usage for a model: the AI Usage Log rows `_update_usage` wrote.

        Counted in the database, not in a Redis counter: the quota is site-wide, and a Redis key
        that is not per user is exactly what the cache rules forbid.
        """
        start_of_day = now_datetime().replace(hour=0, minute=0, second=0, microsecond=0)
        return frappe.db.count("AI Usage Log", {"model": model.value, "timestamp": (">=", start_of_day)})
    
    def route_request(self, task: TaskRequest) -> Dict[str, Any]:
        """Route AI request to optimal model based on complexity and quotas"""
        
        cache_key = self._generate_cache_key(task, frappe.session.user)
        cached = frappe.cache.get_value(cache_key)
        if cached:
            return {**cached, "cached": True}
        
        optimal_model = self._select_model(task)
        
        if not self._check_quota(optimal_model):
            optimal_model = self._get_fallback_model(task.complexity)
        
        try:
            start_time = time.time()
            result = self._execute_request(task, optimal_model)
            response_time = time.time() - start_time
            
            self._update_usage(optimal_model, response_time)
            
            response = {
                "success": True,
                "result": result,
                "model_used": optimal_model.value,
                "response_time": response_time,
                "cached": False
            }
            frappe.cache.set_value(cache_key, response, expires_in_sec=_CACHE_TTL[task.complexity])
            return response
            
        except Exception as e:
            frappe.log_error(f"AI Request failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "model_used": optimal_model.value
            }
    
    def _select_model(self, task: TaskRequest) -> ModelType:
        """Select optimal model based on task complexity and performance"""
        
        complexity_mapping = {
            TaskComplexity.SIMPLE: ModelType.FAST,
            TaskComplexity.MEDIUM: ModelType.FAST,
            TaskComplexity.COMPLEX: ModelType.BALANCED
        }
        
        selected_model = complexity_mapping.get(task.complexity, ModelType.FAST)
        
        query_lower = task.query.lower()
        
        # Complex analysis keywords -> use 70B model
        complex_keywords = [
            "forecast", "predict", "trend analysis", "correlation", 
            "machine learning", "statistical", "regression", "clustering"
        ]
        if any(keyword in query_lower for keyword in complex_keywords):
            selected_model = ModelType.BALANCED
        
        # Simple parsing tasks -> use Haiku
        simple_keywords = [
            "parse", "extract", "classify", "summarize", "translate"
        ]
        if any(keyword in query_lower for keyword in simple_keywords):
            selected_model = ModelType.PREMIUM
            
        return selected_model
    
    def _check_quota(self, model: ModelType) -> bool:
        """Check if model has available quota"""
        quota = self.quotas[model]
        return quota.current_usage < quota.daily_limit
    
    def _get_fallback_model(self, complexity: TaskComplexity) -> ModelType:
        """Get fallback model when primary choice unavailable"""
        for model in [ModelType.FAST, ModelType.PREMIUM, ModelType.BALANCED]:
            if self._check_quota(model):
                return model
        
        # If all quotas exhausted, use the FAST tier (most generous quota)
        return ModelType.FAST
    
    def _execute_request(self, task: TaskRequest, model: ModelType) -> str:
        """Execute AI request with selected model"""
        from nakhoda.intelligence.ai.provider_factory import AIProviderFactory

        client = AIProviderFactory.get_client()
        
        optimized_prompt = self._optimize_prompt(task.query, model, task.context)
        
        if not client.is_available():
            raise RuntimeError(f"AI provider '{client.provider_name}' is not enabled or out of quota. Configure it in Nakhoda Intelligence Settings.")

        # Providers pick their own model list; the tier only shapes the prompt.
        return client.generate_response(optimized_prompt)
    
    def _optimize_prompt(self, query: str, model: ModelType, context: Dict[str, Any]) -> str:
        """Optimize prompt based on model capabilities"""
        
        base_prompt = f"""You are an expert business intelligence analyst for ERPNext ERP system. 
        
User Query: {query}

Context: {json.dumps(context, indent=2) if context else 'No additional context'}

Instructions:
- Provide accurate, actionable business insights
- Use data-driven reasoning
- Format responses clearly with bullet points where appropriate
- Focus on ERPNext business processes and metrics

Response:"""

        if model == ModelType.BALANCED:
            return f"""{base_prompt}

Perform deep analysis with:
1. Statistical insights and trends
2. Predictive recommendations  
3. Risk assessment and opportunities
4. Quantitative metrics and KPIs

Detailed Analysis:"""

        elif model == ModelType.PREMIUM:
            return f"""Parse and extract key information:

Query: {query}
Context: {context}

Provide concise, structured response:"""

        else:  # FAST
            return base_prompt
    
    def _generate_cache_key(self, task: TaskRequest, user: str) -> str:
        """Answer-cache key. The user is part of it: the prompt context carries that user's
        dashboard figures, so one user's answer must never be served to another."""
        key_data = f"{user}:{task.query}:{task.complexity.value}:{json.dumps(task.context, sort_keys=True)}"
        return f"ai_cache:{user}:{hashlib.md5(key_data.encode()).hexdigest()}"

    def _update_usage(self, model: ModelType, response_time: float):
        """Update model usage statistics"""

        usage_log = frappe.get_doc({
            "doctype": "AI Usage Log",
            "model": model.value,
            "response_time": response_time,
            "user": frappe.session.user,
            "timestamp": datetime.now()
        })
        usage_log.insert(ignore_permissions=True)
        
        self.quotas[model].current_usage += 1


_CACHE_TTL = {
    TaskComplexity.SIMPLE: 86400,   # 24 h
    TaskComplexity.MEDIUM: 43200,   # 12 h
    TaskComplexity.COMPLEX: 21600,  #  6 h
}