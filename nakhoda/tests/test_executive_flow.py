"""The executive-report schedule on Frappe Flow (`nakhoda.ai.executive`)."""

import unittest
from unittest import mock

from croniter import croniter

from nakhoda.ai import executive

REPORTS = "nakhoda.intelligence.reports.executive_reports"


class Declarations(unittest.TestCase):
	def test_one_valid_cron_trigger_per_report_type(self):
		triggers = executive.triggers()
		self.assertEqual(len(triggers), 3)
		self.assertEqual(len({t.name for t in triggers}), 3)
		for kind, trigger in zip(executive.REPORT_TYPES, triggers):
			self.assertTrue(croniter.is_valid(trigger.cron), trigger.cron)
			self.assertEqual(trigger.agent, f"nakhoda/{executive.AGENT}")
			self.assertIn(kind, trigger.prompt)
			self.assertEqual(trigger.run_as, "Administrator")

	def test_no_model_declares_no_agent(self):
		with mock.patch.object(executive, "default_model", return_value=None):
			self.assertEqual(executive.agents(), [])

	def test_agent_holds_only_the_report_tool(self):
		with mock.patch.object(executive, "default_model", return_value="Some Model"):
			(agent,) = executive.agents()
		self.assertEqual(agent.tools, [executive.send_executive_report])
		self.assertEqual(agent.model, "Some Model")


class Tool(unittest.TestCase):
	def _run(self, kind, recipients):
		patches = [
			mock.patch.object(executive.frappe, "has_permission", return_value=True),
			mock.patch(f"{REPORTS}.executive_report_recipients", return_value=recipients),
			mock.patch(f"{REPORTS}.send_executive_report_email", return_value={"success": True}),
			mock.patch(f"{REPORTS}.ExecutiveReports"),
		]
		with patches[0], patches[1], patches[2] as send, patches[3] as reports:
			reports.return_value.generate_weekly_executive_report.return_value = {"success": True}
			result = executive.send_executive_report.func(kind, ctx=None)
		return result, send, reports

	def test_recipients_set_mails_the_report(self):
		_result, send, reports = self._run("daily", ["a@example.com"])
		send.assert_called_once_with(report_type="daily")
		reports.assert_not_called()

	def test_no_recipients_stores_the_report_and_mails_nobody(self):
		result, send, reports = self._run("weekly", [])
		send.assert_not_called()
		reports.return_value.generate_weekly_executive_report.assert_called_once()
		self.assertTrue(result["success"])

	def test_failed_mail_raises_so_the_run_shows_it(self):
		class Boom(Exception):
			pass

		with (
			mock.patch.object(executive.frappe, "has_permission", return_value=True),
			mock.patch.object(executive.frappe, "throw", side_effect=Boom),
			mock.patch(f"{REPORTS}.executive_report_recipients", return_value=["a@example.com"]),
			mock.patch(f"{REPORTS}.send_executive_report_email", return_value={"error": "smtp down"}),
		):
			with self.assertRaises(Boom):
				executive.send_executive_report.func("daily", ctx=None)

	def test_unknown_type_is_refused(self):
		class Boom(Exception):
			pass

		with mock.patch.object(executive.frappe, "throw", side_effect=Boom):
			with self.assertRaises(Boom):
				executive.send_executive_report.func("hourly", ctx=None)
