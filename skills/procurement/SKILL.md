---
name: procurement
description: "Overview of the Procurement dashboard: spend, supplier delivery, open purchase orders, price movement, risk score, payables and which tab or skill answers what. Use first for broad purchasing questions: how is procurement doing, what needs attention, where is the risk, what should purchasing fix first."
---
# Procurement Overview

## Where the data is
Call `dashboard_snapshot(dashboard="Procurement")`. One endpoint, so every path starts `procurement_intelligence.`. Money is base currency INR (`base_currency`). The page filter `date_filter` (default 12m) sets the window, `period.start` and `period.end` give its dates.
- Spend and breadth: `spend_overview.total_spend`, `invoice_count`, `supplier_count`, `prior_period_growth`.
- Delivery: `supplier_performance.avg_on_time_rate`, `avg_quality_rate`, `avg_score`, `avg_lead_time`.
- Open orders: `purchase_analytics.pending_count`, `pending_value`, `overdue_po_count`.
- Risk: `risk_analysis.risk_score` (0 to 100, lower is better) and `risk_components`.
- Cash: `risk_analysis.total_outstanding`, `overdue_count`.
- Outlook: `forecasts.forecasts` (next 3 months) and `forecasts.avg_monthly_spend`.
- Plain-language tab summaries: `tab_briefs.<suppliers|analytics|pricing|risks|forecasts>.headline`. There is no brief for the spend tab.
Windowed by `date_filter`: spend, supplier performance, PO status summary, price and risk concentration. Current state, ignoring the filter: `pending_pos`, `pending_count`, `pending_value`, `overdue_po_count`, `payment_exposure`, `total_outstanding`, `overdue_invoices`, `overdue_count`. Forecast history is a fixed 24 months. Say which kind a figure is.

## What it means
- `total_spend` is the sum of submitted Purchase Invoice `base_grand_total` in the window, so it includes GST and nets purchase returns.
- Attention thresholds used on the page: on-time delivery 90% or more is good, 70 to 90 medium, under 70 high. Risk score up to 30 is low, 30 to 60 medium, above 60 high. A pending PO older than 7 days is amber and older than 14 days is red. A single supplier above 30% of spend is High concentration.
- The risk score is built only from three things: supplier concentration (max 35), single-source item spend (max 35) and overdue payables (max 30). A low score does not mean good delivery or fair prices, it means little concentration and few overdue bills.
- India context: payments to micro and small suppliers beyond 45 days (15 days with no written agreement) hurt under the MSMED Act and Sec 43B(h), and purchase GST credit needs the supplier to file (see `tax-itc`).

## Reading patterns
- Spend up, supplier count flat, top-10 share rising: volume is concentrating. Read `procurement-risks`.
- On-time delivery low and `pending_count` large: stale or late POs. Read `procurement-orders` and `procurement-suppliers`.
- `pending_value` far above monthly spend: old POs never closed, so open commitments are overstated.
- Overdue count high but `risk_components.overdue` low: many small residual balances, probably unallocated payments. Read `procurement-payables`.
- Price increases many but total spend flat: volume fell or the mix changed. Read `procurement-pricing`.
- Forecast far below `pending_value`: commitments exist that the trend ignores.

## Drill down
Which skill to load: `procurement-spend` (where money goes), `procurement-suppliers` (delivery, quality, lead time), `procurement-orders` (PO status, pending, cycle times), `procurement-pricing` (rate variance), `procurement-risks` (concentration, single source), `procurement-payables` (outstanding and overdue invoices), `procurement-forecast` (next 3 months). DocTypes: Purchase Invoice, Purchase Order, Purchase Receipt, Supplier, Item.

## Answer playbook
- "How is procurement doing?": snapshot, then spend, on-time rate, risk score and pending value with window stated.
- "Where should purchasing focus?": rank by money: overdue payables, pending PO value, single-source spend, then price increases.
- "Is our supplier base healthy?": on-time and quality rates, `supplier_count`, concentration.
- "What are we spending next quarter?": load `procurement-forecast`.

## Reply shape
One headline with the key number (spend and window, or the biggest risk), then 3 or 4 bullets covering delivery, open POs, risk and cash. Under 150 words. End with one action naming the DocType and owner, for example Purchase Manager to close the oldest pending Purchase Orders.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement")` once for instructions and topic data. Topics: `procurement_intelligence.spend_overview`, `procurement_intelligence.risk_analysis`. Use `section` only for a narrower follow-up. Every figure from a tool result, with window or "current". Name missing data as missing (for example `avg_mr_to_po_days` null). Never invent a supplier, price or date.
