"""Dashboard topic reads carry their playbook and figures in one permission-scoped call."""

import json
import unittest
from types import SimpleNamespace
from unittest import mock

from nakhoda.ai import analyst


class TopicSnapshot(unittest.TestCase):
	def snapshot(self, payload, instructions, **kwargs):
		fr = mock.MagicMock()
		fr.as_json.side_effect = lambda value, **kw: json.dumps(value)
		fr.parse_json.side_effect = json.loads
		fr.PermissionError = PermissionError
		fr.ServiceUnavailableError = ConnectionError
		ctx = SimpleNamespace(agent="nakhoda/Financial Intelligence")
		with (
			mock.patch.object(analyst, "frappe", fr),
			mock.patch.object(analyst, "_call_page", return_value=payload) as page,
			mock.patch("frappe.flow.tools.builtins.bind_load_skill") as loader,
		):
			loader.return_value.return_value = instructions
			result = analyst.dashboard_snapshot.func("Financial", ctx=ctx, **kwargs)
		return result, page, loader

	def test_topic_returns_playbook_and_unabridged_rows_without_unrelated_tabs(self):
		rows = [{"customer": f"Customer {i}", "amount": i * 123} for i in range(20)]
		result, page, loader = self.snapshot(
			{"status": "success", "data": {"receivables": {"rows": rows}, "payables": {"secret": 42}}},
			"Use `financial_intelligence.receivables` and quote the actual figures.",
			skill="nakhoda/financial-receivables",
		)
		self.assertEqual(result["data"], {"financial_intelligence": {"receivables": {"rows": rows}}})
		self.assertIn("financial_intelligence.receivables", result["skill"]["instructions"])
		self.assertEqual(page.call_count, 1)
		loader.assert_called_once_with("nakhoda/Financial Intelligence")

	def test_foreign_skill_is_rejected_before_reading_dashboard(self):
		result, page, loader = self.snapshot({}, "", skill="nakhoda/tax-compliance")
		self.assertIn("error", result)
		page.assert_not_called()
		loader.assert_not_called()

	def test_narrow_section_keeps_skill_and_returns_exact_row(self):
		result, _, _ = self.snapshot(
			{"receivables": {"rows": [{"customer": "A", "amount": 75}, {"customer": "B", "amount": 25}]}},
			"Use `financial_intelligence.receivables`.",
			skill="nakhoda/financial-receivables",
			section="financial_intelligence.receivables.rows.1",
		)
		self.assertEqual(result["data"], {"customer": "B", "amount": 25})
		self.assertIn("skill", result)

	def test_warming_status_survives_topic_selection(self):
		result, _, _ = self.snapshot(
			{"status": "warming", "message": "Computing"},
			"Use `financial_intelligence.receivables`.",
			skill="nakhoda/financial-receivables",
		)
		self.assertEqual(result["data"]["financial_intelligence"]["status"], "warming")

	def test_invalid_followup_path_returns_choices_not_other_data(self):
		result, _, _ = self.snapshot({"receivables": {"total": 10}}, "", section="financial_intelligence.missing")
		self.assertIn("error", result)
		self.assertNotIn("data", result)
