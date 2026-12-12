---
name: risk-payables
description: "Payables risk: what the company owes suppliers, payables aging, supplier risk scores, overdue bills and the MSME 45-day and GST ITC 180-day exposure on the Payables Risk tab. Use when the question mentions payables, who we owe, overdue supplier bills, supplier payment risk, creditors, MSME payments, or paying late."
---
# Payables risk (Payables Risk tab)

## Where the data is
Under `risk_intelligence.payables_risk`, INR:
- `total_outstanding` (all open Purchase Invoices), `avg_days_overdue` with `avg_days_overdue_basis`, `high_risk_suppliers`.
- `supplier_risk_scores` (top 50 suppliers by outstanding, window of 12 months): `supplier`, `supplier_name`, `total_invoices`, `total_purchases`, `outstanding`, `avg_overdue_days`, `max_overdue_days`, `risk_score`, `risk_category`.
- `aging_analysis` (5 rows): `aging_bucket` (`Current`, `1-30 Days`, `31-60 Days`, `61-90 Days`, `90+ Days`), `invoice_count`, `outstanding_amount`.
- `risk_intelligence.overview.total_suppliers`, `risk_intelligence.cashflow_risk.total_payables`, and `risk_intelligence.tab_briefs.payables` for the headline.

## What it means
- Supplier score uses the same formula as customers: (outstanding / purchases) x 60 + (avg overdue days / 90) x 40, capped at 100. Bands: up to 25 Low, 26-50 Medium, 51-75 High, above 75 Critical.
- The risk here is ours: supply being cut, interest charges and legal notice, not supplier failure.
- Caveat in the code: a supplier's `avg_overdue_days` averages today minus due date over every bill in the 12-month window, paid and not-yet-due included, so it reads as the age of the window and overstates lateness. The tab-level `avg_days_overdue` is the correct one (open overdue bills, weighted by amount).
- `high_risk_suppliers` counts rows with score above 70 among the 50 shown, not across all suppliers.
- Aging buckets are by days past due date on open bills; `Current` is not yet due.
- Healthy: average days overdue under 15, 90+ bucket under 5 percent of payables.
- India MSME rule: payments to micro and small suppliers must be made within 45 days of acceptance with a written agreement (15 days without); otherwise the expense is disallowed for income tax in that year (section 43B(h)) and interest accrues at three times the RBI bank rate, compounded monthly (MSMED Act section 16).
- India ITC rule: if a supplier is not paid within 180 days of the invoice date, ITC taken on it must be reversed with interest (CGST Rule 37). Bills in the 90+ bucket are the ones heading there.

## Reading patterns
- Almost everything past due and `Current` near zero: payment runs are behind or due dates are mis-set; check Payment Terms on Purchase Invoice.
- Receivables also all past due: the whole cycle is slow; collections drive the ability to pay (see `risk-credit`, `risk-cashflow`).
- Top supplier by outstanding is also top by purchases: single-supplier dependence with a late-payment relationship; the worst place to be behind.
- Large `max_overdue_days` on a small bill: housekeeping or a dispute; clear or debit-note it.
- Score 100 on many suppliers: inflated by the averaging caveat; rank by `outstanding` and `max_overdue_days` instead.
- Overdue amount rising while liquid cash is negative: stagger payments by criticality, MSME and statutory first.

## Drill down
- `Purchase Invoice` (supplier, bill_no, posting_date, due_date, outstanding_amount, grand_total, status): bucket by due_date and by posting age over 180 days.
- `Payment Entry` (party_type Supplier, party, posting_date, paid_amount) for payment history.
- `Supplier` (supplier_group, payment_terms; check with `find_tables` whether an MSME type field exists).
- `Purchase Order` (supplier, status) to link supply continuity to overdue bills.
- `GL Entry` (account_type Payable, party, posting_date) for ledger balance by supplier.

## Answer playbook
- "How much do we owe and how late?": fetch `payables_risk`; give `total_outstanding`, share past due from `aging_analysis`, `avg_days_overdue`.
- "Which suppliers do we owe most?": fetch `payables_risk.supplier_risk_scores`; rank by `outstanding`, give max overdue days.
- "Any MSME exposure?": say the dashboard does not flag MSME; query Supplier for an MSME field, then Purchase Invoice for bills past 45 days.
- "Any ITC at risk?": query Purchase Invoice for open bills with posting_date older than 180 days and their tax amount; say this is not in the payload.
- "What should we pay first?": rank statutory and MSME, then suppliers with open POs, then the rest by max overdue days.

## Reply shape
Headline: "Rs X is owed to suppliers, P percent past due, average Y days overdue". Bullets: top three suppliers by balance, 90+ bucket, MSME or ITC exposure when computed. Under 150 words. One action with owner, for example "Accounts payable: agree a payment plan with the top three suppliers and clear MSME bills past 45 days".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk-payables")` once for instructions and topic data. Topics: `risk_intelligence.payables_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result. The table shows 50 suppliers; say so. Never invent supplier names, amounts or MSME status.
