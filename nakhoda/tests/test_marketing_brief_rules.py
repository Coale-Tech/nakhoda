"""M6 (model and sample size) and M8: the Marketing tab-brief rule table, on fake payloads."""

import unittest

from nakhoda.intelligence.tab_briefs import marketing


def _funnel(leads, reached, quoted, ordered):
	return [{"count": leads}, {"count": reached}, {"count": quoted}, {"count": ordered}]


def _month(month, leads):
	return {"month": month, "leads": leads, "converted": 0}


class TestOverview(unittest.TestCase):
	def test_severity_is_the_worst_alert(self):
		for alerts, expected in (
			([{"severity": "medium"}, {"severity": "critical"}], "critical"),
			([{"severity": "low"}, {"severity": "high"}], "high"),
			([{"severity": "low"}], "low"),
			([], "none"),
			(None, "none"),
		):
			with self.subTest(alerts=alerts):
				out = marketing._overview({"funnel": _funnel(200, 100, 50, 10), "alerts": alerts})
				self.assertEqual(out["severity"], expected)

	def test_no_verdict_without_leads_or_a_complete_funnel(self):
		for funnel in ([], None, _funnel(0, 0, 0, 0), _funnel(10, 5, 2, 1)[:3]):
			with self.subTest(funnel=funnel):
				self.assertIsNone(marketing._overview({"funnel": funnel}))

	def test_headline_names_the_period_when_known_and_never_divides_by_zero(self):
		out = marketing._overview({"funnel": _funnel(200, 100, 50, 10), "period_start": "2026-01-01", "period_end": "2026-03-31"})
		self.assertEqual(
			out["headline"],
			"Of the 200 leads created 2026-01-01..2026-03-31, 25.0% reach a quotation and 5.0% convert to an order.",
		)
		self.assertIn("0.0% convert", marketing._overview({"funnel": _funnel(5, 3, 2, 0)})["headline"])


class TestChannels(unittest.TestCase):
	def _rows(self, **over):
		a = {"source": "Web", "leads": 900, "won_value": 100.0, "quoted_value": 500.0, "value_per_lead": 0.11, "conversion_rate": 2.0}
		b = {"source": "Referral", "leads": 60, "won_value": 6000.0, "quoted_value": 8000.0, "value_per_lead": 100.0, "conversion_rate": 20.0}
		return {"currency": "USD", "kpis": {"new_leads": 960}, "source_performance": [a, b], **over}

	def test_needs_two_channels_and_a_lead_total(self):
		p = self._rows()
		self.assertIsNone(marketing._channels({**p, "source_performance": p["source_performance"][:1]}))
		self.assertIsNone(marketing._channels({**p, "kpis": {"new_leads": 0}}))
		self.assertIsNone(marketing._channels({**p, "kpis": {}}))
		self.assertIsNone(marketing._channels({"source_performance": []}))

	def test_small_channel_that_returns_more_is_named_with_its_share(self):
		out = marketing._channels(self._rows())
		self.assertEqual(out["severity"], "medium")  # 60 of 960 leads is 6.25%, not below 5%
		self.assertIn("Referral wins $100 per lead", out["headline"])
		self.assertIn("yet supplies 6.2% of leads", out["headline"])

	def test_share_boundary(self):
		# Best channel supplies 60 of 1200 leads = 5.0%: not below 5, so medium. 59 of 1200 is below.
		self.assertEqual(marketing._channels(self._rows(kpis={"new_leads": 1200}))["severity"], "medium")
		p = self._rows(kpis={"new_leads": 1200})
		p["source_performance"][1]["leads"] = 59
		self.assertEqual(marketing._channels(p)["severity"], "high")

	def test_channels_under_the_floor_do_not_win_on_one_deal(self):
		p = self._rows()
		p["source_performance"][1]["leads"] = 10  # 10 leads is below MIN_CHANNEL_LEADS
		p["source_performance"].append({"source": "Ads", "leads": 200, "won_value": 400.0, "quoted_value": 900.0, "value_per_lead": 2.0, "conversion_rate": 3.0})
		self.assertIn("Ads wins", marketing._channels(p)["headline"])

	def test_biggest_channel_is_also_the_best_gets_a_low_verdict(self):
		p = self._rows()
		p["source_performance"][0]["value_per_lead"] = 500.0
		out = marketing._channels(p)
		self.assertEqual(out["severity"], "low")
		self.assertTrue(out["headline"].startswith("Web supplies 93.8% of leads"))

	def test_channels_without_won_value_are_listed_and_get_an_action(self):
		p = self._rows()
		p["source_performance"].append({"source": "Fair", "leads": 70, "won_value": 0, "quoted_value": 9000.0, "value_per_lead": 0, "conversion_rate": 0})
		out = marketing._channels(p)
		self.assertEqual(out["details"][-1]["label"], "1 channel with no won value")
		self.assertEqual(out["actions"][-1]["title"], "Follow up quotations from Fair")

	def test_a_zero_lead_channel_is_ignored(self):
		p = self._rows()
		p["source_performance"].append({"source": "Ghost", "leads": 0})
		self.assertNotIn("Ghost", marketing._channels(p)["headline"])


class TestTrend(unittest.TestCase):
	def _p(self, leads, start=""):
		months = [f"2026-{m:02d}" for m in range(1, len(leads) + 1)]
		return {"lead_trend": [_month(m, n) for m, n in zip(months, leads)], "lead_trend_window_start": start, "kpis": {"period_conversion_rate": 8.0}}

	def test_under_four_months_gives_no_verdict(self):
		self.assertIsNone(marketing._trend(self._p([10, 20, 30])))
		self.assertIsNone(marketing._trend({}))

	def test_no_leads_at_all_gives_no_verdict(self):
		self.assertIsNone(marketing._trend(self._p([0, 0, 0, 0, 0])))

	def test_severity_by_drop_from_peak(self):
		for leads, severity in (
			([100, 100, 100, 100], "low"),  # at peak
			([100, 90, 90, 90], "medium"),  # 10% below
			([100, 51, 51, 51], "medium"),  # 49% below
			([100, 50, 50, 50], "high"),  # exactly 50% below
			([100, 10, 10, 10], "high"),
		):
			with self.subTest(leads=leads):
				self.assertEqual(marketing._trend(self._p(leads))["severity"], severity)

	def test_window_start_hides_months_before_the_period(self):
		# The chart series reaches back; the verdict reads only the window.
		p = self._p([500, 100, 100, 100, 100], start="2026-02")
		self.assertEqual(marketing._trend(p)["severity"], "low")

	def test_headline_states_peak_and_average(self):
		out = marketing._trend(self._p([100, 50, 50, 50]))
		self.assertEqual(out["headline"], "Lead intake is 50% below its 2026-01 peak: 50 a month (3-month average) against 100 at peak.")
		self.assertEqual(out["actions"][0]["title"], "Find what changed after 2026-01")

	def test_conversion_detail_is_omitted_when_the_rate_is_unknown(self):
		p = self._p([100, 50, 50, 50])
		p["kpis"] = {}
		labels = [d["label"] for d in marketing._trend(p)["details"]]
		self.assertNotIn("Conversion", labels)


class TestCoverage(unittest.TestCase):
	def _terr(self, name, leads, converted):
		return {"territory": name, "leads": leads, "converted": converted}

	def test_low_converting_territory_above_floor_is_named(self):
		p = {
			"kpis": {"period_conversion_rate": 10.0},
			"territory_performance": [self._terr("North", 200, 4), self._terr("South", 200, 40)],
		}
		out = marketing._coverage(p)
		self.assertEqual(out["severity"], "medium")
		self.assertIn("North hold 200 leads at 2.0% to 2.0% conversion, below the 10.0% average", out["headline"])
		self.assertNotIn("South", out["headline"])

	def test_territory_under_100_leads_is_noise_and_unassigned_is_not_a_territory(self):
		p = {
			"kpis": {"period_conversion_rate": 10.0},
			"territory_performance": [self._terr("Tiny", 99, 0), self._terr("Unassigned", 500, 0)],
		}
		self.assertIsNone(marketing._coverage(p))

	def test_unassigned_leads_get_an_action_next_to_a_real_verdict(self):
		p = {
			"kpis": {"period_conversion_rate": 10.0},
			"territory_performance": [self._terr("North", 200, 4), self._terr("Unassigned", 30, 3)],
		}
		titles = [a["title"] for a in marketing._coverage(p)["actions"]]
		self.assertIn("Set a territory at lead intake", titles)

	def test_owner_needs_50_leads_to_be_called_best(self):
		owner = lambda n, leads, rate: {"owner": n, "leads": leads, "conversion_rate": rate, "converted": 1}
		p = {"kpis": {"period_conversion_rate": 10.0}, "owner_performance": [owner("a@x", 49, 90.0), owner("b@x", 50, 20.0)]}
		self.assertIn("b@x converts at 20.0%, 2.0× the average", marketing._coverage(p)["headline"])

	def test_brief_names_the_owner_by_the_payload_name_not_the_user_id(self):
		o = {"owner": "Asha Rao", "owner_id": "asha@x.com", "leads": 80, "conversion_rate": 20.0, "converted": 16}
		out = marketing._coverage({"kpis": {"period_conversion_rate": 10.0}, "owner_performance": [o]})
		self.assertIn("Asha Rao converts at 20.0%", out["headline"])
		self.assertNotIn("asha@x.com", str(out))
		self.assertTrue(any("Compare how Asha Rao handles leads" == a["title"] for a in out["actions"]))

	def test_owner_without_a_team_rate_gives_no_verdict_not_a_bare_full_stop(self):
		owner = {"owner": "b@x", "leads": 80, "conversion_rate": 20.0}
		for kpis in ({}, {"period_conversion_rate": None}, {"period_conversion_rate": 0}):
			with self.subTest(kpis=kpis):
				self.assertIsNone(marketing._coverage({"kpis": kpis, "owner_performance": [owner]}))

	def test_empty_payload(self):
		self.assertIsNone(marketing._coverage({}))


class TestWinProbability(unittest.TestCase):
	def test_states_model_sample_and_that_accuracy_is_not_measured(self):
		out = marketing.lazy_winprob({"status": "success", "training": {"closed_total": 1200, "won": 300, "lost": 900}})
		self.assertEqual(out["severity"], "low")
		self.assertIn("not a trained model, so no accuracy is measured", out["headline"])
		self.assertIn("1,200 closed leads (300 won, 900 lost)", out["headline"])

	def test_no_closed_leads_or_failed_run_gives_no_brief(self):
		for r in ({"status": "success", "training": {"closed_total": 0}}, {"status": "success"}, {"status": "error", "training": {"closed_total": 5}}, {}):
			with self.subTest(r=r):
				self.assertIsNone(marketing.lazy_winprob(r))


class TestRegistry(unittest.TestCase):
	def test_empty_payload_registers_no_brief(self):
		self.assertEqual(marketing.briefs({}), {})

	def test_every_registered_brief_has_a_severity_and_headline(self):
		p = {
			"funnel": _funnel(200, 100, 50, 10),
			"lead_trend": [_month(f"2026-{m:02d}", n) for m, n in enumerate([100, 50, 50, 50], 1)],
			"kpis": {"new_leads": 100},
		}
		out = marketing.briefs(p)
		self.assertEqual(set(out), {"overview", "trend"})
		for b in out.values():
			self.assertTrue(b["severity"] and b["headline"])


if __name__ == "__main__":
	unittest.main()
