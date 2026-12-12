---
name: manufacturing-capacity-oee
description: "The Manufacturing 'OEE analysis' and 'Capacity' tabs: OEE (availability, performance, quality), workstation hours worked, utilization, bottlenecks, efficiency by workstation and maintenance need, including why most are unmeasured and how to compute them from DocTypes. Use when the question is about OEE, machine utilization, capacity, bottlenecks, downtime, workstation performance, or maintenance."
---
# Manufacturing OEE and capacity

## Where the data is
- `get_manufacturing_overview.oee_analysis`: when measurable `oee_score_pct`, `availability_pct`, `performance_pct`, `quality_pct`, `oee_rating`, `benchmark_comparison` (all null in this build except `performance_pct`), `oee_data_note`.
  - otherwise only `message` ("No workstation data available for OEE calculation").
- `get_manufacturing_overview.capacity_utilization`: `message` when empty.
  - else `total_worked_hours`, `workstation_count`, plus null `overall_utilization_pct`, `available_capacity_pct`, `available_capacity_hours`, `capacity_constrained_stations`, `underutilized_stations`, `capacity_planning_status`, `capacity_data_note`.
- `get_manufacturing_overview.workstation_performance`: `message` or {workstation_count, `workstation_performance` list of {workstation, job_count, worked_hours, utilization_pct null, status null}, top_performer, bottom_performer}. Ranked by hours worked, NOT by efficiency.
- `get_manufacturing_overview.bottleneck_analysis`, `.maintenance_insights`: `message` when empty.
  - else null counts and a data note. `.efficiency_metrics`: `average_efficiency_pct`, per-workstation fields null, `efficiency_data_note`.
- `get_manufacturing_overview.raw_data.workstation_utilization`: list of {workstation, job_count, total_minutes} from submitted Job Cards in the period.
- `get_manufacturing_overview.tab_briefs.oee` and `.tab_briefs.capacity`: headline naming the prerequisite.
- Units: minutes and hours of actual Job Card time; percent where present.

## What it means
- Real signals: Job Card time per workstation (`total_time_in_mins`), job count, and `performance_pct` (produced / planned quantity). That is all.
- Not computed, by design: availability (needs Workstation working hours and holiday list for available minutes, plus downtime), quality (needs Quality Inspection or process-loss data), composite OEE (needs all three), utilization (worked / available hours), bottleneck severity (utilization above 80-90%), maintenance priority. The code stores null instead of a guess.
  - a composite built from two real factors would be false precision.
- EMPTY CASE: `oee_analysis.message` present and no `raw_data.workstation_utilization` rows means no Job Cards in the period, usually because no Work Orders with operations exist. Say OEE and capacity are unmeasurable, name what is missing, and do not quote any percent.
- Standard definitions to apply only from tool results: OEE = availability x performance x quality. Availability = (planned time - downtime) / planned time. Performance = (ideal cycle time x units made) / run time. Quality = good units / total units. World-class OEE is around 85%, typical plants 60% and below indicates large losses.
  - the weakest of the three is the constraint.
- Healthy utilization 70-85% of available hours; over 90% means no slack and queues; under 50% means idle assets.

## Reading patterns
- Hours worked concentrated on one workstation: de facto bottleneck candidate, but only confirmed with available hours and queue time.
- Work Orders without Job Cards: operations not in the BOM or routing, so worked hours are empty even though output exists.
- Performance above 100%: produced more than planned or planned qty understated; check Work Order qty edits.
- High worked hours, low produced quantity: slow cycle or rework.
  - compare Job Card `total_completed_qty` against `for_quantity` and `process_loss_qty`.
- Workstation with jobs but zero worked hours: time logs not captured on Job Cards (employees not clocking).
- Downtime Entry rows exist but availability null: availability is derivable by query, see drill down.

## Drill down
Job Card (workstation, operation, work_order, for_quantity, total_completed_qty, process_loss_qty, total_time_in_mins, posting_date, status); Job Card Time Log (from_time, to_time, time_in_mins, completed_qty). Workstation (workstation_name, working_hours child with start_time and end_time, production_capacity, holiday_list, status, hour_rate, total_working_hours). Downtime Entry (workstation, from_time, to_time, stop_reason, downtime). Operation and Work Order Operation (time_in_mins per unit, workstation, status) for ideal times. Quality Inspection (reference_name, status Accepted or Rejected, inspection_type). Asset Maintenance Log for planned maintenance. Compute availability, performance and quality by hand from these via run_pipeline, show the formula and inputs, and label the result "computed from Job Cards, not on the dashboard".

## Answer playbook
- "What is our OEE": fetch `get_manufacturing_overview.oee_analysis`.
  - empty: say unmeasurable and why.
  - with data: give `performance_pct` only, note availability and quality are not measured, offer the by-hand computation.
- "How utilised are our machines": fetch `capacity_utilization` and `raw_data.workstation_utilization`.
  - give hours worked per workstation.
  - utilization percent only if you compute it from Workstation working hours and say so.
- "Where is the bottleneck": rank workstations by worked hours, caveat it is not utilization, check Downtime Entry.
- "What needs maintenance": not measured; point to Asset Maintenance Log and Downtime Entry counts per workstation.
- "Why is this tab empty": explain no Work Orders or Job Cards, and the set-up steps below.

## Reply shape
Headline: "OEE cannot be measured: no Job Card data" or the measured hours and performance. Bullets: what is measured, what is missing and the DocType, top workstation by hours if any. Under 150 words. Next action: set Workstation working hours and Holiday List, add operations to BOMs, start Job Card time logging, record Downtime Entry.

## Grounding
Call `dashboard_snapshot(dashboard="Manufacturing", skill="nakhoda/manufacturing-capacity-oee")` once for instructions and topic data. Topics: `get_manufacturing_overview.capacity_utilization`, `get_manufacturing_overview.oee_analysis`, `get_manufacturing_overview.bottleneck_analysis`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name every null as unmeasured; never state an OEE, utilization or bottleneck rank that no tool returned.
