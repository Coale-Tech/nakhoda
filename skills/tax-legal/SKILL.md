---
name: tax-legal
description: "Tax notices, demands, appeals and disputes: exposure, provisions, hearing and reply dates, evidence gaps. Use when the question is about the Legal tab: show cause notices, demand orders, appeals, tax disputes, hearing dates, tax litigation exposure, provision against demands, paid under protest."
---
# Tax Notices, Demands and Disputes

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.legal_register.available`: false (with a reason) means the register DocType is not installed.
  - report "not tracked".
- `tax_intelligence.legal_register.summary`: `open`, `exposure`, `provision`, `disputed`, `paid_under_protest`, `overdue`, `due_soon`, `hearings`, `appeals`, `without_evidence`, `by_case_type`, `by_matter`. INR.
- `tax_intelligence.legal_register.rows`: one per open matter with `case_type`, `matter`, `stage`, `status`, `authority`, `reference_no`, `gstin`, `demand_amount`, `interest_amount`, `penalty_amount`, `disputed_amount`, `provision_amount`, `paid_amount`, `recovery_position`, `next_date`, owners (`business_owner`, `accounts_owner`, `advisor`, `approver`), `next_action`, `has_evidence`.
- `tax_intelligence.compliance_matrix.5` (Notices, Demands & Legal) and `tax_intelligence.tax_cash_outlook.weeks.N.legal` (open matters dated on their next date).
- `tax_intelligence.tab_briefs.legal.headline`.
A register with zero rows and `available` true means no open matters; it does not say no notices exist outside the register. Empty summary maps are zero counts, not missing data.

## What it means
- `exposure` is the register's `total_exposure` summed over open matters: demand plus interest plus penalty, less what has already been paid.
- `provision` is what the books have set aside.
  - `exposure` minus `provision` is unprovided risk. Matters with `recovery_position` "Stay Granted" are excluded from the cash outlook because recovery is paused.
- `paid_under_protest` is a recorded deposit, not a prescribed appeal pre-deposit or guaranteed refund. Legal advisors must confirm applicable law, notice terms, limitation, stays and deposit requirements for each matter.
- `next_date` is the dashboard-derived earliest recorded next step, including internal targets; it is not automatically a binding statutory deadline. An overdue flag calls for checking the underlying dated notice.
- `without_evidence` counts matters whose `evidence_note` is empty: the reply or appeal file is not documented.

## Reading patterns
- `overdue` above 0: a missed reply risks ex parte order; this outranks any amount-based ranking.
- `exposure` far above `provision` and `paid_under_protest`: unfunded risk; raise at the audit committee.
- `by_case_type` concentrated in one type (for example ITC denial): a systemic reconciliation issue.
  - link to `tax-itc` (Sec 16(2)(aa) denials).
- `hearings` or `appeals` dated inside `due_soon`: assign counsel and document pack now.
- Missing evidence means the register lacks documentation, not that no defence exists. A changed interest amount is a recorded revision; do not assume a rate or that a deposit stops interest.

## Drill down
- JKM Tax Legal Case: `company`, `case_type`, `matter`, `stage`, `status`, `authority`, `reference_no`, `gstin`, `internal_target_date`, `statutory_reply_date`, `hearing_date`, `appeal_limitation_date`, `demand_amount`, `interest_amount`, `penalty_amount`, `disputed_amount`, `provision_amount`, `paid_amount`, `recovery_position`, `total_exposure`, `evidence_note`, `advisor`, `approver`, `next_action`. Filter company and recorded open statuses. `next_date` is not a DocType field.
- JKM Action with `plan_type="Tax"` for follow-ups; scope company through `plan` -> JKM Weekly Report, not a nonexistent Action company field.
- Journal Entry on the provision and deposit accounts.

## Answer playbook
- "What is our tax litigation exposure?": `summary.exposure`, `provision`, difference, `paid_under_protest`.
- "What is due or overdue?": `summary.overdue`, `due_soon`, rows sorted by `next_date`.
- "Largest matter?": fetch `legal_register.rows`, sort by `exposure`; give authority, stage, next date, owner.
- "Are we documented?": `without_evidence` of `open`.
- "Is it provided for?": compare `provision` to `exposure` per row; flag rows with none.

## Reply shape
Headline: open matters, total exposure, and how much is unprovided. Bullets: overdue, next dated step, largest matter, evidence gaps. Under 150 words. Action: Tax Lead to file the reply for the earliest overdue matter and attach evidence to the JKM Tax Legal Case.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-legal")` once for instructions and topic data. Topics: `tax_intelligence.legal_register`. Use `section` only for a narrower follow-up. Every figure from a tool result. If the register is unavailable say "not tracked". This is a report of recorded status, not legal advice; defer limits to the advisor.
