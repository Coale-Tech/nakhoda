---
name: manufacturing-work-orders
description: "The Manufacturing 'Overview' tab: Work Order counts, completion rate, planned vs produced quantity, open orders, monthly output trend, top produced items and pending Material Requests, with the empty-data answer. Use when the question is about work orders, production output, completion, what we produced, production vs plan, or production backlog."
---
# Manufacturing work orders and output

## Where the data is
- `get_manufacturing_overview.production_metrics`: `total_work_orders`, `completed_orders`, `open_work_orders`, `completion_rate_pct` (null when no orders), `total_production_qty`, `planned_production_qty`, `quantity_achievement_pct` (null when nothing planned), `monthly_growth_rate` (percent, latest month vs previous), `pending_material_requests`, `production_health` (sentence), `production_health_severity`.
- `get_manufacturing_overview.raw_data.summary` {total_orders, planned_qty, produced_qty}.
  - `.raw_data.work_orders` (list of {status, count, total_qty}, ALL TIME, not period filtered).
  - `.raw_data.top_items` (up to 10 {item_code, item_name, total_produced}).
  - `.raw_data.monthly_trend` (list of {month, planned_qty, produced_qty}).
  - `.raw_data.completed_order_count`.
  - `.raw_data.work_order_summary`.
- `get_manufacturing_overview.quality_metrics.on_time_completion_pct`.
  - `.efficiency_metrics.average_efficiency_pct`.
  - `.raw_data.efficiency` {produced_qty, planned_qty, efficiency_percent}.
- Quantities are in each item's stock UOM (kg, litres, nos).
  - do not add across UOMs without saying so. Period filters on `planned_start_date`.
- EMPTY CASE: `total_work_orders` 0, empty `work_orders`, `top_items`, `monthly_trend`, null percentages, and a `production_health` sentence such as "No Work Orders recorded, N pending material requests need action". Say: no submitted Work Orders exist for the period, so output, completion and trend cannot be measured. Do not report 0% completion.

## What it means
- `completion_rate_pct` = Completed Work Orders / all submitted Work Orders planned to start in the period. The health bands: over 90 on track, over 80 good, otherwise needs attention (high severity).
- `quantity_achievement_pct` = produced / planned over ALL Work Orders in the period, including ones still running, so it understates until orders close. `raw_data.efficiency.efficiency_percent` uses Completed orders only.
  - the gap between them is work in progress.
- `quality_metrics.on_time_completion_pct` is the same ratio as `completion_rate_pct` (completed over total).
  - it does NOT compare to `planned_end_date`. Do not call it on-time delivery.
  - compute true lateness from Work Order actual_end_date vs planned_end_date by run_pipeline.
- `efficiency_metrics.efficiency_trend` is a level label from the efficiency percent (over 75 "improving", over 60 "stable", else "declining"), not a time trend.
- `monthly_growth_rate` is percent change of the last month versus the one before, 0 when fewer than two months or the prior month is 0.
- Healthy: completion above 90%, achievement near 100% on completed orders (shortfall is process loss), few open orders older than planned_end_date. Concerning: completion under 80%, produced well below planned on Completed orders.
- `pending_material_requests` includes Purchase-type requests (see overview skill).

## Reading patterns
- Completion high but achievement low: orders closed short.
  - check `process_loss_qty` and whether produced_qty is booked on the Manufacture Stock Entry.
- Completion low, many Not Started: material not issued or capacity not scheduled.
  - look at `required_items` transferred quantities.
- Many In Process with old planned_start_date: stuck WIP; close or cancel stale orders.
- One item dominates `top_items`: concentration risk in a single product line.
- Monthly produced swings with planned flat: unreliable supply or breakdowns; compare to downtime.
- Zero Work Orders but Stock Entries of purpose Manufacture or Repack: production is booked without Work Orders and is invisible here.

## Drill down
Work Order: group by status, production_item, month of planned_start_date, fg_warehouse; compute produced_qty / qty, late = actual_end_date > planned_end_date or open and planned_end_date < today. Work Order Item (item_code, required_qty, transferred_qty, consumed_qty) for material shortage. Job Card by work_order. BOM (item, is_active, is_default). Stock Entry where stock_entry_type is Manufacture or Material Transfer for Manufacture, joined by work_order. Material Request filtered by material_request_type = Manufacture and status.

## Answer playbook
- "What have we produced": fetch `get_manufacturing_overview.production_metrics`.
  - quantity produced vs planned, completed vs total.
  - `raw_data.top_items` for what.
  - with no orders, say none recorded.
- "Are we on plan": completion and achievement; explain the WIP gap if both are given.
- "Which products": `raw_data.top_items` with quantities and UOM caveat.
- "How many orders are open / late": `open_work_orders` from the snapshot; late count by run_pipeline.
- "Is output growing": `raw_data.monthly_trend` and `monthly_growth_rate`; needs at least two months of data.

## Reply shape
Headline: Work Orders completed over total with the rate, or "no Work Orders recorded". Bullets: produced vs planned qty, open orders, top item, pending Material Requests. Under 150 words. Next action naming the DocType: close stale Work Orders, or create Work Orders from BOMs.

## Grounding
Call `dashboard_snapshot(dashboard="Manufacturing", skill="nakhoda/manufacturing-work-orders")` once for instructions and topic data. Topics: `get_manufacturing_overview.production_metrics`, `get_manufacturing_overview.raw_data`. Use `section` only for a narrower follow-up. Every figure from a tool result with its UOM. Name nulls as unmeasured; never turn null into 0%.
