---
name: tax-einvoice
description: "e-Invoice (IRN) coverage, the all-time missing-IRN backlog, e-waybill status and penalty exposure. Use when the question is about e-invoicing, IRN, invoices without IRN, e-way bills, pending or failed e-waybills, the 30-day reporting rule, or e-invoice penalties."
---
# e-Invoice (IRN) and e-Waybill

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.einvoice_status` (window): `total` (invoices needing an IRN), `filed` (have IRN), `pending`, `failed`, `exempt` (do not need one, such as unregistered buyers), `all_invoices`, `pending_value` (INR grand total of invoices missing IRN), `coverage_pct`, `window.start`, `window.end`.
- `tax_intelligence.einvoice_status.backlog` (all time): `required`, `with_irn`, `pending`, `pending_value`, `oldest_posting_date`, `coverage_pct`, `basis`. The same figures sit flat as `irn_required`, `irn_missing`, `irn_coverage_pct`.
  - these feed the compliance score and the action queue.
- `tax_intelligence.ewaybill_status`: `total` (all invoices in window), `active` (Generated plus Manually Generated), `pending`, `failed`, `not_applicable`, `cancelled` (all time, from e-Waybill Log), `by_status` list of `status`, `count`, `value`.
- `tax_intelligence.einvoice_compliance_info`: `mandatory_threshold_crore` (5), `mandatory_since`, `upload_within_days` (30), `upload_30day_threshold_crore` (10), `upload_30day_mandatory_from`, `exemptions` (supplier classes exempt from e-invoicing, such as SEZ units, banks, insurers), `penalty_min_per_invoice_inr`, `penalty_basis`, `penalty_incorrect_particulars_inr`. Quote these rules from the payload, not from memory.
`coverage_pct` is the window figure; `irn_coverage_pct` is all time. They differ when old invoices are still unreported. `failed` counts invoices whose `einvoice_status` is Failed, so a zero is a real zero.

## What it means
- Needs an IRN: gst_category Registered Regular, Registered Composition, SEZ with or without tax, Deemed Export, Overseas. Unregistered and UIN holders are exempt.
  - that is why `exempt` is large and not an error.
- Coverage should be 100. Every point below is invoices a buyer cannot claim credit on, and the penalty for an invoice without IRN is the higher of ₹10,000 or the tax evaded (Sec 122(1)), per invoice.
  - ₹25,000 for incorrect particulars. Use the count times ₹10,000 as a floor for exposure, labelled indicative.
- 30-day rule: taxpayers with turnover of ₹10 crore or more must report an invoice within 30 days of its date (from 1 Apr 2025). An invoice older than 30 days with no IRN usually cannot be reported on the portal any more, so `oldest_posting_date` far in the past means the backlog is likely unfixable by upload and needs a CA decision (cancel and reissue is not always allowed).
- e-Waybill is needed above ₹50,000 consignment value.
  - validity is 1 day per 200 km. Compliance score measures `active` divided by (`total` minus `not_applicable`).
- `pending` e-waybills on delivered goods are a transit risk (goods and vehicle can be detained with a Sec 129 penalty of up to 100% of the tax).

## Reading patterns
- `coverage_pct` 100 and `backlog.pending` above 0: the gap is entirely before the window.
  - say it plainly, do not call the window clean.
- `pending` rising month on month: process break (IRP outage, missing GSTIN on customer, wrong gst_category).
  - check customers of pending invoices.
- `failed` above 0 with `pending` 0: the IRP rejected them.
  - usual causes are GSTIN mismatch and duplicate invoice numbers.
- `failed` e-waybills with `active` low: transporter ID or vehicle details missing.
  - fix on Sales Invoice, then regenerate.
- Large `cancelled` with few `active`: cancellations within 24 hours are fine.
  - many cancellations point to wrong data entry upstream.
- `exempt` share high: mostly B2C; confirm threshold not breached through registered B2B volume.

## Drill down
- Sales Invoice: `irn`, `einvoice_status`, `e_waybill_status`, `ewaybill`, `gst_category`, `customer`, `posting_date`, `base_grand_total`, `docstatus`=1. Missing IRN: `gst_category` in the needing list and `irn` empty. Group by customer, month or `gst_category`.
- Customer: `gstin`, `gst_category` (wrong category is the common root cause).
- e-Waybill Log: `is_cancelled`, `reference_name`, `valid_upto`.

## Answer playbook
- "Are we e-invoice compliant?": `coverage_pct` (window) and `backlog.coverage_pct` (all time), `backlog.pending`, `oldest_posting_date`.
- "What is the penalty exposure?": `backlog.pending`, `penalty_min_per_invoice_inr` times pending as a floor, plus `pending_value` as the tax-at-stake base.
- "Which customers have missing IRNs?": pipeline on Sales Invoice grouped by customer, count and sum of `base_grand_total`, where IRN is blank and category needs one.
- "Any e-waybill problems?": `ewaybill_status.pending`, `failed`, then by-status table.
- "How old is the backlog?": `oldest_posting_date` and the 30-day rule.

## Reply shape
Headline: all-time IRN coverage and missing count with value. Bullets: window versus all-time, oldest date, e-waybill status, penalty floor. Under 150 words. Action: Tax Accountant to review Sales Invoices without IRN, oldest first, with the CA for the 30-day rule.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-einvoice")` once for instructions and topic data. Topics: `tax_intelligence.einvoice_status`, `tax_intelligence.ewaybill_status`. Use `section` only for a narrower follow-up. Every figure from a tool result, with window or "all time". Do not state a penalty as certain: label as indicative from the payload's `penalty_basis`. Missing e-waybill data is missing, not zero.
