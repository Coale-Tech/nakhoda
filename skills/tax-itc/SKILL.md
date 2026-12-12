---
name: tax-itc
description: "Input tax credit position, credit utilisation, blocked credit, ITC at risk from suppliers who have not filed, GSTR-2A/2B reconciliation match rate and counterparty GSTIN risk. Use when the question is about ITC, input credit, 2A/2B or 2B matching, supplier unfiled, reconciliation, mismatches, cancelled or suspended GSTINs."
---
# ITC and 2A/2B Reconciliation

## Where the data is
Via `dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.itc_health` (INR): `available` (tax on submitted Purchase Invoices, window), `accrued` (GL debits on input tax accounts, window), `utilised` (GL credits: GSTR-3B set-off journals and reversals), `balance` = accrued minus utilised, `ineligible` (Sec 17(5) blocked credit detected by expense account or remarks), `utilizable` = available minus ineligible, `utilization_pct` = utilised / accrued, `at_risk_supplier_unfiled` and `at_risk_invoice_count` (all time: GST Inward Supply rows whose supplier GSTR-1 is not filed), `recon_unactioned` (all-time rows with no action).
- `tax_intelligence.reconciliation_score`: per match status `matched_`, `suggested_`, `mismatch_`, `unmatched_`, `manual_match_`, `amended_` each with `_count` and `_amount`.
  - `total_count`, `unactioned_count`, `match_rate_pct` (exact matches / all rows, by count), `data_from`, `data_through`. All time, not windowed.
- `tax_intelligence.counterparty_risk`: GSTIN registry `registry_total`, `active`, `cancelled`, `suspended`, `blocked`, `status_unknown`.
  - `transacted_at_risk_parties` and `transacted_at_risk_value` are windowed.
- `tax_intelligence.einvoice_compliance_info` contains dashboard assumptions, not a current legal opinion; verify any date or rate before using it.
- `tax_intelligence.compliance_matrix.1` is the ITC row (status At Risk, Healthy, Unknown).
`itc_health` returning an `error` means india_compliance is not installed. `data_through` is the newest bill date in the portal download: if it is more than a month old, 2B has not been imported and every ratio is stale.

## What it means
- `utilization_pct` of 100 means all accrued credit was set off.
  - a low value means credit is piling up as balance, which is cash locked in the ledger. 70 to 100 is normal for a trader with output tax at or above input tax.
  - below 50 is worth a question.
- `at_risk_supplier_unfiled` is a supplier-filing review pool, not confirmed disallowed ITC or interest. [CGST section 16(2)(aa)](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter5/section16_v1.00.html) requires supplier-furnished invoice details communicated to the recipient; check portal evidence and all eligibility conditions with the CA.
- Match statuses are reconciliation workflow signals. Review suggested matches and document corrections before accepting them; a status alone does not establish entitlement.
- [Rule 37](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter5/rule37_v1.00.html) addresses availed credit on supplies other than reverse charge where value plus tax remains unpaid within the section 16 proviso period (180 days). Reversal/payment is proportionate to the unpaid amount, subject to its conditions and exceptions; later payment permits re-availment. Use invoice issue date, actual payment evidence and actual ITC availed, not posting age or total invoice value.
- Interest requires a separately reviewed basis under [section 50](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter10/section50_v1.00.html). Do not equate its statutory ceilings with a currently notified rate or charge interest merely because a match is missing. Verify ITC deadlines and IMS actions on the portal for the relevant period.

## Reading patterns
- Match rate low and `unactioned_count` high: reconciliation was never worked, not a supplier problem.
  - unmatched amount is the review pool.
- `at_risk_supplier_unfiled` large with few suppliers: concentrated; chase the top GSTINs first (drill below).
- `available` much larger than `accrued`: credit not yet booked to GL (journal pending) or posted to a non-"input tax" account name, so utilisation reads wrong.
- `ineligible` zero on a site with vehicle, canteen or construction expenses: the detector keys on account names.
  - check expense account naming before saying no blocked credit.
- `transacted_at_risk_parties` above 0: credit taken from a cancelled or suspended GSTIN may be denied.
  - check dates of cancellation.
- `balance` growing while `utilization_pct` falls: sales shrinking or purchases up; see `tax-gst`.

## Drill down
- GST Inward Supply: `supplier_name`, `supplier_gstin`, `bill_no`, `bill_date`, `taxable_value`, `igst`, `cgst`, `sgst`, `cess`, `match_status`, `action`, `gstr_1_filled`, `is_reverse_charge`, `company`. Group by `supplier_gstin` where `gstr_1_filled` = 0 for at-risk credit.
  - by `match_status` for the funnel.
  - `action` = "No Action" for unactioned.
- Purchase Invoice: `supplier`, `supplier_gstin`, `bill_no`, `bill_date`, `posting_date`, `outstanding_amount`, `is_reverse_charge`, `company`, `docstatus`=1. Missing bill date means statutory age is unknown.
- Link GST Inward Supply to Purchase Invoice only through populated `link_doctype="Purchase Invoice"` and `link_name` -> invoice `name`. Do not join on bill number alone; nonlinked records need reviewed matching. Payment age is only a Rule 37 screening input, not a reversal calculation.
- GSTIN registry: `gstin`, `status`, `is_blocked`. GL Entry `account` -> Account `name`; select uniquely named `account_name`, filter company/date and `is_cancelled`=0 before aggregating debit and credit.

## Answer playbook
- "How much ITC is at risk?": `itc_health.at_risk_supplier_unfiled`, `at_risk_invoice_count`.
  - add top suppliers by query.
  - describe the source-data review pool and the section 16 conditions, not a statutory tax demand.
- "What is our reconciliation status?": `reconciliation_score` counts and `match_rate_pct`, `unactioned_count`, `data_through`.
- "Are we using our credit?": `utilization_pct`, `balance`; explain which side moved.
- "Which suppliers should we chase?": run a pipeline on GST Inward Supply, sum tax by supplier where `gstr_1_filled` is 0, top 10.
- "Any risky GSTINs?": `counterparty_risk` plus `transacted_at_risk_value`.

## Reply shape
Headline: ITC at risk amount and match rate. Bullets: utilisation, unactioned rows, data freshness, top supplier exposure. Under 150 words. Action: Tax Accountant to action unmatched rows in GST Reconciliation Tool before the next GSTR-3B; Purchase team to chase named suppliers.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-itc")` once for instructions and topic data. Topics: `tax_intelligence.itc_health`, `tax_intelligence.reconciliation_score`, `tax_intelligence.counterparty_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result; say "all time" for at-risk and reconciliation. Missing portal evidence is missing. A CA must verify eligibility, deadlines and any reversal or interest.
