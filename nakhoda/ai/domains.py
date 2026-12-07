"""The per-dashboard chat agents (Finance, Tax, HR, ...) on Frappe Flow (16.60+).

Each Coale intelligence agent keeps its persona (`intelligence/agents/*`); the Flow loop and the
Analyst's read-only tools replace the old context-in-the-prompt chat, so an answer is computed
from the company's data as the person asking, not read off the figures on screen.
"""

import pkgutil
import re

import frappe
from frappe.flow import Agent

from nakhoda.ai import analyst, default_model

SUFFIX = "Intelligence"
# The playbooks each agent can load, shipped as `skills/<name>/SKILL.md` and kept in Flow as
# `nakhoda/<name>`; an agent sees their descriptions and loads one when the question fits.
SKILLS = {
	"Sales": [
		"revenue-overview",
		"revenue-payment-mix",
		"revenue-reps",
		"revenue-margins",
		"revenue-forecasts",
		"revenue-attribution",
		"customer-patterns",
		"customer-overview",
		"customer-cohorts",
		"customer-geography",
		"customer-actions",
		"customer-rankings",
		"sales",
	],
	"Customer": [
		"customer-patterns",
		"customer-overview",
		"customer-cohorts",
		"customer-geography",
		"customer-actions",
		"customer-rankings",
		"customer",
	],
	"Financial": [
		"financial-overview",
		"financial-cashflow",
		"financial-receivables",
		"financial-payables",
		"financial-forex",
	],
	"Inventory": ["inventory"],
	"Procurement": ["procurement"],
	"Risk": ["risk"],
	"HR": ["hr"],
	"Manufacturing": ["manufacturing"],
	"Marketing": ["marketing"],
	"ESG": ["esg"],
	"Tax": ["tax"],
}
# The old prompts end their data block with the page payload, which a Flow chat does not have.
DATA_BLOCK = re.compile(r"\n*## (?:Current Dashboard Data|Available Context Data):.*?(?=\n## |\Z)", re.S)
TOOLS = """

## How to get the data
You have no dashboard payload. Call find_verified_query with the question first; if it matched, answer from its rows and say the figure comes from a verified query. Otherwise call find_tables, then write a pipeline in the operation grammar below and call run_pipeline; if it returns an error, fix the pipeline and call again, up to three tries. Use only tables find_tables returned, never invent a table, field or number, and state every assumption. If a table is not permitted, say the person cannot see it. You cannot change anything.

{grammar}
"""


def agent_name(dashboard_type: str) -> str:
	"""The Flow Agent name (without its `nakhoda/` prefix) for a dashboard type."""
	return f"{dashboard_type} {SUFFIX}"


def guidance(dashboard_type: str) -> str:
	"""What the administrator added for this dashboard's agent (Agents tab in Settings)."""
	text = (frappe.db.get_value("Dashboard AI Agent Config", dashboard_type, "guidance") or "").strip()
	return f"\n\n## Guidance from your administrator\n{text}" if text else ""


def build(dashboard_type: str, model: str) -> Agent:
	from nakhoda.bench.driver import grammar
	from nakhoda.intelligence.agents.registry import AgentRegistry

	persona = AgentRegistry.get_agent(dashboard_type)
	return Agent(
		name=agent_name(dashboard_type),
		model=model,
		description=persona.description,
		instructions=DATA_BLOCK.sub("", persona._get_default_system_prompt())
		+ TOOLS.format(grammar=grammar())
		+ guidance(dashboard_type),
		tools=[analyst.find_verified_query, analyst.find_tables, analyst.run_pipeline],
		skills=SKILLS.get(dashboard_type, []),
		max_iterations=12,
	)


def types() -> list[str]:
	"""The dashboard types that have a persona, in name order."""
	import nakhoda.intelligence.agents as package
	from nakhoda.intelligence.agents.registry import AgentRegistry

	for module in pkgutil.iter_modules(package.__path__):
		__import__(f"{package.__name__}.{module.name}")
	return sorted(AgentRegistry.get_all_dashboard_types())


def agents() -> list[Agent]:
	model = default_model()
	return [build(t, model) for t in types()] if model else []
