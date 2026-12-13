"""H7 (and H4/H2 wording): the People tab-brief rule table, on fake payloads."""

import unittest

from nakhoda.intelligence.tab_briefs import hr


def _hc(opening, closing, small=False, total=None):
	return {"opening_headcount": opening, "closing_headcount": closing, "total_employees": total if total is not None else closing, "small_sample": small}


class TestOverview(unittest.TestCase):
	def test_direction_and_severity(self):
		for opening, closing, word, severity in ((12, 10, "fell", "medium"), (10, 12, "grew", "low"), (10, 10, "held steady", "low")):
			with self.subTest(opening=opening, closing=closing):
				out = hr._overview({"period": "YTD", "headcount_metrics": _hc(opening, closing)})
				self.assertEqual(out["headline"], f"Headcount {word} over the year to date.")
				self.assertEqual(out["severity"], severity)

	def test_period_words_and_unknown_period(self):
		for period, words in (("TTM", "the last 12 months"), ("QTD", "the quarter to date"), ("MTD", "the month to date"), ("custom:2026-01-01:2026-03-31", "the selected period"), (None, "the selected period")):
			with self.subTest(period=period):
				self.assertIn(words, hr._overview({"period": period, "headcount_metrics": _hc(5, 6)})["headline"])

	def test_unknown_or_empty_headcount_gives_no_verdict(self):
		for hc in ({}, {"opening_headcount": None, "closing_headcount": 5}, {"opening_headcount": 5, "closing_headcount": None}, _hc(0, 0)):
			with self.subTest(hc=hc):
				self.assertIsNone(hr._overview({"headcount_metrics": hc}))

	def test_small_sample_caveat_states_the_points_one_person_moves(self):
		out = hr._overview({"headcount_metrics": _hc(8, 11, small=True)})
		self.assertEqual(out["details"][0]["label"], "Small sample")
		self.assertIn("one person moves attrition by 10.5 points", out["details"][0]["text"])
		self.assertNotIn("details", hr._overview({"headcount_metrics": _hc(80, 110, small=False)}))


class TestAttrition(unittest.TestCase):
	def _p(self, **am):
		base = {"attrition_rate_pct": 31.58, "total_exits": 3, "voluntary_exits": 1, "involuntary_exits": 2, "period_label": "YTD", "attrition_risk_level": "high"}
		return {"headcount_metrics": _hc(8, 11, small=True), "attrition_metrics": {**base, **am}}

	def test_rate_or_exits_unknown_gives_no_verdict(self):
		self.assertIsNone(hr._attrition({}))
		self.assertIsNone(hr._attrition(self._p(attrition_rate_pct=None)))
		self.assertIsNone(hr._attrition(self._p(total_exits=None)))

	def test_headline_states_period_sample_and_reason_split(self):
		out = hr._attrition(self._p())
		self.assertEqual(out["headline"], "Attrition is 31.6% (n = 11, indicative) YTD: 3 exits, 2 involuntary and 1 voluntary.")
		self.assertEqual(out["severity"], "high")

	def test_exits_without_a_recorded_reason_say_so(self):
		out = hr._attrition(self._p(voluntary_exits=0, involuntary_exits=0))
		self.assertTrue(out["headline"].endswith("3 exits, with no exit reason recorded."))

	def test_zero_exits_is_a_real_zero(self):
		out = hr._attrition(self._p(attrition_rate_pct=0.0, total_exits=0, voluntary_exits=0, involuntary_exits=0, attrition_risk_level="low"))
		self.assertEqual(out["headline"], "Attrition is 0.0% (n = 11, indicative) YTD: 0 exits.")
		self.assertEqual(out["severity"], "low")

	def test_severity_comes_from_the_risk_level_and_unknown_is_not_low(self):
		for level, severity in (("low", "low"), ("medium", "medium"), ("high", "high"), (None, "medium"), ("weird", "medium")):
			with self.subTest(level=level):
				p = self._p(attrition_risk_level=level)
				self.assertEqual(hr._attrition(p)["severity"], severity)
		p = self._p(attrition_risk_level="low")
		p["attrition_risk"] = {"risk_level": "high"}  # the forecast's own level wins over the period's
		self.assertEqual(hr._attrition(p)["severity"], "high")

	def test_every_exit_involuntary_adds_an_action(self):
		out = hr._attrition(self._p(voluntary_exits=0, involuntary_exits=3))
		self.assertEqual(out["actions"][0]["title"], "Review the reasons for involuntary exits")
		self.assertNotIn("actions", hr._attrition(self._p()))

	def test_forecast_and_engagement_details_only_when_measured(self):
		p = self._p()
		self.assertNotIn("details", hr._attrition(p))
		p["attrition_risk"] = {"predicted_attrition_rate": 12.0, "risk_score": 70, "risk_factors": ["Small team"]}
		p["engagement_indicators"] = {"engagement_score": 40.0, "engagement_level": "low", "key_indicators": {"attendance_contribution": 10}}
		labels = [d["label"] for d in hr._attrition(p)["details"]]
		self.assertEqual(labels, ["Attrition rate, FC", "Risk factors", "Engagement"])


class TestDepartment(unittest.TestCase):
	def _p(self, metrics, total=11, **extra):
		return {"headcount_metrics": {"total_employees": total}, "department_health": {"department_metrics": metrics, "largest_department": "Sales - JKM"}, **extra}

	def test_no_departments_or_no_headcount_gives_no_verdict(self):
		self.assertIsNone(hr._department({}))
		self.assertIsNone(hr._department(self._p({}, total=11)))
		self.assertIsNone(hr._department(self._p({"Sales - JKM": {"headcount": 4}}, total=0)))

	def test_single_person_departments_are_named_and_planned_for(self):
		out = hr._department(self._p({"Sales - JKM": {"headcount": 4}, "Accounts - JKM": {"headcount": 1}, "Dispatch - JKM": {"headcount": 1}}, total=6))
		self.assertEqual(out["severity"], "medium")
		self.assertIn("3 departments named", out["headline"])
		self.assertEqual(out["details"][0]["text"], "2 of 3 named departments have one employee: Accounts, Dispatch.")
		self.assertEqual(out["actions"][0]["title"], "Plan cover for single-person departments")

	def test_unassigned_employees_are_counted_out_of_named_departments(self):
		out = hr._department(self._p({"Sales - JKM": {"headcount": 4}, "(Unassigned)": {"headcount": 3}}, total=7))
		self.assertIn("1 department named", out["headline"])
		self.assertIn("3 employees (42.9%) have no department", out["headline"])
		self.assertEqual(out["severity"], "medium")

	def test_all_departments_staffed_and_assigned_is_low(self):
		out = hr._department(self._p({"Sales - JKM": {"headcount": 4}, "Ops - JKM": {"headcount": 3}}, total=7))
		self.assertEqual(out["severity"], "low")
		self.assertNotIn("actions", out)

	def test_the_brief_names_no_individual_level_figure_for_a_small_department(self):
		"""H4: the brief lists single-person departments by name only, never a pay or cost figure."""
		out = hr._department(self._p({"Accounts - JKM": {"headcount": 1, "payroll_cost": None, "cost_per_employee": None}, "Sales - JKM": {"headcount": 4}}, total=5))
		text = " ".join([out["headline"]] + [d["text"] for d in out.get("details", [])] + [a["text"] for a in out.get("actions", [])])
		self.assertNotRegex(text, r"[$₹€£]|\bper employee\b|salary")


class TestPayroll(unittest.TestCase):
	def test_no_payroll_block_gives_no_verdict(self):
		self.assertIsNone(hr._payroll({}))

	def test_no_salary_slips_says_unavailable_and_not_zero(self):
		out = hr._payroll({"payroll_metrics": {"payroll_efficiency": "no_data", "total_payroll_cost": 0}, "headcount_metrics": {"total_employees": 11}})
		self.assertEqual(out["severity"], "medium")
		self.assertIn("payroll and compensation figures are unavailable for 11 active employees", out["headline"])
		self.assertNotRegex(out["headline"], r"[$₹]\s?0")

	def test_cost_headline_and_prior_year_comparison(self):
		p = {
			"currency": "USD",
			"payroll_metrics": {"total_payroll_cost": 1100.0, "employees_on_payroll": 4, "average_salary": 275.0, "cost_per_employee": 275.0, "deduction_rate_pct": 12.5},
			"payroll_metrics_prior": {"total_payroll_cost": 1000.0, "payroll_efficiency": "optimal"},
			"compensation_analysis": {"pay_equity_status": "good", "median_salary": 270.0, "highest_paying_dept": "A - X", "lowest_paying_dept": "B - X"},
		}
		out = hr._payroll(p)
		self.assertEqual(out["headline"], "Payroll cost $1,100 across 4 employees, average salary $275.")
		self.assertEqual(out["severity"], "low")
		details = {d["label"]: d["text"] for d in out["details"]}
		self.assertIn("AC is +10.0%", details["Against PY"])
		self.assertIn("highest paying department A, lowest B", details["Pay spread"])

	def test_prior_year_with_no_data_or_zero_cost_is_not_compared(self):
		base = {"currency": "USD", "payroll_metrics": {"total_payroll_cost": 1100.0, "employees_on_payroll": 4, "average_salary": 275.0}}
		for prior in ({"payroll_efficiency": "no_data", "total_payroll_cost": 0}, {"payroll_efficiency": "optimal", "total_payroll_cost": 0}):
			with self.subTest(prior=prior):
				out = hr._payroll({**base, "payroll_metrics_prior": prior})
				self.assertNotIn("Against PY", [d["label"] for d in out.get("details", [])])

	def test_pay_spread_is_omitted_when_no_department_clears_the_staff_floor(self):
		p = {"currency": "USD", "payroll_metrics": {"total_payroll_cost": 10.0, "employees_on_payroll": 2, "average_salary": 5.0}, "compensation_analysis": {"pay_equity_status": "no_data"}}
		self.assertNotIn("Pay spread", [d["label"] for d in hr._payroll(p).get("details", [])])


class TestPlanning(unittest.TestCase):
	def _p(self, **over):
		p = {
			"hiring_forecast": {"total_hiring_need": 2, "projected_exits_next_quarter": 1, "growth_based_hiring": 1, "hiring_urgency": "high"},
			"attrition_metrics": {"attrition_rate_pct": 31.58, "total_exits": 3, "period_label": "YTD"},
			"headcount_metrics": _hc(8, 11, small=True),
			"attrition_risk": {"risk_level": "high", "predicted_attrition_rate": 20.0},
		}
		p.update(over)
		return p

	def test_unknown_need_gives_no_verdict(self):
		self.assertIsNone(hr._planning({}))
		self.assertIsNone(hr._planning({"hiring_forecast": {}}))

	def test_headline_and_actions(self):
		out = hr._planning(self._p())
		self.assertEqual(out["headline"], "Attrition is 31.6% (n = 11, indicative) on 11 employees: 3 exits in YTD. FC attrition rate is 20.0%. FC hiring need next quarter is 2.")
		self.assertEqual(out["severity"], "high")
		self.assertIn("Plan next quarter's hires", [a["title"] for a in out["actions"]])

	def test_without_attrition_the_headline_falls_back_to_the_forecast(self):
		out = hr._planning(self._p(attrition_metrics={}))
		self.assertEqual(out["headline"], "FC hiring need next quarter is 2 against 1 projected exit.")

	def test_zero_need_adds_no_hiring_action_and_unknown_risk_is_not_low(self):
		p = self._p(attrition_risk={})
		p["hiring_forecast"]["total_hiring_need"] = 0
		out = hr._planning(p)
		self.assertEqual(out["severity"], "medium")
		self.assertNotIn("Plan next quarter's hires", [a["title"] for a in out.get("actions", [])])

	def test_no_payroll_is_stated_as_a_limit_on_replacement_cost(self):
		out = hr._planning(self._p(payroll_metrics={"payroll_efficiency": "no_data"}))
		self.assertIn("Record Salary Slips", [a["title"] for a in out["actions"]])


class TestRegistry(unittest.TestCase):
	def test_empty_payload_registers_no_brief(self):
		self.assertEqual(hr.briefs({}), {})

	def test_registered_briefs_carry_severity_and_headline(self):
		p = {"period": "YTD", "headcount_metrics": _hc(8, 11), "attrition_metrics": {"attrition_rate_pct": 5.0, "total_exits": 1}}
		out = hr.briefs(p)
		self.assertEqual(set(out), {"overview", "attrition"})
		for b in out.values():
			self.assertTrue(b["severity"] and b["headline"])


if __name__ == "__main__":
	unittest.main()
