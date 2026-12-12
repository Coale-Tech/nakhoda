---
name: procurement-orders
description: "Purchase order status mix, pending and overdue purchase orders, PO monthly value and the procure-to-pay cycle times (request to PO, PO to receipt, receipt to invoice). Use when the question is about the Purchase analytics tab: open POs, pending orders, overdue deliveries, PO value, how long purchasing takes, stale POs."
---
# Purchase Orders and Cycle Times

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`:
- `procurement_intelligence.purchase_analytics.po_status_summary`: rows `status`, `count`, `value` (INR). POs created in the window.
- `procurement_intelligence.purchase_analytics.total_po_count` (windowed count of submitted POs).
- `procurement_intelligence.purchase_analytics.pending_count` and `pending_value`: POs not Completed, Closed or Cancelled. Current state, not windowed.
- `procurement_intelligence.purchase_analytics.pending_pos`: the 20 oldest pending POs: `name`, `supplier`, `supplier_name`, `transaction_date`, `grand_total`, `status`, `days_pending`.
- `procurement_intelligence.purchase_analytics.overdue_po_count`: current count where `schedule_date` has passed, status is open and `per_received` is under 100.
- `procurement_intelligence.purchase_analytics.avg_mr_to_po_days`, `avg_po_to_grn_days`, `avg_grn_to_invoice_days` (days, windowed).
- `procurement_intelligence.purchase_analytics.monthly_trend`: rows `period`, `po_count`, `po_value`, `avg_po_value`, `partial`.
- `procurement_intelligence.tab_briefs.analytics.headline`.
`avg_mr_to_po_days` null means POs are not linked to Material Requests, so request-to-order time is not measurable. It is not zero days.

## What it means
- Pending means anything still open, including POs fully received and waiting to be billed ("To Bill"). Pending is therefore not the same as late, `overdue_po_count` is the late number.
- Pending POs only show 20 rows, the oldest first, so the first row's `days_pending` is the true oldest age.
- `days_pending` bands: up to 7 days fine, 8 to 14 amber, over 14 red. A figure of hundreds of days is a PO nobody closed.
- Stale open POs inflate `pending_value` and `overdue_po_count`. Short-close them in ERPNext (set status Closed) so the open commitment is real.
- `avg_po_to_grn_days`: order to goods in. For imported chemicals expect weeks, for local traders days. `avg_grn_to_invoice_days`: how fast the supplier bill is booked. More than 30 days risks GST credit timing, since credit is taken in the month the invoice is booked and appears in GSTR-2B.
- Cycle time is measured on PO and receipt pairs in the window, so POs with no receipt do not count.
- A PO value spike in a month is a bulk order or a price rise. Read with `avg_po_value`.

## Reading patterns
- `pending_count` large, `overdue_po_count` small: most pending POs are "To Bill" or have no `schedule_date`, so it is a billing backlog.
- `overdue_po_count` large and the oldest `days_pending` over 365: housekeeping, not supplier failure. Close or cancel.
- `avg_grn_to_invoice_days` long: invoices booked late. Accruals are missing and so are credits.
- `avg_po_to_grn_days` short with low on-time rate (see `procurement-suppliers`): receipts keyed on the PO date.
- `po_status_summary` dominated by "To Receive and Bill": goods not yet arrived, or receipts not being posted.
- `monthly_trend` PO value falling but spend steady: invoices still catching up on old POs.
- Few "Completed" and many "To Bill" POs: three-way match not enforced.

## Drill down
- Purchase Order: `name`, `supplier`, `transaction_date`, `schedule_date`, `status`, `per_received`, `per_billed`, `base_grand_total`, `docstatus` = 1. Group by supplier or status.
- Purchase Order Item: `item_code`, `qty`, `received_qty`, `material_request`, `schedule_date`.
- Purchase Receipt Item: `purchase_order`, `parent` for the receipt date. Purchase Invoice Item: `purchase_receipt`, `po_detail`.
- Material Request: `transaction_date`, `status`.

## Answer playbook
- "How many POs are open?": `pending_count` and `pending_value`, current state, plus the oldest `days_pending`.
- "Which POs are overdue?": `overdue_po_count` and the oldest rows from `pending_pos`. For the full list, query Purchase Order where `schedule_date` is before today, status open and `per_received` under 100.
- "How long does purchasing take?": the three cycle times, and say which is null.
- "What is our PO volume?": `total_po_count`, `monthly_trend` complete months, and the status mix.
- "Can we clean this up?": list `pending_pos` older than 180 days with supplier and value for the Purchase Manager to close.

## Reply shape
Headline: pending POs with value and oldest age. Bullets: overdue count, cycle times, status mix, the housekeeping point if stale. Under 150 words. Action: Purchase Manager to close or short-close the oldest Purchase Orders in the list, naming the first three by number.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-orders")` once for instructions and topic data. Topics: `procurement_intelligence.purchase_analytics`. Use `section` only for a narrower follow-up. Every figure from a tool result, marked windowed or current. Null cycle times are named as not measurable. Do not call all pending POs late.
