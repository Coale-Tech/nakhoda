"""Risk dashboard tie-outs on a real site (read-only): the same figure agrees wherever it appears.

Run: bench --site <site> run-tests --module nakhoda.tests.test_risk_reconciliation
"""

import unittest

import frappe


def _connected() -> bool:
	return bool(getattr(frappe, "db", None))


@unittest.skipUnless(_connected(), "needs a site: bench --site <site> run-tests --module nakhoda.tests.test_risk_reconciliation")
class TestRiskReconciliation(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		frappe.set_user("Administrator")
		from nakhoda.api.intelligence.risk import risk_intelligence

		cls.p = risk_intelligence()
		cls.ov = cls.p["overview"]
		cls.bands = cls.ov["risk_bands"]

	def _category(self, score):
		for k in ("low", "medium", "high", "critical"):
			if score <= self.bands[k]["max"]:
				return k.capitalize()
		return "Critical"

	def test_K1_overall_score_is_the_weighted_sum_and_its_band(self):
		comps = self.ov["risk_components"]
		self.assertAlmostEqual(sum(c["score"] * c["weight_pct"] / 100 for c in comps.values()), self.ov["aggregate_risk_score"], delta=0.2)
		self.assertEqual(sum(c["weight_pct"] for c in comps.values()), 100)
		self.assertEqual(self._category(self.ov["aggregate_risk_score"]), self.ov["aggregate_risk_category"])

	def test_K1_every_component_category_is_the_band_of_its_score(self):
		for name, c in self.ov["risk_components"].items():
			self.assertEqual(self._category(c["score"]), c["category"], name)
			self.assertTrue(0 <= c["score"] <= 100, name)

	def test_K1_component_contributions_add_to_the_overall_score(self):
		self.assertAlmostEqual(sum(c["contribution"] for c in self.ov["risk_components"].values()), self.ov["aggregate_risk_score"], delta=0.3)

	def test_K3_register_score_is_likelihood_times_impact_and_category_its_band(self):
		for r in self.ov["risk_matrix"]:
			self.assertAlmostEqual(r["risk_score"], r["probability"] * r["impact"] / 100, delta=0.1, msg=r["name"])
			self.assertEqual(self._category(r["risk_score"]), r["risk_category"], r["name"])

	def test_I1_item_groups_partition_the_stock_items_and_the_brief_quotes_their_totals(self):
		from nakhoda.intelligence.tab_briefs import risk as risk_briefs

		groups = self.p["operational_risk"]["inventory_risks"]
		total = sum(g["total_items"] for g in groups)
		out = sum(g["stockout_items"] for g in groups)
		self.assertEqual(len({g["item_group"] for g in groups}), len(groups))
		self.assertEqual(total, self.ov["total_items"])
		self.assertIn(f"({out:,} of {total:,})", risk_briefs.briefs(self.p)["operational"]["headline"])

	def test_K3_band_limits_are_contiguous_and_cover_0_to_100(self):
		order = [self.bands[k] for k in ("low", "medium", "high", "critical")]
		self.assertEqual(order[0]["min"], 0)
		self.assertEqual(order[-1]["max"], 100)
		for a, b in zip(order, order[1:]):
			self.assertEqual(b["min"], a["max"] + 1)

	def test_K5_high_risk_counts_are_high_plus_critical_over_the_scored_population(self):
		cr = self.p["credit_risk"]
		counts = cr["risk_category_counts"]
		self.assertEqual(cr["high_risk_customers"], counts["High"] + counts["Critical"])
		self.assertEqual(cr["critical_customers"], counts["Critical"])
		self.assertEqual(sum(counts.values()), cr["scored_customers"])

	def test_K5_payables_high_risk_count_does_not_exceed_the_suppliers_scored(self):
		ap = self.p["payables_risk"]
		self.assertLessEqual(ap["high_risk_suppliers"], self.ov["total_suppliers"])
		listed = sum(1 for s in ap["supplier_risk_scores"] if s["risk_category"] in ("High", "Critical"))
		self.assertGreaterEqual(ap["high_risk_suppliers"], listed)

	def test_K8_aging_buckets_sum_to_the_outstanding_total(self):
		for key, section in (("credit_risk", "total_outstanding"), ("payables_risk", "total_outstanding")):
			s = self.p[key]
			self.assertAlmostEqual(sum(b["outstanding_amount"] for b in s["aging_analysis"]), s[section], delta=1, msg=key)
			self.assertTrue(all(b["outstanding_amount"] >= 0 for b in s["aging_analysis"]), key)

	def test_K8_cashflow_exposure_ties_to_the_aging_totals(self):
		cf = self.p["cashflow_risk"]
		self.assertAlmostEqual(cf["total_receivables"], self.p["credit_risk"]["total_outstanding"], delta=1)
		self.assertAlmostEqual(cf["total_payables"], self.p["payables_risk"]["total_outstanding"], delta=1)
		self.assertAlmostEqual(cf["net_exposure"], cf["total_receivables"] - cf["total_payables"], delta=1)

	def test_F1_cash_is_total_equal_to_liquid_plus_fixed_deposits(self):
		cr = self.p["cashflow_risk"]["cash_risk"]
		self.assertAlmostEqual(cr["total_cash"], cr["liquid_cash"] + cr["fd_balance"], delta=1)
		self.assertAlmostEqual(self.p["cashflow_risk"]["current_cash_position"], cr["total_cash"], delta=1)

	def test_X4_concentration_shares_are_percentages_and_sorted_worst_first(self):
		rows = self.p["cashflow_risk"]["customer_concentration"]
		shares = [r["revenue_share"] for r in rows]
		self.assertEqual(shares, sorted(shares, reverse=True))
		self.assertTrue(all(0 <= s <= 100 for s in shares))
		self.assertEqual(self.p["cashflow_risk"]["top_customer_share"], shares[0])

	def test_X4_unmeasured_items_are_null_not_zero(self):
		pr = self.p["operational_risk"]["process_risks"]
		self.assertIsNone(pr["system_downtime_incidents"])

	def test_X8_ranked_tables_say_how_many_of_how_many(self):
		cr = self.p["credit_risk"]
		self.assertIn(f"of {cr['scored_customers']}", cr["customer_risk_scores_basis"])
		self.assertLessEqual(len(cr["customer_risk_scores"]), cr["scored_customers"])
		scores = [r["outstanding"] for r in cr["customer_risk_scores"]]
		self.assertEqual(scores, sorted(scores, reverse=True))

	def test_K6_ledger_scan_basis_names_the_window_the_code_uses(self):
		self.assertIn("7", self.p["predictive_analytics"]["anomalies_basis"])

	def test_X10_payload_carries_currency_and_a_generation_time(self):
		self.assertTrue(self.p["base_currency"])
		self.assertTrue(self.p["generated_at"])

	def test_X2_every_brief_has_a_known_severity_and_a_sentence(self):
		for tab, b in self.p["tab_briefs"].items():
			self.assertIn(b["severity"], ("none", "low", "medium", "high", "critical"), tab)
			self.assertTrue(b["headline"].endswith("."), tab)
			self.assertNotIn("—", b["headline"], tab)


if __name__ == "__main__":
	unittest.main()
