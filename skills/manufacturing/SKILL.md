---
name: manufacturing
description: "Overview of the Manufacturing dashboard (Work Order, Job Card, Workstation, Material Request): what is measured, what is deliberately not, what to say when no Work Orders exist, and which tab skill to load. Use for broad questions such as 'summarise manufacturing', 'how is production', 'why is manufacturing empty or blank', 'do we manufacture', or anything spanning output, OEE, capacity, forecast and cost."
---
# Manufacturing overview

## Where the data is
Root key `get_manufacturing_overview`. Call `dashboard_snapshot` with dashboard="Manufacturing", then fetch `section` for depth.
- `get_manufacturing_overview.production_metrics`: `total_work_orders`, `completed_orders`, `open_work_orders`, `completion_rate_pct`, `total_production_qty`, `planned_production_qty`, `quantity_achievement_pct`, `monthly_growth_rate`, `pending_material_requests`, `production_health`, `production_health_severity` (skill `manufacturing-work-orders`).
- `.oee_analysis`, `.capacity_utilization`, `.workstation_performance`, `.bottleneck_analysis`, `.maintenance_insights`, `.efficiency_metrics` (skill `manufacturing-capacity-oee`).
- `.production_forecast`, `.cost_analysis`, `.quality_metrics`, `.recommendations` (skill `manufacturing-forecast-cost`).
- `.raw_data`: `summary`, `work_orders` (status rows), `efficiency`, `top_items`, `monthly_trend`, `workstation_utilization`, `work_order_summary`, `completed_order_count`.
- `.tab_briefs.<oee|capacity|forecast|recommendations>`: server sentences naming the missing prerequisite.
- A top-level `error` key means the collector failed; report it and stop.
- Period: YTD is the calendar year from January 1.
  - Work Orders are bucketed by `planned_start_date`, Job Cards by `posting_date`.
  - only submitted (docstatus 1) records count, and drafts are invisible here.

## What it means
- Measured for real: Work Order counts and status, planned vs produced quantity, completed count, monthly trend, top produced items, Job Card minutes and job count per workstation, pending Material Requests.
- Deliberately NOT computed (null or a `message`): availability, quality, composite OEE, utilization percent, per-workstation efficiency, bottlenecks, maintenance priority, cost per unit, first pass yield, defect ppm. The code returns null rather than an estimate.
  - so do you.
- EMPTY CASE: when `production_metrics.total_work_orders` is 0 every other block says "No ... data available" and `completion_rate_pct` is null. That means no submitted Work Orders in the period, not a failing factory. For a trading business such as a chemicals trader (JKM Chemtrade) this is the expected state: goods are bought and sold, not produced. Say that, and point to the DocTypes below if production does exist.
- `pending_material_requests` counts submitted Material Requests in status Pending or Partially Ordered of ANY type, including Purchase requests. It is not a production backlog unless `material_request_type` is Manufacture.
- Zero alerts in `recommendations` is not an all clear; the engine has nothing to evaluate without Work Orders.

## Reading patterns
- Work Orders 0 and pending Material Requests above 0: purchasing requests exist.
  - check their type, they are probably procurement.
- Work Orders exist but no Job Cards: routing and operations are not used.
  - only quantity metrics work, OEE and capacity stay unmeasurable.
- Produced far below planned on Completed orders: yield or process loss.
  - look at `process_loss_qty` on Work Order and Job Card.
- Many open orders versus completed: scheduling or material shortage.
  - check Work Order Item required vs transferred.
- Output rising but completion rate falling: starting more than finishing (WIP build-up).
- Trader doing repacking or blending in Stock Entry without Work Orders: the activity is invisible here.
  - see drill down.

## Drill down
Work Order (production_item, qty, produced_qty, status, planned_start_date, planned_end_date, actual_end_date, bom_no, wip_warehouse, fg_warehouse, process_loss_qty, total_operating_cost), Job Card (workstation, operation, work_order, for_quantity, total_completed_qty, total_time_in_mins, process_loss_qty), Workstation (working_hours, production_capacity, hour_rate, status), BOM (item, quantity, raw_material_cost, total_cost, is_active), Downtime Entry (workstation, from_time, to_time), Quality Inspection (status, inspection_type, reference_name), Production Plan, Material Request (material_request_type, status). For firms without Work Orders: Stock Entry where purpose is Repack or Manufacture (stock_entry_type, items with s_warehouse and t_warehouse), Batch, Item (item_group, has_batch_no).

## Answer playbook
- "Summarise manufacturing": snapshot.
  - if `total_work_orders` is 0 say no production is recorded in the period, name the 2-3 unmeasured areas, give pending Material Request count with the type caveat, and one set-up action.
- "How is production going" with data: completion rate, quantity achievement, open orders, top item.
- "What is our OEE": load `manufacturing-capacity-oee`; never produce a score from this payload.
- "Do we manufacture": check Work Order and Stock Entry purpose Repack or Manufacture counts by run_pipeline before answering.
- "Why is everything blank": explain the empty case and the DocTypes to start recording.

## Reply shape
Headline with the key number (Work Orders and completion rate, or "no Work Orders recorded in the period"). 3-4 bullets: output versus plan, what is unmeasurable and why, pending Material Requests. Under 150 words. Next action naming the DocType: create BOMs and Work Orders, set Workstation working hours, or clear the Material Requests.

## Grounding
Call `dashboard_snapshot(dashboard="Manufacturing", skill="nakhoda/manufacturing")` once for instructions and topic data. Topics: `get_manufacturing_overview.production_metrics`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name every null as unmeasured. Never invent OEE, yield, utilization or unit cost.
