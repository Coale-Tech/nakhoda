---
name: sales
description: "Orientation for the whole Sales dashboard: which page and tab holds which figure, how revenue and growth are defined, and how to read the headline numbers. Use when the question is broad (how are sales doing, summarise this dashboard, what should I worry about) or you are unsure which sales or customer skill applies."
---
# Sales dashboard overview

## Where the data is

Call `dashboard_snapshot(dashboard="Sales")`. The payload root is `{sales_intelligence, customer_intelligence}`, one per page.

Revenue page, root `sales_intelligence`:
- Revenue Overview: `sales_intelligence.summary`, `sales_intelligence.revenue_metrics`, `sales_intelligence.comparisons`, `sales_intelligence.dimensions`, `sales_intelligence.fulfillment`, `sales_intelligence.verdict_headline`.
- Cash vs Credit: `sales_intelligence.payment_mix` and `sales_intelligence.fulfillment` (DSO). Skill revenue-payment-mix.
- Sales Reps: `sales_intelligence.sales_reps`. Skill revenue-reps.
- Margins: `sales_intelligence.margins`. Skill revenue-margins.
- Forecasts: `sales_intelligence.forecasts`. Skill revenue-forecasts.
- Attribution: NOT in the snapshot (lead source and quotation funnel load on demand). Skill revenue-attribution, then run_pipeline.

Customers page, root `customer_intelligence`: Customer Overview, Customers, Geography, Cohorts, Patterns, Rankings, Actions. Skills customer, customer-overview, customer-geography, customer-cohorts, customer-patterns, customer-rankings, customer-actions.

Server-written tab summaries, each with `severity`, `headline`, `details`, `actions`:
- `sales_intelligence.tab_briefs` keys `rev-payment`, `rev-reps`, `rev-margins`, `rev-forecasts`.
- `customer_intelligence.tab_briefs` keys `cust-list`, `cust-geography`, `cust-actions`, `cust-cohorts`, `cust-rankings`.
- Quote the headline, then verify it against the figures.

Units and window:
- Currency is `sales_intelligence.base_currency` (INR). `revenue_basis` is `net_of_tax`, so GST is excluded everywhere and revenue will not match the GSTR-1 invoice value.
- Lakh is 1,00,000 and crore is 1,00,00,000. Quote the tool's units.
- `sales_intelligence.date_filter` is the window the person chose on the page. Everything follows it except DSO and receivables (open invoices today) and `trailing_12m`.

## What it means

- `summary.total_revenue`: sum of Sales Invoice `base_net_total` with credit notes netted off.
- `total_transactions` and `unique_customers` count non-return invoices only.
- `summary.avg_order_value` is revenue per invoice. It differs on purpose from `customer_intelligence.summary.avg_order_value`, which is the mean of each customer's own average. Never compare them.
- Headline growth is `summary.revenue_growth.value`: trailing 12 months against the prior 12. Its `basis` string names the dates.
- `mom_growth` and `yoy_growth` compare the latest, often partial, month with the same days of the earlier month.
- `mom_growth_full` and `yoy_growth_full` compare it with the whole earlier month. They read very negative while the month is still partial. Do not headline them.
- Always say which basis you quote.
- A growth of exactly 0 can mean no prior-period base rather than flat sales. Check `sales_intelligence.comparisons.last_year_same_month`.
- `summary.overall_margin` is gross profit over net sales. Cost comes from the booked stock ledger or the Delivery Note rate.
- `summary.dso` is open invoices today divided by average daily billing. 30 days or less is good, above 60 is high.
- Every "current" period anchors on the latest invoice in the data, not today.
- If `analysis_date` is weeks past the last date in `revenue_metrics.daily_sales`, the books lag. Say so before calling revenue weak.

## Reading patterns

- Trailing growth negative but the latest month positive: recovery or a one-off. Read `comparisons.monthly_trend` and check `is_partial`.
- Revenue up and margin down: price cuts or low-margin items taking share. Go to revenue-margins.
- Revenue flat but DSO up: growth is being bought with credit. Go to revenue-payment-mix.
- Revenue concentrated in one rep or one territory: key-person and regional risk. See revenue-reps and customer-geography.
- Forecast shows growth while trailing growth is negative: the linear model is extrapolating a short window. Trust the trailing figure.
- Many customers At Risk with stable revenue: a few accounts hold the revenue. See customer-rankings.
- Large backlog value with a high fulfilment rate: a few very large open orders. List them from Sales Order.

## Drill down

- Sales Invoice: `posting_date`, `base_net_total`, `customer`, `territory`, `customer_group`, `is_return`, `outstanding_amount`, `due_date`.
- Sales Invoice Item: `item_code`, `item_group`, `base_net_amount`, `qty`.
- Sales Team: `sales_person`, `allocated_amount`.
- Sales Order: `per_delivered`, `transaction_date`, `base_net_total`.
- Always filter `docstatus = 1`. Run find_tables to confirm names first.

## Answer playbook

- "How are sales doing?": snapshot overview. Quote `summary.total_revenue`, `summary.revenue_growth`, `summary.overall_margin`, `summary.dso`, then the highest-severity brief headline.
- "What should I worry about?": read each `tab_briefs.*.severity`. Lead with high, then medium.
- "Compare to last year": fetch `sales_intelligence.comparisons`. Give the like-for-like and trailing figures with their basis.
- A question on one tab: load that tab's skill and fetch its section.
- A question on customers: load customer or the matching customer-* skill.

## Reply shape

Headline sentence with the key number and its basis. Then 3 or 4 bullets, under 150 words unless asked. End with one next action naming an owner or DocType, for example "Accounts: chase invoices open beyond terms in Sales Invoice".

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/sales")` once for instructions and topic data. Topics: `sales_intelligence.summary`, `sales_intelligence.revenue_metrics`, `sales_intelligence.fulfillment`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Name missing data as missing (an empty `tab_briefs` entry means no data, not no issue). Never invent a number or a cause. Offer causes as hypotheses to check.
