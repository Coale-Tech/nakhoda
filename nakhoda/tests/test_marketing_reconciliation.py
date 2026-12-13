"""M1 to M4 (and the M5 data side). The Marketing and CRM payload adds up to itself.

`TestFillEmptyMonths` is pure. The live class reads the scratch site through the same endpoint the
page calls (read-only) and is skipped when no site is reachable. Run from the bench's `sites`
directory: `NO_PROXY='*' ../env/bin/python -m unittest nakhoda.tests.test_marketing_reconciliation`.
"""

import functools
import os
import unittest

import frappe

from nakhoda.api.intelligence import marketing

SITE = os.environ.get("NAKHODA_TEST_SITE", "nkjn.localhost")
PERIOD = "TTM"


def _connect() -> bool:
	if getattr(frappe, "db", None):
		return True
	try:
		frappe.init(site=SITE, sites_path=os.environ.get("NAKHODA_SITES_PATH", "."))
		frappe.connect()
		frappe.set_user("Administrator")
	except Exception:
		return False
	return True


@functools.lru_cache(maxsize=1)
def _payload() -> dict:
	frappe.set_user("Administrator")
	return marketing.get_marketing_overview(period=PERIOD)["data"]


class TestFillEmptyMonths(unittest.TestCase):
	"""M5, data side: GROUP BY drops months with no leads, so the payload fills them with zero."""

	def test_a_quiet_month_is_zero_not_missing(self):
		rows = [{"month": "2026-01", "leads": 5, "converted": 1}, {"month": "2026-04", "leads": 2, "converted": 0}]
		self.assertEqual(
			[(r["month"], r["leads"], r["converted"]) for r in marketing._fill_empty_months(rows)],
			[("2026-01", 5, 1), ("2026-02", 0, 0), ("2026-03", 0, 0), ("2026-04", 2, 0)],
		)

	def test_crosses_a_year_end(self):
		rows = [{"month": "2025-11", "leads": 1, "converted": 0}, {"month": "2026-02", "leads": 1, "converted": 0}]
		self.assertEqual([r["month"] for r in marketing._fill_empty_months(rows)], ["2025-11", "2025-12", "2026-01", "2026-02"])

	def test_months_after_the_last_lead_are_not_invented(self):
		rows = [{"month": "2026-01", "leads": 5, "converted": 1}, {"month": "2026-02", "leads": 2, "converted": 0}]
		self.assertEqual(marketing._fill_empty_months(rows), rows)

	def test_empty_and_single_month_pass_through(self):
		self.assertEqual(marketing._fill_empty_months([]), [])
		one = [{"month": "2026-01", "leads": 1, "converted": 0}]
		self.assertEqual(marketing._fill_empty_months(one), one)

	def test_real_months_are_kept_untouched(self):
		rows = [{"month": "2026-01", "leads": 5, "converted": 1}, {"month": "2026-03", "leads": 2, "converted": 2}]
		filled = marketing._fill_empty_months(rows)
		self.assertIs(filled[0], rows[0])
		self.assertIs(filled[2], rows[1])


@unittest.skipUnless(_connect(), "needs a site: run from the bench sites dir, or set NAKHODA_TEST_SITE")
class TestMarketingPayloadTies(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.p = _payload()
		cls.k = cls.p["kpis"]

	def test_m1_funnel_never_grows_and_each_step_states_its_rate(self):
		counts = [s["count"] for s in self.p["funnel"]]
		self.assertEqual(counts, sorted(counts, reverse=True))
		self.assertIsNone(self.p["funnel"][0]["conversion_from_prev"])
		for prev, stage in zip(self.p["funnel"], self.p["funnel"][1:]):
			expected = round(stage["count"] / prev["count"] * 100, 1) if prev["count"] else None
			self.assertEqual(stage["conversion_from_prev"], expected, stage["label"])

	def test_m1_funnel_starts_at_the_new_leads(self):
		self.assertEqual(self.p["funnel"][0]["count"], self.k["new_leads"])
		self.assertEqual(self.p["period_comparison"]["current"]["leads"], self.k["new_leads"])

	def test_m2_period_conversion_is_converted_over_leads_created_in_the_period(self):
		ordered = self.p["funnel"][-1]["count"]
		self.assertEqual(self.k["period_conversion_rate"], round(ordered / self.k["new_leads"] * 100, 1))

	def test_m2_all_time_conversion_is_converted_over_all_leads(self):
		self.assertEqual(self.k["lead_conversion_rate"], round(self.k["converted_leads"] / self.k["total_leads"] * 100, 1))

	def test_m2_owner_and_territory_rankings_add_up_to_the_leads_created(self):
		for key in ("owner_performance", "territory_performance"):
			self.assertEqual(sum(r["leads"] for r in self.p[key]), self.k["new_leads"], key)

	def test_owner_ranking_shows_the_full_name_and_keeps_the_user_id(self):
		from nakhoda.intelligence.user_names import full_names

		rows = self.p["owner_performance"]
		names = full_names(r["owner_id"] for r in rows)
		for r in rows:
			self.assertEqual(r["owner"], names[r["owner_id"]])
		self.assertEqual(len({r["owner_id"] for r in rows}), len(rows))
		self.assertEqual(len({r["owner"] for r in rows}), len(rows), "two rows read alike")
		self.assertTrue(any(r["owner"] != r["owner_id"] for r in rows), "no owner resolved to a name")
		self.assertEqual([r["leads"] for r in rows], sorted((r["leads"] for r in rows), reverse=True))

	def test_lead_drill_shows_the_owner_name_and_keeps_the_id(self):
		out = marketing.get_crm_detail("leads", "{}")
		rows = out["rows"]
		self.assertTrue(rows)
		for r in rows:
			if r["lead_owner_id"]:
				self.assertNotEqual(r["lead_owner"], "")
		self.assertTrue(any(r["lead_owner"] != r["lead_owner_id"] for r in rows if r["lead_owner_id"]))

	def test_m3_won_value_is_the_ordered_quotations_in_the_period(self):
		ordered = self.p["funnel"][-1]
		self.assertAlmostEqual(self.k["won_value"], ordered["value"], places=2)
		self.assertEqual(self.k["period_won_count"], ordered["doc_count"])
		self.assertAlmostEqual(sum(r["won_value"] for r in self.p["source_performance"]), self.k["won_value"], places=2)

	def test_m3_win_rate_by_value_is_a_share_not_a_count(self):
		self.assertTrue(0 <= self.k["win_rate_by_value"] <= 100)

	def test_m4_channel_leads_add_up_including_the_unattributed(self):
		sources = [r["source"] for r in self.p["source_performance"]]
		self.assertEqual(len(sources), len(set(sources)))
		self.assertEqual(sum(r["leads"] for r in self.p["source_performance"]), self.k["new_leads"])
		self.assertEqual(sum(r["converted"] for r in self.p["source_performance"]), self.p["funnel"][-1]["count"])

	def test_m4_channel_rates_use_their_own_leads(self):
		for r in self.p["source_performance"]:
			expected = round(r["converted"] / r["leads"] * 100, 1) if r["leads"] else 0
			self.assertEqual(r["conversion_rate"], expected, r["source"])

	def test_m5_months_are_contiguous_and_add_up_to_every_lead(self):
		months = [r["month"] for r in self.p["lead_trend"]]
		self.assertEqual(months, sorted(set(months)))
		for a, b in zip(months, months[1:]):
			y, m = int(a[:4]), int(a[5:])
			self.assertEqual(b, f"{y + 1:04d}-01" if m == 12 else f"{y:04d}-{m + 1:02d}", f"gap after {a}")
		self.assertEqual(sum(r["leads"] for r in self.p["lead_trend"]), self.k["total_leads"])

	def test_deltas_state_their_unit(self):
		for key in self.p["kpi_deltas"]:
			self.assertIn(self.p["kpi_delta_units"][key], ("%", "pp"))


if __name__ == "__main__":
	unittest.main()
