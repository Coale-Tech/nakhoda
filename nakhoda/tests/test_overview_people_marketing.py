"""People headcount trend and the verdict sentences behind the People and Marketing overviews."""

from datetime import date
import unittest
from unittest.mock import patch

import ibis
import pandas as pd

from nakhoda.intelligence import hr_intelligence
from nakhoda.intelligence.tab_briefs import hr as hr_briefs
from nakhoda.intelligence.tab_briefs import marketing as marketing_briefs


class TestOverviewPeopleMarketing(unittest.TestCase):
	def test_headcount_trend_counts_each_month_end_and_the_period_end(self):
		employees = pd.DataFrame({
			"status": ["Active", "Active", "Inactive", "Active"],
			"date_of_joining": pd.to_datetime(["2025-01-01", "2025-02-10", "2025-04-15", "2025-03-05"]),
			"relieving_date": pd.to_datetime(["NaT", "2025-03-20", "NaT", "NaT"]),
		})
		table = ibis.duckdb.connect().create_table("Employee", employees)
		model = object.__new__(hr_intelligence.HRIntelligence)
		model.from_date, model.to_date = date(2025, 2, 1), date(2025, 4, 10)
		with patch.object(hr_intelligence, "t", return_value=table):
			trend = model._headcount_trend()
		self.assertEqual(
			[(p["label"], p["headcount"]) for p in trend],
			[("Jan 25", 1), ("Feb 25", 2), ("Mar 25", 2), ("10 Apr 25", 2)],
		)

	def test_people_overview_states_direction_and_the_small_sample_caveat(self):
		hc = {"opening_headcount": 12, "closing_headcount": 10, "total_employees": 10, "small_sample": True}
		out = hr_briefs._overview({"period": "TTM", "headcount_metrics": hc})
		self.assertEqual(out["headline"], "Headcount fell over the last 12 months.")
		self.assertEqual(out["severity"], "medium")
		self.assertIn("one person moves attrition by 9.1 points", out["details"][0]["text"])
		self.assertIsNone(hr_briefs._overview({"headcount_metrics": {"opening_headcount": 0, "closing_headcount": 0}}))

	def test_marketing_overview_uses_funnel_and_worst_alert(self):
		funnel = [{"count": 200}, {"count": 100}, {"count": 50}, {"count": 10}]
		out = marketing_briefs._overview({"funnel": funnel, "alerts": [{"severity": "medium"}, {"severity": "critical"}]})
		self.assertEqual(out["severity"], "critical")
		self.assertEqual(out["headline"], "Across all 200 leads, 25.0% reach a quotation and 5.0% convert to an order.")
		self.assertIsNone(marketing_briefs._overview({"funnel": []}))
