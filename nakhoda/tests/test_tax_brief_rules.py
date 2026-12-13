"""Tax tab verdicts (T1, T8): severity and wording for normal, empty, unknown and boundary payloads.

Pure functions over fake payloads. An unconfirmed filing is never low, Pending is never called overdue,
and missing data is never read as zero or as "low".
"""

import unittest
from datetime import date
from unittest.mock import patch

from nakhoda.intelligence.tab_briefs import tax


def _filing(status="Compliant", due=3, filed_due=3, overdue=0):
	return {"status": status, "due": due, "filed_due": filed_due, "overdue": overdue}


def _gst_payload(score=90.0, g1=None, g3=None, **extra):
	return {
		"base_currency": "INR",
		"reconciliation_score": {"match_rate_pct": score, "total_count": 10, "matched_count": 9, "unactioned_count": 0} if score is not None else {},
		"itc_health": {},
		"filing_compliance": {"gstr1": g1 or _filing(), "gstr3b": g3 or _filing()},
		**extra,
	}


class TestGstBrief(unittest.TestCase):
	def test_clean_period_is_low(self):
		b = tax._gst(_gst_payload())
		self.assertEqual(b["severity"], "low")
		self.assertIn("90%", b["headline"])

	def test_unconfirmed_filing_is_at_least_medium(self):
		b = tax._gst(_gst_payload(g3=_filing("Unknown", filed_due=2)))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("status not confirmed", [d for d in b["details"] if d["label"] == "Filing"][0]["text"])

	def test_overdue_filing_is_high(self):
		b = tax._gst(_gst_payload(g1=_filing("Overdue", filed_due=1, overdue=2)))
		self.assertEqual(b["severity"], "high")
		self.assertIn("2 overdue", [d for d in b["details"] if d["label"] == "Filing"][0]["text"])

	def test_pending_is_not_called_overdue(self):
		b = tax._gst(_gst_payload(g1=_filing("Pending", filed_due=2, overdue=0)))
		self.assertNotIn("overdue", " ".join(d["text"] for d in b["details"]))
		self.assertNotEqual(b["severity"], "high")

	def test_unfiled_supplier_credit_is_medium_and_high_with_unactioned_rows(self):
		p = _gst_payload()
		p["itc_health"] = {"at_risk_supplier_unfiled": 5000, "at_risk_invoice_count": 2}
		self.assertEqual(tax._gst(p)["severity"], "medium")
		p["reconciliation_score"]["unactioned_count"] = 4
		b = tax._gst(p)
		self.assertEqual(b["severity"], "high")
		self.assertIn("₹5,000", b["headline"])

	def test_unmeasured_match_rate_is_not_zero_or_low(self):
		b = tax._gst(_gst_payload(score=None))
		self.assertIn("not measured", b["headline"])
		self.assertNotIn("0%", b["headline"])
		self.assertEqual(b["severity"], "medium")

	def test_zero_match_rate_is_a_measured_zero(self):
		b = tax._gst(_gst_payload(score=0.0))
		self.assertIn("0%", b["headline"])
		self.assertNotIn("not measured", b["headline"])

	def test_nothing_to_say_without_rate_or_due_returns(self):
		self.assertIsNone(tax._gst({"filing_compliance": {"gstr1": {"due": 0}, "gstr3b": {}}}))
		self.assertIsNone(tax._gst({}))


class TestComplianceBrief(unittest.TestCase):
	def _p(self, *rows, score=70.0):
		return {"compliance_score": score, "base_currency": "INR", "compliance_matrix": list(rows)}

	def test_empty_or_unscored_is_no_brief(self):
		self.assertIsNone(tax._compliance(self._p()))
		self.assertIsNone(tax._compliance(self._p({"area": "GST", "status": "Healthy"}, score=None)))

	def test_all_clear_is_low(self):
		b = tax._compliance(self._p({"area": "GST", "status": "Healthy"}, {"area": "TDS", "status": "On Track"}))
		self.assertEqual(b["severity"], "low")
		self.assertIn("70%", b["headline"])

	def test_unknown_area_is_at_least_medium_and_named(self):
		b = tax._compliance(self._p({"area": "GST", "status": "Unknown"}, {"area": "TDS", "status": "On Track"}))
		self.assertEqual(b["severity"], "medium")
		self.assertIn("GST status is not confirmed", b["headline"])

	def test_overdue_is_high_and_at_risk_is_medium(self):
		self.assertEqual(tax._compliance(self._p({"area": "GST", "status": "Overdue"}))["severity"], "high")
		self.assertEqual(tax._compliance(self._p({"area": "ITC", "status": "At Risk"}))["severity"], "medium")

	def test_no_activity_is_stated_not_scored_as_healthy(self):
		b = tax._compliance(self._p({"area": "Customs", "status": "No Activity"}))
		self.assertEqual(b["severity"], "low")
		self.assertIn("Customs has no activity", b["headline"])

	def test_flagged_area_without_action_gets_an_action_ranked_by_exposure(self):
		b = tax._compliance(self._p(
			{"area": "ITC", "status": "At Risk", "exposure": 100, "open_actions": 0},
			{"area": "GST", "status": "At Risk", "exposure": 900, "open_actions": 0},
			{"area": "TDS", "status": "At Risk", "exposure": 50, "open_actions": 2},
		))
		self.assertEqual([a["title"] for a in b["actions"]], ["Open an action for GST", "Open an action for ITC"])


class TestTdsBrief(unittest.TestCase):
	def test_nothing_deducted_and_no_gap_is_no_brief(self):
		self.assertIsNone(tax._tds({"tds_summary": {"total_payable": 0}, "rcm_summary": {"available": True, "gap": 0}}))
		self.assertIsNone(tax._tds({}))

	def test_unavailable_rcm_is_not_read_as_a_gap(self):
		self.assertIsNone(tax._tds({"rcm_summary": {"available": False, "gap": 500}}))

	def test_rcm_gap_is_medium(self):
		b = tax._tds({"base_currency": "INR", "rcm_summary": {"available": True, "gap": 100, "books": {"tax": 300}, "portal": {"tax": 200}}})
		self.assertEqual(b["severity"], "medium")
		self.assertIn("₹100", b["headline"])

	def test_overdue_tds_deposit_is_high_with_an_action(self):
		p = {
			"base_currency": "INR",
			"tds_summary": {"total_payable": 1000, "receivable": 100, "net_position": -900},
			"tax_cash_outlook": {"tds_periods": [
				{"amount": 400, "overdue": True, "due_date": "2026-09-07"},
				{"amount": 600, "overdue": False, "due_date": "2026-12-07"},
			]},
		}
		b = tax._tds(p)
		self.assertEqual(b["severity"], "high")
		self.assertIn("1 period overdue", b["headline"])
		self.assertEqual(b["actions"][0]["title"], "Deposit overdue TDS")
		self.assertIn("2026-09-07", b["actions"][0]["text"])

	def test_deducted_and_not_late_is_medium(self):
		p = {"tds_summary": {"total_payable": 1000}, "tax_cash_outlook": {"tds_periods": [{"amount": 1000, "overdue": False}]}}
		self.assertEqual(tax._tds(p)["severity"], "medium")


class TestPlanningBrief(unittest.TestCase):
	SCHED = [
		{"label": "1st Instalment", "due_date": "2026-06-15", "cumulative_pct": 15},
		{"label": "2nd Instalment", "due_date": "2026-09-15", "cumulative_pct": 45},
	]

	def test_no_schedule_is_no_brief(self):
		self.assertIsNone(tax._planning({}))

	def test_boundary_due_today_is_next_not_passed(self):
		with patch.object(tax, "_today", return_value=date(2026, 9, 15)):
			b = tax._planning({"advance_tax_schedule": self.SCHED})
		self.assertIn("1 of 2 advance tax instalments have passed", b["headline"])
		self.assertIn("Next is the 2nd Instalment", b["headline"])
		self.assertIn("0 days", b["headline"])

	def test_all_passed_names_no_next(self):
		with patch.object(tax, "_today", return_value=date(2027, 1, 1)):
			b = tax._planning({"advance_tax_schedule": self.SCHED})
		self.assertNotIn("Next is", b["headline"])
		self.assertNotIn("actions", b)

	def test_none_passed_is_low(self):
		with patch.object(tax, "_today", return_value=date(2026, 1, 1)):
			self.assertEqual(tax._planning({"advance_tax_schedule": self.SCHED})["severity"], "low")


class TestActionsLegalCustoms(unittest.TestCase):
	def test_action_queue_unavailable_or_empty_is_no_brief(self):
		self.assertIsNone(tax._actions({}))
		self.assertIsNone(tax._actions({"action_queue": {"available": False, "summary": {"open": 1}}}))
		self.assertIsNone(tax._actions({"action_queue": {"available": True, "summary": {}}}))

	def test_overdue_queue_is_high_and_states_how_late(self):
		aq = {
			"available": True,
			"summary": {"open": 2, "exposure": 1000, "overdue": 1, "unassigned": 0},
			"rows": [
				{"area": "gst", "priority": "High", "status": "Open", "age_days": 9, "due_date": "2026-11-01", "exposure": 1000, "overdue": True, "due_in_days": -12},
				{"area": "tds", "priority": "Low", "status": "Open", "age_days": 1, "due_date": "2027-01-01", "exposure": 0, "overdue": False, "due_in_days": 30},
			],
		}
		b = tax._actions({"base_currency": "INR", "action_queue": aq})
		self.assertEqual(b["severity"], "high")
		self.assertIn("by up to 12 days", b["headline"])

	def test_open_and_not_late_is_medium_and_empty_queue_is_low(self):
		mk = lambda s: {"action_queue": {"available": True, "summary": s, "rows": []}}  # noqa: E731
		self.assertEqual(tax._actions(mk({"open": 3, "exposure": 5, "overdue": 0}))["severity"], "medium")
		self.assertEqual(tax._actions(mk({"open": 0, "exposure": 0, "overdue": 0}))["severity"], "low")

	def test_flagged_area_without_action_makes_the_queue_high(self):
		p = {
			"action_queue": {"available": True, "summary": {"open": 0, "exposure": 0, "overdue": 0}, "rows": []},
			"compliance_matrix": [{"area": "GST", "status": "At Risk", "open_actions": 0}],
		}
		b = tax._actions(p)
		self.assertEqual(b["severity"], "high")
		self.assertIn("GST is flagged with no action", b["headline"])

	def test_legal_register(self):
		self.assertIsNone(tax._legal({}))
		self.assertIsNone(tax._legal({"legal_register": {"available": False}}))
		empty = tax._legal({"legal_register": {"available": True, "summary": {"open": 0, "exposure": 0}}})
		self.assertEqual(empty["severity"], "none")
		self.assertIn("0 legal matters open", empty["headline"])
		self.assertEqual(tax._legal({"legal_register": {"available": True, "summary": {"open": 2, "exposure": 5}}})["severity"], "medium")
		late = tax._legal({"legal_register": {"available": True, "summary": {"open": 2, "exposure": 5, "overdue": 1}}})
		self.assertEqual(late["severity"], "high")
		self.assertEqual(late["actions"][0]["title"], "Resolve overdue legal matters")

	def test_customs(self):
		self.assertIsNone(tax._customs({}))
		self.assertEqual(tax._customs({"customs_summary": {"available": True, "documents": 0}})["severity"], "none")
		b = tax._customs({"customs_summary": {"available": True, "documents": 1, "unreconciled": 1}})
		self.assertEqual(b["severity"], "medium")
		self.assertIn("1 Bill of Entry recorded", b["headline"])


class TestBriefsAssembly(unittest.TestCase):
	def test_empty_payload_has_no_briefs_and_nothing_raises(self):
		self.assertEqual(tax.briefs({}), {})

	def test_only_tabs_with_a_verdict_are_returned(self):
		out = tax.briefs({"legal_register": {"available": True, "summary": {"open": 0}}})
		self.assertEqual(list(out), ["legal"])


if __name__ == "__main__":
	unittest.main()
