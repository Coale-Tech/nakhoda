---
name: revenue-margins
description: "Gross margin overall, by product group, by item, and month by month, including highest-margin and negative-margin items and revenue without cost data. Use when the question is about the Margins tab: gross profit, margin percent, which products or items lose money, margin trend, pricing, uncosted sales."
---
# Margins tab

## Where the data is

Root `sales_intelligence`. Currency `sales_intelligence.base_currency`, tax-exclusive.

- Headline: `sales_intelligence.margins` (`overall_margin` in percent, `total_revenue`, `total_profit`, `uncosted_items_excluded`, `uncosted_revenue`). The same margin is in `sales_intelligence.summary.overall_margin`.
- By group: `sales_intelligence.margins.by_product_group` (`item_group`, `revenue`, `gross_profit`, `qty_sold`, `unique_items`, `margin_pct`, `uncosted_revenue`, `uncosted_revenue_pct`).
- Best items (the "Protect" list): `sales_intelligence.margins.top_margin_items`.
- Worst items (the "Fix" list): `sales_intelligence.margins.low_margin_items`.
- Both lists have 10 rows with `item_code`, `item_name`, `item_group`, `revenue`, `gross_profit`, `qty_sold`, `margin_pct`.
- Trend: `sales_intelligence.margins.margin_trend` (`period`, `revenue`, `gross_profit`, `margin_pct`, `is_partial`), last 12 months.
- Profit by month, week and day also sits in `sales_intelligence.revenue_metrics.monthly_sales` (`cost_of_sales`, `gross_profit`).
- Server brief: `sales_intelligence.tab_briefs.rev-margins` (peak and decline, root-group gap, lowest-margin group).
- Empty cases: `uncosted_revenue` of 0 means every line had a cost. A nonzero value means margins on those lines are overstated.

## What it means

- Gross profit per line is `base_net_amount` minus cost of goods.
- Cost comes from the linked Delivery Note item rate when the invoice did not move stock. Otherwise it comes from the booked stock ledger incoming rate.
- A line whose cost resolves to zero is "uncosted". It is excluded from the top-margin list and reported as `uncosted_revenue`. It is not counted as a 100 percent margin.
- Margin is gross: before freight, handling and interest on credit. GST is outside because revenue is net of tax. Net margin will be lower.
- The item lists consider only items at or above the median revenue of the top 500 items, so tiny one-off items do not appear.
- A negative `margin_pct` means the item sold below booked cost.
- The page rates group margins against your own blended margin. Above 1.2 times blended is strong, below 0.8 times is weak.
- No absolute scale is used because trading margins cluster tightly. For a chemicals trader a blended margin around 6 to 12 percent is typical. Below about 5 percent leaves little room for freight and credit cost. Treat that as a rule of thumb, not a target from the data.
- The root item group "All Item Groups" holds items with no real group. Group margins cover only the revenue outside it. The brief reports that share as the taxonomy gap.
- A margin drop at unchanged volume points to price or cost. A drop with higher volume points to mix.
- Partial months (`is_partial`) are noisy. Ignore them for trend calls.
- Revenue-weighted margin differs from the simple average of group margins. Always quote `overall_margin` for the company and weigh groups by revenue.

## Reading patterns

- Margin falling over several complete months: input cost rising faster than selling price (common in commodity chemicals). Compare recent purchase rates with selling rates for the top items.
- One month with a margin spike: a one-off batch or an inventory revaluation. Do not treat the peak as the norm.
- Negative-margin item with high `qty_sold`: bulk price committed below current cost. Review open quotations for that item.
- Large `uncosted_revenue_pct` in a group: that group's margin is unreliable. Fix item valuation or Delivery Note rates.
- High margin on very low revenue items: opportunistic, not scalable. Do not extrapolate.
- Group margin well below blended with a large revenue share: that group drags the blend most. Weigh revenue share times margin gap.
- Margin high but DSO high: profit is on paper until collected. See revenue-payment-mix.
- Gross profit rising while margin falls: volume growth at thinner margin. Check whether cash and working capital support it.

## Drill down

- Sales Invoice Item: `item_code`, `item_group`, `base_net_amount`, `qty`, `incoming_rate`, `dn_detail`. Join Sales Invoice for `posting_date`, `customer`, `docstatus = 1`.
- Cost sources: Delivery Note Item (`incoming_rate`, `rate`) and Stock Ledger Entry (`incoming_rate`, `stock_value_difference`, `voucher_detail_no`).
- Price comparison: Item Price (`price_list_rate`, `price_list`) and Purchase Invoice Item (`rate`, `item_code`).
- Group by `item_code`, and by customer to find who gets low prices.
- Price-versus-cost recipe: for one item, Sales Invoice Item `rate` by month against Purchase Invoice Item `rate` by month. A widening gap shows where margin went.

## Answer playbook

- "What is our margin and is it falling?": `margins.overall_margin` and `margin_trend` for complete months. Say start, end and the largest drop.
- "Which items lose money?": `low_margin_items` with revenue, loss and qty. Flag items with large qty.
- "Which products make the most profit?": `by_product_group` sorted by `gross_profit`. Show share of total profit, not just margin.
- "Why did margin drop in a month?": compare that month's `margin_pct` in `margin_trend` with its neighbours. Then run_pipeline on Sales Invoice Item for that month grouped by `item_code`.
- "Can we trust these margins?": `uncosted_revenue_pct` and the root-group share.
- "Which customers get the lowest prices?": run_pipeline on Sales Invoice Item joined to Sales Invoice, grouped by `customer` and `item_code`, computing margin from lines.

## Reply shape

Headline: blended margin and its direction. Bullets: strongest and weakest group with margin and revenue share, worst items, data caveat (uncosted or root group). Under 150 words. Action: "Pricing owner: re-quote the negative-margin items in Item Price before the next order."

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/revenue-margins")` once for instructions and topic data. Topics: `sales_intelligence.margins`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Name uncosted revenue and the root group as data limits. Never state a cause for a margin change without evidence from an item-level query.
