"""Calendar-window stock valuation, open overdue risk and net revenue forecasts."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

import ibis
import pandas as pd

from nakhoda.intelligence import ibis_source, risk_intelligence as risk, shared_metrics


TODAY = date(2026, 12, 9)


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 9)


class TestDashboardStockRiskRepairs(unittest.TestCase):
    def setUp(self):
        self.backend = ibis.duckdb.connect()
        self.addCleanup(self.backend.disconnect)

    def table(self, name, rows):
        self.n = getattr(self, "n", 0) + 1
        return self.backend.create_table(f"{name}_{self.n}", pd.DataFrame(rows))

    def turnover(self, movements, start=date(2026, 1, 1), end=date(2026, 1, 10)):
        sle = self.table("sle", [
            {"item_code": "A", "company": "Co", "is_cancelled": 0,
             "voucher_type": "Purchase Receipt", **row}
            for row in movements
        ])
        item = self.table("item", [{"name": "A", "item_group": "Stock"}])
        with (
            patch.object(ibis_source, "t", side_effect=lambda name: {"Stock Ledger Entry": sle, "Item": item}[name]),
            patch.object(ibis_source, "default_company", return_value="Co"),
        ):
            return shared_metrics.inventory_turnover(start, end, (end - start).days if start else 365)

    def test_turnover_uses_daily_average_including_mid_period_change(self):
        result = self.turnover([
            {"posting_date": date(2025, 12, 31), "stock_value_difference": 100.0},
            {"posting_date": date(2026, 1, 6), "stock_value_difference": 100.0},
            {"posting_date": date(2026, 1, 10), "stock_value_difference": -50.0, "voucher_type": "Sales Invoice"},
            {"posting_date": date(2026, 1, 11), "stock_value_difference": 9000.0},
            {"posting_date": date(2026, 1, 5), "stock_value_difference": 9000.0, "is_cancelled": 1},
            {"posting_date": date(2026, 1, 5), "stock_value_difference": 9000.0, "company": "Other"},
        ])
        self.assertEqual(result["average_inventory"], 145.0)
        self.assertEqual(result["current_inventory"], 150.0)
        self.assertEqual(result["cogs"], 50.0)
        self.assertAlmostEqual(result["turnover_ratio"], 50 / 145 * 365 / 10)
        self.assertAlmostEqual(result["days_sales_inventory"], 145 / 50 * 10)
        self.assertEqual(result["by_item_group"][0]["average_inventory"], 145.0)

    def test_no_positive_valuation_does_not_fabricate_turns(self):
        for value in (0.0, -100.0):
            with self.subTest(value=value):
                result = self.turnover([{"posting_date": date(2025, 12, 31), "stock_value_difference": value}])
                self.assertIsNone(result["turnover_ratio"])
                self.assertIsNone(result["days_sales_inventory"])
        result = self.turnover([{"posting_date": date(2027, 1, 1), "stock_value_difference": 100.0}])
        self.assertIsNone(result["turnover_ratio"])
        self.assertIsNone(result["days_sales_inventory"])

    def test_no_cogs_is_zero_turnover_but_not_zero_days_in_stock(self):
        result = self.turnover([{"posting_date": date(2025, 12, 31), "stock_value_difference": 100.0}])
        self.assertEqual(result["turnover_ratio"], 0.0)
        self.assertIsNone(result["days_sales_inventory"])

    def test_all_time_window_starts_at_first_valuation(self):
        result = self.turnover([
            {"posting_date": date(2026, 1, 1), "stock_value_difference": 100.0},
            {"posting_date": date(2026, 1, 10), "stock_value_difference": -50.0, "voucher_type": "Sales Invoice"},
        ], start=None)
        self.assertEqual(result["window_days"], 10)
        self.assertEqual(result["average_inventory"], 95.0)
        self.assertAlmostEqual(result["turnover_ratio"], 50 / 95 * 365 / 10)

    def invoice_rows(self):
        return [
            {"name": str(i), "company": "Co", "docstatus": 1, "posting_date": TODAY - timedelta(days=20),
             "customer": party, "supplier": party, "grand_total": 100.0, "outstanding_amount": outstanding,
             "due_date": due}
            for i, (party, outstanding, due) in enumerate([
                ("Open", 100.0, TODAY - timedelta(days=10)),
                ("Open", 0.0, TODAY - timedelta(days=100)),
                ("Open", 100.0, TODAY + timedelta(days=5)),
                ("Open", -100.0, TODAY - timedelta(days=60)),
                ("Current", 100.0, TODAY + timedelta(days=5)),
                ("Current", 100.0, TODAY),
                ("Current", 100.0, None),
                ("Settled", 0.0, TODAY - timedelta(days=50)),
            ])
        ]

    def test_customer_supplier_and_monthly_overdue_exclude_settled_and_not_due(self):
        invoices = self.table("invoices", self.invoice_rows())
        with (
            patch.object(risk, "t", return_value=invoices),
            patch.object(risk, "datetime", Clock),
            patch.object(risk, "_months_ago", return_value=date(2025, 12, 9)),
            patch.object(risk, "_display_names", return_value={}),
            patch.object(risk, "open_balance_stats", return_value={"total": 300.0, "avg_days_overdue": 10.0}),
            patch.object(risk, "_aging_buckets", return_value=[]),
            patch.object(risk, "_aging_buckets_payables", return_value=[]),
        ):
            customers = risk._score_customers("Co")
            suppliers = risk._analyze_payables_risk("Co")["supplier_risk_scores"]
            monthly = risk._analyze_credit_risk("Co", customers)["payment_patterns"]
            trend = risk._overdue_days_trend("Co")
        for rows, key in ((customers, "customer"), (suppliers, "supplier")):
            by_party = {r[key]: r for r in rows}
            self.assertEqual(by_party["Open"]["avg_overdue_days"], 10.0)
            self.assertEqual(by_party["Open"]["max_overdue_days"], 10)
            self.assertEqual(by_party["Open"]["outstanding"], 200.0)
            for name in ("Current", "Settled"):
                self.assertEqual(by_party[name]["avg_overdue_days"], 0.0)
                self.assertEqual(by_party[name]["max_overdue_days"], 0)
                self.assertTrue(0 <= by_party[name]["risk_score"] <= 100)
        self.assertEqual(monthly[0]["avg_days_overdue"], 10.0)
        self.assertEqual(trend[0]["avg_days_overdue"], monthly[0]["avg_days_overdue"])

    def test_capped_lists_carry_the_true_party_count(self):
        # 3 suppliers / customers are on the books; the tables cap at 50 and 10, so the count is a separate key.
        invoices = self.table("invoices", [dict(r, base_net_total=100.0, customer_name=r["customer"]) for r in self.invoice_rows()])
        with (
            patch.object(risk, "t", return_value=invoices),
            patch.object(risk, "datetime", Clock),
            patch.object(risk, "_months_ago", return_value=date(2025, 12, 9)),
            patch.object(risk, "_display_names", return_value={}),
            patch.object(risk, "open_balance_stats", return_value={"total": 300.0, "avg_days_overdue": 10.0}),
            patch.object(risk, "_aging_buckets_payables", return_value=[]),
        ):
            payables = risk._analyze_payables_risk("Co")
            billed = risk._customers_billed("Co")
        self.assertEqual(payables["supplier_risk_scores_total"], 3)
        self.assertEqual(billed, 3)

    def test_month_with_no_overdue_invoice_has_no_measured_lateness(self):
        invoices = self.table("invoices", [r for r in self.invoice_rows() if r["customer"] != "Open"])
        with (
            patch.object(risk, "t", return_value=invoices),
            patch.object(risk, "datetime", Clock),
            patch.object(risk, "_months_ago", return_value=date(2025, 12, 9)),
        ):
            self.assertIsNone(risk._overdue_days_trend("Co")[0]["avg_days_overdue"])

    def forecast(self, rows):
        inv = self.table("revenue", [
            {"company": "Co", "docstatus": 1, "grand_total": 9000.0, **row}
            for row in rows
        ])
        with patch.object(risk, "t", return_value=inv), patch.object(risk, "datetime", Clock):
            return risk._forecast_revenue("Co")

    def test_forecast_uses_net_base_revenue_per_calendar_day_including_zero_days(self):
        rows = [
            {"posting_date": TODAY - timedelta(days=offset), "base_net_total": amount}
            for offset, amount in ((29, 300.0), (10, 100.0), (10, 200.0), (1, -60.0))
        ]
        rows += [
            {"posting_date": TODAY - timedelta(days=30), "base_net_total": 90000.0},
            {"posting_date": TODAY + timedelta(days=1), "base_net_total": 90000.0},
            {"posting_date": TODAY, "base_net_total": 90000.0, "docstatus": 0},
            {"posting_date": TODAY, "base_net_total": 90000.0, "company": "Other"},
        ]
        result = self.forecast(rows)
        self.assertEqual(result["status"], "success")
        recent, weekly = 540 / 30, -60 / 7
        trend = (weekly - recent) / recent
        self.assertEqual(result["forecast"][0]["yhat"], round(recent * (1 + trend / 30), 2))
        self.assertEqual(result["forecast"][0]["ds"], "2026-12-10")
        self.assertEqual(result["model_performance"]["data_points"], 30)

    def test_forecast_no_trailing_data_is_insufficient_not_stale_projection(self):
        result = self.forecast([{"posting_date": TODAY - timedelta(days=30), "base_net_total": 100.0}])
        self.assertEqual(result["status"], "insufficient_data")
        self.assertNotIn("forecast", result)

    def test_one_active_day_still_averages_over_thirty_calendar_days(self):
        result = self.forecast([{"posting_date": TODAY, "base_net_total": 300.0}])
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["forecast"][0]["yhat"], round(10 * (1 + ((300 / 7 - 10) / 10) / 30), 2))

    def test_negative_net_revenue_keeps_forecast_bounds_ordered(self):
        result = self.forecast([{"posting_date": TODAY - timedelta(days=1), "base_net_total": -300.0}])
        self.assertEqual(result["status"], "success")
        for point in result["forecast"]:
            self.assertLessEqual(point["yhat_lower"], point["yhat"])
            self.assertLessEqual(point["yhat"], point["yhat_upper"])


if __name__ == "__main__":
    unittest.main()
