---
name: inventory-warehouses
description: "Stock by warehouse, reserved and on-order quantity, items split across warehouses, and inter-warehouse transfer recommendations on the Warehouses and transfers tab. Use when the question mentions warehouse, location, transfer, rebalance, reserved stock, committed stock, direct delivery, or stock that is in the wrong place."
---
# Inventory warehouses and transfers (Warehouses tab)

## Where the data is
- `inventory_intelligence.warehouse_analysis.by_warehouse`: per warehouse `warehouse`, `item_count`, `total_qty` (on hand), `stock_value` (INR), `reserved_qty`, `ordered_qty`, `pct_of_total` (share of stock value). Includes bins that hold only reserved or ordered qty. Qty fields can be numeric strings.
- `inventory_intelligence.warehouse_analysis`: `total_warehouses`, `total_stock_value`, `multi_warehouse_items` (top 20 by qty: `item_code`, `item_name`, `warehouse_count`, `total_qty`, `distribution` text such as "WH A: 3000 / WH B: 275").
- `inventory_intelligence.transfer_recommendations`: list (max 20) of `item_code`, `item_name`, `from_warehouse`, `to_warehouse`, `recommended_qty`, `reason`, `priority` (High or Medium). An empty list means no pair qualified, not an error.
- `inventory_intelligence.tab_briefs.warehouses` for the server headline.

## What it means
- Reserved qty comes from open Sales Orders; ordered qty from open Purchase Orders. Both are Bin fields and are only as clean as those documents: stale open orders inflate them.
- Reserved above on hand plus ordered is uncovered demand: orders that cannot be filled from current supply. The brief computes it as reserved minus on-hand minus ordered.
- Transfer rule: per item, a warehouse with demand under 14 days of cover is a destination, one over 60 days is a source. Quantity moves to give the destination 30 days, never taking the source below 30 days. High priority means destination cover under 7 days.
- Demand comes from sales by invoice-line warehouse (falls back to the invoice's set warehouse), so a warehouse that never bills directly has no demand signal and is never a source or destination.
- A single big warehouse is normal for a trader; over 85 percent in one place is concentration, not a fault, unless a second site is the sales point.
- A "Direct Delivery" style warehouse holds goods that ship supplier to customer; stock there is not available to other warehouses, so do not propose transfers from it.

## Reading patterns
- No transfers suggested but items split across warehouses: the split is not causing a shortage under the demand rule; check whether the small bin is simply a dropship or transit location.
- Reserved far above on hand: backlog of unfulfillable orders. Check the age of the Sales Orders before treating it as real demand.
- Ordered qty huge against on hand: either a large inbound or stale POs; compare with `procurement_insights.pending_orders` ages.
- One warehouse with low item_count but high value: few high-value chemicals; theft and damage exposure is concentrated, so insure and count more often.
- Item low in the billing warehouse but plentiful elsewhere: a transfer (Stock Entry, Material Transfer) is cheaper than a new PO.
- Warehouse with stock and zero sales: dead location; read `inventory-aging`.

## Drill down
- `Bin` (warehouse, item_code, actual_qty, reserved_qty, ordered_qty, projected_qty, valuation_rate): group by warehouse or item.
- `Warehouse` (company, parent_warehouse, is_group, disabled) to classify locations.
- `Sales Order Item` (item_code, warehouse, qty, delivered_qty, delivery_date) and `Sales Order` (status, transaction_date) for what is reserved and how old.
- `Purchase Order Item` (item_code, warehouse, qty, received_qty, schedule_date) for what is on order.
- `Stock Entry` (stock_entry_type Material Transfer, from_warehouse, to_warehouse) for past movements.

## Answer playbook
- "Where is our stock?": fetch `warehouse_analysis.by_warehouse`; give value and share per warehouse.
- "Do we need to transfer anything?": fetch `transfer_recommendations`; list High first with qty and reason; if empty say so and why (rule above).
- "Why is available stock so low?": fetch `by_warehouse`; compare reserved with on hand and ordered.
- "Which items are in more than one warehouse?": fetch `warehouse_analysis.multi_warehouse_items`; quote the distribution text.
- "Is reserved stock real?": query Sales Order Item for open lines with warehouse, group by transaction_date month; flag lines older than 90 days.

## Reply shape
Headline: "Rs X of stock across N warehouses; the largest holds P percent". Bullets: reserved versus on hand, transfers suggested or none, split items. Under 150 words. One action with owner, for example "Sales ops: review Sales Orders older than 90 days to release reserved qty".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory-warehouses")` once for instructions and topic data. Topics: `inventory_intelligence.warehouse_analysis`, `inventory_intelligence.transfer_recommendations`. Use `section` only for a narrower follow-up. Figures only from tool results. Name an empty recommendation list as empty. Never invent warehouses or quantities.
