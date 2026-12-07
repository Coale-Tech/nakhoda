"""Ask, on Frappe Flow: Nakhoda's own thin client over Flow's session API.

Flow runs the loop; this module only starts a session for the Analyst and, once the run is
done, turns its transcript into the answer Ask draws (text, table, chart). The chart is why
Ask is not Flow's own panel: Flow renders markdown and a fixed set of tool views, and strips
images and SVG, so a Nakhoda chart cannot appear there.

A verified query answers without a model, a session or the quota, so it still works when AI
is off or the quota is spent.
"""

import json

import frappe
from frappe import _
from frappe.flow.api import api as flow

from nakhoda.agent import charts, quota, verified
from nakhoda.ai.analyst import AGENT
from nakhoda.engine.run import run_pipeline

AGENT_NAME = f"nakhoda/{AGENT}"
# What the table shows. The model is handed fewer (`analyst.MODEL_ROWS`).
RESULT_ROWS = 100
RUN_TOOL = "nakhoda__run_pipeline"


def start(question: str, session: str | None = None) -> dict:
	"""Begin an answer. `{"session", "run"}` to poll with `answer`, a finished answer for a
	verified query, or `{"error"}` when asking cannot start."""
	question = (question or "").strip()
	if not question:
		return {"error": _("Ask a question.")}

	if matched := verified.match(question):
		from nakhoda.api import execute_verified

		ops = frappe.get_cached_value("Nakhoda Verified Query", matched, "operations")
		return {
			"status": "done",
			"verified_query": matched,
			"operations": frappe.parse_json(ops or "[]"),
			**charts.with_chart(execute_verified(matched), ops),
		}

	if not _analyst_ready():
		return {"error": _("AI is not set up. Add a model under Flow settings, then run migrate.")}
	if not quota.available():
		return {"error": _("The AI question limit for this period is used up.")}

	try:
		session = session or flow.create_session(agent=AGENT_NAME, title=question[:140])["name"]
	except frappe.PermissionError:
		return {"error": _("Ask needs the Flow User role. Ask your administrator to add it.")}
	run = flow.run(session, question)["run"]
	quota.consume()
	return {"session": session, "run": run}


def _analyst_ready() -> bool:
	return bool(frappe.db.exists("Flow Agent", {"name": AGENT_NAME, "enabled": 1}))


def answer(session: str, run: str) -> dict:
	"""`{"status": "running"}`, `{"status": "error", "error"}`, or the finished answer.
	Reading is as the asker: Flow refuses a session that is not theirs."""
	row = next((r for r in flow.session(session)["runs"] if r["name"] == run), None)
	if not row:
		frappe.throw(_("That answer does not exist."), frappe.DoesNotExistError)
	if row["status"] == "Running":
		return {"status": "running"}
	if row["status"] != "Completed":
		return {
			"status": "error",
			"error": row["error"] or _("The answer did not finish ({0}).").format(row["status"]),
		}

	entries = flow.entries(session, path="all")["entries"]
	return {
		"status": "done",
		"session": session,
		"run": run,
		**_from_transcript(entries, row["daemon_run_id"]),
	}


def _from_transcript(entries: list[dict], daemon_run_id: str) -> dict:
	"""The last pipeline that ran, re-run for the table and chart, and the closing text."""
	mine, on = [], False
	for entry in entries:
		if entry["type"] == "run_started":
			on = entry.get("run_id") == daemon_run_id
		elif on:
			mine.append(entry)

	calls, ops, text, model = {}, None, "", None
	for entry in mine:
		if entry["type"] == "assistant_message":
			model = entry.get("model") or model
			parts = entry["content"]
			text = "\n\n".join(p["text"] for p in parts if p["type"] == "text") or text
			calls |= {p["id"]: p for p in parts if p["type"] == "tool_call"}
		elif entry["type"] == "tool_result" and entry["name"] == RUN_TOOL and not entry["is_error"]:
			if "error" not in json.loads(entry["content"]):
				ops = calls[entry["tool_call_id"]]["arguments"]["operations"]

	out = {"text": text, "model": model, "operations": ops or []}
	if not ops:
		return out
	# Re-run as the reader, so the table is not capped at what the model saw and a chart has
	# every category it can draw.
	return out | charts.with_chart(run_pipeline(ops, None, RESULT_ROWS), ops)
