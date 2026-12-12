---
name: executive-overview
description: "The Executive dashboard as a whole: how the cross-department summary is built, which departments loaded, the period picker, revenue growth, the narrative, trend sparklines and restricted-access behaviour. Use when the question is 'how is the business doing', 'summarise the executive dashboard', which departments are missing data, or what a trend line or the narrative means."
---
# Executive Overview

## Where the data is
Root `get_executive_summary` (one cached payload that rolls up Sales, Customer, Inventory and Procurement, Financial, Risk, HR and Manufacturing). Top-level keys:
- `period`: `YTD`, `MTD`, `QTD`, `TTM` or `custom:<start>:<end>`; `generated_at`; `currency` (INR).
- `revenue_growth` {value %, basis}: trailing 12 months vs the 12 before, fixed window, the same number every dashboard shows.
- `kpis.<domain>` for `financial`, `sales`, `customer`, `operations`, `risk`, `hr`, `manufacturing` (see executive-kpis for each metric).
- `business_health_score`, `alerts`, `strengths` (see executive-health-score and executive-actions).
- `trends`: `revenue` (monthly sales, INR), `revenue_months` (labels), `revenue_12m` (sum), `sales_growth` (month-on-month %, first month 0), `new_hires_per_month` (12 values), `oee` (monthly work-order completion %, empty without work orders), `customer_activity_change` (month-on-month % change in distinct active customers, positive means more customers), `stock_outflow_index` (outgoing stock qty scaled so the mean is 6.
  - NOT inventory turns, and it is not limited to 12 months).
- `narrative`: a template sentence per department; it restates the first KPI of each domain and is not analysis.
- `restricted_note`: present with `business_health_score`, `trends` and `narrative` set to null when the user cannot read every department.
  - KPIs and alerts are then filtered to permitted departments.
- A domain block `{error, status: "unavailable"}` means that department failed to load or had no data (for example no Work Orders). Treat it as missing, never as zero.

## What it means
- `revenue_growth` is the headline: green at 15% or more, amber at 5% or more, red below that on this page's scorecard.
- `trends.revenue_12m` sums invoice base_net_total (tax excluded, credit notes netted) so it ties to the Sales dashboard, while Financial dashboard revenue is ledger-based and can be a little higher because it includes other income.
- The last month in `trends.revenue` is a partial month; do not call its drop a decline.
- `trends.sales_growth` compounds noise month to month; judge direction over 3 months, not one.
- The score and the RAG colours rate performance against fixed targets set in code, not against budget or last year, so a trader with thin margins will show red on gross margin by design.
- The period picker changes the Financial, Sales, Customer, Inventory, Procurement, HR and Manufacturing blocks, but turns, risk and `revenue_growth` are always trailing 12 months.

## Reading patterns
- Many blocks `unavailable`: the health score is built from only the departments that loaded and is not a whole-company score.
  - Say how many of seven are in it.
- Revenue growth red with sales fulfilment green: demand or price problem, not delivery; look at Sales and Pricing.
- Revenue trend rising but gross margin red: growing volume at thin margin; check Pricing discount pressure.
- Risk all zeros alongside missing departments: probably not enough risk data (no overdue or credit exposure scored) rather than safety.
  - Verify on the Risk dashboard.
- `customer_activity_change` negative for several months while revenue holds: fewer customers buying more each.
  - Concentration risk.
- `stock_outflow_index` falling: outgoing stock volume is dropping, an early volume signal.
- Alerts all in one department: a localised issue; route to that department's dashboard.
- Narrative says "on track" for a domain whose only KPI is a neutral amount: it carries no performance meaning.

## Drill down
- Sales Invoice (docstatus 1): base_net_total by month, customer, territory for any revenue trend question.
- Sales Order (status, per_delivered) and Purchase Order (status) for open orders.
  - Employee (status, date_of_joining, relieving_date) for headcount.
- Work Order (status, planned_start_date) for completion.
  - Stock Ledger Entry (actual_qty, posting_date) for outflow.
- GL Entry joined to Account for profit and cash questions; Payment Entry for collections.
- Quotation and Sales Invoice for quote conversion and growth causes.

## Answer playbook
- "How is the business doing?": fetch the overview, state `business_health_score.overall_score` and RAG with how many departments it covers, then `revenue_growth` and the top alert.
- "Why is the score low?": `business_health_score.department_scores` and the red KPIs in `kpis.sales`.
  - Use executive-health-score.
- "Is revenue up or down?": `revenue_growth` and `trends.revenue` last 3 full months; call out the partial month.
- "Which departments have no data?": list `kpis` blocks with status `unavailable` and what each needs (HR needs employees, manufacturing needs Work Orders).
- "What should the board look at?": top 3 `alerts` plus `strengths`, then route to the department dashboards.

## Reply shape
Headline: health score with its RAG, the revenue growth figure and how many of seven departments are included. 3-4 bullets: top red alert, one strength, one data-coverage caveat, one trend. Under 150 words. One concrete next action with an owner, for example "Sales head to review price and discount on the top five items in the Pricing dashboard."

## Grounding
Call `dashboard_snapshot(dashboard="Executive", skill="nakhoda/executive-overview")` once for instructions and topic data. Topics: `get_executive_summary.business_health_score`, `get_executive_summary.kpis`, `get_executive_summary.alerts`, `get_executive_summary.trends`. Use `section` only for a narrower follow-up. Quote only returned values with units and the period. Say "not available" for unavailable blocks. Never present the score as a company-wide verdict when departments are missing, and never invent a target.
