"""Pure helpers behind the executive prior-year/plan figures and the board deck's period line."""

from __future__ import annotations

import unittest
from datetime import date

from nakhoda.intelligence import executive_intelligence as executive
from nakhoda.intelligence.presentation_service import PresentationModeService


class TestExecutivePeriodHelpers(unittest.TestCase):
	def test_months_between_crosses_year_end(self):
		self.assertEqual(executive._months_between(date(2025, 11, 20), date(2026, 2, 3)), ["2025-11", "2025-12", "2026-01", "2026-02"])

	def test_months_between_single_month(self):
		self.assertEqual(executive._months_between(date(2026, 4, 1), date(2026, 4, 30)), ["2026-04"])

	def test_health_target_is_the_green_threshold(self):
		self.assertEqual(executive.HEALTH_SCORE_TARGET, 80)


class TestDeckPeriodText(unittest.TestCase):
	retrieved = "2026-05-09 10:00:00"

	def test_payload_window_wins_over_requested(self):
		data = {"period_start": "2026-01-01", "period_end": "2026-05-09", "requested_period": {"start": "2025-04-01", "end": "2026-03-31"}}
		self.assertEqual(PresentationModeService._period_text(data, self.retrieved, "executive"), "2026-01-01..2026-05-09")

	def test_requested_range_when_payload_has_no_period(self):
		data = {"requested_period": {"start": "2026-04-01", "end": "2026-05-09"}}
		self.assertEqual(PresentationModeService._period_text(data, self.retrieved, "inventory"), "2026-04-01..2026-05-09 (requested)")

	def test_unfiltered_dashboard_says_so(self):
		data = {"requested_period": {"start": "2026-04-01", "end": "2026-05-09"}}
		self.assertIn("not filtered by period", PresentationModeService._period_text(data, self.retrieved, "price"))

	def test_falls_back_to_retrieval_date_without_request(self):
		self.assertEqual(PresentationModeService._period_text({}, self.retrieved, "price"), "as of 2026-05-09")
