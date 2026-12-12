---
name: risk-cashflow
description: "Cash flow risk: liquid cash versus fixed deposits, runway in months, working capital ratio, receivables and payables exposure trend, overdue-days trend, customer concentration and the 30-day cash forecast on the Cash Flow Risk tab. Use when the question mentions cash risk, runway, liquidity, overdrawn bank, working capital, can we pay, cash forecast, or customer concentration."
---
# Cash flow risk (Cash Flow Risk tab)

## Where the data is
Under `risk_intelligence.cashflow_risk`, INR:
- `cash_risk`: `severity`, `liquid_cash`, `fd_balance`, `total_cash`, `runway_months`, `runway_basis`.
- `liquid_cash_position` (bank + cash accounts, fixed deposits excluded), `current_cash_position` (total including fixed deposits), with `liquid_cash_basis` and `current_cash_basis`.
- `working_capital_ratio`, `current_working_capital`, `cashflow_score` (the component score on the Overview), `total_receivables`, `total_payables`, `net_exposure` (receivables minus payables).
- `exposure_trend` (12 month-ends): `period`, `receivables`, `payables` from the general ledger balance at that month end.
- `overdue_days_trend`: `period`, `avg_days_overdue`, `monthly_sales`, `month_end_outstanding` per invoice month.
- `customer_concentration` (top 10): `customer_name`, `revenue`, `revenue_share`; `top_customer_share`.
- `cash_forecast`: `forecast` (30 days of `ds`, `yhat`, `yhat_lower`, `yhat_upper`), `total_cash`, `liquid_cash`, `fd_balance`, `ending_total_cash`, `ending_liquid_cash`, `model_performance` (method, data_points, trend). `status` may be `insufficient_data` (under 7 days of cash movement).
- `risk_intelligence.tab_briefs.cashflow` for the headline.
Duplicates also under `cash_position` and `net_working_capital` (aliases).

## What it means
- Liquid cash is what can be spent now. Fixed deposits are cash on the books but locked until maturity; the forecast starts from total cash, so read `ending_liquid_cash` for real spendable cash.
- Runway = liquid cash / average monthly Purchase Invoice total over 6 months. 0 when cash is zero or negative; 12 when there is no spend. Severity: liquid cash at or below 0 critical; under 3 months critical; 3-6 high; 6-12 medium; 12 or more none.
- Cash flow score = 70 percent runway risk + 30 percent DSO risk (see `risk`). A negative balance on a bank account can be a bank overdraft or an unreconciled account; check the account.
- Working capital = receivables + cash + bank + stock accounts less payables + tax accounts. Ratio 1.2-2.0 healthy; under 1.0 stress; over 3 idle assets. A ratio of 1.9 with negative liquid cash means the assets are stock and old debtors, not cash.
- `overdue_days_trend`: days late per invoice (settled by paid date, open by today). Recent months are incomplete, so they look better than they are. `month_end_outstanding` is what is open today for invoices of that month.
- Concentration: top customer over 20 percent or top 3 over 40 percent is high dependency.
- Forecast: today's balance plus the average daily net cash movement of the last 30 days, trended by the last 7 days; band is 15 percent of the movement. It does not know about GST on the 20th, TDS on the 7th, payroll, or the advance tax instalment on 15 December, 15 March, 15 June and 15 September.

## Reading patterns
- Total cash healthy, liquid cash negative: the business relies on fixed deposits; decide on FD break or overdraft before supplier payments stall.
- Exposure: receivables above payables with both aging: net exposure small but gross is large; late receipts and late payments offset each other.
- Receivables rising while sales flat: collections slowing; read `risk-credit`.
- Payables rising faster than receivables: you are financing yourself from suppliers; check `risk-payables` for MSME and ITC exposure.
- Forecast trend negative with low liquid cash: expect an overdraft inside 30 days.
- Concentration plus one customer overdue: a single late payer can break cash; escalate.
- Overdue-days trend improving for old months only: that is maturity, not better collection.

## Drill down
- `GL Entry` (account, account_type, debit, credit, posting_date) with `Account` (account_type Bank, Cash; names beginning Fixed Deposit): balances by account and month.
- `Bank Transaction` (bank_account, date, deposit, withdrawal, status) for unreconciled movement.
- `Sales Invoice` (customer, outstanding_amount, due_date) and `Purchase Invoice` (supplier, outstanding_amount, due_date): who pays and who is owed in the next 30 days.
- `Payment Entry` (payment_type, posting_date, paid_amount) for recent cash in and out.
- `Journal Entry` for GST, TDS and advance tax payments.

## Answer playbook
- "Can we pay our bills?": fetch `cashflow_risk.cash_risk`; give liquid cash, runway and severity; state that fixed deposits are excluded.
- "What is our cash forecast?": fetch `cashflow_risk.cash_forecast`; give today, the 30-day ending total and liquid cash, the method, and the caveat on known outflows.
- "Are we exposed to one customer?": fetch `cashflow_risk.customer_concentration`; top customer and top three shares.
- "Is working capital ok?": fetch `cashflow_risk`; ratio and amount, then split cash against receivables.
- "Is the exposure improving?": fetch `cashflow_risk.exposure_trend`; compare the latest month with 6 months ago for receivables and payables.

## Reply shape
Headline: "Liquid cash is Rs X (runway Y months, severity); total cash incl. deposits Rs Z". Bullets: forecast end liquid cash, working capital ratio, concentration or exposure. Under 150 words. One action with owner, for example "CFO: arrange a working capital line or break a fixed deposit, and collect the top three overdue invoices this week".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk-cashflow")` once for instructions and topic data. Topics: `risk_intelligence.cashflow_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result. Say which cash basis (liquid or total) every figure uses. Never invent balances or dates.
