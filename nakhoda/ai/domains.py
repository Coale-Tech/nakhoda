"""The per-dashboard chat agents (Finance, Tax, HR, ...) on Frappe Flow (16.60+).

Each Coale intelligence agent keeps its persona (`intelligence/agents/*`); the Flow loop and the
Analyst's read-only tools replace the old context-in-the-prompt chat: `dashboard_snapshot` returns
the page's own cached figures (as the person asking) and the query tools answer anything beyond them.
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
		"financial-fixed-deposits",
		"financial-liquidity",
	],
	"Executive": ["executive-overview", "executive-health-score", "executive-kpis", "executive-actions"],
	"Pricing": ["pricing-overview", "pricing-margins", "pricing-discounts", "pricing-governance"],
	"ML": ["ml-model-health", "ml-data-dependencies"],
	"Inventory": [
		"inventory",
		"inventory-turnover",
		"inventory-abc-xyz",
		"inventory-aging",
		"inventory-warehouses",
		"inventory-procurement",
		"inventory-itemwise-be",
	],
	"Procurement": [
		"procurement",
		"procurement-spend",
		"procurement-suppliers",
		"procurement-orders",
		"procurement-pricing",
		"procurement-risks",
		"procurement-payables",
		"procurement-forecast",
	],
	"Risk": [
		"risk",
		"risk-credit",
		"risk-payables",
		"risk-cashflow",
		"risk-operational",
		"risk-compliance",
		"risk-predictive",
	],
	"HR": ["hr", "hr-headcount", "hr-attrition", "hr-attendance-leave", "hr-payroll", "hr-departments-planning"],
	"Manufacturing": ["manufacturing", "manufacturing-work-orders", "manufacturing-capacity-oee", "manufacturing-forecast-cost"],
	"Marketing": ["marketing", "marketing-leads-funnel", "marketing-campaigns-attribution", "marketing-trend-coverage"],
	"ESG": ["esg", "esg-environmental", "esg-social-governance"],
	"Tax": [
		"tax",
		"tax-gst",
		"tax-itc",
		"tax-einvoice",
		"tax-compliance",
		"tax-tds",
		"tax-planning",
		"tax-legal",
		"tax-customs",
		"tax-actions",
	],
}
# The old prompts end their data block with the page payload, which a Flow chat does not have.
DATA_BLOCK = re.compile(r"\n*## (?:Current Dashboard Data|Available Context Data):.*?(?=\n## |\Z)", re.S)
TOOLS = """

## How to get the data
"This dashboard" is the {dashboard} dashboard the person is looking at. For a dashboard question, choose the matching topic from your available skills and call dashboard_snapshot with dashboard="{dashboard}" and skill set to that skill's full name. This ONE call loads its playbook and the detailed topic figures together. Do not call load_skill separately or fetch an overview before the topic. Follow the returned playbook and quote only returned figures. Use section only when a narrower followup or missing detail requires it. For a general summary with no matching skill, call dashboard_snapshot without skill.
Keep answers under 150 words (a short headline, then 3-4 bullets) unless the person asks for detail. Missing, warming, unavailable or not_implemented data is not zero: state that limitation. Do not repeatedly query an unimplemented dashboard to fill its gaps unless asked for a specific source-record analysis.
For source-record drilldowns not covered by the snapshot, call find_verified_query with the question. If matched, answer from its rows and name the verified query. Otherwise call find_tables, then write a pipeline in the operation grammar below and call run_pipeline. On error, fix and retry at most three times. Use only tables find_tables returned. Never invent tables, fields, numbers or statutory liabilities. State assumptions and evidence gaps. If a table is not permitted, say the person cannot see it and stop that route. You cannot change anything.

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
		+ TOOLS.format(grammar=grammar(), dashboard=dashboard_type)
		+ guidance(dashboard_type),
		tools=[
			analyst.dashboard_snapshot,
			analyst.find_verified_query,
			analyst.find_tables,
			analyst.run_pipeline,
		],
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
