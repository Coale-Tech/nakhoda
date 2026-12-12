---
name: tax
description: "Overview of the Tax dashboard: GST position, filing status, overdue tax, ITC at risk, compliance score and which tab or skill answers what. Use first for broad tax questions: how are we doing on tax, what is overdue, what is due this week, what should the finance team do first."
---
# Tax Overview (India: GST, TDS, e-invoice, income tax)

## Where the data is
Call `dashboard_snapshot(dashboard="Tax")`. One endpoint, so every path starts `tax_intelligence.`. Money is base currency INR (`tax_intelligence.base_currency`). The page filter (3m, 6m, 12m, fy; default fy) sets the window; `fiscal_year` gives name, start_date, end_date.
- Headline figures: `net_gst`, `effective_tax_rate`, `total_revenue` (net of GST, with `total_revenue_label` and `total_revenue_basis`), `compliance_score` (0-100).
- What is late or due: `tax_cash_outlook.overdue` (gst, tds, legal, total, events), `tax_cash_outlook.weeks.0` (this week), `tax_cash_outlook.markers` (advance tax dates).
- Filing: `filing_compliance.gstr1`, `filing_compliance.gstr3b` (status Compliant, Overdue, Not Due, No Data).
- Credit exposure: `itc_health.at_risk_supplier_unfiled`, `itc_health.at_risk_invoice_count`.
- Owners and exceptions: `action_queue.summary`, `compliance_pulse`, `legal_register.summary`.
- Server-written per-tab summaries: `tab_briefs.<gst|compliance|tds|planning|actions|legal|customs>.headline`.
Windowed: GST, ITC amounts, e-invoice `total` and `coverage_pct`, TDS, HSN. All time, not windowed: `reconciliation_score`, `itc_health.at_risk_*`, `itc_health.recon_unactioned`, `einvoice_status.backlog`, `counterparty_risk` registry, open actions and legal matters.
A section holding `{"error": ...}` or `available: false` with a `reason` means the source is not installed or failed: report it as not measured, never as zero.

## What it means
- `net_gst` = output tax (CGST+SGST+IGST on sales) minus input tax on purchases for the window. Negative means credit carried forward, not a refund.
- `compliance_score` = weighted: filing 35, e-invoice IRN coverage 25, 2A/2B match rate 25, e-waybill 15. At 80 or above it is good, 60 to 80 medium, below 60 high concern. It measures mechanics only.
  - open exceptions are in `compliance_pulse`.
- `tax_cash_outlook.overdue` is a ledger-and-return-log estimate using the dashboard calendar, not proof of an unpaid statutory liability. Confirm portal filings, challans, filer frequency, notifications and applicable dates with the CA before payment advice.
- GST interest and return late fees have different bases. Do not apply a fixed rate to an invoice value or infer a penalty from an overdue flag; see [CGST section 50](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter10/section50_v1.00.html) and [section 47](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter9/section47_v1.00.html).

## Reading patterns
- Overdue tax above zero with `filing_compliance.gstr3b.status` Compliant: the period is not logged in GST Return Log (`gst_periods[].filing_state` = not_logged).
  - sync returns before concluding it is unpaid.
- Compliance score high but `action_queue.summary.overdue` above zero: the mechanics are fine, a known exception is aging with no owner.
- ITC at risk large and 2A/2B match rate low together: the same supplier-filing problem seen twice.
  - start with `tax-itc`.
- IRN backlog large and `einvoice_status.coverage_pct` 100: the gap is older than the window.
  - read `einvoice_status.backlog` (see `tax-einvoice`).
- Net GST small against large output tax: heavy credit offset, normal for a trader whose margin is thin.

## Drill down
Which skill to load: `tax-gst` (output and input GST, effective rate, HSN), `tax-itc` (credit, 2A/2B reconciliation, supplier risk), `tax-einvoice` (IRN, e-waybill), `tax-compliance` (score, matrix, return status), `tax-tds` (TDS and TCS), `tax-planning` (forecast, advance tax, 13-week outlook), `tax-legal` (notices, demands), `tax-customs` (Bill of Entry, reverse charge), `tax-actions` (action queue, PAN). DocTypes for anything else: Sales Invoice, Purchase Invoice, GST Return Log, GST Inward Supply, JKM Action.

## Answer playbook
- "How are we on tax?": fetch the snapshot, state `compliance_score`, `tax_cash_outlook.overdue.total`, `itc_health.at_risk_supplier_unfiled`, open actions.
  - name the single biggest exposure.
- "What is due this week?": `tax_cash_outlook.weeks.0.total` and its `events`.
  - if 0, give the next dated event from `weeks` and `markers`.
- "What should we do first?": rank by money and age: overdue statutory tax, then the oldest action in `action_queue.rows`, then ITC at risk.
- "Are we compliant?": load `tax-compliance`.

## Reply shape
One headline with the key figure (for example overdue tax and compliance score), then 3 or 4 bullets: overdue, due next, credit at risk, open actions. Under 150 words. End with one action naming the DocType and owner role (Tax Accountant for GST, Accounts Payable for TDS). Report the position and the deadline; do not give tax advice.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax")` once for instructions and topic data. Topics: `tax_intelligence.tax_cash_outlook`, `tax_intelligence.compliance_pulse`, `tax_intelligence.itc_health`. Use `section` only for a narrower follow-up. Every figure comes from a tool result with its window or "all time" stated. Name missing data as missing. Never invent a rate, date or amount.
