---
name: esg-social-governance
description: "Social and governance proxies that ERPNext can really measure for an ESG question: workforce gender mix by department, hires and exits, gender pay gap, grievances, training events, supplier GSTIN/TDS/scorecard compliance, approval workflows, cancelled documents and manual journal entries. Use when the question is about diversity, inclusion, employee welfare, grievances, training, safety, supplier compliance, ethics, controls, audit trail or governance."
---
# ESG social and governance proxies

## Where the data is
- The dashboard has none: `get_esg_overview.status` is "not_implemented". Confirm with `dashboard_snapshot` once, then use run_pipeline with find_tables first.
- Social, from Employee (status, gender, department, designation, date_of_joining, relieving_date), Salary Slip (employee, gross_pay, department), Employee Grievance (grievance_type, status, date, resolution_date, employee_responsible), Training Event and Training Event Employee, Leave Application, Expense Claim. HR figures also sit in `get_hr_overview` under dashboard "HR": `workforce_composition.gender_ratios`, `attrition_metrics`.
- Governance, from Supplier (supplier_group, country, gst_category, gstin, pan, tax_withholding_category, on_hold, disabled), Supplier Scorecard (supplier, supplier_score, status), Workflow and Workflow Action, Purchase Invoice and Journal Entry (docstatus, posting_date, creation, owner), User and Has Role.
- Units: counts and percent of employees or suppliers; pay in INR; days for resolution times.
- EMPTY CASE: no Employee Grievance rows, no Training Events, no Supplier Scorecards, no Workflows means "none recorded", not "none occurred".
- NOT in ERPNext: safety incidents and LTIFR, community spend, board composition and independence, ethics or anti-corruption policy attestations, living-wage and child-labour checks. Say not recorded; never fill from norms.

## What it means
- Gender mix = Active Employees by gender over total; blank gender is its own bucket. Diversity at one level (headcount) says nothing about leadership: group by designation or grade too.
- Gender pay gap needs submitted Salary Slips: (average gross of men - average gross of women) / average gross of men. With no slips it is unmeasurable. Compare within the same designation before concluding.
- Grievance resolution time = resolution_date minus date for resolved rows; open count and age show backlog. Under the POSH Act, 2013, firms with 10 or more employees need an Internal Committee; ERPNext cannot show if one exists, only recorded grievances.
- Supplier compliance proxies: share of active suppliers with GSTIN (GST category not Unregistered), PAN, and a TDS category where applicable; purchases from unregistered suppliers carry reverse-charge and input tax credit implications. Scorecard coverage = suppliers with a Supplier Scorecard over active suppliers.
- MSME payment discipline: payment to MSME suppliers is due within 45 days of acceptance (MSMED Act; section 43B(h) of the Income-tax Act ties deduction to it). Measurable only if the site flags MSME suppliers on a Supplier field find_tables exposes; then compare Purchase Invoice posting_date with payment date. Otherwise say it cannot be tested.
- Control proxies: share of Purchase Invoices cancelled (docstatus 2), backdated entries (posting_date earlier than creation date by more than 30 days), manual Journal Entries versus system-generated, documents created and submitted by the same user, count of users holding System Manager. These are indicators to review, not proof of wrongdoing.
- Healthy: gender field filled for all staff; no grievance older than 30 days; all active suppliers with tax identifiers; low cancellation and backdating rates. Concerning: blank gender or department, open grievances older than 90 days, high-value purchases from suppliers without GSTIN.

## Reading patterns
- Balanced gender overall but one department single-gender: inclusion sits at team level; show the by-department split.
- Gender pay gap appears but disappears within designation: a seniority-mix effect, not same-role disparity; report both.
- Many suppliers with blank GST category: master data gap; pair with the Tax dashboard's ITC view.
- Grievances all from one department or one manager (`employee_responsible`): a management issue.
- Zero workflows on Purchase Order or Purchase Invoice: approvals are not system-enforced; governance gap even if people approve informally.
- Frequent manual Journal Entries near period end: review reasons; do not call it fraud.

## Drill down
Employee grouped by gender x department x designation; Employee with relieving_date for exit mix by gender; Salary Slip joined to Employee on gender and designation; Employee Grievance by status and age; Training Event Employee by employee for participation share; Supplier left joined to Purchase Invoice for spend share by compliance status; Supplier Scorecard by status; Workflow by document_type; Purchase Invoice and Journal Entry grouped by docstatus, owner, month; Has Role counted per role.

## Answer playbook
- "How diverse is our workforce": run_pipeline on Employee, status Active, by gender and department; give counts, note it is headcount only.
- "Is there a gender pay gap": Salary Slip join; empty: say unmeasurable, no submitted slips.
- "How many grievances / how fast resolved": Employee Grievance counts by status, average days to resolve; none: say none recorded.
- "Are suppliers compliant": share of active suppliers with GSTIN and TDS category, and spend share from unregistered suppliers.
- "Are our controls strong": cancellation, backdating and manual-journal rates with counts; present as review indicators.
- "What is our governance score": decline; no score exists.

## Reply shape
Headline: the measured proxy with the figure and base (for example suppliers with GSTIN over active suppliers), or "not measured". Bullets: second proxy, the data gap, what is refused. Under 150 words. Next action naming owner and DocType: HR completes Employee gender, procurement completes Supplier tax fields, management enables Workflow on purchasing.

## Grounding
Call `dashboard_snapshot(dashboard="ESG", skill="nakhoda/esg-social-governance")` once for instructions and topic data. Topics: `get_esg_overview.status`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name empty tables as "none recorded". Never present a proxy as an ESG score, and never infer misconduct from an indicator. For proxies, call find_tables then run_pipeline as the same user; do not bypass a permission refusal.
