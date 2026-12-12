---
name: financial-receivables
description: "The Financial dashboard Receivables tab: outstanding customer invoices, aging buckets, DSO, average open age, average days overdue, the largest overdue customers, GL vs invoice balance and the monthly collection trend. Use when the question is about who owes us money, overdue invoices, collections, DSO, bad debt risk or aging."
---
# Financial Receivables

## Where the data is
INR, root `financial_intelligence.receivables`.
- `total_outstanding`, `invoice_count`: open submitted Sales Invoices with a positive outstanding_amount, converted to base currency, tax included.
- `gl_balance`: Receivable control-account balance.
  - It differs from `total_outstanding` by unallocated advances and credit notes.
    - A gap is a reconciliation item, not an error.
- `aging_buckets` [{bucket, count, amount}] with buckets `Current` (not yet due), `1-30 Days`, `31-60 Days`, `61-90 Days`, `90+ Days`, counted from due_date.
  - Only non-empty buckets appear.
- `current_dso`: open balance today divided by average daily billing over the trailing 12 months (fixed window, same number on Revenue, Risk, Executive).
  - `avg_open_receivable_age_days`: average days since invoice date of open items.
  - `avg_overdue_days`: amount-weighted days past due of overdue invoices only (`avg_overdue_basis`).
- `overdue_customers` top 15 [{customer, customer_name, invoice_count, total_outstanding, oldest_due_date, max_overdue_days}]. Note total_outstanding here is only that customer's overdue invoices.
- `collection_trend` [{period, collected}]: Payment Entry Receive allocated to Sales Invoices, per month in the date-filter window.
- `financial_intelligence.tab_briefs.receivables` {severity, headline, details, actions}: server summary, severity low at DSO 30 or under, medium to 60, high above 60.
- Null: `current_dso` null means no billing in 12 months. A missing bucket means zero in it.

## What it means
- DSO = open AR / (billing per day).
  - Compare it with your payment terms, not a generic benchmark: DSO within about 10 days of terms is healthy, more than 15 days above terms means slippage.
  - Under 30 good, 30 to 60 medium, over 60 high (the page's cut-points).
- Because DSO is a flow average and `avg_open_receivable_age_days` is a stock average, DSO can look fine while the open book is old.
  - A big gap between them (for example DSO 36 vs open age 129) means a tail of old unpaid invoices hides behind healthy recent billing.
- AR includes GST. A GST invoice is taxed on the invoice date whether or not the customer pays, so an unpaid invoice also costs working capital for the GST already deposited.
  - Credit notes for genuine bad debt must be issued before the Section 34 deadline (30 November after the financial year or the annual return date, whichever is earlier) to recover GST.
- Concerning: 90+ bucket above 10% of `total_outstanding`.
  - Any single customer above 20% of AR.
  - `avg_overdue_days` over 60.
  - Collected per month persistently below billed incl.
  - GST (revenue x 1.05 to 1.18).
- Provisioning: invoices over 180 days overdue normally need an expected-credit-loss provision under Ind AS 109, or specific provision for doubtful debts under AS.

## Reading patterns
- Overdue concentrated in 2-3 customers (`overdue_customers`): a relationship issue, not a process one.
  - Escalate to the account owner and check credit limits.
- 31-60 bucket large and 90+ small: a fresh slip.
  - Chase now before it ages (the Overview raises this as an attention item).
- DSO rising while `collection_trend` falling: collections weakening, not just sales mix.
- `gl_balance` far below `total_outstanding`: unapplied advances.
  - Allocate them (Payment Entry reconciliation) before chasing customers who have already paid.
- `gl_balance` above `total_outstanding`: opening balances or journal entries posted to the receivable account without an invoice.
- High overdue AND negative liquid cash: collections are the fastest cash lever; rank by amount, then age.
- Few invoices but huge value: one large buyer; credit insurance or an advance may be warranted.
- Collections spike in a month with no billing: a lump settlement of old items, not a trend.

## Drill down
- Sales Invoice (docstatus 1, outstanding_amount > 0): customer, customer_name, due_date, posting_date, grand_total, outstanding_amount, territory, sales_person via Sales Team, payment_terms_template.
- Payment Ledger Entry (against_voucher_type "Sales Invoice", delinked 0): invoice-level ledger of payments and credit notes.
- Payment Entry and Payment Entry Reference: which receipts settled which invoices, posting_date, paid_amount.
- Customer (credit_limit via Customer Credit Limit, customer_group, territory) to compare exposure with limit.
- Dunning, Sales Order for context on disputed or part-delivered orders.

## Answer playbook
- "Who owes us the most?": fetch `financial_intelligence.receivables.overdue_customers`.
  - List top 3 with amount and max_overdue_days, give their share of `total_outstanding`.
- "How old is our receivables book?": `aging_buckets` with shares, then `avg_overdue_days`.
- "Is DSO okay?": `current_dso` plus `avg_open_receivable_age_days`.
  - Compare to terms.
  - Mention the tail if the gap is wide.
- "Are collections improving?": `collection_trend` last 3 vs prior 3 months, and note GST inflates collections.
- "How much could we recover this week?": overdue top 3 total (the brief's action impact) plus 31-60 bucket.
  - Do not promise recovery.

## Reply shape
Headline: total outstanding, invoice count and DSO. 3-4 bullets: aging mix with the largest bucket, top overdue customers with amounts, collection direction, reconciliation gap if any. Under 150 words. One action naming an owner, for example "Sales head to call R R Adhesive on the 4 invoices over 120 days, Finance to hold new orders until a part payment lands."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-receivables")` once for instructions and topic data. Topics: `financial_intelligence.receivables`. Use `section` only for a narrower follow-up. Quote customer names and amounts exactly as returned. Say which window DSO covers (trailing 12 months). Name missing data as missing; never guess customer terms.
