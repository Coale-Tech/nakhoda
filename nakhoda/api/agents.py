"""Settings, Agents: the chat agent each intelligence dashboard has, and the model they run on.

The agents are Flow Agents written from code (`nakhoda/ai/domains.py`); Flow lets a site switch
their model and enable them, nothing else. What an administrator can teach them lives in
`Dashboard AI Agent Config.guidance`, which is folded into the instructions on save.
"""

from typing import Any

import frappe
from frappe import _

from nakhoda.ai import ask, domains

SETTINGS = "Nakhoda Settings"
APP = "nakhoda"


def _agent_doc(dashboard_type: str):
	if dashboard_type not in domains.types():
		frappe.throw(_("No agent for {0}.").format(dashboard_type), frappe.DoesNotExistError)
	name = f"{APP}/{domains.agent_name(dashboard_type)}"
	if not frappe.db.exists("Flow Agent", name):
		frappe.throw(_("{0} is not set up yet. Add a Flow Model, then run migrate.").format(name))
	return frappe.get_doc("Flow Agent", name)


@frappe.whitelist()
def list_agents() -> dict[str, Any]:
	"""One row per dashboard agent with its model, skills and guidance, plus the models to choose from.
	`model` is the one Ask runs on, which `set_model` keeps in step with every other agent."""
	frappe.has_permission(SETTINGS, "read", throw=True)
	from nakhoda.intelligence.agents.registry import AgentRegistry

	rows = []
	for dashboard_type in domains.types():
		name = f"{APP}/{domains.agent_name(dashboard_type)}"
		doc = frappe.db.get_value("Flow Agent", name, ["name", "enabled", "model"], as_dict=True)
		skill = frappe.qb.DocType("Flow Agent Skill")
		skills = (
			frappe.qb.from_(skill).select(skill.skill).where(skill.parent == name).orderby(skill.idx).run(pluck="skill")
		)
		rows.append(
			{
				"dashboard_type": dashboard_type,
				"agent": name,
				"title": AgentRegistry.get_agent(dashboard_type).agent_name,
				"synced": bool(doc),
				"enabled": bool(doc and doc.enabled),
				"model": doc.model if doc else None,
				"skills": [
					{"name": s, "description": frappe.db.get_value("Flow Skill", s, "description")}
					for s in skills
				],
				"guidance": frappe.db.get_value("Dashboard AI Agent Config", dashboard_type, "guidance")
				or "",
			}
		)
	model_t = frappe.qb.DocType("Flow Model")
	return {
		"model": frappe.db.get_value("Flow Agent", ask.AGENT_NAME, "model"),
		"agents": rows,
		"models": (
			frappe.qb.from_(model_t)
			.select(model_t.name, model_t.title, model_t.model_id)
			.where(model_t.enabled == 1)
			.orderby(model_t.title)
			.run(as_dict=True)
		),
	}


@frappe.whitelist(methods=["POST"])
def set_model(model: str) -> int:
	"""Run every Nakhoda agent (Ask, the executive report and the dashboard agents) on `model`."""
	frappe.has_permission(SETTINGS, "write", throw=True)
	if not frappe.db.exists("Flow Model", {"name": model, "enabled": 1}):
		frappe.throw(_("{0} is not an enabled Flow Model.").format(model), frappe.DoesNotExistError)
	agent = frappe.qb.DocType("Flow Agent")
	names = frappe.qb.from_(agent).select(agent.name).where(agent.app == APP).run(pluck="name")
	for name in names:
		doc = frappe.get_doc("Flow Agent", name)
		doc.model = model
		doc.save(ignore_permissions=True)
	return len(names)


@frappe.whitelist(methods=["POST"])
def update_agent(
	dashboard_type: str,
	enabled: int | None = None,
	model: str | None = None,
	guidance: str | None = None,
) -> None:
	"""Switch one dashboard agent on or off, change its model, or replace its guidance."""
	frappe.has_permission(SETTINGS, "write", throw=True)
	doc = _agent_doc(dashboard_type)
	if enabled is not None:
		doc.enabled = frappe.utils.cint(enabled)
	if model:
		if not frappe.db.exists("Flow Model", {"name": model, "enabled": 1}):
			frappe.throw(_("{0} is not an enabled Flow Model.").format(model), frappe.DoesNotExistError)
		doc.model = model
	doc.save(ignore_permissions=True)
	if guidance is not None:
		from nakhoda.nakhoda.doctype.dashboard_ai_agent_config.dashboard_ai_agent_config import (
			DashboardAIAgentConfig,
		)

		config = DashboardAIAgentConfig.get_config(dashboard_type)
		config.guidance = guidance.strip()
		config.save(ignore_permissions=True)
		# the instructions are written from code, so rebuild this one to carry the new guidance
		domains.build(dashboard_type, doc.model).sync()
