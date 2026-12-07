"""Ask on Flow (`nakhoda.ai.ask`): when a question starts, and what a finished run turns into."""

import json
import unittest
from unittest import mock

from nakhoda.ai import ask

FLOW = "nakhoda.ai.ask.flow"
OPS_1 = [{"type": "source", "table": "tabCustomer"}]
OPS_2 = [{"type": "source", "table": "tabSales Invoice"}]


def _call(call_id, ops):
	return {"type": "tool_call", "id": call_id, "name": ask.RUN_TOOL, "arguments": {"operations": ops}}


def _result(call_id, payload, is_error=False):
	return {
		"type": "tool_result",
		"tool_call_id": call_id,
		"name": ask.RUN_TOOL,
		"content": json.dumps(payload),
		"is_error": is_error,
	}


def _assistant(*parts):
	return {"type": "assistant_message", "model": "m", "content": list(parts)}


def _text(text):
	return {"type": "text", "text": text}


class Starting(unittest.TestCase):
	def test_blank_question_starts_nothing(self):
		with mock.patch(FLOW) as flow:
			self.assertIn("error", ask.start("   "))
		flow.create_session.assert_not_called()

	def test_verified_query_answers_without_flow_or_quota(self):
		with (
			mock.patch("nakhoda.agent.verified.match", return_value="VQ-1"),
			mock.patch("nakhoda.api.execute_verified", return_value={"columns": [], "rows": []}),
			mock.patch("frappe.get_cached_value", return_value="[]"),
			mock.patch("nakhoda.agent.quota.consume") as consume,
			mock.patch(FLOW) as flow,
		):
			out = ask.start("total sales")
		self.assertEqual(out["status"], "done")
		self.assertEqual(out["verified_query"], "VQ-1")
		consume.assert_not_called()
		flow.create_session.assert_not_called()

	def test_spent_quota_refuses_before_a_session_exists(self):
		with (
			mock.patch("nakhoda.agent.verified.match", return_value=None),
			mock.patch("nakhoda.ai.ask._analyst_ready", return_value=True),
			mock.patch("nakhoda.agent.quota.available", return_value=False),
			mock.patch(FLOW) as flow,
		):
			self.assertIn("used up", ask.start("anything")["error"])
		flow.create_session.assert_not_called()

	def test_no_analyst_agent_means_ai_is_not_set_up(self):
		with (
			mock.patch("nakhoda.agent.verified.match", return_value=None),
			mock.patch("nakhoda.ai.ask._analyst_ready", return_value=False),
			mock.patch(FLOW) as flow,
		):
			self.assertIn("not set up", ask.start("anything")["error"])
		flow.create_session.assert_not_called()

	def test_a_started_run_counts_once_and_follow_ups_reuse_the_session(self):
		with (
			mock.patch("nakhoda.agent.verified.match", return_value=None),
			mock.patch("nakhoda.ai.ask._analyst_ready", return_value=True),
			mock.patch("nakhoda.agent.quota.available", return_value=True),
			mock.patch("nakhoda.agent.quota.consume") as consume,
			mock.patch(FLOW) as flow,
		):
			flow.create_session.return_value = {"name": "S1"}
			flow.run.return_value = {"run": "R1"}
			first = ask.start("how many customers")
			follow = ask.start("and by territory", "S1")
		self.assertEqual(first, {"session": "S1", "run": "R1"})
		self.assertEqual(follow["session"], "S1")
		flow.create_session.assert_called_once()
		self.assertEqual(consume.call_count, 2)


class Answering(unittest.TestCase):
	def _answer(self, entries, status="Completed", error=None):
		row = {"name": "R", "daemon_run_id": "d2", "status": status, "error": error}
		with (
			mock.patch(FLOW) as flow,
			mock.patch("nakhoda.ai.ask.run_pipeline", return_value={"columns": ["a"], "rows": []}) as rerun,
			mock.patch("nakhoda.agent.charts.with_chart", side_effect=lambda r, ops: r),
		):
			flow.session.return_value = {"runs": [row]}
			flow.entries.return_value = {"entries": entries}
			return ask.answer("S", "R"), rerun

	def test_a_running_run_is_reported_as_running(self):
		out, _ = self._answer([], status="Running")
		self.assertEqual(out, {"status": "running"})

	def test_a_failed_run_carries_its_error(self):
		out, _ = self._answer([], status="Failed", error="model offline")
		self.assertEqual(out, {"status": "error", "error": "model offline"})

	def test_the_last_good_pipeline_of_this_run_is_the_answer(self):
		entries = [
			{"type": "run_started", "run_id": "d1"},
			_assistant(_call("c0", OPS_1)),
			_result("c0", {"columns": ["a"]}),
			{"type": "run_started", "run_id": "d2"},
			_assistant(_call("c1", OPS_2)),
			_result("c1", {"columns": ["a"]}),
			_assistant(_call("c2", [{"type": "bad"}])),
			_result("c2", {"error": "unknown operation"}),
			_assistant(_text("Here is the answer.")),
		]
		out, rerun = self._answer(entries)
		rerun.assert_called_once_with(OPS_2, None, ask.RESULT_ROWS)
		self.assertEqual(out["operations"], OPS_2)
		self.assertEqual(out["text"], "Here is the answer.")
		self.assertEqual(out["status"], "done")

	def test_a_text_only_run_has_no_table_and_nothing_is_rerun(self):
		entries = [{"type": "run_started", "run_id": "d2"}, _assistant(_text("I cannot answer that."))]
		out, rerun = self._answer(entries)
		rerun.assert_not_called()
		self.assertEqual(out["operations"], [])
		self.assertEqual(out["text"], "I cannot answer that.")
