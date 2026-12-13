"""Finance planning tab briefs (F4, F5, F6, F10): rules for normal, empty, unknown and boundary payloads."""

import unittest

from nakhoda.intelligence.tab_briefs import finance_planning as fp


def _sev(brief):
	return brief["severity"] if brief else None


class TestWorking(unittest.TestCase):
	def _p(self, **w):
		return {"base_currency": "KES", "working_capital": {"cash_conversion_cycle": 10.0, "working_capital": 500.0, **w}}

	def test_current_ratio_boundaries(self):
		for cr, expected in ((2.0, "low"), (1.5, "low"), (1.49, "medium"), (1.0, "medium"), (0.99, "high"), (None, "none")):
			with self.subTest(cr=cr):
				self.assertEqual(_sev(fp._working(self._p(current_ratio=cr))), expected)

	def test_unknown_cycle_or_capital_gives_no_brief(self):
		self.assertIsNone(fp._working({}))
		self.assertIsNone(fp._working(self._p(cash_conversion_cycle=None)))
		self.assertIsNone(fp._working(self._p(working_capital=None)))

	def test_zero_cycle_is_a_measured_value_not_missing(self):
		self.assertIn("cycle is 0 days", fp._working(self._p(cash_conversion_cycle=0.0, current_ratio=2.0))["headline"])

	def test_lowest_month_ignores_months_without_a_ratio(self):
		trends = [{"period": "2026-1", "current_ratio": None}, {"period": "2026-2", "current_ratio": 1.2}, {"period": "2026-3", "current_ratio": 1.7}]
		h = fp._working(self._p(current_ratio=1.6, trends=trends))["headline"]
		self.assertIn("lowest over 2 months was 1.2× in 2026-02", h)

	def test_collect_faster_only_when_dso_exceeds_dpo(self):
		self.assertEqual(fp._working(self._p(current_ratio=2, dso=40.0, dpo=30.0))["actions"][0]["title"], "Collect receivables faster")
		self.assertNotIn("actions", fp._working(self._p(current_ratio=2, dso=30.0, dpo=30.0)))
		self.assertNotIn("actions", fp._working(self._p(current_ratio=2, dso=None, dpo=30.0)))


class TestCapital(unittest.TestCase):
	def _p(self, **c):
		return {"base_currency": "KES", "capital_planning": {"total_gross_assets": 1000.0, "total_accumulated_depreciation": 100.0, **c}}

	def test_no_gross_assets_gives_no_brief(self):
		self.assertIsNone(fp._capital({}))
		self.assertIsNone(fp._capital(self._p(total_gross_assets=0)))
		self.assertIsNone(fp._capital(self._p(total_gross_assets=None)))

	def test_severity_rules(self):
		self.assertEqual(_sev(fp._capital(self._p())), "low")
		self.assertEqual(_sev(fp._capital(self._p(total_accumulated_depreciation=0))), "medium")
		self.assertEqual(_sev(fp._capital(self._p(register_gross_assets=900.0, asset_count=4))), "medium")

	def test_ledger_register_gap_boundary(self):
		self.assertEqual(_sev(fp._capital(self._p(register_gross_assets=999.6))), "low")  # gap of 0.4 is rounding
		b = fp._capital(self._p(register_gross_assets=999.0))
		self.assertEqual(b["actions"][0]["title"], "Reconcile the asset register to the ledger")

	def test_unknown_register_is_not_a_gap(self):
		self.assertNotIn("register", fp._capital(self._p(register_gross_assets=None))["headline"])


class TestScenarios(unittest.TestCase):
	def _p(self, prob, sims=1000, **be):
		return {"base_currency": "KES", "scenario_analysis": {"monte_carlo": {"probability_of_loss": prob, "simulations": sims}, "break_even": be}}

	def test_loss_probability_boundaries(self):
		for prob, expected in ((0, "low"), (10, "low"), (10.1, "medium"), (25, "medium"), (25.1, "high")):
			with self.subTest(prob=prob):
				self.assertEqual(_sev(fp._scenarios(self._p(prob))), expected)

	def test_unknown_probability_gives_no_brief(self):
		self.assertIsNone(fp._scenarios({}))
		self.assertIsNone(fp._scenarios(self._p(None)))

	def test_missing_simulation_count_does_not_drop_the_brief(self):
		b = fp._scenarios(self._p(5, sims=None))
		self.assertEqual(b["severity"], "low")
		self.assertIn("5% of the simulated outcomes", b["headline"])

	def test_simulation_count_is_grouped(self):
		self.assertIn("5% of 1,000 simulated outcomes", fp._scenarios(self._p(5))["headline"])

	def test_assumed_fixed_costs_ask_for_configuration(self):
		b = fp._scenarios(self._p(5, fixed_cost_basis="assumed_40pct"))
		self.assertEqual(b["actions"][0]["title"], "Configure fixed and variable costs")

	def test_margin_of_safety_action_only_above_good_loss_probability(self):
		be = {"margin_of_safety": 20.0, "revenue": 800.0, "current_revenue": 1000.0}
		self.assertNotIn("actions", fp._scenarios(self._p(10, **be)))
		b = fp._scenarios(self._p(11, **be))
		self.assertEqual(b["actions"][0]["title"], "Protect the margin of safety")


class TestComparison(unittest.TestCase):
	def _p(self, rev, ni, **extra):
		return {"base_currency": "KES", "period_comparison": {"yoy": {"revenue_change": rev, "net_income_change": ni, **extra}}}

	def test_severity_follows_revenue_direction(self):
		for rev, expected in ((-0.1, "medium"), (0, "low"), (5, "low")):
			with self.subTest(rev=rev):
				self.assertEqual(_sev(fp._comparison(self._p(rev, 1))), expected)

	def test_unknown_change_gives_no_brief(self):
		self.assertIsNone(fp._comparison({}))
		self.assertIsNone(fp._comparison(self._p(None, 1)))
		self.assertIsNone(fp._comparison(self._p(1, None)))

	def test_zero_change_is_reported_not_dropped(self):
		self.assertIn("Revenue up 0%", fp._comparison(self._p(0, 0))["headline"])

	def test_wording_states_direction_and_basis(self):
		h = fp._comparison(self._p(-3.5, 2, prior={"label": "FY 2025-26"}))["headline"]
		self.assertIn("Revenue down 3.5% and net income up 2% against FY 2025-26", h)

	def test_decline_action_needs_both_revenues(self):
		cur = {"revenue": 90.0}
		self.assertNotIn("actions", fp._comparison(self._p(-10, 1, current=cur)))
		b = fp._comparison(self._p(-10, 1, current=cur, prior={"revenue": 100.0}))
		self.assertEqual(b["actions"][0]["title"], "Explain the revenue decline")


class TestRatios(unittest.TestCase):
	@staticmethod
	def _card(name, value, status, benchmark=10.0):
		return {"name": name, "value": value, "status": status, "benchmark": benchmark}

	def _p(self, *cards):
		return {"ratio_trends": {"ratio_cards": list(cards)}}

	def test_no_measurable_ratio_gives_no_brief(self):
		self.assertIsNone(fp._ratios({}))
		self.assertIsNone(fp._ratios(self._p(self._card("ROE", None, "unavailable"))))

	def test_card_without_a_status_is_not_a_shortfall(self):
		b = fp._ratios(self._p(self._card("ROE", 5.0, None), self._card("ROA", 9.0, "good")))
		self.assertEqual(b["severity"], "low")
		self.assertIn("0 of 1 measurable ratio", b["headline"])

	def test_missing_benchmark_does_not_drop_the_brief(self):
		card = {"name": "Gross Margin", "value": 5.0, "status": "warning"}
		b = fp._ratios(self._p(card))
		self.assertEqual(b["severity"], "medium")
		self.assertNotIn("actions", b)

	def test_severity_rules(self):
		self.assertEqual(_sev(fp._ratios(self._p(self._card("ROE", 20.0, "good")))), "low")
		self.assertEqual(_sev(fp._ratios(self._p(self._card("ROE", 5.0, "warning")))), "medium")
		self.assertEqual(_sev(fp._ratios(self._p(self._card("ROE", 1.0, "critical")))), "high")

	def test_unavailable_ratio_is_excluded_from_the_count(self):
		b = fp._ratios(self._p(self._card("ROE", 5.0, "warning"), self._card("DSCR", None, "unavailable")))
		self.assertIn("1 of 1 measurable ratio", b["headline"])

	def test_margins_carry_percent_and_actions_are_ranked_by_gap(self):
		cards = [self._card("Gross Margin", 7.8, "warning", 35.0), self._card("Net Margin", 4.3, "warning", 10.0), self._card("Asset Turnover", 0.5, "warning", 1.2)]
		b = fp._ratios(self._p(*cards))
		self.assertIn("gross margin 7.8% against 35%", b["headline"])
		self.assertIn("asset turnover 0.5 against 1.2", b["headline"])
		self.assertEqual(b["actions"][0]["title"], "Lift gross margin")
		self.assertEqual(len(b["actions"]), 3)
		self.assertIn("pp below the 35% benchmark", b["actions"][0]["text"])


class TestCost(unittest.TestCase):
	def _p(self, status="good", rev=1000.0, gp=300.0, net=100.0, cards=None):
		return {"base_currency": "KES", "cost_structure": {"overall_status": status, "figures": {"revenue": rev, "gross_profit": gp, "net_profit": net}, "ratio_cards": cards or []}}

	def test_overall_status_maps_to_severity(self):
		for status, expected in (("good", "low"), ("moderate", "medium"), ("risky", "high")):
			with self.subTest(status=status):
				self.assertEqual(_sev(fp._cost(self._p(status))), expected)

	def test_missing_or_unknown_status_is_not_low(self):
		self.assertEqual(_sev(fp._cost(self._p(None))), "none")
		self.assertEqual(_sev(fp._cost(self._p("surprise"))), "none")

	def test_zero_revenue_or_unknown_gross_profit_gives_no_brief(self):
		self.assertIsNone(fp._cost({}))
		self.assertIsNone(fp._cost(self._p(rev=0)))
		self.assertIsNone(fp._cost(self._p(rev=None)))
		self.assertIsNone(fp._cost(self._p(gp=None)))

	def test_net_profit_omitted_when_unknown_and_zero_when_zero(self):
		self.assertNotIn("net profit is", fp._cost(self._p(net=None))["headline"])
		self.assertIn("net profit is 0.0%", fp._cost(self._p(net=0.0))["headline"])

	def test_ungraded_ratios_are_named_not_counted_as_within_target(self):
		cards = [
			{"name": "Salary", "value": 2.0, "status": "good", "ideal": 1.0, "unit": "x"},
			{"name": "Marketing", "value": None, "status": "good"},
		]
		h = fp._cost(self._p(cards=cards))["headline"]
		self.assertIn("1 of 1 graded cost ratio are within target", h)
		self.assertIn("no data for marketing", h)

	def test_no_graded_ratio_says_so(self):
		self.assertIn("No cost ratio can be graded", fp._cost(self._p())["headline"])

	def test_action_for_each_off_target_ratio_is_capped_at_three(self):
		cards = [{"name": f"R{i}", "value": 1.0, "ideal": 3.0, "unit": "x", "status": "moderate"} for i in range(5)]
		b = fp._cost(self._p("moderate", cards=cards))
		self.assertEqual(len(b["actions"]), 3)
		self.assertIn("2.0x below the ideal of 3x", b["actions"][0]["text"])


class TestCashForecast(unittest.TestCase):
	def _p(self, current=100.0, base=50.0, pess=10.0, **extra):
		f = {"current_cash": current, "end_of_period": {"base": base, "pessimistic": pess}, "weekly_summary": [{"week": 1, "base_balance": 40.0}, {"week": 2, "base_balance": -30.0}]}
		f.update(extra)
		return {"base_currency": "KES", "cash_forecast": f}

	def test_severity_rules(self):
		for base, pess, expected in ((50.0, 10.0, "low"), (0.0, 0.0, "low"), (50.0, -0.1, "medium"), (-0.1, -5.0, "high"), (50.0, None, "low")):
			with self.subTest(base=base, pess=pess):
				self.assertEqual(_sev(fp._cashforecast(self._p(base=base, pess=pess))), expected)

	def test_unknown_end_or_current_cash_gives_no_brief(self):
		self.assertIsNone(fp._cashforecast({}))
		self.assertIsNone(fp._cashforecast(self._p(base=None)))
		self.assertIsNone(fp._cashforecast(self._p(current=None)))

	def test_shortfall_action_names_the_lowest_week(self):
		b = fp._cashforecast(self._p(base=-5.0))
		self.assertIn("week 2", b["actions"][0]["text"])

	def test_zero_current_cash_is_measured(self):
		self.assertIsNotNone(fp._cashforecast(self._p(current=0.0)))

	def test_thirteen_week_detail_only_when_known(self):
		p = self._p()
		self.assertNotIn("details", fp._cashforecast(p))
		p["thirteen_week_forecast"] = {"summary": {"ending_cash": 12.0}}
		self.assertEqual(fp._cashforecast(p)["details"][0]["label"], "13-week model")

	def test_receivable_reliance_action(self):
		self.assertEqual(fp._cashforecast(self._p(expected_ar_inflows=500.0))["actions"][0]["title"], "Collect the receivables the forecast relies on")
		self.assertNotIn("actions", fp._cashforecast(self._p(expected_ar_inflows=0)))


class TestCashflow13(unittest.TestCase):
	def _p(self, opening=100.0, ending=50.0, low=20.0, below=0, **s):
		return {"base_currency": "KES", "thirteen_week_forecast": {"opening_balance": opening, "summary": {"ending_cash": ending, "minimum_balance": low, "minimum_balance_week": 3, "minimum_balance_date": "2026-12-28", "weeks_below_threshold": below, **s}}}

	def test_severity_rules(self):
		for low, below, expected in ((20.0, 0, "low"), (0.0, 0, "low"), (-0.01, 0, "high"), (20.0, 2, "medium"), (-5.0, 2, "high"), (None, 0, "low"), (None, 1, "medium")):
			with self.subTest(low=low, below=below):
				self.assertEqual(_sev(fp._cashflow13(self._p(low=low, below=below))), expected)

	def test_unknown_opening_or_ending_gives_no_brief(self):
		self.assertIsNone(fp._cashflow13({}))
		self.assertIsNone(fp._cashflow13(self._p(opening=None)))
		self.assertIsNone(fp._cashflow13(self._p(ending=None)))

	def test_zero_opening_balance_is_measured(self):
		self.assertIsNotNone(fp._cashflow13(self._p(opening=0.0)))

	def test_gap_action_carries_the_shortfall(self):
		b = fp._cashflow13(self._p(low=-75.0))
		self.assertEqual(b["actions"][0]["title"], "Cover the 13-week cash gap")
		self.assertIn("75", b["actions"][0]["impact"])


class TestLazyBudget(unittest.TestCase):
	def _p(self, total_budget=1000.0, pct=0.0, adverse=None, favourable=None, **extra):
		s = {"total_budget": total_budget, "variance_percentage": pct, "total_variance": (total_budget or 0) * pct / 100}
		if adverse is not None:
			s["adverse_variance"] = adverse
		if favourable is not None:
			s["favorable_variance"] = favourable
		return {"base_currency": "KES", "has_budget": True, "summary": s, **extra}

	def test_no_budget_says_so_with_the_fiscal_year(self):
		b = fp.lazy_budget({"has_budget": False, "period_info": {"fiscal_year": "2026-27"}})
		self.assertEqual(b["severity"], "medium")
		self.assertIn("FY 2026-27", b["headline"])

	def test_unknown_summary_gives_no_brief(self):
		self.assertIsNone(fp.lazy_budget({"has_budget": True, "summary": {}}))
		self.assertIsNone(fp.lazy_budget(self._p(total_budget=None)))
		self.assertIsNone(fp.lazy_budget({"has_budget": True, "summary": {"total_budget": 1.0, "variance_percentage": None}}))

	def test_adverse_share_boundaries(self):
		# adverse variance as a share of the budget: 10 and 20 are the cut-points
		for adverse, expected in ((0.0, "low"), (100.0, "low"), (100.1, "medium"), (200.0, "medium"), (200.1, "high")):
			with self.subTest(adverse=adverse):
				self.assertEqual(_sev(fp.lazy_budget(self._p(pct=adverse / 10, adverse=adverse))), expected)

	def test_favourable_variance_is_never_high(self):
		# 35% under an expense budget (or over an income budget) is favourable: nothing overspent
		b = fp.lazy_budget(self._p(pct=-35.0, adverse=0.0, favourable=350.0))
		self.assertEqual(b["severity"], "low")

	def test_overspend_is_high_even_when_the_net_variance_is_small(self):
		b = fp.lazy_budget(self._p(pct=1.0, adverse=300.0, favourable=290.0))
		self.assertEqual(b["severity"], "high")

	def test_payload_without_split_falls_back_to_the_net_percentage(self):
		self.assertEqual(_sev(fp.lazy_budget(self._p(pct=25.0))), "high")
		self.assertEqual(_sev(fp.lazy_budget(self._p(pct=-25.0))), "high")

	def test_zero_budget_does_not_divide(self):
		self.assertEqual(_sev(fp.lazy_budget(self._p(total_budget=0.0, pct=0.0, adverse=5.0))), "low")


class TestLazyBreakEven(unittest.TestCase):
	def test_not_configured(self):
		b = fp.lazy_beoverview({"configured": False})
		self.assertEqual(b["severity"], "none")
		self.assertEqual(b["actions"][0]["title"], "Configure fixed and variable costs")

	def test_unknown_figures_give_no_brief(self):
		self.assertIsNone(fp.lazy_beoverview({}))
		self.assertIsNone(fp.lazy_beoverview({"be_revenue": 1.0}))
		self.assertIsNone(fp.lazy_beoverview({"actual_revenue": 1.0}))

	def test_rag_maps_to_severity_and_unknown_is_none(self):
		for rag, expected in (("green", "low"), ("Amber", "medium"), ("RED", "high"), ("", "none"), (None, "none"), ("purple", "none")):
			with self.subTest(rag=rag):
				self.assertEqual(_sev(fp.lazy_beoverview({"be_revenue": 1.0, "actual_revenue": 2.0, "rag": rag})), expected)

	def test_zero_safety_margin_is_stated(self):
		self.assertIn("a 0% safety margin", fp.lazy_beoverview({"be_revenue": 1.0, "actual_revenue": 1.0, "safety_margin": 0, "rag": "amber"})["headline"])


class TestRegistry(unittest.TestCase):
	def test_empty_payload_registers_nothing(self):
		self.assertEqual(fp.briefs({}), {})

	def test_one_bad_payload_shape_does_not_hide_the_other_tabs(self):
		p = {"base_currency": "KES", "working_capital": {"cash_conversion_cycle": 1.0, "working_capital": 2.0}}
		self.assertEqual(set(fp.briefs(p)), {"working"})


if __name__ == "__main__":
	unittest.main()
