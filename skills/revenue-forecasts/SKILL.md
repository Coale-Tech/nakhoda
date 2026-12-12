---
name: revenue-forecasts
description: "The 30-day sales forecast with its range and reliability, how stale the training data is, and the item demand forecast with reorder alerts. Use when the question is about the Forecasts tab: expected sales next month, projection, forecast accuracy or error, can we trust the forecast, what to reorder, stock cover."
---
# Forecasts tab

## Where the data is

Root `sales_intelligence`. Currency `sales_intelligence.base_currency`.

Sales forecast:
- Daily rows: `sales_intelligence.forecasts.sales_forecast.forecast` (30 rows with `ds`, `yhat`, `yhat_lower`, `yhat_upper`).
- Summary: `sales_intelligence.forecasts.sales_forecast.forecast_summary` (`total_forecast`, `avg_daily_forecast`, `trend` up, down or stable, `days`, `first_day`, `stale_days`, `quality_note`).
- Error: `sales_intelligence.forecasts.sales_forecast.metrics` (`smape`, `rmse`, `mae`, `n_points`, `horizon_days`, `method_tested`).
- History used: `sales_intelligence.forecasts.sales_forecast.data_range` (`start`, `end`, `days`). Method name: `sales_intelligence.forecasts.sales_forecast.method`.

Demand forecast:
- Counts: `sales_intelligence.forecasts.demand_forecast.summary` (`total_items_analyzed`, `reorder_now_count`, `monitor_count`, `adequate_count`).
- Alerts: `sales_intelligence.forecasts.demand_forecast.reorder_alerts` (top 20 with `item_code`, `monthly_forecast`, `current_stock`, `months_cover`, `status`).
- Total items: `sales_intelligence.forecasts.demand_forecast.total_items`.

Other:
- Server brief: `sales_intelligence.tab_briefs.rev-forecasts`.
- Not in the snapshot: the by-product-group and by-territory projections lower on the tab. Query Sales Invoice by month instead.
- Empty cases: `stale_days` of 0 or absent means the history reaches today. `yhat_lower` of 0 on every day means the downside is floored at zero.

## What it means

- The method is a least-squares linear trend over the daily history plus a band of plus or minus two residual standard deviations.
- With fewer than 7 observed days it falls back to the historical mean.
- It has no seasonality, price or pipeline input. It is directional only.
- `smape` is the error of the trend against its own history. Page bands: below 20 high reliability, 20 to 40 medium, 40 or above low.
- Daily sales are lumpy, with some zero days. Errors above 40 are common for a trading business. The point forecast should not become a plan number.
- `stale_days` is how long ago the last training invoice was. Above 30 days the page flags it. The gap days were never seen.
- Scenarios: downside is the sum of daily `yhat_lower`, base is `total_forecast`, upside is the sum of `yhat_upper`. If `yhat_lower` is all zero, say there is no usable downside.
- Demand: `months_cover` is current stock divided by `monthly_forecast`.
- `reorder_now` means cover is short against supplier lead time. `monitor` is borderline. `adequate` is fine.
- For imported chemicals, lead time plus port clearance often exceeds a month, so even 1 to 2 months of cover can need action.
- A large `reorder_now_count` against small revenue can include slow movers. Sort by `monthly_forecast`.

## Reading patterns

- High `smape` and a wide band: do not quote the total as a target. Give the range of downside, base and upside.
- Large `stale_days`: refresh invoices first. Say the projection rests on old data.
- Forecast `trend` up while trailing 12-month growth is negative: the model fits a short upswing. Ask for the seasonal pattern from `revenue_metrics.monthly_sales`.
- Reorder alerts with zero `current_stock` and high `monthly_forecast`: stock-out risk. Check open Sales Orders for those items.
- Many `reorder_now` items but low `backlog_value` in revenue-overview: the alerts may be forecast noise, not committed demand.
- Forecast total far above the last three complete months of `monthly_sales`: treat as optimistic unless Sales Orders support it.
- `n_points` small against `data_range.days`: many zero days, so accuracy is poor by construction.

## Drill down

- Sales Invoice by `posting_date` (sum `base_net_total`) for history.
- Sales Order (`transaction_date`, `per_delivered`, `delivery_date`, `base_net_total`) for committed demand.
- Bin (`item_code`, `warehouse`, `actual_qty`, `projected_qty`, `reserved_qty`, `ordered_qty`) for stock.
- Item Reorder (`warehouse_reorder_level`, `warehouse_reorder_qty`) and Purchase Order Item (open `qty`, `schedule_date`) for inbound.

## Answer playbook

- "What will sales be next month?": give `total_forecast` as a range from the scenario sums. Add `smape` and `stale_days`, and say it is directional.
- "Can I trust the forecast?": `smape` band, `stale_days`, method, `n_points`. Recommend planning on the range.
- "What should we reorder?": `reorder_alerts` ordered by `monthly_forecast`. List top items with `months_cover`. Cross-check inbound Purchase Orders with run_pipeline.
- "Is the forecast growing?": `trend`, and compare `avg_daily_forecast` with the recent daily average from `revenue_metrics.weekly_sales`.
- "Why is the downside zero?": the lower bound is floored at zero because the daily spread is wide.

## Reply shape

Headline: 30-day forecast total with range and reliability band. Bullets: staleness, trend against trailing growth, top reorder items. Under 150 words. Action: "Planner: raise Material Requests for the reorder_now items with under one month of cover."

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/revenue-forecasts")` once for instructions and topic data. Topics: `sales_intelligence.forecasts`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Say the model is a simple trend. Do not present the forecast as a commitment.
