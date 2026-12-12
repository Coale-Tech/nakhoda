---
name: risk-operational
description: "Operational risk: stock-out risk by item group, supplier delivery reliability, supplier concentration and invoice cancellation rate on the Operational Risk tab. Use when the question mentions operational risk, stock-outs as a risk, supplier reliability, late deliveries, cancelled purchase orders, key supplier dependence, or process errors."
---
# Operational risk (Operational Risk tab)

## Where the data is
Under `risk_intelligence.operational_risk`:
- `inventory_risks` (per item group, worst first): `item_group`, `total_items`, `stockout_items`, `stock_value` (INR, remaining stock), `stockout_risk_score`, `risk_category`. `top_inventory_risk` is the first row.
- `supplier_performance` (up to 20 suppliers with more than 5 POs in 12 months, by value): `supplier`, `supplier_name`, `total_orders`, `total_value`, `avg_delay_days`, `cancelled_orders`, `reliability_risk_score`, `risk_category`. `worst_supplier` is the highest score.
- `process_risks`: `invoice_error_rate` (cancelled Sales Invoices as percent of all), `average_approval_time` and `system_downtime_incidents` (always null: not measured).
- `risk_intelligence.overview.risk_components.operational_risk` for the component score; `overview.total_items` for the SKU base; `risk_intelligence.tab_briefs.operational` for the headline.
Supplier concentration (top supplier's share of 12-month purchases) feeds the score but has no figure in this section; use the risk matrix row "Key Supplier Failure" at `risk_intelligence.overview.risk_matrix`.

## What it means
- Stock-out: an active SKU (any actual, reserved or ordered qty) whose total across warehouses is 0 or below. Group score = stock-out items / items in the group x 100. Per-group counts are by item group, so an "All Item Groups" row means unclassified items.
- Operational component = 40 percent stock-out rate + 40 percent top supplier share + 20 percent invoice cancel rate.
- Supplier delay = first Purchase Receipt date minus the PO due date (schedule date); an open PO past due counts as late by days past due; POs not yet due are excluded. Reliability score = delay days / 30 x 50 plus cancellation rate x 50, capped at 100.
- Healthy: stock-out rate under 10 percent; top supplier share under 30 percent (over 40 percent is dependency); average delay under 3 days; cancellation rate under 10 percent; invoice cancel rate under 2 percent.
- Delay can be negative or near zero because receipts are booked on the PO date; judge reliability together with cancelled orders.
- Cancelled POs are counted among the supplier's orders; high cancellation may be our own cancellations, not supplier failure.

## Reading patterns
- Many stock-outs but suppliers deliver on time: the problem is reorder levels or purchasing triggers, not suppliers. See `inventory-procurement`.
- Stock-outs and late suppliers together: supply chain issue; find the supplier of the stocked-out items in Purchase Order Item.
- One supplier with a very large `total_value` and a low score: dependence is high even though reliability is good; qualify a second source.
- Invoice error rate rising: wrong invoices cancelled and re-issued; GST consequence (IRN cancellation within 24 hours, otherwise credit note) and customer disputes.
- Null approval time and downtime: unmeasured, not zero; do not claim they are fine.
- Stock-out group has little stock value left: little cash at stake in that group but sales are being lost.
- Worst supplier labelled Low: all scores may be low; name it as relatively worst, not as a problem.

## Drill down
- `Bin` (item_code, warehouse, actual_qty, reserved_qty, ordered_qty) with `Item` (item_group, is_stock_item).
- `Purchase Order` (supplier, transaction_date, schedule_date, status, docstatus) and `Purchase Receipt Item` (purchase_order, parent) with `Purchase Receipt` (posting_date): delays.
- `Purchase Invoice` (supplier, grand_total, posting_date): supplier share of spend.
- `Sales Invoice` (docstatus 2 for cancelled; cancel reason via `Version`): error causes.
- `Item Supplier` (parent, supplier) to map stocked-out items to suppliers.

## Answer playbook
- "Where is stock-out risk?": fetch `operational_risk.inventory_risks`; groups by stock-out items and score.
- "Which suppliers are unreliable?": fetch `operational_risk.supplier_performance`; sort by `reliability_risk_score`; give delay and cancellations.
- "Are we dependent on one supplier?": fetch `risk_intelligence.overview.risk_matrix` row Key Supplier Failure; then query Purchase Invoice by supplier for share.
- "How good are our processes?": fetch `operational_risk.process_risks`; give cancel rate; say approval time and downtime are not measured.
- "What is the single biggest operational risk?": compare `top_inventory_risk` and `worst_supplier` with the matrix rows.

## Reply shape
Headline: "Operational risk is score (band): N of M active items are out of stock". Bullets: the worst group, supplier reliability finding, supplier concentration or error rate. Under 150 words. One action with owner, for example "Purchase manager: reset reorder levels for the stocked-out groups and qualify a second supplier for the top supplier's items".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk-operational")` once for instructions and topic data. Topics: `risk_intelligence.operational_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name null process metrics as unmeasured. Never invent suppliers or rates.
