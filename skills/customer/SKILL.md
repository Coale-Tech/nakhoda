---
name: customer
description: "Orientation for the Customer dashboard and the meaning of every customer score (lifetime value tier, churn risk, health, RFM segment), plus the Customers directory tab. Use when the question is broad (who are our customers, summarise customer health, who is at risk, what does this score mean, find a customer's tier or churn) or you are unsure which customer skill applies."
---
# Customer dashboard overview and scores

## Where the data is

Call `dashboard_snapshot(dashboard="Customer")`. The same payload sits under the same root on the Sales dashboard. Root `customer_intelligence`. Currency `customer_intelligence.base_currency`. `revenue_basis` is `net_of_tax`.

Tab to skill:
- Customer Overview: customer-overview.
- Customers (directory): this skill.
- Geography: customer-geography.
- Cohorts: customer-cohorts.
- Patterns: customer-patterns.
- Rankings: customer-rankings.
- Actions: customer-actions.

Figures:
- Headline: `customer_intelligence.summary`. Keys `total_customers` (buyers in the window), `customers_total` (all enabled customers), `total_clv`, `avg_clv`, `avg_order_value`, `avg_health_score`, `avg_churn_risk`, `quote_conversion_rate`.
- Distributions: `customer_intelligence.summary.clv_tier_distribution`, `health_distribution`, `churn_risk_distribution`, `rfm_segment_distribution`.
- Window labels: `summary.customers_active_label`, `summary.customers_total_label`.
- Directory: `customer_intelligence.customers`, one row per buyer sorted by `total_clv`. Row 0 is `customer_intelligence.customers.0`. A section call returns only the first rows.
- Row keys: `customer_id`, `customer_name`, `customer_group`, `territory`, `historical_clv`, `predicted_12m_clv`, `total_clv`, `clv_tier`, `clv_score`, `order_count`, `avg_order_value`, `recency_days`, `purchase_frequency`, `churn_score`, `churn_risk`, `health_score`, `health_status`, `outstanding_amount`, `rfm_score`, `rfm_segment`, `revenue_score`, `engagement_score`, `longevity_score`, `growth_score`, `gross_profit`.
- Find a named customer with run_pipeline on Customer and Sales Invoice.
- Server briefs: `customer_intelligence.tab_briefs` keys `cust-list`, `cust-geography`, `cust-actions`, `cust-cohorts`, `cust-rankings`.

## What it means

- Buyers are customers with a submitted non-return invoice in the window.
- `historical_clv` is net-of-tax invoice revenue in the window, credit notes excluded. It is not lifetime. It differs slightly from Revenue-page totals, which net credit notes off.
- `summary.avg_order_value` is the mean of each customer's own average, not revenue per invoice. Do not compare it with the Revenue page figure.
- CLV: `total_clv` is `historical_clv` plus the predicted next 12 months. The prediction is orders per month of tenure x 12 x average order value, scaled by tenure over 24 months and capped at 1.5.
- `clv_score` is `total_clv` over the 99th percentile, capped at 100.
- Tiers: Diamond 80 or more, Platinum 60, Gold 40, Silver 20, Bronze below 20. In a skewed book almost everyone is Bronze. Tiers show concentration, not poor customers.
- Churn score runs 0 to 100. It starts at 35 and adds 25 per overdue purchase cycle. The cycle is that customer's own average gap, or 180 days for one-order customers.
- Churn then subtracts credits for rising frequency and spend, adds up to 12 for unpaid balance against value, and adds 5 for any overdue invoice.
- Churn bands: Low below 30, Medium 30 to 50, High 50 to 70, Critical 70 or more.
- Recency counts from the latest invoice in the data, not today. When the window is under a year, churn is scored on the 12 months to window end. Churn counts can then differ from the window's buyers.
- Health score is the mean of five 0 to 100 parts: revenue rank percentile, engagement, payment speed, tenure over 24 months, and growth.
- Payment speed is 100 minus a days-to-pay risk. Under 15 days is 0 risk, 30 days is 30, 60 days is 80, 90 or more is 100. No paid invoices counts as 50.
- Health bands: Excellent 80 or more, Healthy 60, At Risk 40, Critical below 40.
- Percentile rank alone averages 50, so most customers land in At Risk by construction. A high At Risk share is a scale effect first. Use churn risk, recency and unpaid balance to decide who is really in trouble.
- RFM: quintile 1 to 5 each on recency (recent is high), order count and revenue. The score reads like "555".
- Segments: Champions, Loyal Customers, Potential Loyalists, New Customers, Promising, Need Attention, About to Sleep, At Risk, Can't Lose, Hibernating, Lost.

## Reading patterns

- High churn risk and large `historical_clv`: priority save. Sort at-risk by value, not by score.
- Low health but low churn: a steady small buyer. The low health is mostly the scale. Do not escalate.
- Large `outstanding_amount` with Low churn: a collections issue, not a retention issue.
- Champions with At Risk health: recency is fine, so payment or growth parts are dragging. Check payment timing with run_pipeline on Sales Invoice and Payment Entry.
- Can't Lose segment present: high past value, silent now. Contact this week.
- Many New Customers but weak cohort retention: acquisition works, repeat does not. See customer-cohorts.
- `customers_total` far above `total_customers`: most master records are dormant. The active base is the second number.

## Drill down

- Customer: `customer_name`, `customer_group`, `territory`, `disabled`, `account_manager`.
- Sales Invoice: `customer`, `posting_date`, `base_net_total`, `outstanding_amount`, `due_date`, `is_return`, `docstatus = 1`.
- Payment Entry: `party`, `paid_amount`, `posting_date`.
- For one customer, group Sales Invoice by month and by item (through Sales Invoice Item).

## Answer playbook

- "Summarise our customers": `summary` plus the top brief. Give buyers, concentration, churn mix and the biggest action.
- "Who is at risk?": `customer_intelligence.at_risk_customers`, sorted by value. Name the top five with value, recency, churn risk and outstanding.
- "What is customer X worth and are they healthy?": run_pipeline for X. Quote tier, churn risk and health, with the score meaning.
- "What do the tiers or segments mean?": give the thresholds above.
- "How healthy is the base?": `health_distribution` with the scale caveat, then `churn_risk_distribution`.

## Reply shape

Headline with buyer count and the one risk that matters most. Bullets: value concentration, at-risk value, a data caveat. Under 150 words. Action: "Account managers: call the top five High or Critical churn customers by `historical_clv` this week."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer")` once for instructions and topic data. Topics: `customer_intelligence.summary`, `customer_intelligence.at_risk_customers`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. The scores are rules over invoices, not predictions from a trained model. Say so if asked how accurate they are. Name missing data as missing.
