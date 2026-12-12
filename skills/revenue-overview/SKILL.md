---
name: revenue-overview
description: "Total revenue, order count, average order value, month-over-month and year-over-year growth, monthly trend, and revenue split by product group, customer segment and territory, plus order fulfilment. Use when the question is about the Revenue Overview tab: how much did we sell, is revenue growing, which product or region drives it, is the latest month weak, how many orders."
---
# Revenue Overview tab

## Where the data is

Root `sales_intelligence`. Currency `sales_intelligence.base_currency`, tax-exclusive.

- Headline figures: `sales_intelligence.summary` (`total_revenue`, `total_transactions`, `avg_order_value`, `unique_customers`, `revenue_growth`, `mom_growth`, `yoy_growth`, `overall_margin`, `fulfillment_rate`, `dso`).
- The sentence the page shows: `sales_intelligence.verdict_headline`.
- Basis labels to quote with growth: `summary.revenue_growth.basis`, `summary.mom_basis`, `summary.yoy_basis`, `summary.trailing_12m.basis`.
- Monthly series: `sales_intelligence.revenue_metrics.monthly_sales` (period, revenue, transactions, unique_customers, `is_partial`, cost_of_sales, gross_profit).
- Weekly series: `sales_intelligence.revenue_metrics.weekly_sales` (last 12 ISO weeks).
- Daily series: `sales_intelligence.revenue_metrics.daily_sales` (last 30 days of data). Weekly and daily end at the latest invoice date, not today.
- Month comparison: `sales_intelligence.comparisons` with `current_month`, `last_month` (same-days slice), `last_month_full`, `last_year_same_month`, `last_year_full`, `mom_txn_growth`, `yoy_txn_growth`, `trailing_12m`, and `monthly_trend` (with `mom_pct`).
- Splits: `sales_intelligence.dimensions.by_product_group`, `sales_intelligence.dimensions.by_customer_segment`, `sales_intelligence.dimensions.by_territory`. Each row has revenue, transactions and `pct`. Territory is a long tail of 100+ rows.
- Orders: `sales_intelligence.fulfillment` (`fulfillment_rate`, `fulfilled`, `partial`, `pending`, `backlog_value`, `by_status`, `total_orders`).
- Empty cases: `revenue_metrics.avg_days_between_orders` is 0 when no customer bought twice. A growth of 0 against a zero base means no comparison, not flat.

## What it means

- Revenue is net of credit notes. Transactions and AOV exclude returns.
- `avg_days_between_orders`: for repeat buyers, the span from first to last order day divided by the gaps. Same-day invoices count once. Under 30 is a monthly-or-faster rhythm.
- `trailing_12m.growth_pct` is the dependable growth figure.
- Month figures cover only the latest month, often partial (`is_partial`). A swing beyond plus or minus 20 percent is usually timing before it is demand. Think invoice posting lag, month-end cut-off, one large order.
- Product-group revenue sums to total revenue.
- The root group "All Item Groups" and the segment "Uncategorized" mean master data is not filled in. They are not real categories.
- Fulfilment rate is Sales Orders with `per_delivered` at 100 over all submitted orders in the window. 95 or above is good, 85 to 95 is watch, below 85 is concerning.
- `backlog_value` is undelivered value on open orders. It is revenue won but not yet invoiced.
- DSO is covered in revenue-payment-mix. 30 days is the target, above 60 is high.
- Seasonality is not removed. Compare a month with the same month a year earlier (`sales_intelligence.comparisons.last_year_same_month`), not only with the previous month.

## Reading patterns

- Revenue up, transactions down, AOV up: fewer, bigger orders. Check customer concentration in customer-rankings.
- Revenue up, `unique_customers` flat: growth from existing buyers. Compare new against repeat on the Customer Overview tab.
- Latest month far below the previous: check `is_partial` first, then `comparisons.last_month` (the same-days slice).
- Territory share rising in one place: compare `dimensions.by_territory` with margin by territory in customer-geography.
- High fulfilment but high backlog value: few very large pending orders. List them from Sales Order.
- Softest complete month in `monthly_trend` with a margin dip too: price discounting or a stock-out month.
- Trailing growth negative while the forecast is up: see revenue-forecasts. The model ignores seasonality.
- Growth positive on every basis but transactions falling: price or mix is carrying revenue, not demand. Check AOV.

## Drill down

- Sales Invoice grouped by `posting_date` month, `customer_group`, `territory`. Filter `docstatus = 1`, `is_return = 0`, sum `base_net_total`.
- Sales Invoice Item grouped by `item_group` or `item_code`. Sum `base_net_amount` and `qty`.
- Sales Order where `per_delivered` is below 100, for the backlog.
- Credit notes: Sales Invoice with `is_return = 1`.
- Weak-month recipe: Sales Invoice for that month grouped by `customer` and sorted by revenue, set against the same grouping for the prior month. The largest drops explain most of the gap.
- Check credit notes (`is_return = 1`) in the month. They net straight off revenue.

## Answer playbook

- "What was revenue and is it growing?": `summary` plus `comparisons.trailing_12m`. Give total, trailing growth with basis, latest-month like-for-like, and flag partial months.
- "Which product group or territory drives revenue?": fetch `dimensions.by_product_group` or `dimensions.by_territory`. Name the top three with `pct`. Note if the root group is large.
- "Why was last month weak?": fetch `comparisons`, then `revenue_metrics.monthly_sales`. Compare transactions and AOV separately (volume against price) and check `is_partial`.
- "How many orders and what is the order value?": `summary.total_transactions`, `summary.avg_order_value`, `revenue_metrics.avg_days_between_orders`.
- "Are we delivering what we sold?": `fulfillment`. State the rate, partial and pending counts and `backlog_value`.
- "Is revenue seasonal?": `revenue_metrics.monthly_sales` over 12 or more months with `comparisons.last_year_same_month`. Say two years are needed to confirm.

## Reply shape

Headline with revenue, trailing growth and its basis. Three or four bullets: biggest contributor, what moved, a fulfilment or DSO flag, a caveat on partial month or data lag. Under 150 words. One action, for example "Sales ops: assign item groups to items under All Item Groups so product mix is visible".

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/revenue-overview")` once for instructions and topic data. Topics: `sales_intelligence.summary`, `sales_intelligence.revenue_metrics`, `sales_intelligence.comparisons`. Use `section` only for a narrower follow-up. Every figure comes from a tool result with its currency and basis. If a series is empty or the last invoice date is far behind `analysis_date`, say the data lags. Never invent a cause. Give causes as things to check.
