# Copyright (c) 2023, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
import json
from typing import Dict, Any
from nakhoda.intelligence.ai_reasoning.model_router import AIModelRouter, TaskRequest, TaskComplexity


@frappe.whitelist()
def get_ai_insights(query: str, context: str = None, complexity: str = "simple") -> Dict[str, Any]:
    """
    Get AI-powered insights for a natural language query
    
    Args:
        query: Natural language question
        context: Optional context (doctype, filters, etc.)
        complexity: Task complexity (simple, medium, complex)
    
    Returns:
        Dict with AI response, processing time, and metadata
    """
    # Outside the try: a denied caller gets a PermissionError, not a {"success": False} body.
    frappe.has_permission("Insights AI Query", "create", throw=True)

    try:

        task_request = TaskRequest(
            query=query,
            complexity=TaskComplexity(complexity.lower()),
            context=json.loads(context) if context else {},
            user_id=frappe.session.user
        )

        start_time = frappe.utils.now()
        routed = AIModelRouter().route_request(task_request)
        processing_time = frappe.utils.time_diff_in_seconds(frappe.utils.now(), start_time)

        if not routed.get("success"):
            return {"success": False, "error": routed.get("error") or _("The AI service returned no answer"), "processing_time": processing_time}

        return {
            "success": True,
            # The page reads response.content
            "response": {"content": routed.get("result"), "model_used": routed.get("model_used")},
            "cached": routed.get("cached", False),
            "processing_time": processing_time,
            "generated_at": frappe.utils.now(),
            "model_used": routed.get("model_used"),
        }
        
    except frappe.PermissionError:
        raise
    except Exception as e:
        frappe.log_error(f"AI Insights Error: {str(e)}", "AI Insights")
        return {
            "success": False,
            "error": str(e),
            "processing_time": 0
        }
