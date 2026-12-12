---
name: tax-actions
description: "The tax action queue (open exceptions with owner, priority, exposure, due date) and PAN exceptions on suppliers. Use when the question is about the Action Queue tab: what should the team fix first, open tax actions, who owns what, overdue or unassigned actions, missing PAN, which exceptions drive exposure."
---
# Tax Action Queue and PAN Exceptions

## Where the data is
`dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.action_queue.available`: false (with a reason) means the queue source is not installed, report "not tracked".
- `tax_intelligence.action_queue.summary`: `open`, `exposure` (company base currency), `overdue`, `overdue_exposure`, `due_soon`, `unassigned`, `by_priority`, `by_owner_role`.
- `tax_intelligence.action_queue.rows`: one per open action with `name`, `title`, `action_key`, `area`, `area_label`, `priority`, `severity`, `status`, `plan_state`, `owner_role`, `owner_type`, `exposure`, `due_date`, `due_in_days` (negative means overdue), `overdue`, `age_days`, `assigned_to`, `rationale`, `steps`.
- `tax_intelligence.pan_exceptions.summary`: `suppliers_missing_pan`, `transacted_in_window`, `exposure`, `statutory_basis`. `pan_exceptions.rows`: `supplier`, `withholding_category`, `exposure`, `invoices`.
- `tax_intelligence.compliance_pulse` carries the same totals for the Compliance tab. `tax_intelligence.tab_briefs.actions.headline`.
Queue rows are `JKM Action` documents with plan type Tax and open status. Physical `impact_kes` is a legacy field name: project it as `exposure`, interpreted using `tax_intelligence.base_currency`, never as KES by its spelling. Empty rows with an available source mean no recorded open actions.

## What it means
- Detector codes: `tax.missing_irn` and `tax.gstin_at_risk` (GST), `tax.gstr2b_supplier_unfiled` and `tax.recon_unactioned` (ITC), `tax.pan_missing` (TDS), `tax.ewaybill_pending` (e-waybill). Customs and legal items have no detector, so they are tracked in their own tabs.
- The missing-IRN row is restated live from the all-time backlog in `einvoice_status.backlog`, so its `exposure` equals `pending_value`.
- Priority and severity are set by the detector. `plan_state` shows whether an item is new or carried over from an earlier weekly plan. `age_days` is days since the item was first raised, `due_in_days` is days to the planned due date.
- `unassigned` above 0 means exposure without a person. `overdue_exposure` is the money behind late actions and is the better priority number than count.
- Missing PAN with a withholding category is a master-data review exception. Exposure is source invoice value, not tax or proof of an incorrect deduction; the CA must verify the applicable period-specific treatment.

## Reading patterns
- `overdue_exposure` close to `exposure`: the queue is stale, not growing. Reset due dates only with a decision.
- `by_owner_role` concentrated in one role: a bottleneck. Redistribute or add cover.
- High `age_days` and status Blocked: waiting on an external party (supplier, portal). Escalate with a named date.
- `unassigned` equal to `open`: the queue is a report, not a work list. Assign owners first.
- `pan_exceptions.summary.suppliers_missing_pan` above 0 and `tax.pan_missing` not in rows: the weekly sync has not run since the supplier was added.
- Rows for ITC and e-invoice both large: the same cause upstream, see `tax-itc` and `tax-einvoice`.
- `due_soon` above 0 with no `assigned_to`: a deadline will pass without an owner.

## Drill down
- JKM Action: filter `plan_type="Tax"` and open statuses. Select `title`, `action_key`, `area`, `priority`, `status`, `owner_role`, `due_date`; project `impact_kes` as `exposure`. Join `plan` -> JKM Weekly Report `name`, select a unique `report_company` alias and filter requested company.
- Assignees: ToDo `reference_type="JKM Action"`, `reference_name` -> action `name`, `allocated_to`. Multiple assignments repeat actions: aggregate action exposure before joining assignments, or list assignments without summing exposure.
- Supplier: `pan`, `tax_id`, `tax_withholding_category`, `supplier_group`. Group suppliers lacking `pan` by category.
- Purchase Invoice: `supplier`, `base_net_total`, `posting_date`, `apply_tds` for the invoices behind a PAN exception.

## Answer playbook
- "What should we fix first?": rank `rows` by `overdue`, then `exposure`, then `priority`. Give the top 3 with title, owner role, due date.
- "How many open tax actions and what is at stake?": `summary.open`, `exposure`, `overdue`, `overdue_exposure`.
- "Who owns what?": `summary.by_owner_role` and `unassigned`.
- "Which suppliers are missing PAN?": `pan_exceptions.rows` if populated, else run a Supplier query for blank `pan` with a withholding category.
- "What is overdue?": rows with `overdue` true, oldest `age_days` first, with `rationale` and the first of `steps`.

## Reply shape
Headline: open actions, exposure and the overdue part. Bullets: top three items with owner and due date, unassigned count, PAN gap. Under 150 words. Action: Tax Lead to assign the unassigned rows today, naming the JKM Action titles.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-actions")` once for instructions and topic data. Topics: `tax_intelligence.action_queue`, `tax_intelligence.pan_exceptions`. Use `section` only for a narrower follow-up. Every figure from a tool result. If the queue is unavailable say so. Do not invent owners or dates.
