"""Finance actuals tab briefs (F1, F10): severity and wording rules for normal, empty, unknown and boundary payloads."""

import unittest

from nakhoda.intelligence.tab_briefs import finance_actuals as fa


def _sev(brief):
	return brief["severity"] if brief else None


class TestOverview(unittest.TestCase):
	def _p(self, profit, liquid, runway, severity=None):
		return {
			"base_currency": "KES",
			"overview": {"period": {"start": "2026-04-01", "end": "2026-12-09", "profit": profit}},
			"cash_flow": {"liquid_cash": liquid, "runway_months": runway, "runway_severity": severity},
		}

	def test_table(self):
		# (profit, liquid, runway, supplied runway_severity, expected severity)
		for profit, liquid, runway, given, expected in (
			(500, 1000, None, None, "low"),
			(0, 1000, None, None, "low"),  # break-even is not a loss
			(-1, 1000, None, None, "medium"),
			(500, 0, None, None, "critical"),  # exactly zero cash counts as overdrawn
			(500, -1, 0, None, "critical"),
			(500, 100, 2.99, None, "critical"),  # runway under 3 months
			(500, 100, 3, None, "high"),  # 3 months: no longer "short" in the headline, but the 3 to 6 month cut is high
			(500, 100, 5, None, "high"),
			(500, 100, 9, None, "medium"),
			(500, None, None, None, "low"),  # unknown cash is not read as overdrawn
			(-5, None, None, None, "medium"),
			(500, 100, 20, "high", "high"),  # a supplied severity wins over recomputing
		):
			with self.subTest(profit=profit, liquid=liquid, runway=runway, given=given):
				self.assertEqual(_sev(fa._overview(self._p(profit, liquid, runway, given))), expected)

	def test_unknown_profit_or_window_gives_no_brief(self):
		self.assertIsNone(fa._overview(self._p(None, 100, None)))
		p = self._p(10, 100, None)
		p["overview"]["period"]["end"] = None
		self.assertIsNone(fa._overview(p))
		self.assertIsNone(fa._overview({}))

	def test_unknown_cash_is_not_called_overdrawn(self):
		self.assertNotIn("overdrawn", fa._overview(self._p(10, None, None))["headline"])


class TestCashflow(unittest.TestCase):
	def _p(self, **cash):
		base = {"liquid_cash": 1000.0, "runway_severity": "none", "as_of": "2026-12-12", "monthly_cash_movement": []}
		return {"base_currency": "KES", "cash_flow": {**base, **cash}}

	def test_unknown_liquid_cash_gives_no_brief(self):
		self.assertIsNone(fa._cashflow({}))
		self.assertIsNone(fa._cashflow(self._p(liquid_cash=None)))

	def test_overdrawn_has_gap_action_and_is_never_lower_than_given_severity(self):
		b = fa._cashflow(self._p(liquid_cash=-50.0, runway_severity="critical"))
		self.assertEqual(b["severity"], "critical")
		self.assertEqual(b["actions"][0]["title"], "Close the liquid cash gap")

	def test_zero_cash_has_no_gap_action(self):
		self.assertNotIn("actions", fa._cashflow(self._p(liquid_cash=0.0, runway_severity="critical")))

	def test_severity_falls_back_to_runway_cuts(self):
		for runway, expected in ((2.9, "critical"), (3, "high"), (5.9, "high"), (6, "medium"), (11.9, "medium"), (12, "none"), (None, "none")):
			with self.subTest(runway=runway):
				p = self._p(runway_months=runway)
				p["cash_flow"].pop("runway_severity")
				self.assertEqual(fa._cashflow(p)["severity"], expected)

	def test_only_complete_months_are_counted_and_capped_at_six(self):
		months = [{"period": f"2026-{m:02d}", "net": -10.0 if m % 2 else 5.0} for m in range(1, 13)]
		b = fa._cashflow(self._p(monthly_cash_movement=months))
		# as_of is December: January..November are complete (11), the last 6 are Jun..Nov
		self.assertIn("last 6 complete months", b["headline"])
		self.assertIn("fell in 3 of", b["headline"])  # Jun..Nov odd months Jul, Sep, Nov

	def test_current_month_is_excluded(self):
		b = fa._cashflow(self._p(monthly_cash_movement=[{"period": "2026-12", "net": -999.0}]))
		self.assertNotIn("Net cash fell", b["headline"])

	def test_fixed_deposits_named_only_when_held(self):
		self.assertIn("fixed deposits", fa._cashflow(self._p(fd_balance=500.0))["headline"])
		self.assertNotIn("fixed deposits", fa._cashflow(self._p(fd_balance=0))["headline"])

	def test_average_month_detail_needs_all_three_figures(self):
		full = fa._cashflow(self._p(avg_monthly_inflow=1.0, avg_monthly_outflow=2.0, net_burn_rate=1.0))
		self.assertEqual(full["details"][0]["label"], "Average month")
		partial = fa._cashflow(self._p(avg_monthly_inflow=1.0, avg_monthly_outflow=2.0, net_burn_rate=None))
		self.assertNotIn("details", partial)


class TestReceivables(unittest.TestCase):
	def _p(self, dso=40, total=1000.0, buckets=None, **extra):
		buckets = [{"bucket": "1-30 Days", "amount": 400.0}, {"bucket": "90+ Days", "amount": 600.0}] if buckets is None else buckets
		return {"base_currency": "KES", "receivables": {"total_outstanding": total, "aging_buckets": buckets, "invoice_count": 5, "current_dso": dso, **extra}}

	def test_dso_boundaries(self):
		for dso, expected in ((0, "low"), (30, "low"), (30.1, "medium"), (60, "medium"), (60.1, "high"), (None, "none")):
			with self.subTest(dso=dso):
				self.assertEqual(_sev(fa._receivables(self._p(dso=dso))), expected)

	def test_no_total_or_no_buckets_gives_no_brief(self):
		self.assertIsNone(fa._receivables({}))
		self.assertIsNone(fa._receivables(self._p(total=0)))
		self.assertIsNone(fa._receivables(self._p(total=None)))
		self.assertIsNone(fa._receivables(self._p(buckets=[])))
		self.assertIsNone(fa._receivables(self._p(buckets=[{"bucket": "x", "amount": 0}])))

	def test_largest_bucket_share_comes_from_the_payload(self):
		self.assertIn("90+ Days", fa._receivables(self._p())["headline"])
		self.assertIn("(60.0% of receivables)", fa._receivables(self._p())["headline"])

	def test_unknown_age_is_not_printed_as_zero(self):
		self.assertNotIn("open for", fa._receivables(self._p())["headline"])
		self.assertIn("open for 12.5 days", fa._receivables(self._p(avg_open_receivable_age_days=12.5))["headline"])

	def test_collection_action_ranks_three_largest_overdue_customers(self):
		late = [
			{"customer_name": n, "total_outstanding": t, "max_overdue_days": d}
			for n, t, d in (("A", 10, 5), ("B", 50, 9), ("C", 30, 1), ("D", 20, 40))
		]
		b = fa._receivables(self._p(overdue_customers=late))
		self.assertIn("B, C, D", b["actions"][0]["text"])
		self.assertIn("40 days", b["actions"][0]["text"])

	def test_dso_detail_omits_overdue_days_when_unknown(self):
		self.assertTrue(fa._receivables(self._p())["details"][0]["text"].endswith("sales."))
		self.assertIn("average 7 days late", fa._receivables(self._p(avg_overdue_days=7.0))["details"][0]["text"])


class TestPayables(unittest.TestCase):
	def _p(self, upcoming=None, schedule=None, liquid=1000.0, total=500.0):
		p = {"base_currency": "KES", "payables": {"total_outstanding": total, "invoice_count": 3, "upcoming_payments": upcoming or [], "payment_schedule": schedule or []}}
		if liquid is not None:
			p["cash_flow"] = {"liquid_cash": liquid}
		return p

	@staticmethod
	def _bill(days, amount, name="PINV-1"):
		return {"name": name, "days_until_due": days, "outstanding_amount": amount, "due_date": "2026-12-20"}

	def test_unknown_total_gives_no_brief(self):
		self.assertIsNone(fa._payables({}))
		self.assertIsNone(fa._payables(self._p(total=None)))

	def test_nothing_due_and_nothing_overdue_is_none(self):
		self.assertEqual(_sev(fa._payables(self._p())), "none")

	def test_overdue_without_due_soon_is_not_a_clean_book(self):
		b = fa._payables(self._p(schedule=[{"period": "Overdue", "count": 4, "amount": 300.0}]))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("already overdue", b["headline"])
		self.assertEqual(b["actions"][0]["title"], "Agree a plan for overdue payables")

	def test_due_soon_window_boundaries(self):
		self.assertEqual(_sev(fa._payables(self._p(upcoming=[self._bill(7, 10.0)]))), "medium")
		self.assertEqual(_sev(fa._payables(self._p(upcoming=[self._bill(0, 10.0)]))), "medium")
		self.assertEqual(_sev(fa._payables(self._p(upcoming=[self._bill(8, 10.0)]))), "none")
		self.assertEqual(_sev(fa._payables(self._p(upcoming=[self._bill(-1, 10.0)]))), "none")

	def test_due_against_liquid_cash(self):
		up = [self._bill(2, 600.0), self._bill(5, 400.0, "PINV-2")]
		self.assertEqual(_sev(fa._payables(self._p(upcoming=up, liquid=1000.0))), "medium")  # equal is not a shortfall
		self.assertEqual(_sev(fa._payables(self._p(upcoming=up, liquid=999.0))), "high")
		self.assertEqual(_sev(fa._payables(self._p(upcoming=up, liquid=-5.0))), "high")
		self.assertEqual(_sev(fa._payables(self._p(upcoming=up, liquid=None))), "medium")  # unknown cash is not "enough" or "short"

	def test_names_the_earliest_bill(self):
		b = fa._payables(self._p(upcoming=[self._bill(6, 1.0, "LATER"), self._bill(1, 2.0, "FIRST")]))
		self.assertIn("the first being FIRST", b["headline"])


class TestForex(unittest.TestCase):
	def test_unknown_block_gives_no_brief(self):
		self.assertIsNone(fa._forex({}))

	def test_no_exposure_is_none_and_says_so(self):
		b = fa._forex({"base_currency": "INR", "forex": {"exposure_summary": []}})
		self.assertEqual(b["severity"], "none")
		self.assertIn("No foreign currency exposure", b["headline"])

	def test_realised_trend_is_gain_minus_loss(self):
		trend = [{"forex_gain": 10.0, "forex_loss": 4.0}, {"forex_gain": 0.0, "forex_loss": 8.0}]
		b = fa._forex({"base_currency": "USD", "forex": {"exposure_summary": [], "realized_forex_trend": trend}})
		self.assertIn("nets -\u2060$2 over", b["headline"])

	def test_exposure_severity_follows_at_risk_invoices(self):
		rows = [{"currency": "EUR"}]
		for risky, expected in (([], "low"), ([{"name": "SINV-1"}], "medium")):
			with self.subTest(risky=len(risky)):
				b = fa._forex({"base_currency": "INR", "forex": {"exposure_summary": rows, "net_exposure_base": 100.0, "at_risk_invoices": risky}})
				self.assertEqual(b["severity"], expected)


class TestRegistry(unittest.TestCase):
	def test_empty_payload_registers_nothing(self):
		self.assertEqual(fa.briefs({}), {})

	def test_tabs_registered_match_the_page(self):
		p = {
			"base_currency": "KES",
			"overview": {"period": {"start": "2026-01-01", "end": "2026-02-01", "profit": 1}},
			"cash_flow": {"liquid_cash": 5.0},
			"receivables": {"total_outstanding": 10.0, "aging_buckets": [{"bucket": "x", "amount": 10.0}]},
			"payables": {"total_outstanding": 1.0},
			"forex": {"exposure_summary": []},
		}
		self.assertEqual(set(fa.briefs(p)), {"overview", "cashflow", "receivables", "payables", "forex"})


if __name__ == "__main__":
	unittest.main()
