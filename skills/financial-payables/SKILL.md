---
name: financial-payables
description: "The Financial dashboard Payables tab: outstanding supplier bills, aging, DPO, average open age, overdue days, top suppliers, the payment schedule (overdue, this week, next week, this month, later), upcoming payments and the 7-day cash adequacy check. Use when the question is about what we owe suppliers, overdue bills, DPO, MSME payment risk, ITC risk or whether cash covers upcoming payments."
---
# Financial Payables

## Where the data is
INR, root `financial_intelligence.payables`.
- `total_outstanding`, `invoice_count`: open submitted Purchase Invoices with outstanding_amount above 0, base currency, tax included.
  - `gl_balance`: Payable control account (differs by advances paid and debit notes).
- `aging_buckets` [{bucket, count, amount}]: `Current`, `1-30 Days`, `31-60 Days`, `61-90 Days`, `90+ Days` past due_date.
  - Only non-empty buckets appear.
- `current_dpo`: open payables / average daily purchases over the DATE-FILTER window (unlike DSO, which is always trailing 12 months).
  - If the filter is not `12m`, DPO and DSO are on different windows; say so when comparing.
  - `avg_open_payable_age_days`, `avg_overdue_days` (amount-weighted, `avg_overdue_basis`).
- `top_suppliers` top 10 [{supplier, supplier_name, invoice_count, total_outstanding}].
- `payment_schedule` [{period, count, amount}] with periods `Overdue`, `This Week` (0-7 days), `Next Week` (8-14), `This Month` (15-30), `Later`.
  - A single `Overdue` row holding every invoice means no bill has a future due date.
- `upcoming_payments`: up to 20 earliest bills due in the next 30 days [{name, supplier, supplier_name, due_date, outstanding_amount, days_until_due}]. Empty when nothing is due ahead.
- `cash_adequacy_7d` {due_amount, liquid_cash, shortfall, warning, basis}: bills due in 7 days against liquid cash.
  - `shortfall` and `warning` are null unless something is due and exceeds liquid cash.
  - It reads only the 20 earliest upcoming bills, so a heavy week undercounts.
- `financial_intelligence.tab_briefs.payables` {severity, headline, details, actions}. Its severity is `none` when nothing is due within 7 days even if everything is already overdue, so judge overdue from `payment_schedule` and aging, not from that severity alone.

## What it means
- DPO is how many days of purchases are unpaid.
  - Rising DPO means stretching suppliers; a DPO above the agreed terms means you are paying late on average.
  - DPO well above DSO means suppliers are funding customers, which is fragile.
- India rules that turn lateness into cost:
  - MSME suppliers (Udyam registered): the MSMED Act requires payment within 45 days of acceptance (15 days if no written agreement), with compound interest at 3 times the RBI bank rate on delay, and under Income Tax Section 43B(h) the expense is disallowed for the year if unpaid beyond the limit at year end.
  - GST Input Tax Credit must be reversed with interest if the supplier is not paid within 180 days of the invoice date (CGST Rule 37), so bills older than about 150 days from invoice date are an ITC risk.
  - TDS: tax deducted on bills must be deposited by the 7th of the next month regardless of whether the supplier was paid.
- Concerning: `avg_overdue_days` above 45 for MSME-heavy supply.
  - 90+ bucket above 10% of payables.
  - One supplier above 20% of payables with overdue bills (supply risk).
  - `cash_adequacy_7d.shortfall` not null.
- All bills past due with none upcoming usually means due dates are missing or equal to posting date (default payment terms not set), so the schedule is not a true calendar.

## Reading patterns
- Everything in `Overdue`, `upcoming_payments` empty: check Purchase Invoice due_date vs bill_date and payment terms before concluding that you are 100% late.
- `total_outstanding` well above `gl_balance`: advances paid to suppliers not yet adjusted.
  - Allocate them to cut the overdue figure.
- DPO flat but `avg_overdue_days` high: a few ancient bills drag the average; list the oldest.
- Overdue payables while liquid cash is negative: a genuine squeeze.
  - Rank by supplier criticality and MSME status, pay MSME and ITC-risk bills first.
- Top supplier is also top of the overdue list: supply continuity risk and a negotiation point (early-payment discount or a staged plan).
- DPO shorter than DSO by a wide margin: paying suppliers faster than being paid.
  - Working capital gap, funded by overdraft or FDs.
- Large `This Week` amount above `liquid_cash`: shortfall; check FD release or customer receipts due that week.
- High supplier invoice count with small amounts: consolidate payment runs.

## Drill down
- Purchase Invoice (docstatus 1, outstanding_amount > 0): supplier, bill_no, bill_date, posting_date, due_date, grand_total, outstanding_amount, payment_terms_template, tax_withholding_category.
- Supplier (supplier_group, payment_terms) and Supplier Group.
  - Udyam/MSME status is usually a custom field or in the supplier address documents, ask the user which field holds it.
- Payment Ledger Entry (against_voucher_type "Purchase Invoice", delinked 0) and Payment Entry Reference for settlement history.
- Payment Request or Payment Order if used; Tax Withholding Category and GL Entry for TDS payable.

## Answer playbook
- "What do we owe?": fetch `financial_intelligence.payables`.
  - Give total_outstanding, invoice_count, overdue amount from `payment_schedule`.
- "Who is the biggest supplier balance?": `top_suppliers`, top 3 with amounts and share.
- "Can we pay what is due this week?": `cash_adequacy_7d` and `upcoming_payments`.
  - If due is 0 say nothing falls due, and mention overdue backlog separately.
- "Are we late on supplier payments?": `avg_overdue_days`, `aging_buckets`, 90+ share, plus the MSME 45-day and 180-day ITC rules as risk framing.
- "Is DPO good?": `current_dpo` against supplier terms and against DSO; state the window.

## Reply shape
Headline: total payable, bill count and how much is overdue. 3-4 bullets: largest supplier, aging tail, DPO vs DSO, cash adequacy. Under 150 words. One action with owner, for example "Accounts payable to confirm due dates on the 320 open bills and pay MSME-supplier bills over 45 days first."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-payables")` once for instructions and topic data. Topics: `financial_intelligence.payables`. Use `section` only for a narrower follow-up. Every amount comes from a tool result. Do not state a supplier is MSME unless a queried field says so. Name missing data (for example no upcoming bills) as missing.
