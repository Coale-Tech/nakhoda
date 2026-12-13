"""Risk tab briefs: severity is the worst of the server categories, wording states only what the payload holds,
and missing data never reads as zero or as low risk."""

import unittest

from nakhoda.intelligence.tab_briefs import risk


def _aging(*pairs):
	return [{"aging_bucket": b, "outstanding_amount": a, "invoice_count": 1} for b, a in pairs]


def _p(**sections):
	return {"base_currency": "KES", "overview": {"risk_components": {}}, **sections}


def _comp(**cats):
	return {"risk_components": {k + "_risk": {"category": v} for k, v in cats.items()}}


class TestCreditBrief(unittest.TestCase):
	def test_no_receivables_means_no_brief(self):
		self.assertIsNone(risk._credit(_p(credit_risk={"aging_analysis": [], "total_outstanding": 0})))

	def test_days_overdue_thresholds(self):
		for avg, sev in [(0, "low"), (30, "low"), (31, "medium"), (60, "medium"), (61, "high")]:
			b = risk._credit(_p(credit_risk={"aging_analysis": _aging(("Current", 100)), "total_outstanding": 100, "avg_days_overdue": avg}))
			self.assertEqual(b["severity"], sev, avg)

	def test_unmeasured_days_are_not_low(self):
		b = risk._credit(_p(credit_risk={"aging_analysis": _aging(("Current", 100)), "total_outstanding": 100, "avg_days_overdue": None}))
		self.assertEqual(b["severity"], "none")
		self.assertFalse(any(d["label"] == "Collection speed" for d in b.get("details", [])))

	def test_worst_of_component_and_days_wins(self):
		p = _p(overview=_comp(credit="Critical"), credit_risk={"aging_analysis": _aging(("Current", 100)), "total_outstanding": 100, "avg_days_overdue": 5})
		self.assertEqual(risk._credit(p)["severity"], "critical")

	def test_count_wording_matches_the_strip(self):
		b = risk._credit(_p(credit_risk={"aging_analysis": _aging(("Current", 50), ("31-60 Days", 50)), "total_outstanding": 100, "avg_days_overdue": 10, "high_risk_customers": 2}))
		self.assertIn("2 customers rated high or critical risk", b["headline"])
		self.assertIn("50% of receivables", b["headline"])


class TestPayablesBrief(unittest.TestCase):
	def test_all_past_terms_reads_all_of_it(self):
		b = risk._payables(_p(payables_risk={"aging_analysis": _aging(("31-60 Days", 100)), "total_outstanding": 100, "avg_days_overdue": 40}))
		self.assertIn("all of it past terms", b["headline"])

	def test_partly_past_terms_gives_a_percentage(self):
		b = risk._payables(_p(payables_risk={"aging_analysis": _aging(("Current", 75), ("1-30 Days", 25)), "total_outstanding": 100, "avg_days_overdue": 10}))
		self.assertIn("25% of it", b["headline"])

	def test_severity_is_worst_of_days_and_the_three_largest_balances(self):
		rows = [{"supplier": f"S{i}", "outstanding": 100 - i, "risk_category": c} for i, c in enumerate(["Low", "Low", "Medium", "Critical"])]
		b = risk._payables(_p(payables_risk={"aging_analysis": _aging(("Current", 100)), "total_outstanding": 100, "avg_days_overdue": 5, "supplier_risk_scores": rows}))
		self.assertEqual(b["severity"], "medium")  # the Critical supplier is fourth by balance and outside the rule

	def test_count_wording_matches_the_strip(self):
		b = risk._payables(_p(payables_risk={"aging_analysis": _aging(("Current", 100)), "total_outstanding": 100, "avg_days_overdue": 1, "high_risk_suppliers": 1}))
		self.assertIn("1 supplier rated high or critical risk", b["headline"])


class TestCashflowBrief(unittest.TestCase):
	def test_no_cash_figure_means_no_brief(self):
		self.assertIsNone(risk._cashflow(_p(cashflow_risk={})))

	def test_shared_liquid_cash_rating_wins_over_the_score_band(self):
		p = _p(overview=_comp(cashflow="Low"), cashflow_risk={"current_cash_position": 100, "cash_risk": {"severity": "critical", "liquid_cash": 10}})
		self.assertEqual(risk._cashflow(p)["severity"], "critical")

	def test_score_band_is_the_fallback_for_an_old_payload(self):
		p = _p(overview=_comp(cashflow="High"), cashflow_risk={"current_cash_position": 100})
		self.assertEqual(risk._cashflow(p)["severity"], "high")

	def test_negative_cash_leads_with_collecting_the_largest_overdue_bucket(self):
		p = _p(credit_risk={"aging_analysis": _aging(("Current", 10), ("61-90 Days", 90))}, cashflow_risk={"current_cash_position": -5})
		self.assertEqual(risk._cashflow(p)["actions"][0]["title"], "Collect the 61-90 Days bucket")


class TestOperationalBrief(unittest.TestCase):
	def test_not_measured_without_a_stockout_score(self):
		self.assertIsNone(risk._operational(_p(operational_risk={"top_inventory_risk": {}})))

	def test_stockout_share_comes_from_the_groups(self):
		o = {"top_inventory_risk": {"stockout_risk_score": 1, "risk_category": "Low"}, "inventory_risks": [{"item_group": "A", "stockout_items": 1, "total_items": 4, "stock_value": 0}, {"item_group": "B", "stockout_items": 1, "total_items": 4, "stock_value": 0}]}
		self.assertIn("25% of active stock items have projected quantity at or below zero (2 of 8)", risk._operational(_p(operational_risk=o))["headline"])

	def test_early_suppliers_are_not_called_late(self):
		o = {"top_inventory_risk": {"stockout_risk_score": 0, "total_items": 4, "stockout_items": 0}, "supplier_performance": [{"supplier_name": "S", "avg_delay_days": -2}]}
		self.assertIn("deliver early", risk._operational(_p(operational_risk=o))["headline"])


class TestPredictiveAndLedgerBrief(unittest.TestCase):
	def test_no_forecast_means_no_predictive_brief(self):
		self.assertIsNone(risk._predictive(_p(predictive_analytics={"cash_flow_forecast": {"forecast": []}})))

	def test_flagged_customers_make_it_at_least_medium(self):
		a = {"cash_flow_forecast": {"forecast": [{"ds": "2026-12-31", "yhat": 100}]}, "payment_risk_forecast": {"high_risk_customers": [{"customer": "C", "avg_delay_days": 40}]}}
		self.assertEqual(risk._predictive(_p(predictive_analytics=a))["severity"], "medium")

	def test_ledger_with_no_scan_data_has_no_brief_and_a_clean_scan_is_none(self):
		self.assertIsNone(risk._ledger(_p()))
		self.assertEqual(risk._ledger(_p(predictive_analytics={"anomalies": []}))["severity"], "none")

	def test_ledger_severity_is_the_worst_anomaly_and_states_its_basis(self):
		rows = [{"type": "revenue_spike", "description": "A", "severity": "medium"}, {"type": "expense_spike", "description": "B", "severity": "high"}]
		b = risk._ledger(_p(predictive_analytics={"anomalies": rows}))
		self.assertEqual(b["severity"], "high")
		self.assertIn("last 7 invoicing days", b["headline"])


class TestBriefsAssembly(unittest.TestCase):
	def test_an_empty_payload_gives_no_briefs_and_no_exception(self):
		self.assertEqual(risk.briefs({}), {})


if __name__ == "__main__":
	unittest.main()
