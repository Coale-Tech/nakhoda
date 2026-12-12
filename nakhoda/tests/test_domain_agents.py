"""The per-dashboard Flow agents (`nakhoda.ai.domains`) and the frontend registry that names them."""

import re
import unittest
from pathlib import Path
from unittest import mock

from nakhoda.ai import analyst, domains

APP = Path(__file__).parents[2]
REGISTRY = APP / "frontend/src/intelligence/helpers/dashboards.ts"


class DomainAgents(unittest.TestCase):
	def agents(self):
		with (
			mock.patch.object(domains, "default_model", return_value="M"),
			mock.patch.object(domains, "guidance", return_value=""),
		):
			return domains.agents()

	def test_no_model_declares_none(self):
		with mock.patch.object(domains, "default_model", return_value=None):
			self.assertEqual(domains.agents(), [])

	def test_every_frontend_chat_type_has_an_agent(self):
		# The sidebar opens `nakhoda/<chatType> Intelligence`; a type the server lacks fails to start.
		declared = {a.name for a in self.agents()}
		types = set(re.findall(r"chatType: '(\w+)'", REGISTRY.read_text())) | {"General"}
		self.assertEqual({f"nakhoda/{domains.agent_name(t)}" for t in types} - declared, set())

	def test_agents_are_read_only_and_carry_no_page_payload(self):
		for agent in self.agents():
			self.assertFalse(any(t.requires_confirmation for t in agent.tools), agent.name)
			self.assertNotIn("Current Dashboard Data", agent.instructions, agent.name)
			self.assertIn("run_pipeline", agent.instructions, agent.name)

	def test_every_skill_is_shipped_and_attached(self):
		shipped = {p.parent.name for p in (APP / "skills").glob("*/SKILL.md")}
		attached = {name for names in domains.SKILLS.values() for name in names}
		self.assertEqual(attached ^ shipped, set())
		for name in shipped:
			head = (APP / "skills" / name / "SKILL.md").read_text().split("---")[1]
			self.assertIn(f"name: {name}\n", head)  # Flow rejects a skill whose name differs from its folder

	def test_agents_carry_their_skills(self):
		by_name = {a.name: a for a in self.agents()}
		self.assertEqual(by_name["nakhoda/Financial Intelligence"].skills, domains.SKILLS["Financial"])
		self.assertEqual(by_name["nakhoda/General Intelligence"].skills, [])

	def test_administrator_guidance_reaches_the_instructions(self):
		with mock.patch.object(domains.frappe, "db", mock.MagicMock(), create=True) as db:
			db.get_value.return_value = "  Quote KES.  "
			text = domains.guidance("Tax")
		self.assertIn("Guidance from your administrator\nQuote KES.", text)


class DashboardSnapshot(unittest.TestCase):
	def test_every_chat_dashboard_has_a_snapshot_and_the_agent_a_tool(self):
		for agent in DomainAgents().agents():
			dashboard = agent.name.removeprefix("nakhoda/").removesuffix(f" {domains.SUFFIX}")
			self.assertIn("dashboard_snapshot", [t.name for t in agent.tools])
			if dashboard != "General":
				self.assertIn(dashboard, analyst.SNAPSHOTS, dashboard)
				self.assertIn(f'dashboard="{dashboard}"', agent.instructions)

	def test_snapshot_endpoints_exist(self):
		import importlib

		for pages in analyst.SNAPSHOTS.values():
			for module, name in pages:
				mod = importlib.import_module(f"nakhoda.api.intelligence.{module}")
				self.assertTrue(callable(getattr(mod, name)), f"{module}.{name}")

	def test_compact_keeps_figures_and_bounds_lists(self):
		rows = [{"name": f"c{i}", "amount": 1.23456} for i in range(50)]
		out = analyst._compact({"total": 5.55555, "empty": [], "rows": rows}, 3, 4)
		self.assertEqual(out["total"], 5.56)
		self.assertNotIn("empty", out)
		self.assertEqual(len(out["rows"]), 4)
		self.assertEqual(out["rows"][-1], "... 47 more")
		self.assertEqual(out["rows"][0], {"name": "c0", "amount": 1.23})

	def test_snapshot_replays_the_filter_the_page_last_used(self):
		# The cache is keyed on the filter; calling with the default read a cold key ("warming")
		# while the page showed figures.
		seen = {}

		def endpoint(date_filter="12m"):
			seen["args"] = (date_filter, dict(analyst.frappe.local.form_dict))
			return {"status": "success", "data": {}}

		demand = {
			"a": {"endpoint": "e.f", "user": "u", "params": {"date_filter": "old"}, "ts": 1},
			"b": {"endpoint": "e.f", "user": "u", "params": {"date_filter": "fy"}, "ts": 2},
			"c": {"endpoint": "e.f", "user": "other", "params": {"date_filter": "3m"}, "ts": 3},
		}
		fr = mock.MagicMock()
		fr.session.user = "u"
		fr.local.form_dict = {}
		fr._dict = dict
		fr.get_attr.return_value = endpoint
		fr.cache.hgetall.return_value = demand
		with mock.patch.object(analyst, "frappe", fr), mock.patch("nakhoda.intelligence.utils.frappe", fr):
			analyst._call_page("e.f")
		self.assertEqual(seen["args"], ("fy", {"cmd": "e.f", "date_filter": "fy"}))
		self.assertEqual(fr.local.form_dict, {})
