---
name: tax-customs
description: "Customs and import documents (Bill of Entry, customs duty, IGST on imports) and reverse charge (RCM) liability, credit and the books versus portal gap. Use when the question is about the Customs tab: imports, Bill of Entry, customs duty, unreconciled BoE, reverse charge, RCM, RCM on unregistered suppliers or freight, books versus GSTR-2B RCM."
---
# Customs / Import and Reverse Charge (RCM)

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.customs_summary`: `available`, `documents` (Bills of Entry in the window), `note`, `customs_duty` (INR, sum of `total_customs_duty`), `by_reconciliation_status` (list of status, count, duty), `unreconciled` (count with status Unreconciled).
- `tax_intelligence.rcm_summary.books`: `invoices` (Purchase Invoices flagged reverse charge), `taxable_value`, `tax`, `liability` (tax booked on the RCM accounts), `credit` (tax booked on the plain input accounts), `net_cash` (liability minus credit).
- `tax_intelligence.rcm_summary.portal`: `available`, `rows` and `tax` of GST Inward Supply rows the supplier reported as reverse charge.
- `tax_intelligence.rcm_summary.gap` = books tax minus portal tax.
- `tax_intelligence.compliance_matrix.4` is the Customs / Import row. `tax_intelligence.tab_briefs.customs.headline`.
`documents` 0 with the note "No Bill of Entry documents recorded for this window" is a genuine zero: no imports in the window, not missing data. `available` false means the Bill of Entry DocType or india_compliance is not installed, report "not tracked". The window is the page filter. The Customs row of the matrix has no queue detector, so it never owns action rows.

## What it means
- Import and RCM amounts are recorded accounting/reconciliation signals, not a determination of credit entitlement or cash paid. Unreconciled does not automatically mean unusable ITC; zero books-minus-portal gap does not prove legal compliance.
- Matrix status is No Activity at zero documents, Action Required when `unreconciled` is positive, otherwise On Track; this is a dashboard rule.
- Do not infer reverse-charge applicability solely from an unregistered supplier, a freight account name or equal liability/credit. The Tax Accountant must verify the supply, current notification, payment and credit eligibility.

## Reading patterns
- `invoices` high and `taxable_value` small: many small purchases on reverse charge (freight, cartage). Check the Item or Supplier tax category setting.
- `portal.rows` far below `books.invoices`: the supplier side is not reporting. Do not chase them if they are unregistered.
- `liability` not equal to `credit`: an ineligible head or a missing credit line. Compare account heads on the Purchase Invoice taxes table.
- Unreconciled Bills of Entry need document matching and Tax Accountant review; the duty total is not necessarily the amount of ITC at risk.
- Zero recorded documents means no Bills of Entry recorded in this window, not proof of no imports or unclaimed credit.
- `by_reconciliation_status` empty with documents above 0: statuses are blank, a data gap.

## Drill down
- Bill of Entry: `bill_of_entry_no`, `bill_of_entry_date`, `total_customs_duty`, `reconciliation_status`, `company`, `docstatus`=1. Aggregate header duty without joining item rows.
- Supplier links require Bill of Entry Item (`parenttype="Bill of Entry"`, `parentfield="items"`) `parent` -> Bill of Entry `name`, then `purchase_invoice` -> Purchase Invoice `name`. Select distinct document/supplier pairs; never sum header duty after this one-to-many join.
- Purchase Invoice: `is_reverse_charge`, `supplier`, `supplier_gstin`, `base_net_total`, `posting_date`, `company`, `docstatus`=1. Purchase Taxes and Charges joins through constrained `parent` -> invoice `name`; aggregate child `base_tax_amount` by account.
- GST Inward Supply: `is_reverse_charge`, `supplier_name`, `igst`, `cgst`, `sgst`, `company`; compare matched records and periods, not unrelated totals.

## Answer playbook
- "Do we have imports pending reconciliation?": `customs_summary.unreconciled`, `documents`, `customs_duty`.
- "What is our RCM liability?": state booked liability, credit and `net_cash`, explicitly not confirmed cash payment or eligible credit.
- "Why does RCM not match the portal?": `rcm_summary.gap`, explain registered versus unregistered suppliers, and query Purchase Invoice by supplier GSTIN.
- "Which suppliers drive RCM?": run a pipeline on Purchase Invoice with `is_reverse_charge` = 1, group by supplier.
- "Any customs duty?": `customs_duty` for the window, or say no Bills of Entry were recorded.

## Reply shape
Headline: documents, duty and unreconciled count (or "no imports recorded"). Bullets: RCM tax and net cash, gap versus portal, who drives it. Under 150 words. Action: Accounts team to reconcile open Bills of Entry, and Purchase to confirm RCM flags on freight invoices.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-customs")` once for instructions and topic data. Topics: `tax_intelligence.customs_summary`, `tax_intelligence.rcm_summary`. Use `section` only for a narrower follow-up. Every figure from a tool result. Zero documents is a zero, an unavailable source is "not tracked". Do not give tax advice.
