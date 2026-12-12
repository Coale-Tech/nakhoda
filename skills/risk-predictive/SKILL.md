---
name: risk-predictive
description: "Predictive risk and ledger anomalies: cash and revenue forecasts, customers likely to pay late, early warnings and unusual invoice days on the Predictive Analytics and Ledger Anomalies tabs. Use when the question mentions forecast, predict, early warning, expected late payers, unusual transactions, anomalies, outliers, or ledger scan."
---
# Predictive analytics and ledger anomalies (Predictive and Ledger tabs)

## Where the data is
Under `risk_intelligence.predictive_analytics`:
- `cash_flow_forecast` (same as `cashflow_risk.cash_forecast`): `forecast` (30 daily points `ds`, `yhat`, bounds), `total_cash`, `liquid_cash`, `fd_balance`, `ending_total_cash`, `ending_liquid_cash`, `model_performance` (`method`, `data_points`, `trend`), `status`.
- `revenue_forecast`: `forecast`, `total_forecasted_revenue`, `model_performance`.
- `payment_risk_forecast`: `high_risk_customers` (top 10: `customer_name`, `avg_delay_days`, `risk_score`, `risk_category`), `average_market_delay`.
- `anomalies` (list, may be empty; `anomalies_label`, `anomalies_basis`): `type` (revenue_anomaly or expense_anomaly), `date`, `description`, `severity`, `amount`.
- `early_warnings`: `type`, `severity`, `title`, `description`, `timeframe`, `amount`.
- `forecast_confidence` (null: no accuracy tracking), `last_model_training`.
- Headlines: `risk_intelligence.tab_briefs.predictive` and `risk_intelligence.tab_briefs.ledger`.
The Ledger tab's full scan (top 50 general-ledger entries by z-score against the whole ledger and each account) runs on request from a separate endpoint and is not in the snapshot; open the tab and run the scan, or query `GL Entry`.

## What it means
- Cash forecast: today's cash plus the average daily net cash movement of the last 30 calendar days, trended by the last 7 days; start is total cash including fixed deposits. It is a moving average, no seasonality, no known future bills or receipts. Use `ending_liquid_cash` for spendable cash.
- Revenue forecast: built on the last 30 invoices (not 30 days) averaged, then projected for 30 days from the date of the last invoice. The total is therefore 30 times an average invoice amount, which can be far from a real month of sales, and the dates start after the last invoice, which may be in the past. Treat it as indicative only; for sales outlook use the Revenue forecast (`revenue-forecasts`).
- `trend` is the last 7 points against the last 30 average; for revenue it compares invoices, not days.
- Payment risk: customers with more than 5 settled invoices in 12 months whose average days from due date to payment exceeds 30; score = delay / 90 x 100. Early payments are negative days, which pull `average_market_delay` down.
- Anomalies: daily sales or purchase invoice totals in the last 7 days that differ more than 2 standard deviations from the mean of the last month's daily totals (medium below 3 deviations, high above). An empty list means none flagged; the scan is not a fraud test.
- Early warnings: a critical cash warning when forecast total cash on day 30 is under 5 lakh (INR 500,000); a medium seasonal warning is added automatically every December to February.
- Insufficient data statuses mean fewer than 7 days of cash movement or fewer than 7 invoices.

## Reading patterns
- Forecast total cash healthy but `ending_liquid_cash` negative: the forecast hides an overdraft behind fixed deposits.
- Forecast trend strongly negative: last week's net outflow is worse than the 30-day average; check big payments in the last 7 days.
- Revenue forecast far below recent monthly sales: artefact of the method; do not report it as a sales collapse.
- Payment-risk customers also in the top overdue list (`risk-credit`): confirmed chronic late payers; set shorter terms or advance payment.
- Anomaly on a month-end day: often batch invoicing; check before alarm.
- Expense anomaly on a day with a large Purchase Invoice: a normal bulk purchase may trigger it; verify in `Purchase Invoice`.
- Seasonal warning only: no data-driven early warnings fired.

## Drill down
- `Sales Invoice` (posting_date, grand_total, customer, docstatus): daily totals; `Purchase Invoice` (posting_date, grand_total, supplier).
- `Payment Entry` (party, posting_date, references) and `Payment Ledger Entry` for days-to-pay by customer.
- `GL Entry` (posting_date, account, debit, credit, voucher_type, voucher_no, party): large or odd entries; group by account and month for the ledger scan.
- `Bank Transaction` for daily cash movement behind the forecast.

## Answer playbook
- "What will cash look like in 30 days?": fetch `predictive_analytics.cash_flow_forecast`; start, end total, end liquid, method and caveat.
- "Who is likely to pay late?": fetch `predictive_analytics.payment_risk_forecast`; names, delay days; compare with overdue list.
- "Any early warnings?": fetch `predictive_analytics.early_warnings`; say whether it is data-driven or the seasonal default.
- "Any unusual transactions?": fetch `predictive_analytics.anomalies`; list with date and amount; if empty, say the daily scan found none and that the ledger scan is a separate, on-request check.
- "What is the revenue forecast?": fetch `predictive_analytics.revenue_forecast`; give it with the invoice-based caveat and point to the Revenue forecast.

## Reply shape
Headline: "30-day forecast: total cash Rs X, liquid cash Rs Y; N early warnings". Bullets: top late-payer risks, anomalies or none, model caveat. Under 150 words. One action with owner, for example "Credit controller: tighten terms for the named late payers; Finance: run the ledger scan".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk-predictive")` once for instructions and topic data. Topics: `risk_intelligence.predictive_analytics`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name an empty anomaly list as empty and `forecast_confidence` as not measured. Never invent a forecast figure.
