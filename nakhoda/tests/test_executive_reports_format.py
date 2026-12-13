"""E5. Report narrative money uses the dashboards' own currency format, and every figure in the
narrative comes from the report data it was given (nothing invented, nothing defaulted to a number).

Pure: no site needed.
"""

import re
import unittest
from pathlib import Path

from nakhoda.intelligence.reports import executive_reports
from nakhoda.intelligence.reports.executive_reports import ExecutiveReports

FIGURE = 1234567.0


def _reports(currency: str) -> ExecutiveReports:
	r = object.__new__(ExecutiveReports)
	r.currency = currency
	return r


def self_doc() -> str:
	return ExecutiveReports._money.__doc__ or ""


def _data(revenue=FIGURE, burn=FIGURE, profit=FIGURE):
	return {
		"sales": {"summary": {"total_revenue": revenue, "revenue_growth_rate": 3}},
		"financial": {"cash_flow": {"net_burn_rate": burn}, "overview": {"ytd_profit": profit, "net_margin": 5.0}},
		"executive": {"business_health_score": {"overall_score": 60}},
	}


class TestReportMoneyFormat(unittest.TestCase):
	def _texts(self, r: ExecutiveReports, data: dict) -> list[str]:
		trends = r._analyze_weekly_trends(data)
		board = r._generate_board_summary(data)
		return [
			r._generate_daily_executive_summary(data),
			r._generate_weekly_executive_summary(data),
			r._generate_monthly_executive_summary(data),
			*(a["message"] for a in r._identify_daily_alerts(data)),
			*trends["key_trends"],
			*trends["risk_factors"],
			*r._generate_weekly_recommendations(data),
			*r._extract_department_highlights(data).values(),
			board["executive_summary"],
			*board["key_achievements"],
			*board["key_challenges"],
		]

	def test_inr_reads_with_lakh_grouping_and_symbol(self):
		text = " ".join(self._texts(_reports("INR"), _data()))
		self.assertIn("₹12,34,567", text)
		self.assertNotIn("INR 1,234,567", text)

	def test_usd_reads_with_symbol_and_thousands_grouping(self):
		text = " ".join(self._texts(_reports("USD"), _data()))
		self.assertIn("$1,234,567", text)
		self.assertNotIn("USD 1,234,567", text)

	def test_no_narrative_prints_the_old_code_then_number_form(self):
		for currency in ("INR", "USD", "KES"):
			for text in self._texts(_reports(currency), _data()):
				self.assertIsNone(re.search(rf"\b{currency} -?[\d,]+", text), text)

	def test_negative_cash_flow_is_signed_once(self):
		r = _reports("INR")
		alerts = [a["message"] for a in r._identify_daily_alerts(_data())]
		cash = next(m for m in alerts if m.startswith("Negative cash flow"))
		self.assertIn("₹12,34,567", cash)
		self.assertEqual(cash.count("-") + cash.count("\u2212"), 1)

	def test_money_helper_is_the_one_formatter_in_the_module(self):
		source = Path(executive_reports.__file__).read_text()
		self.assertNotIn("self.currency} {", source)
		self.assertIsNone(re.search(r"\{[^}]*:,\.0f\}", source.replace(self_doc(), "")))


class TestReportFiguresComeFromTheData(unittest.TestCase):
	def test_a_missing_figure_is_left_out_not_printed_as_zero(self):
		r = _reports("INR")
		data = {"sales": {"summary": {}}, "financial": {"cash_flow": {}, "overview": {}}, "executive": {}}
		for text in (
			r._generate_daily_executive_summary(data),
			r._generate_weekly_executive_summary(data),
			r._generate_monthly_executive_summary(data),
			r._generate_board_summary(data)["executive_summary"],
		):
			self.assertNotIn("₹0", text)
			self.assertNotIn("Revenue", text.replace("executive report generated", ""))

	def test_the_figure_in_the_text_is_the_figure_in_the_data(self):
		r = _reports("INR")
		for revenue in (1000.0, 250000.0, 98765432.0):
			text = r._generate_daily_executive_summary(_data(revenue=revenue, burn=None))
			self.assertIn(r._money(revenue), text)

	def test_department_highlight_says_so_when_there_is_no_data(self):
		self.assertEqual(
			_reports("INR")._extract_department_highlights({"sales": {}})["sales"],
			"No sales data available",
		)

	def test_marketing_highlight_prints_na_for_an_unmeasured_conversion(self):
		r = _reports("INR")
		for conversion, shown in ((None, "conversion n/a)"), (12.34, "conversion 12.3%)")):
			data = {"marketing": {"lead_metrics": {"total_leads": 5, "conversion_rate": conversion}}}
			self.assertTrue(r._extract_department_highlights(data)["marketing"].endswith(shown))


if __name__ == "__main__":
	unittest.main()
