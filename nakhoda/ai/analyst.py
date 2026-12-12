"""The Nakhoda Analyst: Ask on Frappe Flow (16.60+).

Flow runs the model loop, the providers, sessions and approvals. What stays Nakhoda's is what
the measured Ask design depends on: retrieval of the relevant tables (`semantic/`), the closed
operation grammar and its validator (`engine/`), the verified-query short-circuit, and the
permission boundary (`insights_bridge`, `NotPermitted`). The tools below only expose those,
as the session user, read-only.
"""

import re

import frappe
from frappe.flow import Agent, ToolContext, tool

from nakhoda.ai import default_model

AGENT = "Nakhoda Analyst"
# Rows handed back to the model; the full result is not needed to write a sentence.
MODEL_ROWS = 50

INSTRUCTIONS = """You answer questions about this company's data for the person you are chatting with.

Work like this:
1. Call find_verified_query with the question. If it matched, answer from its rows and say the figure comes from a verified query.
2. Otherwise call find_tables, then write a pipeline in the operation grammar below and call run_pipeline.
3. If run_pipeline returns an error, read it, fix the pipeline and call again. Give up after three tries and say what failed.
4. Answer in plain sentences with the numbers. State every assumption you made that the question did not settle.

Rules: use only the tables find_tables returned. Never invent a table, field or number. If run_pipeline says a table is not permitted, tell the person they cannot see it; do not try another route to the same data. You cannot change anything.

{grammar}
"""


def _trim(result: dict) -> dict:
	rows = result.get("rows") or []
	out = {k: v for k, v in result.items() if k != "rows"}
	return out | {"rows": rows[:MODEL_ROWS], "rows_shown": min(len(rows), MODEL_ROWS)}


@tool
def find_tables(question: str, *, ctx: ToolContext) -> str:
	"""The tables, fields and relations of this company's data that are relevant to the question.
	Call this before writing a pipeline."""
	from nakhoda.semantic.retrieval import BUDGET, build_index, context

	index = build_index()
	return context(index.select(question, BUDGET), index)


@tool
def find_verified_query(question: str, *, ctx: ToolContext) -> dict:
	"""Run the human-approved query that answers exactly this question, if there is one."""
	from nakhoda.agent import verified
	from nakhoda.api import execute_verified

	matched = verified.match(question)
	if not matched:
		return {"matched": False}
	return {"matched": True, "query": matched} | _trim(execute_verified(matched))


@tool
def run_pipeline(operations: list[dict], data_source: str | None = None, *, ctx: ToolContext) -> dict:
	"""Run a pipeline in the operation grammar, as the person asking. Returns columns, rows and
	the row count, or {"error": ...} when the pipeline is invalid; fix it and call again."""
	from nakhoda.engine.run import run_pipeline as run

	try:
		return _trim(run(operations, data_source or None, MODEL_ROWS))
	except (frappe.ValidationError, ValueError, TypeError) as exc:
		return {"error": str(exc)}


# What each dashboard's page loads, as (module, function); the chat reads the same cached payloads.
SNAPSHOTS = {
	"Sales": [("sales", "sales_intelligence"), ("customer", "customer_intelligence")],
	"Customer": [("customer", "customer_intelligence")],
	"Financial": [("financial", "financial_intelligence")],
	"Tax": [("tax", "tax_intelligence")],
	"Procurement": [("procurement", "procurement_intelligence")],
	"Inventory": [("inventory", "inventory_intelligence")],
	"Risk": [("risk", "risk_intelligence")],
	"HR": [("hr", "get_hr_overview")],
	"Marketing": [("marketing", "get_marketing_overview")],
	"Manufacturing": [("manufacturing", "get_manufacturing_overview")],
	"ESG": [("esg", "get_esg_overview")],
	"Executive": [("executive", "get_executive_summary")],
	"Pricing": [("price", "get_selling_price_intelligence")],
	"ML": [("model_ops", "model_health")],
}


def _call_page(endpoint: str):
	"""Call a dashboard endpoint as the person's page did: with the filter it last asked for, and
	with the request context `cached_run` reads, so a cold cache queues this endpoint (not the
	chat's own callback) and a hot one is the payload on screen."""
	from nakhoda.intelligence.utils import last_params

	params = last_params(endpoint, str(frappe.session.user))
	saved = frappe.local.form_dict
	frappe.local.form_dict = frappe._dict(cmd=endpoint, **params)
	try:
		return frappe.get_attr(endpoint)(**params)
	finally:
		frappe.local.form_dict = saved


SNAPSHOT_CHARS = 7000


def _compact(value, items: int, limit: int, depth: int = 0):
	"""Shrink a payload for the model: short lists, short strings, rounded numbers, no empties."""
	if isinstance(value, dict):
		if depth >= limit and not all(not isinstance(v, (dict, list, tuple)) for v in value.values()):
			return f"<{len(value)} fields>"
		out = {k: _compact(v, items, limit, depth + 1) for k, v in value.items()}
		return {k: v for k, v in out.items() if v not in (None, "", [], {})}
	if isinstance(value, (list, tuple)):
		head = [_compact(v, items, limit, depth + 1) for v in value[:items]]
		return [*head, f"... {len(value) - items} more"] if len(value) > items else head
	if isinstance(value, float):
		return round(value, 2)
	if isinstance(value, str):
		return value[:200]
	return value


SECTION_CHARS = 9000


@tool
def dashboard_snapshot(
	dashboard: str, section: str | None = None, skill: str | None = None, *, ctx: ToolContext
) -> dict:
	"""Read the dashboard's figures with the same filters and permissions as its page.
	For a topic, pass its available skill name (e.g. "nakhoda/financial-receivables"):
	this returns the playbook AND its referenced topic data in one call, no load_skill needed.
	For a narrower followup, pass a dotted section path (list indexes allowed).
	Without a skill or section, returns an overview and the available sections."""
	pages = SNAPSHOTS.get(dashboard)
	if not pages:
		return {"error": f"No snapshot for {dashboard!r}; use find_tables and run_pipeline."}
	instructions = ""
	if skill:
		from frappe.flow.tools.builtins import bind_load_skill

		from nakhoda.ai.domains import SKILLS

		if skill not in {f"nakhoda/{name}" for name in SKILLS.get(dashboard, [])}:
			return {"error": f"Skill {skill!r} is not configured for {dashboard!r}."}
		instructions = bind_load_skill(ctx.agent)(name=skill, ctx=ctx)
	extra = {"skill": {"name": skill, "instructions": instructions}} if skill else {}
	out = {}
	for module, name in pages:
		try:
			payload = _call_page(f"nakhoda.api.intelligence.{module}.{name}")
		except (frappe.PermissionError, frappe.ServiceUnavailableError) as exc:
			out[name] = {"error": str(exc) or "not permitted"}
			continue
		out[name] = payload.get("data", payload) if isinstance(payload, dict) else payload
	if section:
		node = out
		for part in section.split("."):
			if isinstance(node, dict) and part in node:
				node = node[part]
			elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
				node = node[int(part)]
			else:
				keys = list(node)[:60] if isinstance(node, dict) else f"a list of {len(node)}" if isinstance(node, list) else "a value"
				return {"error": f"No section {section!r}; at {part!r} the choices are {keys}."}
		for items, limit in ((30, 6), (15, 5), (8, 4), (4, 3)):
			text = frappe.as_json(_compact(node, items, limit), indent=None)
			if len(text) <= SECTION_CHARS:
				break
		return {"dashboard": dashboard, "section": section, "data": frappe.parse_json(text), **extra}
	if instructions:
		# The shipped playbook names its payload paths; only select keys the real page returned.
		roots = "|".join(re.escape(name) for _, name in pages)
		focused = {}
		for name, key in re.findall(rf"\b({roots})\.([a-z_]\w*)", instructions):
			payload = out[name]
			if isinstance(payload, dict) and key in payload:
				focused.setdefault(name, {})[key] = payload[key]
		if focused:
			out = focused
		for items, limit in ((30, 6), (15, 5), (8, 4), (4, 3)):
			text = frappe.as_json(_compact(out, items, limit), indent=None)
			if len(text) <= SECTION_CHARS:
				break
		return {"dashboard": dashboard, "data": frappe.parse_json(text), **extra}
	for items, limit in ((8, 6), (5, 5), (3, 4), (2, 4), (2, 3), (1, 3)):
		text = frappe.as_json(_compact(out, items, limit), indent=None)
		if len(text) <= SNAPSHOT_CHARS:
			break
	sections = {n: list(p) if isinstance(p, dict) else [] for n, p in out.items()}
	return {"dashboard": dashboard, "data": frappe.parse_json(text), "sections": sections}


def agents() -> list[Agent]:
	model = default_model()
	if not model:
		return []
	from nakhoda.bench.driver import grammar

	return [
		Agent(
			name=AGENT,
			model=model,
			description="Answers questions about the company's data.",
			instructions=INSTRUCTIONS.format(grammar=grammar()),
			tools=[find_verified_query, find_tables, run_pipeline],
			max_iterations=12,
		)
	]
