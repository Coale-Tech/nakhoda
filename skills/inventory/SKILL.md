---
name: inventory
description: "Overview of the Inventory dashboard: stock value, health score, out-of-stock, low-stock and overstock counts, stock by item group, and which tab holds the detail. Use when the question is a general one about stock position or inventory health, or you need to route to turnover, ABC/XYZ, aging, warehouses or procurement."
---
# Inventory overview (Stock overview tab)

## Where the data is
Payload root is `inventory_intelligence`. Money is base currency INR; the window follows the page filter (`date_filter`, default 12m, shown in `inventory_intelligence.period`).
- `inventory_intelligence.stock_overview`: `total_skus`, `total_qty`, `total_value` (on-hand qty x valuation rate, positive stock only), `out_of_stock_count`, `low_stock_count`, `overstock_count`, `warehouse_count`, `health_score` (0-100, higher is better), `health_severity`.
- `inventory_intelligence.stock_overview.by_item_group`: top 15 groups with positive stock: `item_group`, `item_count`, `total_qty`, `stock_value`. Qty and value can arrive as numeric strings. Out-of-stock items are not in this list.
- `inventory_intelligence.tab_briefs.<turnover|abc-xyz|aging|procurement|warehouses>`: server-built `severity`, `headline`, `details`, `actions` per tab. Quote the headline, then verify with the tab data.
- `inventory_intelligence.generated_at`, `base_currency`, `period` for freshness and units.
`health_score` null means no stock value at all (not a fake 50). A group named "All Item Groups" is the ERPNext root group: items parked there lack a real classification.

## What it means
- Active SKU: item with any non-zero actual, reserved or ordered qty in a Bin. Dormant catalogue items are excluded.
- Out of stock: an item with a Bin at actual qty 0 or below. It is counted per Bin, so an item empty in one warehouse but stocked in another still counts. Risk dashboard counts per item across warehouses, so the two figures can differ.
- Low stock: stock above 0 but under 14 days of window sales. Overstock: stock above 90 days of window sales. Both need sales in the window.
- Health score = 100 minus 1.5 per overstock, 2.5 per low, 4 per out-of-stock item, each multiplied by 1,000,000 / max(stock value, 100,000). Small stock value makes each problem item cost more, so a few stock-outs can floor the score at 0.
- Bands: 80+ healthy, 60-79 good, 40-59 fair, 20-39 poor, below 20 critical.
- Healthy for a chemicals trader: out-of-stock under 10 percent of active SKUs, low plus overstock under 15 percent. Above 25 percent out of stock means regular lost or delayed sales, unless the items are drop-shipped (see warehouses).

## Reading patterns
- Out-of-stock high and stock value small: the trader is running thin, not lean. Check `procurement_insights.reorder_needed` and stale POs before blaming demand.
- Out-of-stock high but sales steady: items are likely sold direct-delivery from the supplier or made to order. Check `warehouse_analysis.by_warehouse` for a Direct Delivery warehouse before calling it a failure.
- Overstock count low but aging 181+ high: stock is old yet not above 90 days of sales, which usually means sales collapsed. Read `inventory-aging`.
- Health score 0 with small stock value: the score is saturated; judge by the counts and the capital in `dead_stock`.
- One item group holding most of the value: concentration risk; compare with the A-class list in `abc_xyz.top_items`.
- Warehouse count of 1 or 2 with large reserved qty: the shortage is a supply problem, see `inventory-warehouses`.

## Drill down
- `Bin` (item_code, warehouse, actual_qty, reserved_qty, ordered_qty, projected_qty, valuation_rate, stock_value): group by warehouse or item.
- `Item` (item_group, is_stock_item, disabled) joined to `Bin` for group views.
- `Item Reorder` (parent, warehouse, warehouse_reorder_level, warehouse_reorder_qty) to see which items have no reorder level set.
- `Stock Ledger Entry` (item_code, posting_date, actual_qty, voucher_type) for movement history.

## Answer playbook
- "How is stock?": fetch `inventory_intelligence.stock_overview`; give value, health word, out-of-stock share of active SKUs, then the tab that explains the worst count.
- "Why is health critical?": fetch `stock_overview`; show the counts times their weights and say the score is scale-sensitive.
- "Where is the money?": fetch `stock_overview.by_item_group`; name the top group and its share of `total_value`.
- "Which tab should I look at?": use the tab briefs severities; start with the highest severity.
- "Out of stock, which items?": fetch `inventory_intelligence.procurement_insights.reorder_needed` and filter current_stock 0; name the top three by `avg_daily_demand`.

## Reply shape
Headline with stock value and health word, then 3-4 bullets (stock-out share, capital in worst group, aging or reorder pressure), under 150 words. End with one action and owner, for example "Purchase team: raise Material Requests for the top 5 stocked-out items".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory")` once for instructions and topic data. Topics: `inventory_intelligence.stock_overview`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Say a figure is missing when the section is empty. Never invent a number or item.
