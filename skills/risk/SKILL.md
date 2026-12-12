---
name: risk
description: "Overview of the Risk dashboard: aggregate risk score, the four weighted components (credit, cash flow, operational, compliance), top alerts, the risk matrix, and which tab to open. Use when the question is a general one about overall risk, the biggest exposure, what is driving the score, or when routing to credit, payables, cash flow, operational, compliance, predictive or ledger risk."
---
# Risk overview (Overview tab)

## Where the data is
Payload root is `risk_intelligence`; money is base currency INR.
- `risk_intelligence.overview`: `aggregate_risk_score`, `aggregate_risk_category`, `risk_verdict` (names the driver component), `total_customers` (enabled), `customers_active` (invoiced in the last 12 months, the ones scored), `total_suppliers`, `total_items` (active stock SKUs).
- `risk_intelligence.overview.risk_components.<credit_risk|cashflow_risk|operational_risk|compliance_risk>`: `score` (0-100, higher is worse), `category`.
- `risk_intelligence.overview.alerts` (up to 10): `type`, `severity`, `customer`, `title`, `description`, `action`, `amount` (null when not money), `overdue_days`.
- `risk_intelligence.overview.risk_matrix` (6 rows, worst first): `name`, `probability`, `impact`, `category`, `risk_score`, `risk_category`.
- `risk_intelligence.tab_briefs.<credit|payables|cashflow|operational|compliance|predictive|ledger>`: server-built `severity`, `headline`, `details`, `actions`. Quote the headline, then verify in the tab data.

## What it means
- Aggregate = 0.30 credit + 0.30 cash flow + 0.25 operational + 0.15 compliance. Bands: 0-25 low, 26-50 medium, 51-75 high, above 75 critical.
- Credit score = 60 percent weight on open balance / 12-month sales plus 40 percent on overdue share of the open balance.
- Cash flow score = 70 percent runway risk (100 minus 10 per month of runway, runway from liquid cash) plus 30 percent DSO risk (1.5 x DSO days, capped at 100).
- Operational score = 40 percent stock-out rate + 40 percent top supplier share of purchases + 20 percent cancelled Sales Invoice rate.
- Compliance score = average of incomplete-invoice rate and a GST filing factor (60 per overdue return type, 40 per pending, 25 per untracked; 30 when India Compliance is missing).
- Matrix: probability is a component score (or stock-out rate, top supplier share); impact is a fixed judgement per risk (customer default 90, key supplier failure 80, cash shortage 70, payment delays 60, GST 60, stock-out 40), not measured. Risk score = probability x impact / 100.
- Alerts: top 5 customers with balances more than 60 days past due (`overdue_days` 60 is the cutoff, not the actual age), low liquid cash (under 10 lakh high, under 5 lakh critical), stock-outs above 50 items.
- The weighted contribution, not the raw score, drives `risk_verdict`: 86 on cash flow outweighs 60 on compliance.

## Reading patterns
- Cash flow critical and credit medium: receivables are not the problem; liquid cash is thin or overdrawn. Read `risk-cashflow` and check whether fixed deposits hide the gap.
- Credit high and cash flow high together: collections are feeding the liquidity squeeze; chase the largest overdue balances first.
- Compliance score here differs from `risk_intelligence.compliance_risk.overall_compliance_score`: they use different formulas (average of factors vs 15 points per issue). Quote the source you use and name which one.
- Operational medium driven by stock-outs: link to the Inventory dashboard (`inventory`).
- All alerts are customer overdue: exposure is concentrated; use `risk-credit` for names and amounts.
- High matrix score with low component score: the impact weight, not data, is lifting it.

## Drill down
- `Sales Invoice` (customer, outstanding_amount, due_date, grand_total, posting_date, docstatus): overdue by customer.
- `Purchase Invoice` (supplier, outstanding_amount, due_date): payables.
- `GL Entry` (account, debit, credit, posting_date, party) with `Account` (account_type Bank, Cash, Receivable, Payable): cash and ledgers.
- `Customer` (credit_limits child: credit_limit), `Supplier`, `GST Return Log` (return_type, return_period, filing_status).

## Answer playbook
- "What is our overall risk?": fetch `risk_intelligence.overview`; give score and band, name the driver from `risk_verdict`, then the two largest weighted components.
- "What is driving it?": fetch `overview.risk_components`; compute score x weight for each and rank.
- "What are the biggest exposures?": fetch `overview.alerts`; list by `amount`, then the worst two matrix rows.
- "Is anything getting worse?": fetch `risk_intelligence.cashflow_risk.exposure_trend` and `predictive_analytics`; say the overview has no history of its own.
- "Where do I start?": rank by severity in `tab_briefs`; open that tab skill.

## Reply shape
Headline: "Overall risk is X (band), driven by component". Then 3-4 bullets (top two components with scores, largest exposure with amount, one early warning). Under 150 words. One action with owner, for example "Finance head: collect the top three overdue balances and defer non-urgent supplier payments".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk")` once for instructions and topic data. Topics: `risk_intelligence.overview`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name missing data as missing. Never invent a score, name or amount.
