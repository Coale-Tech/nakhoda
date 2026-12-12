---
name: tax-planning
description: "Net GST forecast, advance income tax schedule and the 13-week tax cash outlook. Use when the question is about the Income Tax or planning tab: what will we pay next month, tax cash needs, next 13 weeks, advance tax instalments, 15 Jun 15 Sep 15 Dec 15 Mar, forecast of GST, when is the peak tax week."
---
# Tax Planning: Forecast, Advance Tax, 13-Week Outlook

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.tax_forecast`: `forecast` (list of `month_offset`, `projected_net_gst`), `trend_slope` (INR per month), `r_squared`, `months_used`, `last_closed_month`, `note`. Empty `forecast` with a `note` means fewer than 3 closed months.
- `tax_intelligence.advance_tax_schedule`: 4 rows `label`, `due_date` (text like "15 Dec 2026", not ISO), `cumulative_pct`, `note`.
- `tax_intelligence.tax_cash_outlook`: `weeks` (13 entries: `label`, `week_start`, `week_end`, `gst`, `tds`, `legal`, `total`, `events`), `overdue` (same split, `events`), `total_horizon`, `peak_week`, `peak_amount`, `gst_periods`, `tds_periods`, `markers` (advance tax dates with `cumulative_pct`, `amount`, `reason`), `basis`.
- `tax_intelligence.tab_briefs.planning.headline`.
All INR. `markers[].amount` is null by design: there is no reviewed annual tax estimate in the system, so no instalment amount can be quoted. Say that; do not derive one from revenue.

## What it means
- The outlook re-dates ledger estimates using dashboard calendar assumptions and recorded legal dates, excluding recorded stays. It is not proof of statutory due dates, unpaid liability or recovery status. Verify filer frequency, current notifications, portal filings, challans and legal advice.
- `tax_forecast` is a straight-line fit on closed months of net GST only.
  - the running month is excluded. It is not floored at zero: negative means credit carry-forward, not a refund. `r_squared` below 0.5 means the line explains little.
  - treat the numbers as a direction, not a budget. With lumpy trading volume expect a low fit.
- Advance-tax dates and percentages are source-data planning markers, not a reviewed payment obligation. Without a CA-approved annual tax estimate and applicable regime, instalment amounts are unknown; do not derive them from revenue or prescribe a corporate rate.
- Verify period-specific rules, transition and section mappings with the CA and [official Income-tax Act 2025 guidance](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/income-tax-act-2025); do not assume that legacy labels or rates remain valid.

## Reading patterns
- `overdue.total` large and `weeks.0.total` zero: the tax pain is arrears, not the coming week.
  - sequence payment of arrears first.
- `peak_week` after a quarter end: GST for the last month plus TDS plus the 15 Dec or 15 Mar instalment can stack.
  - plan cash for that week.
- `tax_forecast.r_squared` low and `trend_slope` negative: do not announce a falling tax bill.
  - check the latest closed months by hand in `gst_summary`.
- `total_horizon` far above monthly net GST: legal matters dominate; open `tax-legal`.
- GST period with `filing_state` not_logged inside the horizon: may already be paid; verify before reserving cash.
- Forecast negative for several months: credit pool is growing; check blocked or aged ITC in `tax-itc`.

## Drill down
- GST Return Log (`return_period`, `filing_status`) for which months are filed.
- Sales Invoice and Purchase Invoice monthly tax totals for any month.
- GL Entry on GST payable and input tax accounts for cash actually paid.
- Payment Entry or Journal Entry against Tax Payable for challans.
- JKM Tax Legal Case: `internal_target_date`, `statutory_reply_date`, `hearing_date`, `appeal_limitation_date`, `total_exposure`, `recovery_position`. `next_date` is a payload-derived alias, not a DocType field. Read these dates separately; do not invent a pipeline minimum-across-columns function.
- Account `root_type="Expense"` and ledger profit are context only, not a reviewed taxable-income estimate.

## Answer playbook
- "What tax cash do we need over the next 13 weeks?": `tax_cash_outlook.total_horizon`, `overdue.total`, the weeks with non-zero `total`, `peak_week` and `peak_amount`.
- "When is the next advance tax and how much?": the next date after today from `advance_tax_schedule` with its cumulative percent.
  - amount unavailable, say so.
- "What will next month's GST be?": first row of `tax_forecast.forecast` with `r_squared` caveat.
  - if empty, quote `note`.
- "What is due this week?": `weeks.0` split and `events` with names.
- "What is overdue?": dashboard-flagged split and events, with calendar and evidence caveats; do not add a flat-rate interest estimate.

## Reply shape
Headline: total tax cash over 13 weeks and the overdue part. Bullets: peak week, next advance tax date, forecast direction with fit quality. Under 150 words. Action: Finance Controller to reserve cash for the peak week; Tax Accountant to get the annual estimate from the CA so the instalment amount can be set.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-planning")` once for instructions and topic data. Topics: `tax_intelligence.tax_cash_outlook`, `tax_intelligence.tax_forecast`, `tax_intelligence.advance_tax_schedule`. Use `section` only for a narrower follow-up. Every figure from a tool result; say which are accrued liability and which are statistical. Missing instalment amounts and an empty forecast are named as missing.
