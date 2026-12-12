---
name: pricing-governance
description: "Pricing controls on the Pricing dashboard: quotations priced below the floor price (floor breaches with shortfall) and the pricing request approval queue by workflow state. Use when the question is about floor price, quotes below floor, pricing approvals, pending price requests, approval backlog, or whether sales follows pricing policy."
---
# Pricing Governance (floor breaches and approval queue)

## Where the data is
Root `get_selling_price_intelligence`, INR. Both panels have the shape {status, message, rows}.
- `floor_breaches`:
  - `status` `available` or `unavailable`; `message` gives the reason when unavailable.
  - Rows (at most 25, ordered by quotation name then item code, NOT by size, so larger shortfalls may be cut off): {quotation, customer_name, item_code, rate, floor_price, qty, shortfall}.
  - `shortfall` = (floor_price minus rate) x qty, the INR value under the floor.
  - Source is Quotation Item with the Custom Field `jkm_floor_price` (added by the jkm_finance app) and rate below it, on quotations that are not cancelled.
  - Unavailable if the floor field is not installed on the site.
- `approval_queue`:
  - Rows {state, count, value}: JKM Sales Pricing Request records grouped by `workflow_state`, with value = sum of total_offer.
  - Unavailable if the DocType, permission or workflow state column is missing.
- Empty rows with `available` means no breaches (or no requests), not an error. `unavailable` means the control cannot be assessed at all.

## What it means
- A floor breach is a quote priced under the minimum allowed price. It becomes a loss or a thin sale if accepted at that rate.
  - Any breach is a policy exception; the page rates this medium severity.
  - The shortfall is the maximum revenue at stake on that quote, not a loss unless it is accepted.
- The floor is only as good as its upkeep: items with no `jkm_floor_price` can never breach, so zero breaches does not prove compliance.
- Breach rows include drafts and submitted quotes, including ones later lost or expired.
  - The open pipeline is the subset not yet ordered or lost.
  - The panel does not filter on quotation status.
- Approval queue states include completed ones (for example Approved or Rejected) as well as pending ones.
  - The count of requests waiting is the non-final states only, so read state names before calling it a backlog.
- High value in a pending state means deals are waiting on pricing sign-off.
  - Ageing is not in the payload, so check creation dates.
- India context: an approval trail on discounts supports the GST position that the discount was agreed before supply, and keeps internal control evidence for audits.

## Reading patterns
- Breaches concentrated on one customer: a customer-specific deal; confirm authority.
- Breaches concentrated on one item: the floor price may be set wrongly or the market has moved.
  - Review the floor itself.
- Breaches present and approval queue small: breaches are not routed to approval; enforce the workflow.
- Large pending value and falling quote conversion on Executive: slow approvals cost deals.
- `unavailable` message citing a missing field: the control is not deployed on this site.
  - Recommend installing it rather than concluding all is fine.
- Shortfall large relative to quote value: aggressive undercutting; connect with `discount_pressure`.
- Same quotation with multiple breached lines: a whole-deal discount, not a line error.
- No rows and `available`: report compliance only with the caveat on unset floors.

## Drill down
- Quotation and Quotation Item: name, party_name, status, transaction_date, valid_till, item_code, rate, qty, jkm_floor_price.
- Sales Order and Sales Order Item: whether the breaching quote converted, at what rate.
- JKM Sales Pricing Request: name, workflow_state, total_offer, owner, creation, modified.
  - Join to Workflow Action for who is pending and how long.
- Item: items with no floor price (Custom Field jkm_floor_price null) via Quotation Item.
- Sales Invoice Item: realised rate vs floor for converted deals.

## Answer playbook
- "Are we quoting below floor?": fetch `floor_breaches`.
  - State status, row count and total shortfall.
  - List the top 3 by shortfall among the returned rows and say the panel is capped at 25 rows.
- "What is waiting for pricing approval?": fetch `approval_queue.rows`.
  - List states with count and value.
  - Separate pending states from final ones.
- "Is pricing policy followed?": combine breach count with the approval queue and the caveat on unset floors.
- "Which customer or item breaches most?": group `floor_breaches.rows` by customer_name or item_code.
- "Why is the panel unavailable?": quote `message` and name the missing field or DocType.

## Reply shape
Headline: the number of breaching quotations and total shortfall (or "no breaches" with the caveat), plus pending approvals value. 3-4 bullets: top breach, concentration, approval states, any unavailable panel. Under 150 words. One action with owner, for example "Pricing manager to approve or reject the pending requests and set floor prices for items that have none."

## Grounding
Call `dashboard_snapshot(dashboard="Pricing", skill="nakhoda/pricing-governance")` once for instructions and topic data. Topics: `get_selling_price_intelligence.floor_breaches`, `get_selling_price_intelligence.approval_queue`. Use `section` only for a narrower follow-up. Quote rows exactly; report the panel status. State that an empty available panel is not proof of compliance. Never invent quotations, customers or approvals.
