---
name: customer-patterns
description: "When customers buy: day-of-week, monthly and quarterly purchase patterns of the top customers, order frequency and seasonality. Use when the question is about the Patterns tab: busiest day, peak month or quarter, seasonality, buying rhythm, how often customers reorder, when to plan stock or follow-ups."
---
# Patterns tab

## Where the data is

The Patterns tab loads on demand and is NOT in `dashboard_snapshot`. There is no purchase-patterns key in `customer_intelligence`. What the snapshot does give:

- Per-customer rhythm: `customer_intelligence.customers`. Fields `order_count`, `purchase_frequency`, `recency_days`, `avg_order_value`.
- Company-wide series on the Sales dashboard only:
  - `sales_intelligence.revenue_metrics.monthly_sales` (revenue, transactions, `is_partial`, gross_profit by month).
  - `sales_intelligence.revenue_metrics.weekly_sales` and `sales_intelligence.revenue_metrics.daily_sales`.
  - `sales_intelligence.revenue_metrics.avg_days_between_orders`.
  - `sales_intelligence.comparisons.monthly_trend` (`period`, `revenue`, `mom_pct`, `is_partial`).
  - `sales_intelligence.payment_mix.daily_mix` for the daily cash and credit mix.
- The tab itself reports day-of-week, month and quarter tables for the top 20 percent of customers by revenue. Each has `order_count`, `total_revenue`, `avg_order_value`, `gross_profit` and peak labels. Rebuild them with run_pipeline on Sales Invoice.
- Empty cases: fewer than 12 months of history cannot show seasonality. Partial months (`is_partial`) distort peaks.

## What it means

- The tab restricts to the top 20 percent of customers by revenue. It describes the accounts that matter, not all buyers. Quote that scope.
- Quarter means the fiscal quarter. The fiscal year starts in the month of the newest Fiscal Year record, April in India. Q1 is April to June and Q4 is January to March. Months are listed in fiscal order.
- Day-of-week uses invoice posting date. That reflects billing and dispatch days, not order day.
- Sundays are usually near zero. A Monday spike often means weekend orders billed on Monday.
- `purchase_frequency` per customer is orders per month of tenure within the window.
- `avg_days_between_orders` is the company-wide cadence. Near 30 days means monthly buying.
- Seasonality for a chemicals trader: agro-chemical buyers follow kharif (June to September) and rabi (October to December). Pharma and industrial buyers are flatter.
- The March financial year-end often brings billing pushes. GSTR-1 (the 11th) and GSTR-3B (the 20th) deadlines and festival closures such as Diwali shift billing.
- These are rules of thumb to test against the data, not facts about this company.
- A peak only matters against the average. A month at 1.3 times the monthly mean is a real peak. Within 10 percent is noise.
- With high AOV and few orders per customer, one large order can create a "peak". Read `order_count` beside revenue.
- Order-day patterns differ from billing-day patterns when dispatch is delayed. Sales Order `transaction_date` gives order day, Sales Invoice `posting_date` gives billing day.

## Reading patterns

- Revenue peak with transactions flat: bigger orders, not more orders.
- Peak month matches a known season: plan purchasing and stock three to four weeks earlier.
- Peak quarter is Q4 (January to March): a year-end push or customers using budgets. Watch the April dip that follows.
- Strong day-of-week skew: dispatch and billing capacity limits. Smoothing may improve DSO.
- Average gap between orders above 60 days: low-frequency, order-driven buying. Forecasts are weak. See revenue-forecasts.
- A customer whose `recency_days` is far above its usual gap: due or lapsed. See customer-actions.
- Margin lower in peak months: peak volume bought with discounts.
- Billing concentrated in the last week of each month: customers or the team push month-end. It inflates DSO and hides true demand timing.

## Drill down

- Sales Invoice: `posting_date`, `customer`, `base_net_total`, `is_return = 0`, `docstatus = 1`.
- Find the top 20 percent by revenue first. Then group their invoices by weekday, month and fiscal quarter. If no date function exists, group by `posting_date` and bucket the dates yourself.
- Sales Invoice Item: `base_net_amount`, `item_group`, for what sells in the peak.
- Sales Order: `transaction_date`, `delivery_date`, for order-day patterns.
- Fiscal Year: `year_start_date`.
- Cadence recipe: Sales Invoice for one customer, ordered by `posting_date`, and the gaps between consecutive dates. Compare the latest gap with the median gap.

## Answer playbook

- "Which month or quarter is busiest?": company `monthly_sales` plus the top-customer rebuild. Name the peak, its ratio to the mean, and whether it is partial.
- "Which day do customers buy?": run_pipeline by weekday for the top 20 percent. Say the date basis.
- "How often do customers reorder?": `avg_days_between_orders` and the spread of `purchase_frequency`.
- "Is there seasonality?": check 12 or more months of `monthly_sales`. Say two years are needed to confirm.
- "When should we follow up or stock up?": lead time before the peak month, and the median reorder gap.
- "Do we sell more at month end?": run_pipeline grouping Sales Invoice by day of month. Say the billing-date basis.

## Reply shape

Headline: the peak period and its size against average. Bullets: day pattern, quarter pattern, reorder cadence, a scope or data caveat. Under 150 words. Action: "Procurement: schedule Purchase Orders for peak-season items four weeks before the peak month."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer-patterns")` once for instructions and topic data. Topics: `customer_intelligence.customers`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. State the scope (top 20 percent of customers) when quoting the tab. Do not assert seasonality from less than a year of data.
