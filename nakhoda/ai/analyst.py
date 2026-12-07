"""The Nakhoda Analyst: Ask on Frappe Flow (16.60+).

Flow runs the model loop, the providers, sessions and approvals. What stays Nakhoda's is what
the measured Ask design depends on: retrieval of the relevant tables (`semantic/`), the closed
operation grammar and its validator (`engine/`), the verified-query short-circuit, and the
permission boundary (`insights_bridge`, `NotPermitted`). The tools below only expose those,
as the session user, read-only.
"""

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
