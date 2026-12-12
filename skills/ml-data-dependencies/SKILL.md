---
name: ml-data-dependencies
description: "Data sources and software libraries behind the Machine Learning dashboard: which ERPNext tables feed the models, row counts, populated, empty or absent state, and the installed Python libraries. Use when the question is about data coverage for models, why a model lacks data, which tables are empty, missing DocTypes, or library versions such as pandas, scikit-learn, statsmodels or prophet."
---
# ML Data and Dependencies

## Where the data is
Root `model_health`.
- `model_health.data` [{doctype, used_by, rows, state}], 11 entries:
  - Sales Invoice (Sales, revenue, forecasts), Sales Invoice Item (demand forecast, product mix), Purchase Invoice (procurement spend).
  - Purchase Order (procurement cycle times), Lead (lead conversion), GL Entry (ledger anomalies, financials).
  - Work Order (manufacturing intelligence), Employee (HR intelligence), Salary Slip (HR payroll analytics).
  - Budget (budget variance), Delivery Note (ESG intelligence).
- `state`: `populated` (rows above 0), `empty` (table exists, 0 rows), `absent` (DocType not installed; rows null).
- `model_health.libraries` {pandas, numpy, scikit-learn, statsmodels, prophet}: installed version string or null.
- `model_health.libraries_missing`: names of null libraries; empty list means all present.
- `rows` counts all records in the table, not only those in the model's window.
- Not in the data: freshness (latest posting date), data quality, duplicates.

## What it means
- A model blocked on data usually traces to one of these tables being empty or too small relative to its gate.
  - Lead: 50 won and 50 lost leads. GL Entry: 500 or more entries in the window. Sales Invoice Item with 2 or more lines per invoice and 10 or more such invoices for recommendations.
  - Sales Invoice: daily history; 2 days minimum, 7 for a trend.
- `empty` for Work Order, Salary Slip, Budget or Delivery Note means the related intelligence dashboards (Manufacturing, HR payroll, Budget, ESG) will show unavailable or zero values.
  - It is a usage gap, not a bug.
- `absent` means the app or module providing the DocType is not installed (for example Manufacturing disabled).
- Libraries: pandas and numpy do the actual calculations for forecasting and segmentation. scikit-learn, statsmodels and prophet are listed as optional dependencies.
  - The current sales forecast is a closed-form linear trend and does not need them, so a null for statsmodels or prophet does not by itself reduce forecast quality.
- Version null for pandas or numpy would block most models; flag it as critical.
- Rows far larger than usage (for example 11 populated tables with thousands of rows) mean volume is not the limiting factor.
  - Method quality is.

## Reading patterns
- Lead rows high but lead_conversion blocked: leads are not marked converted or lost; a status hygiene issue.
- Sales Invoice populated, Sales Invoice Item small: item lines missing or data imported at header level only.
  - Demand forecast weak.
- GL Entry below 500: anomaly model gate not met.
- Work Order empty and Executive manufacturing KPIs unavailable: same root cause, no work orders.
- Employee populated but Salary Slip empty: HR present, payroll not run in ERPNext.
  - Payroll analytics will be empty.
- Budget empty: budget variance dashboards and forecasts have no baseline.
- `libraries_missing` non-empty: install the library; check the model that depends on it in ml-model-health.
- Purchase Order empty: procurement cycle-time insights cannot be built.

## Drill down
- Count and date range per table: Sales Invoice (min and max posting_date, docstatus 1 count), Sales Invoice Item, Lead (status), GL Entry (posting_date), Work Order (status), Employee (status), Salary Slip (docstatus), Budget, Delivery Note, Purchase Invoice, Purchase Order.
- Lead by status for the 50-and-50 gate.
- GL Entry count with is_cancelled = 0 in the last 12 months.
- Sales Invoice with at least 2 items (Sales Invoice Item grouped by parent) for recommendation volume.
- Use find_tables for the DocType names, then run_pipeline to count.

## Answer playbook
- "Which tables are empty?": fetch `model_health.data`; list `empty` and `absent` entries with `used_by`.
- "Do we have enough data for model X?": match the model's gate to the relevant table rows.
  - If the table has rows, query the filtered count.
- "Are all libraries installed?": `libraries` and `libraries_missing`; state versions and what each is used for.
- "Why is lead scoring blocked?": Lead rows, then query won vs lost counts.
- "What data feeds the dashboards?": list `data` with `used_by`.

## Reply shape
Headline: how many of the 11 sources are populated and whether libraries are complete. 3-4 bullets: empty or absent tables and the dashboards they affect, the table most relevant to a blocked model, library status, one data-quality caveat. Under 150 words. One action with owner, for example "Admin to run Work Order and Budget set-up or accept that Manufacturing and Budget insights stay empty."

## Grounding
Call `dashboard_snapshot(dashboard="ML", skill="nakhoda/ml-data-dependencies")` once for instructions and topic data. Topics: `model_health.data`, `model_health.libraries`. Use `section` only for a narrower follow-up. Quote row counts exactly. Say `rows` counts all records. When asked about quality or freshness, state it is not in the payload and offer a query. Never invent versions or counts.
