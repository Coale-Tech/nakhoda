# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Dashboard scoring and ranking must not depend on the row order a query returns.

MariaDB happens to return tied rows in a stable order; DuckDB does not. Each helper below is
fed the same rows in several shuffled orders and must produce one answer, so a tie never
changes which customer lands in which RFM quintile or which row survives a top-N cut.
Pure functions, no site needed.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from unittest.mock import patch


def _customers(n: int = 60):
	"""Rows whose recency, order count and value collide on purpose (ties across quintile edges)."""
	import pandas as pd

	return pd.DataFrame(
		{
			"customer": [f"CUST-{i:03d}" for i in range(n)],
			"recency_days": [(i % 4) * 30 for i in range(n)],
			"order_count": [1 + i % 3 for i in range(n)],
			"historical_clv": [float(100 * (1 + i % 5)) for i in range(n)],
			"customer_name": [f"Customer {i}" for i in range(n)],
			"avg_order_value": [float(50 + i % 2) for i in range(n)],
			"clv_tier": ["Gold" if i % 2 else "Silver" for i in range(n)],
			"health_status": ["Healthy" if i % 3 else "At Risk" for i in range(n)],
		}
	)


def _shuffled(df, seed: int):
	return df.sample(frac=1, random_state=seed).reset_index(drop=True)


class RowOrderIndependence(unittest.TestCase):
	def setUp(self):
		try:
			from nakhoda.intelligence import customer
		except ImportError as e:  # frappe / ibis / pandas absent on a bare interpreter
			self.skipTest(f"customer intelligence needs frappe, ibis and pandas: {e}")
		self.customer = customer
		self.rows = _customers()

	def test_rfm_assignment_ignores_input_order(self):
		base = self.customer._rfm_assign(self.rows.copy()).set_index("customer").sort_index()
		for seed in range(5):
			got = self.customer._rfm_assign(_shuffled(self.rows, seed)).set_index("customer").sort_index()
			self.assertTrue(
				base[["R", "F", "M", "rfm_score", "rfm_segment"]].equals(
					got[["R", "F", "M", "rfm_score", "rfm_segment"]]
				),
				f"RFM changed for shuffle seed {seed}",
			)

	def test_pareto_ignores_input_order(self):
		base = self.customer._pareto_analysis(self.rows.copy())
		for seed in range(5):
			self.assertEqual(
				base,
				self.customer._pareto_analysis(_shuffled(self.rows, seed)),
				f"Pareto changed for shuffle seed {seed}",
			)


class ForecastInputOrder(unittest.TestCase):
	def test_revenue_forecast_ignores_query_row_order(self):
		"""Same-day invoices tie on posting_date; the moving average must still see the same last rows."""
		try:
			import ibis
			import pandas as pd

			from nakhoda.intelligence import risk_intelligence as risk
		except ImportError as e:
			self.skipTest(f"risk intelligence needs frappe, ibis and pandas: {e}")
		rows = pd.DataFrame(
			{
				"name": [f"SINV-{i:03d}" for i in range(40)],
				"docstatus": 1,
				"posting_date": [date.today() - timedelta(days=9 - i // 4) for i in range(40)],
				"base_net_total": [float(10 + (i * 7) % 23) for i in range(40)],
			}
		)

		def forecast(frame):
			with (
				patch.object(risk, "t", lambda _doctype: ibis.memtable(frame)),
				patch.object(risk, "_months_ago", lambda _n: date(2000, 1, 1)),
				patch.object(risk, "company_filter", lambda q, _company: q),
			):
				return risk._forecast_revenue(None)

		base = forecast(rows)
		self.assertEqual(base["status"], "success")
		for seed in range(5):
			self.assertEqual(base, forecast(_shuffled(rows, seed)), f"forecast changed for seed {seed}")


if __name__ == "__main__":
	unittest.main()
