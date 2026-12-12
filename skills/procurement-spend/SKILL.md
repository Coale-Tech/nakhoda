---
name: procurement-spend
description: "Total purchase spend, growth versus the prior period, monthly spend trend, spend by item group and top suppliers by share. Use when the question is about the Spend overview tab: how much did we spend, where does the money go, top suppliers, spend by category, spend trend, uncategorised spend."
---
# Spend Overview

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`:
- `procurement_intelligence.spend_overview.total_spend`: INR, sum of submitted Purchase Invoice `base_grand_total` in the window. It includes GST and nets returns.
- `procurement_intelligence.spend_overview.prior_period_growth`: percent change against the preceding window of equal length. Null for an all-time window (nothing to compare), not zero.
- `procurement_intelligence.spend_overview.invoice_count` and `supplier_count` (distinct suppliers invoiced).
- `procurement_intelligence.spend_overview.monthly_trend`: rows `period` (YYYY-MM), `spend`, `invoice_count`, `supplier_count`, `partial` (true for a month cut by the window start or still running).
- `procurement_intelligence.spend_overview.by_category`: top 15 rows `category` (Item Group), `spend`, `invoice_count`, `pct_of_total`. Here `spend` is item `base_amount`, before tax.
- `procurement_intelligence.spend_overview.top_suppliers`: top 10 rows `supplier`, `supplier_name`, `invoice_count`, `spend`, `pct_of_total`.
- Window dates in `period.start`, `period.end` and the filter in `date_filter`.
There is no tab brief for spend. Spend is zero rows when there were no submitted invoices, say "no purchases in the window".

## What it means
- Category percentages divide pre-tax item spend by tax-inclusive `total_spend`, so they never reach 100 even with every group listed. Compare categories with each other, not against 100.
- "Uncategorised" is the root Item Group "All Item Groups". When it exceeds 5% of spend the page flags it. A high share means category analysis is weak because items are not grouped, fix Item Group on Item before drawing conclusions.
- Top-supplier share: the top 10 together above 70% is concentrated, and any single supplier above 30% is High risk (see `procurement-risks`). For a trading business a few principal suppliers is normal, so judge against alternatives, not the number alone.
- Spend includes GST. Input tax claimed as credit is not a real cost, so the economic cost is lower by the credit taken (check `tax-gst` input tax).
- Partial months look like drops. The page excludes them from its trend line and so should you.
- A last complete month more than 30% below the window average often means invoices not yet booked (reporting lag), not less buying.

## Reading patterns
- `total_spend` up while `invoice_count` flat: bigger invoices or price rises. Check `procurement-pricing`.
- `supplier_count` rising and top-10 share falling: tail spend is growing, so consolidate or set approved vendors.
- `prior_period_growth` positive and `pending_value` high: buying ahead of delivery, check `procurement-orders`.
- One category growing fast while others flat: a project or a price shock in that group, drill by item.
- Spend concentrated in one month: a lumpy bulk purchase or a catch-up of invoices, not a trend.
- `by_category[0]` Uncategorised and large: look at the top items under the root group before reading categories.

## Drill down
- Purchase Invoice: `supplier`, `posting_date`, `base_grand_total`, `base_net_total`, `base_total_taxes_and_charges`, `is_return`, `docstatus` = 1. Group by supplier or month.
- Purchase Invoice Item: `item_code`, `item_group`, `base_amount`, `stock_qty`, `parent`. Group by `item_code` inside a category.
- Item: `item_group`, `is_stock_item`. Supplier: `supplier_group`.
- Spend by item for the "Uncategorised" share: Purchase Invoice Item where `item_group` = "All Item Groups".

## Answer playbook
- "How much did we spend?": `total_spend`, `invoice_count`, window, and `prior_period_growth` with its sign.
- "Who are our biggest suppliers?": `top_suppliers` with spend and share, and the combined top-10 share.
- "Where does the money go?": `by_category` ranked, note Uncategorised and that percentages are pre-tax over tax-inclusive total.
- "Is spend trending up?": `monthly_trend` complete months only, compare the first and last three.
- "Why is last month low?": check `partial` and the 30% lag rule.

## Reply shape
Headline: total spend, window and growth. Bullets: top supplier share, top category (and the uncategorised share), trend direction, one anomaly. Under 150 words. Action: Purchase Manager to assign Item Groups to the largest uncategorised items, or to review top-supplier terms.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-spend")` once for instructions and topic data. Topics: `procurement_intelligence.spend_overview`. Use `section` only for a narrower follow-up. Every figure from a tool result with its window. State that spend includes GST. Missing growth (null) is stated as not comparable.
