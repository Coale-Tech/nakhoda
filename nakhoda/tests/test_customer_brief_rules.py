"""R10: Customer tab brief rules. Severity and wording for normal, empty, unknown and boundary inputs."""

import unittest

from nakhoda.intelligence.tab_briefs import customer


def _list(at_risk, total=100, churn=None, par=None):
	return {
		"summary": {
			"total_customers": total,
			"health_distribution": {"At Risk": at_risk, "Healthy": total - at_risk},
			"churn_risk_distribution": churn or {},
		},
		"pareto_analysis": par or {},
	}


def _terr(**kw):
	a = {"territory": "North", "customer_share": 40, "revenue_share": 30, "customer_count": 40, "total_revenue": 300, "gross_profit": 90}
	b = {"territory": "South", "customer_share": 30, "revenue_share": 20, "customer_count": 30, "total_revenue": 200, "gross_profit": 40}
	a.update(kw.get("a", {}))
	b.update(kw.get("b", {}))
	return {"geographic_analysis": {"territory_analysis": [a, b] + kw.get("rest", [])}}


class TestCustomerListBrief(unittest.TestCase):
	def test_at_risk_share_cut_points(self):
		# 25 and above is medium, 50 and above is high, below 25 is low
		for at_risk, sev in [(0, "low"), (24, "low"), (25, "medium"), (49, "medium"), (50, "high"), (100, "high")]:
			self.assertEqual(customer._cust_list(_list(at_risk), "KES")["severity"], sev, at_risk)

	def test_no_customers_or_no_health_gives_no_brief(self):
		self.assertIsNone(customer._cust_list({}, "KES"))
		self.assertIsNone(customer._cust_list({"summary": {"total_customers": 0, "health_distribution": {"At Risk": 0}}}, "KES"))
		self.assertIsNone(customer._cust_list({"summary": {"total_customers": 10, "health_distribution": {}}}, "KES"))

	def test_critical_churn_leads_the_actions(self):
		b = customer._cust_list(_list(10, churn={"Critical": 3, "High": 2}), "KES")
		self.assertEqual(b["actions"][0]["title"], "Contact Critical churn accounts first")
		self.assertIn("3 of them Critical", b["headline"])

	def test_missing_top_ten_share_is_not_shown_as_zero(self):
		b = customer._cust_list(_list(10, par={"top_80_percent_customers": 20}), "KES")
		text = " ".join(d["text"] for d in b["details"])
		self.assertIn("not measured", text)
		self.assertNotIn("contribute 0.0%", text)

	def test_quote_conversion_is_a_detail_only_when_measured(self):
		p = _list(10)
		self.assertNotIn("Quotes", [d["label"] for d in customer._cust_list(p, "KES")["details"]])
		p["summary"].update(quote_conversion_rate=25, converted_quotes=5, total_quotes=20)
		self.assertIn("Quotes", [d["label"] for d in customer._cust_list(p, "KES")["details"]])


class TestCustomerGeographyBrief(unittest.TestCase):
	def test_fewer_than_two_territories_gives_no_brief(self):
		self.assertIsNone(customer._cust_geography({}, "KES"))
		self.assertIsNone(customer._cust_geography({"geographic_analysis": {"territory_analysis": [{}]}}, "KES"))

	def test_top_four_share_boundary_50_is_medium(self):
		self.assertEqual(customer._cust_geography(_terr(a={"revenue_share": 30}, b={"revenue_share": 20}), "KES")["severity"], "medium")
		self.assertEqual(customer._cust_geography(_terr(a={"revenue_share": 30}, b={"revenue_share": 19.9}), "KES")["severity"], "none")

	def test_lower_margin_second_territory_gets_a_pricing_action(self):
		b = customer._cust_geography(_terr(), "KES")
		self.assertEqual(b["actions"][0]["title"], "Review pricing in South")

	def test_territory_without_revenue_has_unmeasured_margin_not_zero(self):
		b = customer._cust_geography(_terr(b={"total_revenue": 0, "gross_profit": 0}), "KES")
		self.assertIn("margin not measured", b["headline"])
		self.assertFalse(b.get("actions"))

	def test_territory_without_profit_has_unmeasured_margin(self):
		b = customer._cust_geography(_terr(a={"gross_profit": None}), "KES")
		self.assertIn("gross margin not measured", b["headline"])


class TestCustomerActionsBrief(unittest.TestCase):
	def _p(self, total, churn):
		return {"next_best_actions_total": total, "summary": {"churn_risk_distribution": churn}}

	def test_none_flagged_gives_no_brief(self):
		self.assertIsNone(customer._cust_actions(self._p(0, {"Critical": 5}), "KES"))
		self.assertIsNone(customer._cust_actions({}, "KES"))

	def test_critical_is_high_high_is_medium(self):
		self.assertEqual(customer._cust_actions(self._p(5, {"Critical": 1, "High": 4}), "KES")["severity"], "high")
		b = customer._cust_actions(self._p(5, {"Critical": 0, "High": 4}), "KES")
		self.assertEqual(b["severity"], "medium")
		self.assertEqual(b["actions"][0]["title"], "Work the High risk list first")

	def test_no_high_or_critical_is_low_with_no_zero_account_action(self):
		b = customer._cust_actions(self._p(5, {"Medium": 3, "Low": 2}), "KES")
		self.assertEqual(b["severity"], "low")
		self.assertFalse(b.get("actions"))

	def test_unknown_churn_is_not_read_as_low(self):
		b = customer._cust_actions(self._p(5, {}), "KES")
		self.assertEqual(b["severity"], "none")


class TestCustomerCohortsBrief(unittest.TestCase):
	def _p(self, avg, cohorts=None):
		return {"cohort_analysis": {"average_retention": avg, "cohort_retention": cohorts or []}}

	def test_retention_cut_points(self):
		# 50 and above is low (good), 25 and above is medium, below is high
		for m1, sev in [(60, "low"), (50, "low"), (49.9, "medium"), (25, "medium"), (24.9, "high"), (0, "high")]:
			self.assertEqual(customer._cust_cohorts(self._p({"1": m1}), "KES")["severity"], sev, m1)

	def test_no_month_one_gives_no_brief(self):
		self.assertIsNone(customer._cust_cohorts({}, "KES"))
		self.assertIsNone(customer._cust_cohorts(self._p({"2": 30}), "KES"))

	def test_zero_month_one_does_not_divide_by_zero(self):
		b = customer._cust_cohorts(self._p({"1": 0, "2": 0}), "KES")
		self.assertEqual(b["severity"], "high")
		self.assertNotIn("Month 2", [d["label"] for d in b.get("details", [])])

	def test_best_cohort_is_named(self):
		cohorts = [
			{"cohort": "2026-01", "size": 10, "retention": {"0": 100, "1": 20}},
			{"cohort": "2026-02", "size": 12, "retention": {"0": 100, "1": 45}},
			{"cohort": "2026-03", "size": 8, "retention": {"0": 100}},
		]
		b = customer._cust_cohorts(self._p({"1": 32}, cohorts), "KES")
		best = next(d for d in b["details"] if d["label"] == "Best month 1")
		self.assertIn("2026-02", best["text"])


class TestCustomerRankingsBrief(unittest.TestCase):
	def _rows(self, n=6, same=True):
		rows = []
		for i in range(n):
			rows.append({
				"customer_id": f"C{i}", "customer_name": f"Cust {i}",
				"historical_clv": 1000 - i * 10,
				"gross_profit": (100 - i) if same else (i + 1),
			})
		return rows

	def test_fewer_than_five_gives_no_brief(self):
		self.assertIsNone(customer._cust_rankings({"top_customers": self._rows(4)}, "KES"))
		self.assertIsNone(customer._cust_rankings({}, "KES"))

	def test_rows_without_gross_profit_are_not_counted(self):
		rows = self._rows(6)
		for r in rows[:3]:
			r["gross_profit"] = None
		self.assertIsNone(customer._cust_rankings({"top_customers": rows}, "KES"))

	def test_same_top_five_is_neutral(self):
		self.assertEqual(customer._cust_rankings({"top_customers": self._rows(6, same=True)}, "KES")["severity"], "none")

	def test_profit_ranking_that_differs_is_medium(self):
		b = customer._cust_rankings({"top_customers": self._rows(8, same=False)}, "KES")
		self.assertEqual(b["severity"], "medium")
		self.assertIn("changes the list", b["headline"])

	def test_leader_without_a_name_falls_back_to_the_id(self):
		rows = self._rows(6)
		rows[0]["customer_name"] = None
		b = customer._cust_rankings({"top_customers": rows}, "KES")
		self.assertIn("C0", b["details"][0]["text"])


class TestCustomerPatternsBrief(unittest.TestCase):
	def test_empty_response_says_no_patterns(self):
		self.assertIn("no purchase patterns", customer.lazy_cust_patterns({})["headline"])

	def test_peak_day_share_and_quarter(self):
		r = {
			"day_of_week": {"peak_day": "Friday", "data": [{"day_name": "Friday", "total_revenue": 250}]},
			"monthly": {"peak_month": "March"},
			"seasonal": {"peak_quarter": "Q1"},
			"summary": {"total_revenue": 1000, "total_orders": 9},
			"analysis_scope": {"transaction_count": 9},
		}
		h = customer.lazy_cust_patterns(r)["headline"]
		self.assertIn("Friday (25.0% of revenue)", h)
		self.assertIn("Q1 is the strongest quarter", h)

	def test_zero_total_revenue_omits_the_share(self):
		r = {
			"day_of_week": {"peak_day": "Friday", "data": [{"day_name": "Friday", "total_revenue": 0}]},
			"monthly": {"peak_month": "March"},
			"summary": {"total_revenue": 0, "total_orders": 1},
		}
		self.assertNotIn("% of revenue", customer.lazy_cust_patterns(r)["headline"])


class TestCustomerBriefsEnvelope(unittest.TestCase):
	def test_empty_payload_returns_empty_dict(self):
		self.assertEqual(customer.briefs({}), {})


if __name__ == "__main__":
	unittest.main()
