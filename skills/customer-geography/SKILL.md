---
name: customer-geography
description: "Customers, revenue, margin and churn or health by territory and customer group, concentration in the top territories, and the map coverage. Use when the question is about the Geography tab: which regions or states or cities drive revenue, where customers are, margin by territory, regional concentration, customer group mix, unmapped territories."
---
# Geography tab

## Where the data is

Root `customer_intelligence`. Currency `customer_intelligence.base_currency`, net of tax.

- Territory table: `customer_intelligence.geographic_analysis.territory_analysis`, top 50 by revenue. Fields: `territory`, `customer_count`, `total_revenue`, `total_orders`, `avg_order_value`, `gross_profit`, `avg_churn_risk`, `avg_health_score`, `revenue_share`, `customer_share`.
- `customer_intelligence.geographic_analysis.top_territories` is the first 10 rows of that table.
- Customer groups: `customer_intelligence.geographic_analysis.customer_group_analysis`. Fields: `customer_group`, `customer_count`, `total_revenue`, `avg_order_value`, `avg_health_score`. A blank `customer_group` means customers with no group set.
- Map: `customer_intelligence.geographic_analysis.territory_geo` has `world` by country, `india` by state, and `unmapped` territories that could not be placed. `customer_intelligence.geographic_analysis.map_data` lists all territories, not capped at 50.
- Coverage: `customer_intelligence.geographic_analysis.coverage` (`territories_covered`, `customer_groups_covered`, `total_revenue`, `total_customers`).
- Server brief: `customer_intelligence.tab_briefs.cust-geography` (top two territories, margin gap, top-four share).
- Revenue-page view of the same cut with every territory and transaction counts: `sales_intelligence.dimensions.by_territory` and `sales_intelligence.dimensions.by_customer_segment`. Sales dashboard only.
- Not in the snapshot: the breakdown by item group, salesperson or customer, with territory, item group and salesperson narrowing. Use run_pipeline for that.
- Empty cases: fewer than 2 territory rows gives no brief. A non-empty `unmapped` means those customers are missing from the map, not from the table.
- Companion figures: `customer_intelligence.summary.total_customers` for the buyer base and `customer_intelligence.pareto_analysis.total_revenue` for the revenue base the shares are taken from.

## What it means

- Revenue is by the territory on the invoice (Sales Invoice `territory`). It matches the Pareto total, net of tax and gross of credit notes.
- A customer invoiced under two territories appears in both rows. Summed `customer_count` can exceed `coverage.total_customers`.
- Territory margin is `gross_profit / total_revenue x 100`. It is not a field, so compute it. Cost is booked stock-ledger cost.
- Margin gaps of a few points on a large revenue share are worth money. Each margin point is about 1 percent of that territory's revenue.
- `revenue_share` against `customer_share`: a higher revenue share means larger accounts. The reverse means many small customers.
- Concentration: the brief rates the top four territories at 50 percent or more of revenue as medium. A home-region hub usually dominates for a trader, so check whether the concentration is intentional.
- `avg_churn_risk` and `avg_health_score` are means of the customers in that territory. Health averages sit near 50 by scale, so compare territories with each other, not with 100.
- High `total_orders` with low `avg_order_value` is a retail-style footprint. The opposite is project or bulk buying.
- Territory names are free master data. A city, a district or a state may all be territories. Do not add states and cities as if they were disjoint. Use `territory_geo.india` for state totals.
- Gross profit by territory uses invoice-line cost, so a territory served from a distant warehouse still shows cost of goods but not freight.

## Reading patterns

- Top territory with the highest margin: a healthy core. Protect it.
- Large territory with margin well below the top territory: a pricing or freight problem. The brief proposes a pricing review.
- High revenue share with high `avg_churn_risk`: regional churn exposure. Combine with at-risk customers.
- Many territories each under 1 percent: a long tail with high selling cost. Consider distributors or dropping small drops.
- A territory with near-zero or negative margin and growing share: expanding at a loss.
- Large `unmapped` list: territory master has non-geographic names. Rename or map them.
- Big blank customer group: a classification gap that limits segment analysis.
- Customer share much higher than revenue share: many small accounts. Serve them cheaply.

## Drill down

- Sales Invoice: `territory`, `customer`, `base_net_total`, `posting_date`. Join Sales Invoice Item (`item_group`, `base_net_amount`) for territory by product.
- Sales Team: `sales_person`, to see who covers a territory.
- Territory: `parent_territory`, `territory_manager`. Target Detail: `target_amount`, for targets.
- Customer: `territory`, `customer_group`.
- Group by `territory`, then `customer`, for the account list.
- Margin-by-territory recipe: Sales Invoice Item joined to Sales Invoice, grouped by `territory`, sum `base_net_amount`, then subtract cost per line.

## Answer playbook

- "Which territories drive revenue?": `territory_analysis` top 5 with revenue share, customers and computed margin. Give the top-four share.
- "Where is margin weakest?": compute margin for each large territory. Name those several points below the leader with the revenue at stake.
- "How many customers by region?": `territory_analysis.customer_count` or `territory_geo.india`. Explain the overlap.
- "Which customer groups matter?": `customer_group_analysis` sorted by revenue. Note the blank group size.
- "What is our regional risk?": top-territory share plus its `avg_churn_risk`. Name the dependency.
- "Where are customers but no revenue?": compare Customer `territory` counts with `territory_analysis`. Territories with customers and no invoices are dormant.

## Reply shape

Headline: top territory share and the top-four share. Bullets: margin gap, customer share against revenue share, the unmapped or blank-group caveat. Under 150 words. Action: "Pricing owner: review Item Price or delivery charges for the lowest-margin large territory (Sales Invoice by territory)."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer-geography")` once for instructions and topic data. Topics: `customer_intelligence.geographic_analysis`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Compute margins and label them as computed. Say when a table is capped at 50 rows.
