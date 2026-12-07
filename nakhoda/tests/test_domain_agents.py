"""The per-dashboard Flow agents (`nakhoda.ai.domains`) and the frontend registry that names them."""

import re
import unittest
from pathlib import Path
from unittest import mock

from nakhoda.ai import domains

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
