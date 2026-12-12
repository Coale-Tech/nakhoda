---
name: inventory-turnover
description: "Stock turns, days sales in inventory, COGS and gross margin, turnover by item group, fast-moving and slow-moving items on the Turnover tab. Use when the question mentions turnover, ITR, DSI, days of stock, fast movers, slow movers, COGS against stock, or capital tied up relative to sales."
---
# Inventory turnover (Turnover tab)

## Where the data is
All under `inventory_intelligence.turnover_analysis`, INR, window per page filter (annualised).
- Headline: `overall_turnover_ratio`, `days_sales_inventory`, `cogs_12m`, `revenue_12m`, `gross_margin_pct`, `current_inventory_value`, `turnover_basis`, `window_label`, `window.days`. The `_12m` suffix is historic: the values follow the selected window.
- `turnover_analysis.by_product_group`: per item group `sales_12m`, `cogs_12m`, `current_stock_value`, `turnover_ratio`, `dsi`. Top 10 groups by sales.
- `turnover_analysis.fast_moving`: top 10 items by qty sold: `item_code`, `item_name`, `qty_sold`, `sales_value`, `current_stock`.
- `turnover_analysis.slow_moving`: 10 stocked items with the least window sales: `actual_qty`, `valuation_rate`, `qty_sold_90d` (holds the selected window, historic name), `stock_value`, `current_stock`.
- `inventory_intelligence.tab_briefs.turnover` for the server headline (weakest group against overall).
`turnover_ratio` and `dsi` are null for a group with no stock on hand (undefined, not zero).

## What it means
- COGS: stock value leaving on Delivery Notes and Sales Invoices from the Stock Ledger (cancelled and transfers excluded). Revenue is Sales Invoice base amount, kept separate.
- Turns = COGS / today's positive stock value x (365 / window days). It uses current stock, not an average, so a drained store inflates the ratio. The page label says average inventory; the code does not.
- DSI = 365 / turns. Group turns use group COGS (falls back to group sales when COGS is 0).
- Gross margin = (revenue - COGS) / revenue. For a chemicals trader 5-12 percent is normal; below 5 percent leaves no room for freight and bad debt.
- Healthy: DSI 30-60 days (6-12 turns) for imported or bulk chemicals with 2-4 week resupply. Under 15 days with stock-outs means understocked. Over 120 days means capital and storage cost piling up.
- Fast movers with `current_stock` 0 are the urgent list. Slow movers with large `stock_value` are the cash list.

## Reading patterns
- Turns very high and out-of-stock count high: the ratio reflects a thin denominator, not efficiency. Read `inventory` overview, then `inventory-procurement`.
- Turns high but gross margin low: volume is moving at thin spread; check pricing before restocking aggressively.
- A group turning far below overall while holding the largest stock value: the headline group to review; compare with `aging_analysis.by_product_group`.
- Revenue grows but COGS grows faster: margin squeeze; check landed cost and valuation rate on slow movers.
- Slow mover with qty sold 0 and stock value material: move to `inventory-aging` for dead stock.
- Stock value tiny against COGS: turnover over 50 times means roughly a week of cover; any supplier delay stocks out.

## Drill down
- `Stock Ledger Entry` (item_code, posting_date, voucher_type, actual_qty, stock_value_difference): COGS by item_group via Item.
- `Sales Invoice Item` (item_code, stock_qty, base_amount, base_net_amount) with `Sales Invoice` (posting_date, docstatus): sales by item.
- `Bin` (item_code, actual_qty, valuation_rate) for stock now; `Item` (item_group).
- `Item Price` and `Purchase Receipt Item` (rate) to explain valuation rate differences.

## Answer playbook
- "What is our turnover?": fetch `turnover_analysis`; give turns, DSI, window label, and the caveat that the denominator is today's stock.
- "Which group is slowest?": fetch `turnover_analysis.by_product_group`; rank by `turnover_ratio` ascending among groups with sales, quote stock value.
- "What are the fast movers and are they in stock?": fetch `turnover_analysis.fast_moving`; list items with `current_stock` at or near 0.
- "What is stuck?": fetch `turnover_analysis.slow_moving`; sum `stock_value` of the top rows, name the biggest.
- "Is the margin ok?": fetch `turnover_analysis` for `gross_margin_pct`; compare with the 5 percent floor and say the basis (invoice amount less ledger COGS).

## Reply shape
Headline: "Stock turns X times a year (about N days of sales) on window label". Then 3-4 bullets: weakest group with its value, fast movers out of stock, margin. Under 150 words. One action with owner, for example "Sales ops: review pricing on the group with the lowest turns".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory-turnover")` once for instructions and topic data. Topics: `inventory_intelligence.turnover_analysis`. Use `section` only for a narrower follow-up. Every figure from a tool result. If a group's turns are null, say stock is nil there. Never invent.
