---
name: executive-actions
description: "Executive dashboard priorities: the alerts (needs attention and watch lists), strengths, severity ordering, and how to turn red and amber KPIs into owner-assigned actions routed to the right department dashboard. Use when the question is 'what needs attention', 'what should the CEO or board act on', 'what are our strengths', or 'what do we do about this alert'."
---
# Executive Alerts, Strengths and Actions

## Where the data is
Root `get_executive_summary`.
- `alerts` [{priority, severity, domain, department, message, rag_status}]: red and amber KPIs only, up to 5 red then up to 5 amber (capped per colour), worst severity first.
  - `message` reads like "Revenue growth (12 months) at -13.4%".
  - `department` is a display label ("People" for hr); `domain` is the key.
- `strengths` [{key, domain, label, value, format}]: KPIs that are green, have a real value, have a target to beat and are not neutral amounts.
- `kpis.<domain>.<kpi>` for the full figures behind each alert (value, target, variance_pct, note, basis).
- `business_health_score.department_scores` for which department to look at first.
- `trends` for direction behind an alert (revenue, customer_activity_change, stock_outflow_index).
- Empty `alerts`: nothing is red or amber, or those departments are unavailable or filtered by permissions.
  - Check `kpis` blocks and `restricted_note` before saying "all clear".

## What it means
- Severity: a KPI's own `severity` wins (cash runway uses the liquid-cash rule: critical when overdrawn, or runway under 3 months, high under 6, medium under 12).
  - Risk scores use the risk severity scale.
  - Otherwise red becomes critical for financial and risk, high elsewhere, and amber becomes medium.
- Red means worse than the amber threshold.
  - Amber is "watch". Both are measured against fixed targets, not against budget.
- Strengths exclude missing and neutral KPIs on purpose: a bare revenue amount or a missing value is never a strength.
- The five-per-colour cap means a long list is truncated; the real count of red KPIs may be higher in `kpis`.
- Department routing:
  - Financial: Financial dashboard (cash, receivables, payables).
  - Sales and customer: Sales and Customer dashboards, Pricing for margin and discount.
  - Operations: Inventory and Procurement dashboards.
  - Risk: Risk dashboard. hr: HR dashboard. manufacturing: Manufacturing dashboard.

## Reading patterns
- Sales growth red and gross margin red together: volume and price both weak.
  - Start with Pricing discount pressure and margin by item.
- Financial runway or margin red with receivables strong: spending or cost issue.
  - Red with receivables weak: collections.
- Operations amber because of missing data: a data-quality action (stock records, supplier scoring), not an operating one.
- Customer alerts without sales alerts: early warning; act on churn drivers before revenue falls.
- Risk red with financial green: exposure building (overdue, credit) under a healthy P&L.
- One critical alert and several strengths: concentrate effort on the critical item; do not average it away.
- Strengths all in one function (for example fulfilment) and alerts in commercial KPIs: operations works, the commercial engine does not.
- Every alert amber, none red: slow drift; focus on the amber with the worst `variance_pct`.

## Drill down
- Revenue and growth alerts: Sales Invoice by month, customer, item group; Quotation and Sales Order pipeline.
- Margin alerts: Sales Invoice Item (base_net_amount, price_list_rate, qty, item_code), Bin valuation_rate.
- Cash and runway alerts: GL Entry on Bank, Cash, Fixed Deposit accounts.
  - Sales Invoice and Purchase Invoice outstanding.
- Stockout and turns alerts: Bin (actual_qty, reorder levels via Item Reorder), Stock Ledger Entry, Purchase Order.
- People alerts: Employee, Attendance, Leave Application. Manufacturing alerts: Work Order, Workstation.

## Answer playbook
- "What needs attention first?": fetch `get_executive_summary.alerts`.
  - List the top 3 by severity with domain, value and why.
  - Map each to a department dashboard.
- "What are we doing well?": fetch `strengths`.
  - List up to 3 with values.
  - Add that neutral and missing KPIs are excluded.
- "Give me an action plan": for each of the top 3 alerts give an owner role, a DocType or dashboard to open, and a measurable target (the KPI's own target from `kpis`).
- "Is it getting better or worse?": `trends` direction for the alert's metric, with the caveat that the last month is partial.
- "Anything the board should know?": critical alerts, `revenue_growth`, coverage gaps from unavailable blocks.

## Reply shape
Headline: the number of red and amber items and the most severe one with its value. 3-4 bullets: top three alerts with owners, one strength, one data-coverage caveat. Under 150 words. One concrete next action with an owner, for example "Sales head to present a margin recovery plan for the five lowest-margin items by next review."

## Grounding
Call `dashboard_snapshot(dashboard="Executive", skill="nakhoda/executive-actions")` once for instructions and topic data. Topics: `get_executive_summary.alerts`, `get_executive_summary.strengths`. Use `section` only for a narrower follow-up. Quote messages and values as returned. Owners are role suggestions, label them as such. State when the list is capped or when departments were unavailable. Never invent alerts or targets.
