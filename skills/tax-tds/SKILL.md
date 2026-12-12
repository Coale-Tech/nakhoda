---
name: tax-tds
description: "TDS payable by section, TDS and TCS receivable, net TDS position, challan deposit status and TDS due dates. Use when the question is about the TDS tab: how much TDS we owe, which sections, TDS deposited or overdue, TDS receivable from customers, 194C, 194J, 194Q, challan, Form 26Q, Form 16A."
---
# TDS and TCS

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.tds_summary.payable_by_section`: rows with `section` (the GL account head, for example a "TDS Payable" account), `amount` (INR, window), `transaction_count`, `section_code`, `description`, `rate_pct`, `threshold`.
- `tax_intelligence.tds_summary.total_payable`: TDS deducted in the window and sitting in liability accounts.
- `tax_intelligence.tds_summary.receivable`: net GL balance on asset accounts named TDS or TCS (tax customers deducted from our receipts).
- `tax_intelligence.tds_summary.net_position` = `receivable` minus `total_payable`.
  - negative means we are a net payer.
- `tax_intelligence.tax_cash_outlook.tds_periods`: per month `period`, `amount` (ledger accrual less estimated deposits applied oldest first), `due_date` (dashboard calendar assumption), `overdue`.
- `tax_intelligence.tax_cash_outlook.overdue.tds` and `tax_cash_outlook.weeks.N.tds`.
- `tax_intelligence.pan_exceptions` (shown on the Action Queue tab): suppliers with a withholding category but no PAN.
  - see `tax-actions`.
- `tax_intelligence.tab_briefs.tds.headline`.
`section_code`, `rate_pct` and `threshold` fill only when the account head names a section code (194C, 194J, 194H, 194I, 194Q and so on). When the head is generic ("TDS Payable - JKM"), `section_code` is empty and `rate_pct` null: section split is not available on this ledger, say so; the UI then shows the head name. `total_payable` 0 is a real zero only when `payable_by_section` is empty.

## What it means
- Payable and deposit allocation are ledger estimates, not challan or return confirmation. Reconcile payment dates, challans and filed statements before calling a deduction overdue.
- Section codes, rates and thresholds parsed from account names or configured in Tax Withholding Category are not statutory advice. Use CA-reviewed, period-specific rules for the payer, payee and transaction; do not prescribe missing-PAN rates or compute interest/late fees from dashboard balances.
- `receivable` is a GL balance to reconcile against Form 26AS/AIS and certificates, not automatically available tax credit.
- Legacy section labels do not establish a current Income-tax Act 2025 crosswalk or unchanged rates. Verify the applicable law and tax period using the [official Income-tax Act 2025 guidance](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/income-tax-act-2025) and the CA.

## Reading patterns
- Large payable with no overdue periods can reflect current accrual, allocation assumptions or missing evidence; reconcile rather than concluding deposits are matched.
- Blank `section_code` means the ledger cannot establish a section split. Supplier withholding setup describes the current master, not necessarily the historical invoice treatment.
- Growing receivable calls for a certificate/portal reconciliation. Missing PAN is a master-data exception, not proof that the wrong tax rate was used.

## Drill down
- Purchase Invoice: `supplier`, `apply_tds`, `base_net_total`, `posting_date`, `company`, `docstatus`=1. It has no `tax_withholding_category` field. Join `supplier` -> Supplier `name` for the current `tax_withholding_category`, labelled current setup.
- Purchase Taxes and Charges: constrain `parenttype="Purchase Invoice"`, `parentfield="taxes"`, join `parent` -> submitted Purchase Invoice `name`, aggregate child `base_tax_amount` by `account_head`. Do not repeat invoice totals per tax row.
- Tax Withholding Category: `tds_section`, `old_income_tax_section`; rates are Tax Withholding Rate rows with `parenttype="Tax Withholding Category"`, `parentfield="rates"`, `from_date`, `to_date`, `tax_withholding_rate`, `single_threshold`, `cumulative_threshold`. These are site settings.
- Supplier: `pan`, `tax_id`, `tax_withholding_category`. GL Entry `account` -> Account `name`, company/date and `is_cancelled`=0, for liability movements. Reconcile voucher references to submitted Payment Entry / Journal Entry and external challans; a Payment Entry account alone does not prove deposit.

## Answer playbook
- "How much TDS do we owe?": `total_payable`, then undeposited `tds_periods` amounts and `overdue.tds`.
- "Which sections?": `payable_by_section`.
  - if `section_code` blank, say the ledger is not split by section and offer the invoice-level query.
- "Is TDS overdue?": report dashboard-flagged periods and estimated amounts; ask the Tax Accountant to verify dates and challans before calculating interest.
- "What is our TDS receivable?": `receivable` with the note that it is a GL balance, and the 26AS reconciliation step.
- "Are deductions missing?": summarize submitted base-currency purchases by supplier and `apply_tds`; compare with CA-supplied period/category rules, not a hardcoded spend threshold.

## Reply shape
Headline: ledger TDS balance and dashboard-flagged periods. Bullets: account-head split, evidence gaps, receivable and PAN exceptions. Under 150 words. Action: Accounts Payable and Tax Accountant reconcile the oldest flagged period to challans and record the approved accounting voucher; do not force a particular Payment Entry account.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-tds")` once for instructions and topic data. Topics: `tax_intelligence.tds_summary`, `tax_intelligence.tax_cash_outlook`. Use `section` only for a narrower follow-up. Every figure from a tool result; window stated. Empty section split is "not available", not zero. Estimates of interest are labelled estimates.
