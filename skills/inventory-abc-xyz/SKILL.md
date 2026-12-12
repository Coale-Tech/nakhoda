---
name: inventory-abc-xyz
description: "ABC/XYZ classification: which items carry the sales value (A, B, C), how stable their demand is (X, Y, Z), the 3x3 matrix and the stocking strategy per cell. Use when the question mentions ABC, XYZ, Pareto, class A items, erratic demand, safety stock policy, or which items to control tightly."
---
# Inventory ABC/XYZ (ABC/XYZ tab)

## Where the data is
Under `inventory_intelligence.abc_xyz`:
- `summary`: `a_count`, `b_count`, `c_count`, `x_count`, `y_count`, `z_count`; `total_items` (items that sold in the window, so larger than the stocked SKU count); `classification_date`.
- `abc_summary` list: `class`, `item_count`, `total_value` (sales value in the window, INR). `xyz_summary`: `class`, `item_count`.
- `matrix` list of 9 cells `AX`..`CZ`: `item_count`, `total_value` (sales), `stock_value` (stock on hand today). Cells with no items are absent.
- `top_items` (top 50 by sales value): `item_code`, `item_name`, `item_group`, `total_value`, `total_qty`, `avg_monthly_qty`, `stock_qty`, `stock_value`, `cv`, `abc_class`, `xyz_class`, `abc_xyz_class`, `strategy`.
- `inventory_intelligence.tab_briefs.abc-xyz` for the A-class share headline.
`cv` of 999 means fewer than 2 months of sales: the item is treated as Z, not measured.

## What it means
- ABC ranks items by sales value in the window; cumulative share up to 80 percent is A, up to 95 percent is B, the rest C. It is sales value, not stock value.
- XYZ uses the coefficient of variation of monthly sold qty: below 0.5 is X (stable), below 1.0 is Y (variable), otherwise Z (erratic).
- The monthly series only has months in which the item sold, so intermittent items can look steadier than they are. Treat X with few sold months with care.
- Strategy per cell comes from the code: AX tight control with frequent review; AY buffer stock; AZ critical review or drop-ship; BX standard reorder; BY and BZ periodic review with larger buffers for Z; CX and CY bulk reorder; CZ consider discontinuing.
- Healthy shape: A about 20 percent of items and about 80 percent of value. Class A with `stock_value` 0 is the biggest risk: the money items have no stock.

## Reading patterns
- A-class item with `stock_qty` 0: stock-out on a top earner. Treat before anything else; link to `inventory-procurement` for its reorder and POs.
- Many AZ items: high value but erratic demand. Hold safety stock only if lead time is long, otherwise order against confirmed sales orders or drop-ship.
- CZ cell holding material `stock_value`: candidate for write-down, see `inventory-aging`.
- A-class share above 85 percent from fewer than 15 items: concentration risk; one supplier delay hits most revenue.
- Large Z count vs X count: demand is project-driven (typical of industrial chemicals); the forecast reorder flags will be noisy.
- `matrix` cell with high `total_value` and low `stock_value`: under-stocked relative to what it sells.

## Drill down
- `Sales Invoice Item` (item_code, stock_qty, base_amount) joined to `Sales Invoice` (posting_date, customer): group by item_code, month; add customer to see whether one buyer drives an AZ item.
- `Bin` (item_code, warehouse, actual_qty, stock_value) for current cover.
- `Item` (item_group, lead_time_days) and `Item Reorder` (warehouse_reorder_level) for the control parameters of A items.
- `Purchase Order Item` (item_code, qty, received_qty) for what is already on order.

## Answer playbook
- "Which items matter most?": fetch `abc_xyz.top_items`; list the first five with sales value share and stock.
- "How concentrated is revenue?": fetch `abc_xyz.abc_summary`; A share of total_value and A share of items.
- "Where is demand erratic?": fetch `abc_xyz.matrix`; name AZ and BZ counts and values.
- "What do we do with class X items?": fetch `abc_xyz.top_items` rows with that class; quote the `strategy` text.
- "Any A items out of stock?": fetch `abc_xyz.top_items`; filter `abc_class` A with `stock_qty` 0; then query Purchase Order Item for open orders.

## Reply shape
Headline: "N A-class items carry P percent of sales value". Bullets: stock-outs among A items, the AZ exposure, CZ stock to review. Under 150 words. One action with owner, for example "Purchase team: confirm safety stock for the A items with zero stock".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory-abc-xyz")` once for instructions and topic data. Topics: `inventory_intelligence.abc_xyz`. Use `section` only for a narrower follow-up. Figures only from tool results. State that `top_items` shows 50 of the classified items. Never invent a class.
