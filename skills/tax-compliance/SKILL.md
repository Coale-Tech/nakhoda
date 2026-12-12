---
name: tax-compliance
description: "Compliance score, the six-area compliance matrix, GSTR-1 and GSTR-3B filing status, overdue returns and the statutory calendar. Use when the question is about the Compliance tab: are we compliant, why is the score low, which returns are late or unfiled, what is overdue or due soon, compliance matrix areas."
---
# Compliance Score, Matrix and Return Filing

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`, all under `tax_intelligence.`:
- `compliance_score`: 0 to 100, one number for the page.
- `compliance_pulse`: `compliance_score`, `open_items`, `overdue`, `due_soon`, `on_track`, `exposure` (INR), `unassigned`, `without_evidence`, `sources`.
- `compliance_matrix`: 6 rows in order GST, ITC, TDS / TCS, e-Waybill, Customs / Import, Notices Demands & Legal. Each row has `area`, `status`, `reconciliation`, `filing`, `evidence`, `escalation` (each a cell of `value`, `note`, `unit`, where `unit` is percent, count, currency or text), `open_actions`, `exposure`.
- `filing_compliance.gstr1` and `.gstr3b`: `total`, `filed`, `pending`, `unknown`, `due` (periods whose due date has passed), `filed_due`, `overdue`, `due_through`, `late`, `latest_period` (MMYYYY), `status`. `filing_compliance.logged_all_time` lists `return_type`, `count`, `latest_period`.
- `tax_cash_outlook.gst_periods` (per month filing state and due date) and `tax_cash_outlook.overdue.events`.
- `tab_briefs.compliance.headline`.
A matrix cell with `value` null means "not measured" (for example TDS evidence is never recorded). It is not a pass. `status` values: GST and others use On Track or Action Required; ITC uses At Risk; Customs uses No Activity; Legal uses Clear, Under Control, Action Required.

## What it means
- Score weights: filing 35 (filed_due / due, GSTR-1 and GSTR-3B pooled), e-invoice IRN coverage 25 (all time), 2A/2B match rate 25, e-waybill 15. Bands: 80 or above good, 60 to 80 medium, below 60 high concern. Find the weakest component first: that is where the points are.
- Due flags use the dashboard calendar. Verify the actual company/period filing frequency, notifications and extensions on the GST portal; do not prescribe monthly, quarterly or annual deadlines from memory.
- `filing.status`: Compliant (all due periods filed), Overdue, Not Due, No Data (no log rows).
- `unknown` is a GST Return Log row with a blank `filing_status`: never synced from the portal. It is a data gap, not a confirmed non-filing. Sync returns before escalating.
- `late` is not computed on this site and stays 0; do not read it as no late filings.
- Return late fees and tax interest are different obligations under [CGST section 47](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter9/section47_v1.00.html) and [section 50](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter10/section50_v1.00.html). Current notifications, caps, waivers, payment evidence and the applicable calculation basis require CA verification; no flat-rate or invoice-count penalty calculation.
- Matrix status logic: ITC At Risk if tax of unfiled suppliers is above 0.
  - TDS Action Required if suppliers lack PAN.
  - e-Waybill Action Required if any pending.
  - Customs Action Required if Bills of Entry are unreconciled.
  - Legal Action Required if any matter is past due.

## Reading patterns
- Score below 60 with filing component high: the drag is e-invoice backlog or 2A/2B, not late returns.
  - read `tax-einvoice` and `tax-itc`.
- `filing_compliance.gstr3b.overdue` above 0 and `tax_cash_outlook.overdue.gst` above 0: genuinely unfiled or unlogged.
  - confirm on the portal first.
- `unknown` large with `filed` small: the sync, not the business, is failing; run a GST Return Log sync.
- Matrix says On Track but `compliance_pulse.overdue` above 0: an exception outside the detectors (legal, notices).
  - see `tax-legal`.
- `without_evidence` above 0: matters or actions with no proof attached; audit-trail risk.
- `unassigned` high: exposure with no owner; fix before chasing numbers (see `tax-actions`).
- `latest_period` in the future: log rows exist for periods not yet due; they are not filed.

## Drill down
- GST Return Log: `return_type` (GSTR1, GSTR3B), `return_period`, `filing_status`, `company`. Group by period to list the unfiled ones.
- JKM Action: filter `plan_type="Tax"`; `area`, `status`, `priority`, `owner_role`, `due_date`, and select physical `impact_kes` as `exposure` in company base currency. Join `plan` -> JKM Weekly Report `name`, filter its company.
- JKM Tax Legal Case: `status`, `internal_target_date`, `statutory_reply_date`, `hearing_date`, `appeal_limitation_date`, `total_exposure`; `next_date` exists only in the payload.
- Company: `gstin`, `gst_category`.

## Answer playbook
- "Why is the compliance score X?": rebuild each component from `einvoice_status.irn_coverage_pct`, `reconciliation_score.match_rate_pct`, `filing_compliance`, `ewaybill_status`.
  - name the lowest times its weight.
- "Which returns are late?": `filing_compliance.gstr1`, `gstr3b` `overdue` and `due_through`.
  - list months from `tax_cash_outlook.gst_periods` where `overdue` is true.
- "Are we compliant?": matrix `status` per area plus pulse counts; say which areas are not On Track.
- "What is due soon?": `compliance_pulse.due_soon` and `tax_cash_outlook.weeks`.
- "Which area is worst?": matrix rows sorted by `exposure`.

## Reply shape
Headline: score with band and weakest component. Bullets: returns status, matrix areas off track, exposure and unassigned count. Under 150 words. Action: Tax Accountant to sync GST Return Log and confirm the oldest overdue period; name the portal period.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-compliance")` once for instructions and topic data. Topics: `tax_intelligence.filing_compliance`, `tax_intelligence.compliance_matrix`, `tax_intelligence.compliance_pulse`. Use `section` only for a narrower follow-up. Every figure from a tool result. A null cell is "not measured". Do not call a business compliant on score alone; cite the matrix.
