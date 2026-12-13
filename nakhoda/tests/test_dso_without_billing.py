"""DSO with receivables open but no billing in the window is unmeasured (None), not 0 days."""

import unittest

from nakhoda.intelligence.sales_intelligence import no_billing_dso
from nakhoda.intelligence.tab_briefs import revenue


class TestDsoWithoutBilling(unittest.TestCase):
	def test_open_receivables_without_billing_is_unmeasured(self):
		self.assertIsNone(no_billing_dso(12500.0))

	def test_no_receivables_stays_zero(self):
		self.assertEqual(no_billing_dso(0), 0)
		self.assertEqual(no_billing_dso(0.0), 0)

	def test_brief_stays_silent_for_unmeasured_dso(self):
		payload = {
			"payment_mix": {"credit_ratio": 0, "cash_ratio": 0, "daily_mix": []},
			"fulfillment": {"dso": None, "total_receivables": 12500.0, "avg_daily_sales": 0},
		}
		self.assertIsNone(revenue._rev_payment(payload, "USD"))
