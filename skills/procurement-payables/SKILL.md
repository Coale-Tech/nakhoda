---
name: procurement-payables
description: "What we owe suppliers: total outstanding, outstanding by supplier, overdue supplier invoices and their age. Use when the question is about payables inside the Risk analysis tab: how much do we owe, overdue bills, who do we owe most, aged supplier invoices, late payment, MSME payment rule, creditors."
---
# Supplier Payables and Overdue Invoices

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`. All of these are current state, they ignore `date_filter`:
- `procurement_intelligence.risk_analysis.total_outstanding`: INR, sum of `outstanding_amount` times `conversion_rate` over submitted Purchase Invoices with a positive balance.
- `procurement_intelligence.risk_analysis.payment_exposure` (top 15 suppliers by balance): `supplier`, `supplier_name`, `outstanding`, `invoice_count`, `earliest_due`.
- `procurement_intelligence.risk_analysis.overdue_invoices` (20 rows): `name`, `supplier`, `supplier_name`, `posting_date`, `due_date`, `grand_total`, `outstanding_amount`, `days_overdue`. Sorted by `days_overdue`, oldest first, not by amount.
- `procurement_intelligence.risk_analysis.overdue_count`: all overdue invoices, not just the 20 listed.
- `procurement_intelligence.risk_analysis.risk_components.overdue`: points 0 to 30, the share of the risk score that comes from overdue bills.
- `procurement_intelligence.tab_briefs.risks.details` mentions the largest balance.
There is no overdue total value field. Estimate it as `risk_components.overdue` / 30 times window spend (`spend_overview.total_spend`) unless the component is at its cap of 30, or sum `outstanding_amount` by query. `grand_total` is the invoice value in base currency, `outstanding_amount` the unpaid part.

## What it means
- Overdue means `due_date` before today with a balance above 0. `days_overdue` bands on the page: 0 is fine, up to 30 amber, over 30 red.
- Many overdue invoices with small `outstanding_amount` against `grand_total` often mean part payments, unallocated advances or debit notes not reconciled, not unpaid bills. Run Payment Reconciliation per supplier.
- MSMED Act: payment to micro and small suppliers is due within the agreed period, at most 45 days from acceptance (15 days if there is no written agreement). Interest is three times the RBI bank rate, compounded monthly. Income Tax Sec 43B(h) disallows the expense until paid if it crosses 45 days. Check the Supplier's MSME status before escalating.
- GST Rule 37: an invoice not paid within 180 days of the invoice date needs input credit reversed with interest, so age it from `posting_date`, not `due_date`.
- Reverse the credit in the GSTR-3B of the month the 180 days lapse, and re-claim it when the supplier is paid. See `tax-itc` for the credit side.
- `earliest_due` is the oldest unpaid due date for that supplier, not the total age.
- `payment_exposure` differs from the spend ranking: a supplier with modest spend can top it if unpaid.

## Reading patterns
- `overdue_count` in the hundreds while `total_outstanding` is small: residual balances and unallocated payments, clean up the ledger first.
- `overdue` component at its cap of 30: overdue bills are at least as large as the whole window's spend, which is serious.
- A supplier at the top of `payment_exposure` and also at the top of `procurement-suppliers` by value: exposure to a key principal, risk of supply stoppage.
- `days_overdue` over 180 with a large `outstanding_amount`: ITC reversal risk, and dispute or disputed-bill review needed.
- `total_outstanding` high but `overdue_count` low: payables are in terms, a normal credit position, not a problem.
- `invoice_count` high for one supplier: payment run not matching that supplier's invoices.
- `earliest_due` more than 90 days back for several suppliers: payment cycle slipping.

## Drill down
- Purchase Invoice: `supplier`, `posting_date`, `due_date`, `outstanding_amount`, `conversion_rate`, `base_grand_total`, `status` (Overdue, Unpaid, Partly Paid), `is_return`, `bill_no`, `docstatus` = 1. Group by supplier and by age bucket of `due_date`.
- Payment Entry: `party`, `unallocated_amount`, `posting_date`. Look for suppliers with unallocated payments and overdue invoices.
- Payment Ledger Entry for the true open items per supplier.
- Supplier: `supplier_group`, `payment_terms`, and the MSME flag if configured.
- Purchase Invoice with `is_return` = 1 for debit notes not adjusted.

## Answer playbook
- "How much do we owe suppliers?": `total_outstanding` and the top three of `payment_exposure`.
- "How much is overdue?": `overdue_count`, the estimated overdue value (label it an estimate), or query the exact sum.
- "Who is the worst overdue?": rows of `overdue_invoices` sorted by `days_overdue`, then by amount from a query.
- "Are we breaching MSME terms?": query Purchase Invoice overdue more than 45 days for suppliers flagged micro or small.
- "Do we have ITC at risk from unpaid bills?": query unpaid invoices older than 180 days from `posting_date`, sum the tax.

## Reply shape
Headline: total payable and overdue count. Bullets: top supplier balances, oldest overdue invoice with days, whether balances are small residuals, one compliance angle (MSME or Rule 37). Under 150 words. Action: Accounts Payable to run Payment Reconciliation for the top overdue suppliers, then schedule a payment run in Payment Entry.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-payables")` once for instructions and topic data. Topics: `procurement_intelligence.risk_analysis`. Use `section` only for a narrower follow-up. Every figure from a tool result and marked as current. Label derived overdue value an estimate. Missing data is missing, never zero.
