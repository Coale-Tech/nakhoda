"""R10: Revenue tab brief rules. Severity and wording for normal, empty, unknown and boundary inputs."""

import unittest

from nakhoda.intelligence.tab_briefs import revenue


def _pay(dso, ar=1000, daily=10, credit=40, cash=60, daily_mix=True):
	return {
		"payment_mix": {
			"credit_ratio": credit, "cash_ratio": cash, "cash_total": 600, "credit_total": 400,
			"daily_mix": [1] if daily_mix else [],
		},
		"fulfillment": {"dso": dso, "total_receivables": ar, "avg_daily_sales": daily},
	}


def _margins(overall, trend=None, groups=None, total=1000):
	return {"margins": {"overall_margin": overall, "margin_trend": trend or [], "by_product_group": groups or [], "total_revenue": total}}


def _fc(smape=None, total=1000, stale=0):
	return {"forecasts": {"sales_forecast": {
		"forecast_summary": {"total_forecast": total, "days": 30, "stale_days": stale},
		"metrics": {"smape": smape},
	}}}


class TestRevenuePaymentBrief(unittest.TestCase):
	# boundaries of the DSO cut-points: 30 is low, 60 is medium, above 60 is high
	def test_dso_cut_points(self):
		for dso, sev in [(0, "low"), (30, "low"), (30.1, "medium"), (60, "medium"), (60.1, "high")]:
			self.assertEqual(revenue._rev_payment(_pay(dso), "KES")["severity"], sev, dso)

	def test_over_target_names_the_locked_receivables(self):
		b = revenue._rev_payment(_pay(45), "KES")
		self.assertIn("locking", b["headline"])
		self.assertTrue(b["actions"])

	def test_within_target_is_not_described_as_locking(self):
		b = revenue._rev_payment(_pay(20), "KES")
		self.assertNotIn("locking", b["headline"])
		self.assertIn("within", b["headline"])
		self.assertFalse(b.get("actions"))

	def test_unknown_dso_or_receivables_gives_no_brief(self):
		self.assertIsNone(revenue._rev_payment(_pay(None), "KES"))
		self.assertIsNone(revenue._rev_payment({"payment_mix": {}, "fulfillment": {"dso": 10}}, "KES"))
		self.assertIsNone(revenue._rev_payment({}, "KES"))

	def test_missing_cash_ratio_is_not_shown_as_zero(self):
		p = _pay(10)
		p["payment_mix"]["cash_ratio"] = None
		text = " ".join(d["text"] for d in revenue._rev_payment(p, "KES")["details"])
		self.assertIn("not measured", text)
		self.assertNotIn("(0.0%)", text)

	def test_empty_daily_mix_is_flagged_as_data_gap(self):
		b = revenue._rev_payment(_pay(10, daily_mix=False), "KES")
		self.assertIn("Data gap", [d["label"] for d in b["details"]])


class TestRevenueRepsBrief(unittest.TestCase):
	def _reps(self, revs):
		reps = [{"sales_person": f"R{i}", "total_revenue": r, "margin_pct": 20, "unique_customers": 5, "total_incentives": 1} for i, r in enumerate(revs)]
		return {"sales_reps": {"reps": reps, "total_team_revenue": sum(revs), "top_performer": reps[0]}}

	def test_top_rep_at_50_percent_is_medium(self):
		self.assertEqual(revenue._rev_reps(self._reps([50, 50]), "KES")["severity"], "medium")

	def test_top_rep_below_50_percent_is_neutral(self):
		self.assertEqual(revenue._rev_reps(self._reps([49, 26, 25]), "KES")["severity"], "none")

	def test_single_rep_is_medium(self):
		b = revenue._rev_reps(self._reps([100]), "KES")
		self.assertEqual(b["severity"], "medium")
		self.assertIn("one rep", b["headline"])

	def test_empty_or_zero_team_gives_no_brief(self):
		self.assertIsNone(revenue._rev_reps({}, "KES"))
		self.assertIsNone(revenue._rev_reps({"sales_reps": {"reps": [], "total_team_revenue": 0}}, "KES"))


class TestRevenueMarginsBrief(unittest.TestCase):
	def test_unknown_margin_gives_no_brief(self):
		self.assertIsNone(revenue._rev_margins({}, "KES"))
		self.assertIsNone(revenue._rev_margins(_margins(None), "KES"))

	def test_positive_margin_no_losers_is_neutral(self):
		self.assertEqual(revenue._rev_margins(_margins(25), "KES")["severity"], "none")

	def test_negative_blended_margin_is_high(self):
		self.assertEqual(revenue._rev_margins(_margins(-3), "KES")["severity"], "high")

	def test_zero_blended_margin_is_not_high(self):
		self.assertEqual(revenue._rev_margins(_margins(0), "KES")["severity"], "none")

	def test_loss_making_group_is_flagged_medium(self):
		groups = [
			{"item_group": "A", "margin_pct": 30, "revenue": 600},
			{"item_group": "B", "margin_pct": -5, "revenue": 400},
		]
		b = revenue._rev_margins(_margins(15, groups=groups), "KES")
		self.assertEqual(b["severity"], "medium")
		self.assertIn("Loss-making groups", [d["label"] for d in b["details"]])

	def test_group_without_margin_is_ignored_not_zero(self):
		groups = [
			{"item_group": "A", "margin_pct": 30, "revenue": 600},
			{"item_group": "B", "margin_pct": None, "revenue": 400},
		]
		b = revenue._rev_margins(_margins(15, groups=groups), "KES")
		self.assertEqual(b["severity"], "none")
		self.assertNotIn("outlier", b["headline"])

	def test_month_without_margin_does_not_break_the_trend(self):
		trend = [
			{"period": "2026-01", "margin_pct": 30, "gross_profit": 3, "revenue": 10},
			{"period": "2026-02", "margin_pct": None, "gross_profit": None, "revenue": 0},
			{"period": "2026-03", "margin_pct": 20, "gross_profit": 2, "revenue": 10},
			{"period": "2026-04", "margin_pct": 10, "gross_profit": 1, "revenue": 10},
		]
		b = revenue._rev_margins(_margins(20, trend=trend), "KES")
		self.assertIn("fell from 30.0%", b["headline"])

	def test_partial_month_is_not_part_of_the_trend(self):
		trend = [
			{"period": "2026-01", "margin_pct": 30, "gross_profit": 3, "revenue": 10},
			{"period": "2026-02", "margin_pct": 25, "gross_profit": 2, "revenue": 10},
			{"period": "2026-03", "margin_pct": 20, "gross_profit": 2, "revenue": 10},
			{"period": "2026-04", "margin_pct": -50, "gross_profit": -5, "revenue": 10, "is_partial": True},
		]
		b = revenue._rev_margins(_margins(20, trend=trend), "KES")
		self.assertNotIn("-50", b["headline"])


class TestRevenueForecastBrief(unittest.TestCase):
	def test_no_forecast_gives_no_brief(self):
		self.assertIsNone(revenue._rev_forecasts({}, "KES"))

	def test_smape_boundary_40_is_neutral_above_is_medium(self):
		self.assertEqual(revenue._rev_forecasts(_fc(smape=40), "KES")["severity"], "none")
		self.assertEqual(revenue._rev_forecasts(_fc(smape=40.1), "KES")["severity"], "medium")

	def test_unknown_error_is_not_read_as_reliable(self):
		b = revenue._rev_forecasts(_fc(smape=None), "KES")
		self.assertNotIn("Forecast error", b["headline"])
		self.assertNotEqual(b["severity"], "low")

	def test_zero_forecast_is_still_a_brief(self):
		self.assertIsNotNone(revenue._rev_forecasts(_fc(total=0), "KES"))


class TestRevenueSourcesBrief(unittest.TestCase):
	def test_no_quotations_asks_for_lead_source(self):
		self.assertIn("Lead Source", revenue.lazy_rev_sources({"total": 0})["headline"])

	def test_conversion_is_stated(self):
		b = revenue.lazy_rev_sources({"total": 10, "won": 4, "lost": 3, "pending": 3, "conversion_rate": 40})
		self.assertIn("conversion 40.0%", b["headline"])

	def test_missing_conversion_is_not_shown_as_zero(self):
		b = revenue.lazy_rev_sources({"total": 10, "won": 4, "lost": 3, "pending": 3, "conversion_rate": None})
		self.assertNotIn("conversion", b["headline"])

	def test_most_common_loss_reason_named(self):
		b = revenue.lazy_rev_sources({
			"total": 5, "won": 1, "lost": 4, "pending": 0, "conversion_rate": 20,
			"lost_reasons": [{"order_lost_reason": "Price", "count": 3}, {"order_lost_reason": "Late", "count": 1}],
		})
		self.assertIn("Price (3)", b["headline"])


class TestRevenueBriefsEnvelope(unittest.TestCase):
	def test_empty_payload_returns_empty_dict(self):
		self.assertEqual(revenue.briefs({}), {})

	def test_only_tabs_with_data_are_returned(self):
		out = revenue.briefs({**_pay(10), "base_currency": "KES"})
		self.assertEqual(list(out), ["rev-payment"])


if __name__ == "__main__":
	unittest.main()


class TestEmptySiteIsNotAnAllClear(unittest.TestCase):
	def test_no_receivables_and_no_sales_gives_no_dso_finding(self):
		from nakhoda.intelligence.tab_briefs.revenue import _rev_payment

		p = {"fulfillment": {"dso": 0.0, "total_receivables": 0, "avg_daily_sales": 0}, "payment_mix": {}}
		self.assertIsNone(_rev_payment(p, "USD"))
