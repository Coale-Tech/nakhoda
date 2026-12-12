---
name: procurement-forecast
description: "Purchase spend history, the next three months of forecast spend, trend direction and category run-rate. Use when the question is about the Forecasts and planning tab: what will we spend next month or quarter, purchasing budget, spend trend, is spend going up, category forecast, how reliable is the forecast."
---
# Spend Forecast and Planning

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`:
- `procurement_intelligence.forecasts.status`: "success" or "insufficient_data". With insufficient data only `historical` and a `message` ("Need at least 6 months of data for forecasting") are present.
- `procurement_intelligence.forecasts.historical`: 24 months plus the running month: `period` (YYYY-MM), `spend` (INR, tax-inclusive Purchase Invoice total), `partial` (true for the running month).
- `procurement_intelligence.forecasts.forecasts`: 3 rows `period`, `predicted_spend`.
- `procurement_intelligence.forecasts.avg_monthly_spend`: average of the last 6 complete months.
- `procurement_intelligence.forecasts.trend_direction` ("up" or "down") and `trend_amount` (absolute slope, INR per month).
- `procurement_intelligence.forecasts.category_forecast` (top 10): `category`, `avg_monthly_spend`, `forecast_3m`.
- `procurement_intelligence.tab_briefs.forecasts.headline`.
History and forecast ignore `date_filter`. The forecast is empty when `status` is not "success". Compare with `purchase_analytics.pending_value` for commitments.

## What it means
- Forecast = straight-line least-squares fit on complete months starting at the first month with spend, then extended three months and floored at 0. The running month is shown but excluded from the fit.
- No seasonality, no price or volume split, no open-order input, and no fit-quality number is returned. Judge fit by eye from `historical`: if monthly values jump around by more than 30% either side of the average, the line is a weak guide.
- `trend_amount` is the slope per month. For a trader with lumpy bulk buys, one large month can swing it. Look at the last 6 months against the first 6 months.
- `category_forecast` is a different method: trailing 12 months of item spend divided by 12, held flat for 3 months. It is pre-tax and by Item Group, so it will not add up to the main forecast, which is tax-inclusive and trend-based.
- "Uncategorised" in the categories means items in the root group, so the category forecast cannot be used for budgeting that part.
- A forecast below the trailing average while open POs are high means commitments are not in the trend. Add pending value of near-term POs.
- GST in the figures: the cash need is the total, but the net cost after credit is lower. Budget cash on the total, P&L on the net.

## Reading patterns
- `trend_direction` "down" while `pending_value` is high: spend will not fall as the line says, since open orders will invoice soon.
- Forecast months all equal to 0: the fit sloped below zero, so the trend is untrustworthy, use `avg_monthly_spend`.
- `avg_monthly_spend` above all three forecast values with "down": a steady decline in the line, check the last 3 complete months.
- `historical` has long leading zeros: the history is short, so the fit is on fewer months than 24.
- Large last complete month followed by a small partial: month not yet booked, ignore the partial.
- `forecast_3m` of one category much larger than its share of spend: it grew within the trailing year, so confirm it is not a one-off project.
- `insufficient_data`: fewer than 6 complete months, say a forecast cannot be made.

## Drill down
- Purchase Invoice: `posting_date`, `base_grand_total`, `supplier`, `docstatus` = 1. Group by month for any recomputation.
- Purchase Invoice Item: `item_group`, `base_amount` for category spend by month.
- Purchase Order: `schedule_date`, `status`, `base_grand_total` where open, to find commitments falling in the next three months.
- Budget and Cost Center (if used) for the approved budget to compare against.
- Material Request: pending requests not yet ordered.

## Answer playbook
- "What will we spend next quarter?": sum the 3 `forecasts`, compare with `avg_monthly_spend` times 3, state the weakness of a straight line.
- "Is spend going up?": `trend_direction` with `trend_amount` per month, then the last six months from `historical`.
- "What will we need per category?": `category_forecast`, with the pre-tax and flat-run-rate note.
- "How reliable is this?": no fit statistic is available, describe the method and judge the volatility of `historical`.
- "Will we overspend the budget?": compare the forecast total with the budget the user states, plus open POs from a query.

## Reply shape
Headline: forecast spend for the next 3 months and the direction. Bullets: monthly figures, comparison to the 6-month average, largest category, a reliability caveat. Under 150 words. Action: Purchase Manager to set the quarter's purchase plan against the forecast and open POs, reviewing Purchase Orders due in the period.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-forecast")` once for instructions and topic data. Topics: `procurement_intelligence.forecasts`. Use `section` only for a narrower follow-up. Every figure from a tool result. Forecasts are projections, label them so. If `status` is "insufficient_data" or the lists are empty, say the forecast is not available.
