---
name: inventory-procurement
description: "Reorder needs, forecast cover (reorder now / monitor / adequate), open purchase orders and their age, and supplier lead time as seen from stock on the Procurement tab of Inventory. Use when the question mentions reorder, what to buy, stock-out risk, months of cover, pending or stale purchase orders, supplier delivery time, or demand forecast for stock."
---
# Inventory procurement and reorder (Procurement tab)

## Where the data is
- `inventory_intelligence.procurement_insights.reorder_needed` (top 20 by demand) and `reorder_count` (full count): `item_code`, `item_name`, `current_stock`, `reorder_level` (effective trigger), `avg_daily_demand`.
- `inventory_intelligence.procurement_insights.pending_orders` (20 oldest open POs) and `pending_orders_count`: `name`, `supplier_name`, `transaction_date`, `grand_total` (INR), `status`, `days_pending`.
- `inventory_intelligence.procurement_insights.supplier_performance` (top 15 suppliers by PO value in window): `supplier_name`, `order_count`, `total_value`, `avg_lead_time` (days, null when no receipts linked).
- `inventory_intelligence.demand_planning`: `summary` (`total_items`, `reorder_now_count`, `monitor_count`, `adequate_count`), `reorder_alerts` (20 most urgent: `item_code`, `monthly_forecast`, `current_stock`, `months_cover`, `status`), `forecast_date`. `months_cover` null means no forecast demand.
- `inventory_intelligence.tab_briefs.procurement` for the server headline; `stock_overview.out_of_stock_count` for context.

## What it means
- Reorder candidate: item sold in the window and stock at or below max(configured reorder level, 14 days of average daily sales). `reorder_level` shows whichever applies; an item with no Item Reorder row is judged on 14 days only.
- Forecast cover: weighted mean of the last 3 completed months of sales (weights 20/30/50, newest highest), zero-filled. Cover = stock / forecast. Under 1.5 months is reorder now, under 3 is monitor, else adequate.
- The two lists differ on purpose: reorder_count is days-based on the page window; demand planning is months-based on recent months, so counts will not match. Quote both with their definition.
- Pending PO: submitted, status not Completed, Closed or Cancelled, oldest first, not windowed. Over 90 days pending is stale in the brief. Open POs also feed Bin `ordered_qty` and projected qty, so stale ones hide real shortages from planning.
- `avg_lead_time` is PO date to first linked Purchase Receipt date. Near-zero values usually mean POs are raised after goods arrive, not that suppliers are instant.
- Severity in the brief: high when open POs exceed 10 or reorder items exceed 5.

## Reading patterns
- Reorder list long and open POs old: purchasing is not closing the loop; chase or cancel before raising new POs.
- Reorder item with current stock 0 and an open PO: ask for the supplier date; if PO is over 60 days, treat it as not coming.
- Reorder_now high but demand_planning adequate for the same item: demand fell in recent months; confirm with `abc_xyz`.
- Supplier with highest PO value and tiny lead time: lead time is back-dated; use PO schedule date against receipt date (Procurement dashboard) for true reliability.
- Open POs "To Receive and Bill" for a year: goods probably received but receipt not booked, or PO should be closed; check Purchase Receipt Item links.
- Large `ordered_qty` in `warehouse_analysis` but old POs: projected stock is overstated.
- MSME suppliers (payment within 45 days under section 43B(h)) on stale POs: also a payment-risk item, see `risk-payables`.

## Drill down
- `Purchase Order` (supplier, transaction_date, schedule_date, status, per_received, per_billed, base_grand_total) and `Purchase Order Item` (item_code, qty, received_qty, warehouse): group by supplier or age.
- `Purchase Receipt` (posting_date, supplier) and `Purchase Receipt Item` (purchase_order, item_code, qty): receipts against a PO.
- `Item Reorder` (parent, warehouse_reorder_level, warehouse_reorder_qty) and `Item` (lead_time_days, safety_stock) to set levels.
- `Material Request` (status, material_request_type Purchase) for requests not yet converted.
- `Bin` (projected_qty, ordered_qty) to see the effect of open POs.

## Answer playbook
- "What should we buy?": fetch `procurement_insights.reorder_needed`; list top items by demand with stock and trigger; add the forecast status from `demand_planning.reorder_alerts`.
- "How urgent is it?": fetch `demand_planning.summary` and the first alerts; quote months of cover.
- "Which POs are stuck?": fetch `procurement_insights.pending_orders`; sum `grand_total` for those over 90 days, name the oldest.
- "How reliable are suppliers?": fetch `procurement_insights.supplier_performance`; give order count, value, lead time, caveat on near-zero lead time.
- "Why are we out of stock?": combine stock-outs, open PO ages and missing reorder levels (query Item Reorder for items with none).

## Reply shape
Headline: "N items are below reorder level and M POs are open, K older than 90 days worth Rs X". Bullets: top three items to buy, stalest PO, lead-time caveat. Under 150 words. One action with owner, for example "Purchase manager: close or chase POs older than 90 days, then raise Material Requests for the top reorder items".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory-procurement")` once for instructions and topic data. Topics: `inventory_intelligence.procurement_insights`, `inventory_intelligence.demand_planning`. Use `section` only for a narrower follow-up. Every figure from a tool result. `reorder_needed` shows 20 of `reorder_count`; say so. Never invent items or dates.
