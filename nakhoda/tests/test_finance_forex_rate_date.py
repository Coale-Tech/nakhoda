"""F8: forex revaluation uses the stated rate, and a currency with no rate is unmeasured, not a zero gain."""

import unittest

from nakhoda.intelligence.financial_intelligence import _current_base_total, _revalue


def _row(currency, foreign, base):
	return {"currency": currency, "outstanding_foreign": foreign, "outstanding_base": base, "avg_rate": base / foreign}


class TestRevalue(unittest.TestCase):
	def test_gain_is_current_value_less_booked_value_with_the_rate_date(self):
		rows = [_row("USD", 100.0, 8000.0)]  # booked at 80
		base, gain = _revalue(rows, {"USD": 83.0}, {"USD": "2026-12-10"})
		self.assertEqual(base, 8000.0)
		self.assertAlmostEqual(gain, 300.0)
		self.assertEqual(rows[0]["current_rate"], 83.0)
		self.assertEqual(rows[0]["rate_date"], "2026-12-10")
		self.assertAlmostEqual(rows[0]["current_value"], 8300.0)
		self.assertAlmostEqual(rows[0]["unrealized_gain_loss"], 300.0)

	def test_a_receivable_losing_value_is_negative(self):
		rows = [_row("EUR", 10.0, 1000.0)]
		self.assertAlmostEqual(_revalue(rows, {"EUR": 95.0}, {"EUR": "2026-12-01"})[1], -50.0)

	def test_currency_without_a_rate_is_unmeasured(self):
		rows = [_row("USD", 100.0, 8000.0), _row("JPY", 1000.0, 600.0)]
		base, gain = _revalue(rows, {"USD": 83.0}, {"USD": "2026-12-10"})
		jpy = rows[1]
		self.assertIsNone(jpy["current_rate"])
		self.assertIsNone(jpy["rate_date"])
		self.assertIsNone(jpy["current_value"])
		self.assertIsNone(jpy["unrealized_gain_loss"])
		self.assertAlmostEqual(gain, 300.0)  # JPY adds nothing, rather than a made-up figure
		self.assertEqual(base, 8600.0)  # still counted at its booked value

	def test_exposure_totals_use_the_current_rate_not_the_invoice_rate(self):
		rec, pay = [_row("USD", 100.0, 8000.0)], [_row("USD", 40.0, 3200.0)]  # booked at 80
		rates, dates = {"USD": 83.0}, {"USD": "2026-12-10"}
		_revalue(rec, rates, dates)
		_revalue(pay, rates, dates)
		self.assertAlmostEqual(_current_base_total(rec), 8300.0)
		self.assertAlmostEqual(_current_base_total(rec) - _current_base_total(pay), 60.0 * 83.0)  # not 60 x 80

	def test_current_total_skips_unrated_currencies_and_is_none_when_nothing_is_rated(self):
		rows = [_row("USD", 100.0, 8000.0), _row("JPY", 1000.0, 600.0)]
		_revalue(rows, {"USD": 83.0}, {"USD": "2026-12-10"})
		self.assertAlmostEqual(_current_base_total(rows), 8300.0)
		unrated = [_row("JPY", 1000.0, 600.0)]
		_revalue(unrated, {}, {})
		self.assertIsNone(_current_base_total(unrated))
		self.assertEqual(_current_base_total([]), 0.0)

	def test_no_rows(self):
		self.assertEqual(_revalue([], {}, {}), (0.0, 0.0))


if __name__ == "__main__":
	unittest.main()
