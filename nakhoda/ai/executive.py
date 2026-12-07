"""Executive-report schedule on Frappe Flow (16.60+).

Three cron `Trigger`s start the `Executive Reporter` agent, whose only tool generates the report
and mails it. Hooks: `flow_tools` / `flow_agents` / `flow_triggers` in `hooks.py`.

The agent adds no judgement: the report is built by `ExecutiveReports`; the agent only calls the
tool once. A run therefore fails when Flow has no enabled model, and nothing falls back to a
Frappe scheduler job.
"""

import frappe
from frappe import _
from frappe.flow import Agent, ToolContext, Trigger, tool

from nakhoda.ai import default_model

AGENT = "Executive Reporter"
REPORT_TYPES = ("daily", "weekly", "monthly")
# Server time. The fork ran these in Frappe's daily / weekly / monthly buckets, with no fixed hour.
CRON = {"daily": "0 7 * * *", "weekly": "0 7 * * 1", "monthly": "0 7 1 * *"}
# `Administrator` because the report is company-wide and fixed recipients receive it; a
# narrower user would mail a rollup scoped to that user's permissions.
RUN_AS = "Administrator"


def _trigger_title(report_type: str) -> str:
	return f"{report_type.capitalize()} executive report"


@tool(requires_confirmation=True, background=True)
def send_executive_report(report_type: str, *, ctx: ToolContext) -> dict:
	"""Generate the daily, weekly or monthly executive report, store it as an Executive Report,
	and email its PDF to the recipients set in Nakhoda Intelligence Settings. Only those
	recipients are ever mailed; with none set the report is stored and nothing is sent."""
	if report_type not in REPORT_TYPES:
		frappe.throw(_("Unknown report type: {0}").format(report_type))
	frappe.has_permission("Executive Report", "read", throw=True)

	from nakhoda.intelligence.reports.executive_reports import (
		ExecutiveReports,
		executive_report_recipients,
		send_executive_report_email,
	)

	if executive_report_recipients():
		result = send_executive_report_email(report_type=report_type)
		if result.get("error"):
			frappe.throw(result["error"])
		return result
	result = getattr(ExecutiveReports(), f"generate_{report_type}_executive_report")()
	if not result.get("success"):
		frappe.throw(result.get("error") or _("Report generation failed"))
	return {"success": True, "message": "Report stored; no recipients set, nothing sent"}


def agents() -> list[Agent]:
	# No enabled Flow Model yet: declare nothing. Triggers stay declared and start working at the
	# first migrate after a model is added.
	model = default_model()
	if not model:
		return []
	return [
		Agent(
			name=AGENT,
			model=model,
			description="Runs Nakhoda's scheduled executive reports.",
			instructions=(
				"You run scheduled executive reports. The request names a report type: daily, weekly "
				"or monthly. Call send_executive_report once with that type and nothing else. If the "
				"call fails, reply with its error in one line and do not retry."
			),
			tools=[send_executive_report],
			max_iterations=4,
		)
	]


def triggers() -> list[Trigger]:
	return [
		Trigger(
			title=_trigger_title(kind),
			agent=AGENT,
			cron=CRON[kind],
			prompt=f"Send the {kind} executive report.",
			run_as=RUN_AS,
		)
		for kind in REPORT_TYPES
	]


def schedule_status() -> dict:
	"""`{daily_reports: "0 7 * * *", ...}` for each enabled trigger; a missing key is "Not scheduled".

	Read with `db.get_value`, which skips Flow doctype permissions: the cron string is not sensitive,
	and Executive Report readers are not Flow users.
	"""
	status = {}
	for kind in REPORT_TYPES:
		cron = frappe.db.get_value(
			"Flow Trigger", {"title": f"nakhoda/{_trigger_title(kind)}", "enabled": 1}, "cron_expression"
		)
		if cron:
			status[f"{kind}_reports"] = f"{cron} (server time)"
	return status
