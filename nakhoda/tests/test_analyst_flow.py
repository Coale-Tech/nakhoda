"""The Nakhoda Analyst's tools (`nakhoda.ai.analyst`): what the model is handed."""

import unittest
from unittest import mock

import frappe

from nakhoda.ai import analyst

ENGINE = "nakhoda.engine.run.run_pipeline"


class Tools(unittest.TestCase):
	def test_invalid_pipeline_comes_back_as_an_error_the_model_can_repair(self):
		with mock.patch(ENGINE, side_effect=frappe.ValidationError("unknown operation 'sql'")):
			result = analyst.run_pipeline.func([{"type": "sql"}], None, ctx=None)
		self.assertEqual(result, {"error": "unknown operation 'sql'"})

	def test_permission_refusal_is_not_swallowed(self):
		with mock.patch(ENGINE, side_effect=frappe.PermissionError("Needs read access to Salary Slip")):
			with self.assertRaises(frappe.PermissionError):
				analyst.run_pipeline.func([{"type": "source", "table": "tabSalary Slip"}], None, ctx=None)

	def test_model_sees_at_most_model_rows(self):
		rows = [{"n": i} for i in range(analyst.MODEL_ROWS + 25)]
		with mock.patch(ENGINE, return_value={"columns": ["n"], "rows": rows, "row_count": len(rows)}):
			result = analyst.run_pipeline.func([], None, ctx=None)
		self.assertEqual(len(result["rows"]), analyst.MODEL_ROWS)
		self.assertEqual(result["row_count"], analyst.MODEL_ROWS + 25)

	def test_no_verified_match_is_reported_not_run(self):
		with (
			mock.patch("nakhoda.agent.verified.match", return_value=None),
			mock.patch("nakhoda.api.execute_verified") as run,
		):
			self.assertEqual(analyst.find_verified_query.func("anything", ctx=None), {"matched": False})
		run.assert_not_called()


class Declaration(unittest.TestCase):
	def test_no_model_declares_no_agent(self):
		with mock.patch.object(analyst, "default_model", return_value=None):
			self.assertEqual(analyst.agents(), [])

	def test_agent_is_private_and_read_only(self):
		with mock.patch.object(analyst, "default_model", return_value="M"):
			(agent,) = analyst.agents()
		self.assertFalse(agent.public)
		self.assertEqual(
			sorted(t.name for t in agent.tools), ["find_tables", "find_verified_query", "run_pipeline"]
		)
		# a tool that asked for confirmation would be a tool that writes
		self.assertFalse(any(t.requires_confirmation for t in agent.tools))
		self.assertIn("Never invent a table", agent.instructions)
