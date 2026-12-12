---
name: risk-compliance
description: "Compliance risk: GSTR-1 and GSTR-3B filing status, overdue returns, e-invoice (IRN) coverage, document completeness, GST and PAN registration and the open compliance issues on the Compliance Risk tab. Use when the question mentions compliance risk, GST returns overdue, GSTR, IRN or e-invoice, GSTIN, late fees, penalties, or missing invoice data."
---
# Compliance risk (Compliance Risk tab)

## Where the data is
Under `risk_intelligence.compliance_risk`:
- `gst_status`: `gstr1_status`, `gstr1_overdue`, `gstr1_latest_period`, `gstr3b_status`, `gstr3b_overdue`, `gstr3b_latest_period` (periods as MMYYYY), `einvoice_coverage_pct`, `einvoice_pending_value` (INR). Status values: Filed-type results, `Pending`, `Overdue`, `No Data`, `Not Tracked`, `Not Available` (India Compliance missing).
- `document_audit` (Sales Invoice, Purchase Invoice): `document_type`, `total_docs`, `incomplete_docs` (no customer or supplier name).
- `licenses`: GST Registration and PAN, each `reference`, `status`, `risk_level`; read from the Company master.
- `compliance_issues`: `issue`, `severity`, `rate` (null for filing issues).
- `overall_compliance_score` and `compliance_category` (on this tab).
- `risk_intelligence.overview.risk_components.compliance_risk` has a different compliance score (the one used in the aggregate). `risk_intelligence.tab_briefs.compliance` has the headline.

## What it means
- Filing status comes from `GST Return Log` for the current fiscal year, counting a period only after its due date has passed. A latest period that is the current or next month is a future obligation, not an overdue one. Overdue count = periods past due and not filed.
- Statutory dates: GSTR-1 on the 11th and GSTR-3B on the 20th of the following month (monthly filers; quarterly QRMP filers differ). Late fee runs per day per return plus 18 percent interest on late tax payment.
- The two compliance scores differ. Overview score (in the aggregate) = average of the incomplete-invoice rate and a filing factor (60 per overdue return type, 40 pending, 25 untracked, 30 if India Compliance is not installed). This tab's score = 15 points per issue in `compliance_issues`, capped at 100. State which one you quote.
- `einvoice_coverage_pct`: invoices that carry an IRN among those that need one (registered buyers, SEZ, deemed exports, overseas; B2C and unregistered need none). Healthy: 100 percent; below 98 percent needs a fix. IRN must be generated within the e-invoice reporting window (30 days for taxpayers above 10 crore turnover), otherwise the invoice cannot be e-reported.
- Document audit counts invoices with an empty party name, a data-quality check, not a legal one. Healthy: 0 percent; issue is raised above 5 percent.
- Missing GSTIN on the Company master is a High issue; PAN too.
- `No Data` or `Not Tracked` means the return log is not populated, not that returns are filed.

## Reading patterns
- GSTR-1 and GSTR-3B both overdue: sales are not reported and tax not paid; ITC for customers is blocked and your own ITC is exposed; fix before anything else.
- GSTR-3B overdue but GSTR-1 filed: tax payment is late; interest accrues daily at 18 percent.
- IRN coverage under 100 percent with `einvoice_pending_value` above 0: invoices without IRN are not valid for the buyer's ITC; generate or cancel within the window.
- Incomplete documents zero but issues flagged: the issues are filing, not data entry.
- Overview compliance score high while this tab's score is medium: formulas differ; reconcile before escalating.
- Late filing history plus a seasonal quarter end (Dec to Mar): schedule the filing calendar around the 11th and 20th.
- Licenses Low risk: only GSTIN and PAN presence is checked; other licences (pollution control, hazardous chemicals, drug) are not tracked here.

## Drill down
- `GST Return Log` (return_type GSTR1 or GSTR3B, return_period, filing_status, filing date): per period status.
- `Sales Invoice` (irn, einvoice_status, gst_category, posting_date, customer): invoices missing IRN.
- `e-Invoice Log` and `Sales Invoice` (e_waybill_status) for failures.
- `Company` (gstin, pan) for registration; `Purchase Invoice` (supplier_name, bill_no) for incomplete bills.
- Tax dashboard (`tax`) for fuller GST views.

## Answer playbook
- "Are our GST returns filed?": fetch `compliance_risk.gst_status`; give status and overdue counts per return, latest period.
- "What is our e-invoice coverage?": fetch `compliance_risk.gst_status`; coverage percent and pending value.
- "What compliance issues are open?": fetch `compliance_risk.compliance_issues`; list with severity.
- "Is our data complete?": fetch `compliance_risk.document_audit`; incomplete share per document type.
- "What will it cost us?": state the late-fee and 18 percent interest rules and say the amount cannot be computed from the dashboard; query GST Return Log for the periods.

## Reply shape
Headline: "N GSTR-1 and M GSTR-3B periods are overdue; e-invoice coverage P percent". Bullets: issues by severity, document data, registration status. Under 150 words. One action with owner, for example "Tax manager: file the overdue GSTR-1 and GSTR-3B periods and generate missing IRNs".

## Grounding
Call `dashboard_snapshot(dashboard="Risk", skill="nakhoda/risk-compliance")` once for instructions and topic data. Topics: `risk_intelligence.compliance_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name `No Data` as unknown. Never invent filing dates or penalties.
