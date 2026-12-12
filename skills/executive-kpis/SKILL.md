---
name: executive-kpis
description: "Catalog of every Executive dashboard KPI by department with its target, RAG thresholds, direction and basis: financial (revenue, net margin, cash runway), sales, customer, operations, risk, HR, manufacturing. Use when the question is about a specific KPI value, its target or colour, what a KPI means, why it is red or amber, or why a KPI shows N/A."
---
# Executive KPI Catalog

## Where the data is
Root `get_executive_summary.kpis`; each leaf is {label, value, format, target, rag_status, variance_pct, direction, note, basis}. `direction` is `higher_is_better`, `lower_is_better` or `neutral`. `variance_pct` is value minus target (percentage points) for ratios. A block `{status: "unavailable"}` has no KPIs.
- `kpis.financial`: `revenue` (neutral amount, period), `net_margin`, `cash_runway`.
- `kpis.sales`: `growth_rate`, `profit_margin` (label Gross Margin %), `pipeline_value` (label Sales Revenue (period), neutral), `fulfillment_rate`.
- `kpis.customer`: `churn_risk`, `health_score`, `avg_clv`, `quote_conversion`.
- `kpis.operations`: `stockout_rate`, `inventory_turns`, `inventory_value`, `supplier_performance`.
- `kpis.risk`: `aggregate_risk`, `credit_risk`, `operational_risk`, `compliance_risk`.
- `kpis.hr`: `headcount`, `attrition_rate`, `engagement_score`.
- `kpis.manufacturing`: `oee`, `on_time_completion`, `capacity_utilization`.
- Null values: `value` null renders as N/A: no inventory data, no supplier scores, or cash not burning (runway). Always read the `note`.

## What it means (target, green, amber, else red)
- `net_margin`: target 10%; green 10 or more, amber 5 or more. Null when no revenue in the window.
- `cash_runway`: weeks = runway months x 4.33; target 13 weeks; green 13 or more, amber 8 or more.
  - Value null with a note when cash is not burning.
  - `severity` and `basis` come from the liquid-cash rule (FDs excluded), which can say critical when overdrawn even if the weeks figure looks fine.
- `growth_rate`: trailing 12 months vs prior 12; target 15%; green 15 or more, amber 5 or more.
- `profit_margin`: gross margin target 25%.
  - Green 25 or more, amber 15 or more. A distributor will often sit red by design.
- `fulfillment_rate`: target 95%; green 95 or more, amber 85 or more.
- `churn_risk`: lower is better; green 5 or less, amber 15 or less; average churn score 0 to 100.
- `health_score` (customer): target 75.
  - Amber 50. `avg_clv`: target 100,000 INR.
  - Amber 50,000. `quote_conversion`: target 30%.
  - Amber 20%.
- `stockout_rate`: lower is better.
  - Green 2 or less, amber 10 or less.
  - Includes `skus_out` and `skus_total`.
  - N/A without inventory data.
- `inventory_turns`: trailing 12 months COGS / stock value today.
  - Target 6.
  - Green 6 or more, amber 4 or more.
  - Rated `none` above 24 with the note "Unusually high" because it usually means stock on hand is understated.
- `inventory_value` is neutral (green if above 0). `supplier_performance`: target 85%.
  - Amber 70%.
  - N/A without supplier scores.
- Risk scores (lower is better): aggregate, credit, operational green at 25 or less, amber at 50 or less.
  - Compliance green at 15 or less, amber at 30 or less.
- `attrition_rate`: lower is better.
  - Green 10% or less, amber 15% or less. `engagement_score`: target 75, amber 50. `headcount` is neutral.
- `oee`: target 85.
  - Amber 60. `on_time_completion`: target 90.
  - Amber 80. `capacity_utilization`: target 80.
  - Amber 60. All unavailable if there are no Work Orders.

## Reading patterns
- `inventory_turns` huge with `inventory_value` 0 and a high stockout rate: stock records are incomplete, so turns are not credible.
- `profit_margin` red with `growth_rate` red: shrinking and thin; both Pricing and Sales matter.
- `fulfillment_rate` green with `quote_conversion` red: you deliver what you win but win too few.
  - Look at pricing and follow-up.
- `cash_runway` N/A but financial severity critical: overdrawn liquid cash.
  - The weeks figure is not applicable, the severity is.
- Risk KPIs all 0 and green: probably no scored exposure; confirm on the Risk dashboard before calling it safe.
- `net_margin` positive but `cash_runway` red: profit not converting to cash; use financial-liquidity.
- `churn_risk` amber with `health_score` red: customer base weakening in quality, not yet in count.
- `attrition_rate` red with `engagement_score` red: people risk compounding; HR dashboard.

## Drill down
- Sales: Sales Invoice (base_net_total, posting_date, customer), Sales Order (per_delivered, status).
- Customer: Customer, Quotation (status, grand_total), Sales Invoice by customer and month.
- Operations: Bin (actual_qty, valuation_rate), Stock Ledger Entry, Purchase Order and Purchase Receipt (supplier delivery).
- Financial: GL Entry with Account, Payment Entry.
- Risk: Sales Invoice overdue, Purchase Invoice overdue. HR: Employee (status, date_of_joining, relieving_date). Manufacturing: Work Order, Job Card.

## Answer playbook
- "What is our gross margin and is it good?": fetch `kpis.sales.profit_margin`.
  - Give value, target 25, RAG, add trader context and send detail to Pricing.
- "Why is X red?": fetch the KPI and cite value, target, variance_pct and the rule above.
- "Why does the dashboard show N/A?": read the KPI `note`; say what data is missing.
- "Are inventory turns real?": `kpis.operations.inventory_turns` note and `inventory_value`.
- "Compare departments": list each loaded block's red and green KPIs in one line each.

## Reply shape
Headline: the KPI with value, target and colour. 3-4 bullets: the rule that makes it that colour, related KPI that explains it, any data caveat, where to drill. Under 150 words. One action with owner.

## Grounding
Call `dashboard_snapshot(dashboard="Executive", skill="nakhoda/executive-kpis")` once for instructions and topic data. Topics: `get_executive_summary.kpis`. Use `section` only for a narrower follow-up. Quote value, target and units as returned. Treat targets as this page's configured targets. Report N/A and unavailable honestly; never fill a gap.
