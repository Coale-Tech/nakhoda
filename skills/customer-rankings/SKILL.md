---
name: customer-rankings
description: "Top customers by value, revenue, gross profit, margin and buying consistency, and who is a profit leader versus a volume leader. Use when the question is about the Rankings tab: top customers, best customers, biggest accounts, most profitable customers, margin by customer, loyal or consistent buyers, revenue versus profit ranking."
---
# Rankings tab

## Where the data is

Root `customer_intelligence`. Currency `customer_intelligence.base_currency`, net of tax.

- Top 20 by lifetime-value score: `customer_intelligence.top_customers`. Row 0 is `customer_intelligence.top_customers.0`.
- Row fields: `customer_id`, `customer_name`, `customer_group`, `territory`, `historical_clv`, `predicted_12m_clv`, `total_clv`, `clv_tier`, `order_count`, `avg_order_value`, `recency_days`, `churn_risk`, `health_status`, `outstanding_amount`, `gross_profit`.
- Top 20 by window revenue with running share: `customer_intelligence.pareto_analysis.top_customers`, which includes `cumulative_percent`.
- Full list to rank on any field: `customer_intelligence.customers`. A section call shows the leading rows only, so use run_pipeline for a complete ranking.
- Server brief: `customer_intelligence.tab_briefs.cust-rankings` (top five by revenue against top five by gross profit, with overlap).
- Not in the snapshot: the scorecard behind the Rankings tab and the margin-versus-consistency quadrant. The scorecard has revenue, gross profit, margin, `months_active`, `consistency_score` and monthly spend. Compute them with run_pipeline.
- Empty case: a `gross_profit` of 0 for a customer means cost was unavailable, not that margin is 0. Do not rank it for margin.

## What it means

- `historical_clv` is net-of-tax revenue in the window.
- `total_clv` adds predicted next-12-month value. Ranking by `total_clv` can differ from ranking by revenue, since a young fast-growing account ranks higher.
- `gross_profit` per customer is invoice line profit, net amount less booked cost.
- Margin is `gross_profit / historical_clv x 100`. It is not a field, so compute it.
- A customer high on revenue but low on profit is a volume customer. The brief states how many of the top five by revenue fall outside the top five by profit.
- `months_active` is the count of months with an invoice.
- `consistency_score` is 0.5 x (months active over months in the window) plus 0.5 x (1 minus the coefficient of variation of monthly spend, floored at 0).
- It runs 0 to 1. Above 0.7 is steady, 0.4 to 0.7 is variable, below 0.4 is lumpy. These are rules of thumb.
- A single big order gives a low score. Lumpy buyers are normal in project chemicals but harder to forecast.
- Quadrant: split margin and consistency at the medians. High and high are stars. High margin, low consistency are opportunistic buyers. Low margin, high consistency are reliable but need a price review. Low and low need an account review.
- Margin rankings need a revenue floor. A very small customer with a high margin is noise. Use customers above the median revenue.
- Rankings are only as complete as cost data. Check any outlier above 50 percent margin before trusting it.
- Rank stability matters. A customer in the top 5 for every month is a pillar. One in the top 5 only because of a single large order is not.

## Reading patterns

- Top revenue customer with low margin: the biggest account is paid for in price. Check the rate card and credit terms before offering more discount.
- Top profit customer outside the revenue top five: a quiet profit source. Protect it with account management.
- High value customer with High or Critical churn risk: the most urgent retention case. See customer-actions.
- High value with large `outstanding_amount`: a credit exposure. Look at overdue.
- Top customers all in one territory or group: concentration. Check customer-geography.
- High consistency but low growth: a steady base. Upsell product range, not volume.
- Single-order customer in the top 20: a one-off. Do not count on repeat. Check `order_count`.
- Large gap between a customer's revenue rank and profit rank: the discount the customer receives. Quantify it as revenue times the margin gap to blended.

## Drill down

- Sales Invoice: `customer`, `base_net_total`, `posting_date`, `docstatus = 1`, `is_return = 0`, `outstanding_amount`.
- Sales Invoice Item: `base_net_amount`, `item_code`, `item_group`, for profit by item.
- Cost: Delivery Note Item or Stock Ledger Entry.
- Group by `customer` and month to compute months active and spend variation.
- Quotation: `party_name`, `status`, for the pipeline on top accounts.
- Use find_tables before querying. Margin is not stored, so derive it from lines.
- Monthly rank recipe: Sales Invoice grouped by `customer` and month, to see whether a top customer's revenue is steady or one spike.

## Answer playbook

- "Who are our top customers?": `top_customers` or `pareto_analysis.top_customers`. Give the top five with revenue, share, tier and churn risk.
- "Who is most profitable?": rank by `gross_profit` (query for the full list). Give margin and name the volume-versus-profit mismatches.
- "Which customers are loyal and consistent?": compute consistency per customer for the top accounts. Name those above 0.7.
- "Are our biggest customers safe?": `churn_risk`, `recency_days` and `outstanding_amount` on `top_customers`.
- "What share do the top customers hold?": `pareto_analysis.top_customers` `cumulative_percent` at ranks 1, 5 and 10.
- "Which top customers are growing?": compare `predicted_12m_clv` with `historical_clv` on `top_customers`. A ratio above 1 means expected growth.

## Reply shape

Headline: top customer and the top-five share of revenue. Bullets: revenue leaders against profit leaders, one risk (churn or outstanding), a margin caveat. Under 150 words. Action: "Sales head: review pricing for the top-revenue customer with margin below the blended margin (Item Price, customer price rules)."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer-rankings")` once for instructions and topic data. Topics: `customer_intelligence.top_customers`, `customer_intelligence.customers`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Label computed margins and consistency as computed. Name zero-profit rows as missing cost data.
