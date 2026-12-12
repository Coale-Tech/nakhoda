---
name: customer-overview
description: "Size and health of the customer base: buyers in the window, health and churn mix, RFM segment mix, revenue concentration (Pareto), new versus repeat versus reactivated, active versus inactive counts. Use when the question is about the Customer Overview tab: how many customers, how many active, new customers, concentration, 80/20, churn mix, what needs attention."
---
# Customer Overview tab

## Where the data is

Root `customer_intelligence`. Currency `customer_intelligence.base_currency`, net of tax.

- Base and mix: `customer_intelligence.summary`. Keys `total_customers`, `customers_total`, `customers_active_label`, `customers_total_label`, `clv_tier_distribution`, `health_distribution`, `churn_risk_distribution`, `rfm_segment_distribution`, `avg_health_score`, `avg_churn_risk`, `total_clv`, `avg_clv`.
- Needs-attention rail: `customer_intelligence.at_risk_customers`. These are High or Critical churn, sorted by `historical_clv`. Fields: `customer_id`, `customer_name`, `order_count`, `recency_days`, `historical_clv`, `outstanding_amount`, `churn_score`, `churn_risk`.
- Concentration: `customer_intelligence.pareto_analysis`. Keys `total_customers`, `total_revenue`, `top_80_percent_customers`, `top_10_percent_contribute`, `top_20_percent_contribute`, `pareto_80_threshold_pct`, `top_customers`, `pareto_curve`.
- Server brief: `customer_intelligence.tab_briefs.cust-list` (at-risk share, concentration, quote conversion).
- Not in the snapshot: the count tiles and the customers-by-period table. Tiles are all customers, buyers, new, repeat, reactivated, active, inactive, advance payments, manufacturers and traders. Get them with run_pipeline on Customer, Sales Invoice, Sales Order and Payment Entry.
- The "inactive after 3, 6 or 12 months" selector changes the active and inactive counts only.
- Empty cases: `summary.total_customers` of 0 means no invoices in the window. An empty `at_risk_customers` means no High or Critical churn, or a window too short to judge.

## What it means

- `total_customers` counts buyers in the window. It is the "Customers" figure on the Revenue page.
- `customers_total` is every enabled Customer master record. A large gap means a mostly dormant master list. Use buyers as the active base.
- New means first-ever invoice inside the window.
- Repeat means bought in the window and before it.
- Reactivated means a repeat buyer whose prior purchase was more than 6 months before the window.
- Active means a Sales Order or invoice in the last 6 months (3 or 12 by selector). Inactive is enabled customers minus active.
- Advance payments means customers with an unallocated receipt.
- Pareto: `top_80_percent_customers` is the PERCENT of customers that generate 80 percent of revenue. Multiply by `total_customers` for the count.
- Pareto revenue is net of tax but gross of credit notes, so `pareto_analysis.total_revenue` is slightly above the Revenue page total.
- Concentration for a B2B trader: the top 20 percent contributing 80 to 90 percent is normal. The top 10 percent contributing over 60 percent is concentrated.
- One customer holding over 10 percent is a dependency. Read it from `customer_intelligence.pareto_analysis.top_customers.0.cumulative_percent`. These are rules of thumb.
- Health and churn labels are defined in the customer skill. `health_distribution` shows an At Risk majority by construction. The churn mix is the sharper signal.
- High plus Critical churn counts equal the length of `at_risk_customers`.
- RFM mix: Champions and Loyal are the engine. Hibernating, Lost and About to Sleep are lapsed. Can't Lose and At Risk are the recoverable valuable ones.
- Counts on this tab use the window chosen on the page. Compare tiles only against tiles from the same window.

## Reading patterns

- At Risk or Critical health above 50 percent plus a Critical churn tail: confirm with churn mix and unpaid balances first. The health label alone overstates.
- Few buyers produce most revenue and several are High churn: real revenue risk. Rank by value.
- Large Hibernating and Lost counts with a small New segment: the base is ageing and acquisition is not replacing churn.
- Buyers far below enabled customers: clean the master by disabling dormant customers so counts and credit limits are trustworthy.
- Many reactivated customers: win-back campaigns or seasonal buyers. Check `cohort_analysis` for seasonality.
- High repeat share with falling revenue: existing customers order less, not leave. Look at order size and frequency in the directory.
- Average order value falling while buyers are steady: mix is shifting toward smaller accounts.
- Rising customer count with falling revenue per customer: many small new accounts. Check AOV and the cohort tab.

## Drill down

- Customer: `disabled`, `creation`, `custom_customer_type` (Manufacturer or Trader), `customer_group`, `territory`.
- Sales Invoice: `customer`, `posting_date`, `base_net_total`, `is_return = 0`, `docstatus = 1`. Take first and last `posting_date` per customer for new and lapsed.
- Sales Order: `customer`, `transaction_date`, for activity.
- Payment Entry: `payment_type = Receive`, `party_type = Customer`, `unallocated_amount`.
- Group by `customer_group` and `territory`.
- Dormant-master recipe: Customer with `disabled = 0` and no Sales Invoice in the last 12 months. These are candidates to disable.

## Answer playbook

- "How many customers do we have?": give buyers (`total_customers`) with the window label and the enabled total (`customers_total`). Say which is which.
- "How concentrated is revenue?": `pareto_analysis` top 10 and top 20 shares and the count at 80 percent. Add the largest single customer's share.
- "How many new customers did we win?": run_pipeline for customers whose first invoice is in the window. Mention the definition.
- "What needs attention?": top five `at_risk_customers` by value with recency and outstanding. Total count from `summary.churn_risk_distribution`.
- "What is the mix of customer types?": `rfm_segment_distribution`. Group the segments into engine, lapsed and recoverable.
- "How many customers are dormant?": `customers_total` minus `total_customers` as an upper bound, then the dormant-master recipe for the exact list.

## Reply shape

Headline: buyers and the concentration fact. Bullets: churn mix, RFM mix in groups, top at-risk accounts, a data caveat. Under 150 words. Action: "Sales manager: review the top at-risk accounts from `at_risk_customers` and assign a call owner on each Customer."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer-overview")` once for instructions and topic data. Topics: `customer_intelligence.summary`, `customer_intelligence.pareto_analysis`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. State the window label. Label tile counts you could not fetch as unavailable rather than estimating.
