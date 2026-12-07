# Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Dashboard Chat API
API endpoints for AI-powered dashboard chat functionality
"""

import json
from typing import Any, Dict

import frappe
from frappe import _
from frappe.utils import now_datetime, time_diff_in_hours
# Note: using direct flat returns {"success": True/False, ...} instead of
# the success()/error() helpers which wrap data under {"status": ..., "data": ...}
# to match what the frontend DashboardChatButton.vue expects.

# Import agents — all agents now extend BaseIntelligenceAgent
from nakhoda.intelligence.agents.registry import AgentRegistry
from nakhoda.intelligence.ai import safe_log_error as _safe_log_error
from nakhoda.intelligence.agents.sales_agent import SalesIntelligenceAgent
from nakhoda.intelligence.agents.risk_agent import RiskIntelligenceAgent
from nakhoda.intelligence.agents.inventory_agent import InventoryIntelligenceAgent
from nakhoda.intelligence.agents.procurement_agent import ProcurementIntelligenceAgent
from nakhoda.intelligence.agents.financial_agent import FinancialIntelligenceAgent
from nakhoda.intelligence.agents.customer_agent import CustomerIntelligenceAgent
from nakhoda.intelligence.agents.general_agent import GeneralIntelligenceAgent
from nakhoda.intelligence.agents.tax_agent import TaxIntelligenceAgent
from nakhoda.intelligence.agents.hr_agent import HRIntelligenceAgent
from nakhoda.intelligence.agents.executive_agent import ExecutiveIntelligenceAgent
from nakhoda.intelligence.agents.marketing_agent import MarketingIntelligenceAgent
from nakhoda.intelligence.agents.manufacturing_agent import ManufacturingIntelligenceAgent
from nakhoda.intelligence.agents.esg_agent import ESGIntelligenceAgent
from nakhoda.intelligence.permissions import DASHBOARD_DOCTYPES, authorize_dashboard


SESSION_TIMEOUT_HOURS = 24


def get_agent_for_dashboard(dashboard_type: str):
    """Get the appropriate agent for a dashboard type.

    All agents now extend BaseIntelligenceAgent and are registered via
    @AgentRegistry.register(). The fallback dict is kept for safety in case
    the decorator hasn't run yet (e.g. module not imported).
    """
    agent = AgentRegistry.get_agent(dashboard_type)
    if agent:
        return agent

    agents = {
        "Sales": SalesIntelligenceAgent,
        "Risk": RiskIntelligenceAgent,
        "Inventory": InventoryIntelligenceAgent,
        "Procurement": ProcurementIntelligenceAgent,
        "Financial": FinancialIntelligenceAgent,
        "Customer": CustomerIntelligenceAgent,
        "General": GeneralIntelligenceAgent,
        "Tax": TaxIntelligenceAgent,
        "HR": HRIntelligenceAgent,
        "Executive": ExecutiveIntelligenceAgent,
        "Marketing": MarketingIntelligenceAgent,
        "Manufacturing": ManufacturingIntelligenceAgent,
        "ESG": ESGIntelligenceAgent,
    }

    agent_class = agents.get(dashboard_type)
    if agent_class:
        return agent_class()

    frappe.throw(_("No agent available for dashboard type: {0}").format(dashboard_type))

def _no_session() -> Dict[str, Any]:
    """The one refusal every session endpoint gives.

    A session that exists but is not yours reports "not found", the same as one
    that does not exist. "Access denied" would confirm the id is real, which is
    a free enumeration oracle over other people's conversations.
    """
    return {"success": False, "error": "Session not found"}


def _own_session(session_id: str | None):
    """Load a chat session the caller is entitled to, else None.

    Ownership is the whole permission model here: a session is one user's
    conversation, and `Dashboard Chat Session` grants blanket read/write to
    System Manager with no `if_owner` rule, so the check cannot come from the
    doctype.
    """
    if not session_id or not frappe.db.exists("Dashboard Chat Session", session_id):
        return None

    session = frappe.get_doc("Dashboard Chat Session", session_id)
    if session.user != frappe.session.user and frappe.session.user != "Administrator":
        return None

    return session


CHAT_ROLE = "Nakhoda Intelligence"


def authorize(doctype: str, ptype: str = "read", dashboard_type: str | None = None) -> None:
    """Gate a chat endpoint: the Nakhoda Intelligence role, `ptype` on `doctype`, and read on
    everything the dashboard is built from when `dashboard_type` has such a data map.

    Runs before an endpoint's `try`, or is re-raised from it, so a denied caller gets a
    PermissionError instead of the `{"success": False}` the chat UI shows as an error bubble.
    """
    frappe.only_for(CHAT_ROLE)
    frappe.has_permission(doctype, ptype, throw=True)
    key = (dashboard_type or "").lower()
    if key in DASHBOARD_DOCTYPES:
        authorize_dashboard(key)


@frappe.whitelist()
def get_recent_session(dashboard_type: str) -> Dict[str, Any]:
    """
    Get the user's most recent active session for a dashboard.
    Auto-loads the session if it's within the timeout period.
    
    Args:
        dashboard_type: Type of dashboard (Sales, Risk, etc.)
        
    Returns:
        Dict with session data or empty dict if no recent session
    """
    authorize("Dashboard Chat Session", "read", dashboard_type=dashboard_type)
    try:
        from nakhoda.nakhoda.doctype.dashboard_chat_session.dashboard_chat_session import DashboardChatSession
        
        session = DashboardChatSession.get_user_recent_session(dashboard_type)
        
        if not session:
            return {
                "has_session": False,
                "session_id": None,
                "messages": [],
                "dashboard_type": dashboard_type
            }

        if session.last_activity:
            hours_since_activity = time_diff_in_hours(now_datetime(), session.last_activity)
            if hours_since_activity > SESSION_TIMEOUT_HOURS:
                session.is_active = 0
                session.save(ignore_permissions=True)
                return {
                    "has_session": False,
                    "session_id": None,
                    "messages": [],
                    "dashboard_type": dashboard_type,
                    "expired_session": session.name
                }

        return {
            "has_session": True,
            "session_id": session.name,
            "messages": session.get_messages(),
            "dashboard_type": dashboard_type,
            "last_activity": session.last_activity,
            "context": session.get_compressed_context()
        }
        
    except Exception as e:
        _safe_log_error(f"Get session: {str(e)[:200]}", "Chat API")
        return {
            "has_session": False,
            "session_id": None,
            "messages": [],
            "dashboard_type": dashboard_type,
            "error": str(e)
        }


@frappe.whitelist(allow_guest=False, methods=["POST"])
def start_new_session(dashboard_type: str | None = None):
    """Create a new chat session for a dashboard."""
    authorize("Dashboard Chat Session", "create", dashboard_type=dashboard_type)
    try:
        existing_sessions = frappe.get_list(
            "Dashboard Chat Session",
            filters={
                "user": frappe.session.user,
                "dashboard_type": dashboard_type,
                "is_active": 1
            },
            pluck="name"
        )
        
        for session_name in existing_sessions:
            frappe.db.set_value("Dashboard Chat Session", session_name, "is_active", 0)
        
        session = frappe.get_doc({
            "doctype": "Dashboard Chat Session",
            "dashboard_type": dashboard_type,
            "user": frappe.session.user,
            "context_snapshot": "{}",
            "compressed_context": "{}",
            "messages": "[]",
            "last_activity": now_datetime(),
            "is_active": 1
        })
        session.insert(ignore_permissions=True)
        frappe.db.commit()
        
        agent = get_agent_for_dashboard(dashboard_type)
        quick_actions = agent.get_quick_actions()
        
        return {
            "success": True,
            "session_id": session.name,
            "dashboard_type": dashboard_type,
            "quick_actions": quick_actions,
            "message": f"New {dashboard_type} Intelligence chat session started"
        }
        
    except Exception as e:
        _safe_log_error(f"Start session: {str(e)[:200]}", "Chat API")
        return {
            "success": False,
            "error": str(e)
        }


@frappe.whitelist(allow_guest=False, methods=["POST"])
def send_message(session_id: str | None = None, query: str | None = None, context: str | dict | None = None):
    """Send a message to the dashboard AI agent with dashboard context."""
    authorize("Dashboard Chat Session", "write")
    try:
        if not session_id or not query:
            return {"success": False, "error": "Missing session_id or query"}

        query = str(query)[:2000]

        # Parse context if provided (comes as JSON string from frontend)
        ctx = {}
        if context:
            try:
                if isinstance(context, str):
                    ctx = json.loads(context)
                elif isinstance(context, dict):
                    ctx = context
            except json.JSONDecodeError:
                ctx = {}

        session = _own_session(session_id)
        if session is None:
            return _no_session()
        dashboard_type = session.dashboard_type
        authorize("Dashboard Chat Session", "read", dashboard_type=dashboard_type)

        agent = get_agent_for_dashboard(dashboard_type)

        session.add_message("user", query)

        history = session.build_conversation_history(max_tokens=1000)

        result = agent.execute(
            query=query,
            session_id=session_id,
            context=ctx,
            conversation_history=history
        )

        if result.get("success"):
            session.add_message("assistant", result.get("response", ""))

        # Log query for audit trail / recent-queries sidebar
        try:
            from nakhoda.nakhoda.doctype.insights_ai_query.insights_ai_query import InsightsAIQuery
            InsightsAIQuery.log_query(
                query=query,
                response=(result.get("response") or "")[:10000],
                model_used=result.get("model_used"),
                complexity=ctx.get("complexity"),
                processing_time=result.get("processing_time"),
                cached=result.get("cached", False),
                conversation=session_id,
                tokens_used=result.get("tokens_used"),
                source_module=dashboard_type,
            )
        except Exception:
            pass  # Non-critical — don't break the response

        return {
            "success": result.get("success", False),
            "response": result.get("response"),
            "error": result.get("error"),
            "model_used": result.get("model_used"),
            "processing_time": result.get("processing_time"),
            "cached": result.get("cached", False),
            "timestamp": result.get("timestamp"),
            "session_id": session_id,
            "dashboard_type": dashboard_type,
            "should_redirect": result.get("should_redirect"),
            "redirect_to": result.get("redirect_to"),
            "redirect_reason": result.get("redirect_reason"),
        }

    except frappe.PermissionError:
        raise
    except Exception as e:
        _safe_log_error(f"Send error: {str(e)[:200]}", "Chat API")
        return {"success": False, "error": str(e)}


@frappe.whitelist()
def get_session(session_id: str) -> Dict[str, Any]:
    """
    Get full session data including messages.
    
    Args:
        session_id: Chat session ID
        
    Returns:
        Dict with session data
    """
    authorize("Dashboard Chat Session", "read")
    try:
        session = _own_session(session_id)
        if session is None:
            return _no_session()
        
        return {
            "success": True,
            "session_id": session.name,
            "dashboard_type": session.dashboard_type,
            "messages": session.get_messages(),
            "last_activity": session.last_activity,
            "is_active": session.is_active,
            "context": session.get_compressed_context()
        }
        
    except Exception as e:
        _safe_log_error(f"Get session: {str(e)[:200]}", "Chat API")
        return {
            "success": False,
            "error": str(e)
        }


@frappe.whitelist()
def list_sessions(dashboard_type: str, limit: int = 10) -> Dict[str, Any]:
    """
    List user's recent sessions for a dashboard.
    
    Args:
        dashboard_type: Type of dashboard
        limit: Maximum number of sessions to return
        
    Returns:
        Dict with list of sessions
    """
    authorize("Dashboard Chat Session", "read", dashboard_type=dashboard_type)
    try:
        from nakhoda.nakhoda.doctype.dashboard_chat_session.dashboard_chat_session import DashboardChatSession
        
        sessions = DashboardChatSession.get_user_sessions(
            dashboard_type=dashboard_type,
            user=frappe.session.user,
            limit=limit
        )
        
        for session in sessions:
            doc = frappe.get_doc("Dashboard Chat Session", session["name"])
            messages = doc.get_messages()
            session["message_count"] = len(messages)
            session["preview"] = messages[-1]["content"][:100] if messages else ""
            session["title"] = doc.get("session_title") or ""
        
        return {
            "success": True,
            "sessions": sessions,
            "dashboard_type": dashboard_type
        }
        
    except Exception as e:
        _safe_log_error(f"List error: {str(e)[:200]}", "Chat API")
        return {
            "success": False,
            "error": str(e),
            "sessions": []
        }


@frappe.whitelist()
def get_quick_actions(dashboard_type: str) -> Dict[str, Any]:
    """
    Get quick action buttons for a dashboard type.
    
    Args:
        dashboard_type: Type of dashboard
        
    Returns:
        Dict with quick actions list
    """
    authorize("Dashboard Chat Session", "read", dashboard_type=dashboard_type)
    try:
        agent = get_agent_for_dashboard(dashboard_type)
        actions = agent.get_quick_actions()
        
        return {
            "success": True,
            "quick_actions": actions,
            "dashboard_type": dashboard_type
        }
        
    except Exception as e:
        _safe_log_error(f"Actions error: {str(e)[:200]}", "Chat API")
        return {
            "success": False,
            "error": str(e),
            "quick_actions": []
        }


@frappe.whitelist(methods=["POST"])
def update_session_context(session_id: str, context: str) -> Dict[str, Any]:
    """
    Update the context for an existing session.
    Called when dashboard data changes.
    
    Args:
        session_id: Chat session ID
        context: JSON string of new dashboard context
        
    Returns:
        Dict with success status
    """
    authorize("Dashboard Chat Session", "write")
    try:
        session = _own_session(session_id)
        if session is None:
            return _no_session()
        
        ctx = json.loads(context) if isinstance(context, str) else context
        agent = get_agent_for_dashboard(session.dashboard_type)
        compressed = agent.compress_context(ctx)
        
        session.set_context(ctx, compressed)
        
        return {
            "success": True,
            "session_id": session_id,
            "message": "Context updated"
        }
        
    except Exception as e:
        _safe_log_error(f"Context error: {str(e)[:200]}", "Chat API")
        return {
            "success": False,
            "error": str(e)
        }
