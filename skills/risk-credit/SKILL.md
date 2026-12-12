---
name: risk-credit
description: "Credit risk on receivables: customer risk scores and tiers, receivables aging, overdue days, outstanding balance per customer on the Credit Risk tab. Use when the question mentions credit risk, overdue customers, bad debt, who owes us, risky customers, collections, aging of receivables, or credit limits."
---
# Credit risk (Credit Risk tab)

## Where the data is
Under `risk_intelligence.credit_risk`, INR:
- Counts: `scored_customers` (invoiced in last 12 months), `risk_category_counts` (`Low`, `Medium`, `High`, `Critical`, whole population), `critical_customers`, `high_risk_customers` (High plus Critical), `avg_days_overdue` with `avg_days_overdue_basis`, `total_outstanding` (all open receivables).
- `customer_risk_scores` (top 50 by amount owed; the basis text is in `customer_risk_scores_basis`): `customer`, `customer_name`, `total_invoices`, `total_sales`, `outstanding`, `avg_overdue_days`, `max_overdue_days`, `risk_score`, `risk_category`.
- `aging_analysis` (5 rows): `aging_bucket` (`Current`, `1-30 Days`, `31-60 Days`, `61-90 Days`, `90+ Days`), `invoice_count`, `outstanding_amount`. Buckets are by days past due date.
- `payment_patterns` by invoice month: `total_invoices`, `total_amount`, `outstanding_amount`, `avg_days_overdue`.
- `risk_intelligence.overview.alerts` (customer overdue alerts) and `risk_intelligence.tab_briefs.credit` for the headline.

## What it means
- Customer score = (open balance / 12-month invoiced) x 60 + (avg days overdue on open overdue invoices / 90) x 40, capped at 100. Bands: up to 25 Low, 26-50 Medium, 51-75 High, above 75 Critical.
- A customer whose invoices are mostly unpaid scores at least about 60 even if nothing is due yet, so a freshly invoiced large order can show High. Check `avg_overdue_days` before calling it a default risk.
- `avg_days_overdue` (tab level) is weighted by amount owed on open overdue invoices only. Healthy under 30 days; 31-60 medium; over 60 high.
- `total_outstanding` covers all open invoices; customer rows cover invoices from the last 12 months, so the table can sum to less.
- `payment_patterns[].avg_days_overdue` averages today minus due date over every invoice of the month, paid ones included, so old months read hundreds of days. Do not use it as a collections trend; use `risk_intelligence.cashflow_risk.overdue_days_trend`.
- Concentration: a single customer over 15 percent of receivables is a credit event waiting to happen.
- India: GST on a sale is due on the 20th of the next month (GSTR-3B) whether or not the customer has paid, so overdue receivables also cost output GST in cash. Late receipts also push your own supplier payments past the 45-day MSME limit (see `risk-payables`).

## Reading patterns
- `Current` bucket at zero and everything past due: terms are not being enforced or due dates are set short; check Payment Terms Template on the invoices.
- Critical count small but `outstanding` concentrated in them: a handful of customers carry the risk; rank by amount, not score.
- High score with `max_overdue_days` far above `avg_overdue_days`: one stale invoice drags the customer; settle or dispute it.
- Customers with large balance and recent `payment_patterns` activity: still trading; hold credit rather than stop supply.
- 90+ bucket large: provision and consider legal notice; for GST, check whether a credit note is due before year end.
- Average overdue rising while sales rise: growth is being financed by your balance sheet.
- Overdue customer also a supplier: net the balances by Journal Entry instead of paying cash.

## Drill down
- `Sales Invoice` (customer, name, posting_date, due_date, outstanding_amount, grand_total, status, is_return): group by customer and bucket by due_date.
- `Payment Entry` (party, posting_date, paid_amount, references) and `Payment Ledger Entry` for actual payment behaviour.
- `Customer` (credit_limits child: credit_limit, bypass_credit_limit_check; customer_group, territory).
- `Dunning` and `Payment Request` for chasing history; `Sales Order` (customer, status) for open commitments.

## Answer playbook
- "Who are our riskiest customers?": fetch `credit_risk.customer_risk_scores`; list top five by outstanding with score and max overdue.
- "How much is overdue?": fetch `credit_risk.aging_analysis`; sum buckets other than `Current`, give share of `total_outstanding`.
- "Are collections getting better?": fetch `cashflow_risk.overdue_days_trend`; compare recent mature months; warn the latest months are incomplete.
- "How many customers are high risk?": fetch `credit_risk` counts; High plus Critical of `scored_customers`.
- "What do we do about customer X?": query Sales Invoice for its open invoices and due dates; propose hold, payment plan or dunning.

## Reply shape
Headline: "Rs X is owed, P percent past due; N customers are high or critical". Bullets: top three balances with names, oldest bucket, trend caveat. Under 150 words. One action with owner, for example "Credit controller: send Dunning on the 61+ day invoices of the top three customers".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk-credit")` once for instructions and topic data. Topics: `risk_intelligence.credit_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result. The table shows 50 of the scored customers; say so. Never invent customer names or amounts.
