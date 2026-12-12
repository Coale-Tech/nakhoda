---
name: manufacturing-forecast-cost
description: "The Manufacturing 'Production forecast' and 'Recommendations' tabs plus quality and cost blocks: three-month output forecast, forecast confidence, production cost per unit, labour/material/overhead split, first pass yield, defect rate and rule-based recommendations. Use when the question is about forecasting production, expected output, cost of production, cost per unit, quality or yield, or what manufacturing should do next."
---
# Manufacturing forecast, cost, quality and recommendations

## Where the data is
- `get_manufacturing_overview.production_forecast`: `message` ("Insufficient data for production forecasting") when under 3 months of Work Order history.
  - else `current_monthly_avg`, `trend_direction`, `monthly_growth_rate` (units per month, not percent), `quarterly_forecast` (3 rows of {month 1-3, forecasted_quantity, confidence}), `forecast_reliability`.
- `get_manufacturing_overview.cost_analysis`: always null in this build: `total_production_cost`, `cost_per_unit`, `labor_cost_pct`, `material_cost_pct`, `overhead_cost_pct`, `cost_efficiency`, with `cost_data_note`.
- `get_manufacturing_overview.quality_metrics`: `first_pass_yield_pct`, `defect_rate_ppm`, `quality_status`, `quality_trends` all null with `quality_data_note`.
  - `on_time_completion_pct` is just the completion rate (see `manufacturing-work-orders`).
- `get_manufacturing_overview.recommendations`: list of {priority, category, title, description, actions}.
  - can be `[]`.
- `get_manufacturing_overview.raw_data.monthly_trend` is the input to the forecast. `get_manufacturing_overview.tab_briefs.forecast` and `.tab_briefs.recommendations` explain empties.
- Units: forecast in item stock UOM summed across items; cost fields would be INR but are unavailable.
- EMPTY CASE: no Work Orders means no forecast, no cost, no quality, no recommendations. Say each is unmeasurable because no history exists, not that the outlook is flat.

## What it means
- Forecast = mean of the last up to 6 months of produced quantity, plus (last minus first) / n x step. It is a straight-line extrapolation on a handful of points.
  - `confidence` is "medium" when the slope is under 10% of the mean, else "low". Treat it as indicative only, and never present it as demand-based.
- It ignores seasonality, order book, raw material availability and capacity. For a plan that matters, compare it with open Sales Orders and Production Plan.
- Cost: nothing computed. Real sources are Work Order `total_operating_cost`, `actual_operating_cost`, Job Card `hour_rate` x time, BOM `raw_material_cost` and `total_cost`, and the Manufacture Stock Entry valuation.
- Quality: nothing computed. Real sources are Quality Inspection results and Work Order or Job Card `process_loss_qty`. First pass yield = units accepted at first inspection / units inspected.
- Recommendations fire only if Work Orders exist AND completion rate is under 80% (priority high), plus a generic quality-monitoring item when any production data exists. A blank list means the rules found nothing to flag, not that production is fine.
- Healthy: forecast confidence "medium", completion above 90%, cost per unit stable month to month. Concerning: negative trend with low confidence, cost per unit rising faster than selling price.

## Reading patterns
- Forecast rising while completion rate falls: planned volumes are growing but finishing is not.
  - the number is optimistic.
- `trend_direction` "decreasing" and open Sales Orders for the same items rising: capacity or supply is the limit, not demand.
  - check Work Order Item shortages.
- Three months of tiny quantities: forecast is noise; do not quote it as a plan.
- Cost per unit wanted but no Job Cards: only BOM standard cost exists; label it standard, not actual.
- High-priority recommendation about completion with only one or two orders: small sample; check which orders.
- No history at all and the business trades goods: the right answer may be that manufacturing is not a business line here.
  - see overview skill.

## Drill down
Work Order (production_item, qty, produced_qty, planned_start_date, total_operating_cost, actual_operating_cost, process_loss_qty): group by item and month. BOM (item, raw_material_cost, operating_cost, total_cost, is_default). Job Card (hour_rate, total_time_in_mins, process_loss_qty). Stock Entry with stock_entry_type Manufacture (total_outgoing_value, total_incoming_value, value_difference). Quality Inspection (status, item_code, inspection_type). Production Plan and Material Request (material_request_type = Manufacture) for the forward plan; Sales Order Item for demand to cover.

## Answer playbook
- "What will we produce next quarter": fetch `get_manufacturing_overview.production_forecast`.
  - with rows give the three months and the confidence.
  - empty: say insufficient history (needs 3 months of Work Orders) and offer open Sales Order quantities as the demand view.
- "What does it cost to make X": say cost is not computed.
  - run_pipeline on BOM total_cost for the item, or Work Order operating cost, labelled standard or actual.
- "What is our yield / defect rate": not measured.
  - point to Quality Inspection and process loss.
  - give counts only if a query returns them.
- "What should manufacturing do": fetch `recommendations` and `tab_briefs.recommendations`.
  - if empty say so and give the set-up actions.
- "Is the forecast reliable": explain the straight-line method and the confidence rule.

## Reply shape
Headline: forecast for next month with confidence, or "no forecast: no production history". Bullets: method limit, missing cost and quality inputs with DocType, any triggered recommendation. Under 150 words. Next action: create BOMs and Work Orders, enable Quality Inspection on Stock Entry, set Workstation hour rates.

## Grounding
Call `dashboard_snapshot(dashboard="Manufacturing", skill="nakhoda/manufacturing-forecast-cost")` once for instructions and topic data. Topics: `get_manufacturing_overview.production_forecast`, `get_manufacturing_overview.cost_analysis`, `get_manufacturing_overview.quality_metrics`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name every null as unmeasured; never invent a unit cost, yield or forecast.
