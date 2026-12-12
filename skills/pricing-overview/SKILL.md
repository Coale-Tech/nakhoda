---
name: pricing-overview
description: "The Selling Price Intelligence (Pricing) dashboard as a whole: what the four panels cover (margin by item, discount pressure, floor price breaches, pricing approval queue), data basis, lookback and the severity rules. Use when the question is a general pricing question, 'how is our pricing doing', 'what does this page show', or unclear which pricing panel applies."
---
# Pricing Overview (Selling Price Intelligence)

## Where the data is
Root `get_selling_price_intelligence`, currency INR (`currency`), company `company`, window `lookback_days` (365, fixed, trailing).
- `margin_by_item`: top 25 items by revenue with cost and margin (see pricing-margins).
- `discount_pressure` and `discount_total`: where invoices sold below list price (see pricing-discounts).
- `floor_breaches` and `approval_queue`: governance panels, each `{status, message, rows}` (see pricing-governance).
- `status` of the whole payload is `success`.
  - Each governance panel has its own `status`: `available` (data source exists, rows may be empty) or `unavailable` (with a `message` saying why).
- Not in the snapshot: the per-item price forecast (a separate on-demand call on the page).
  - Do not claim forecast values from the snapshot.
- All sales figures come from submitted, non-return Sales Invoice Items with stock quantity above 0, using net amount in INR after document-level discounts.

## What it means
- The page answers three questions: are we selling above cost (margin), how much list price are we giving away (discount), and are quotes and approvals respecting the floor (governance).
- Page severity logic: high if any item in `margin_by_item` has a negative margin (sold below stock cost), medium if any quotation breaches its floor price, otherwise none.
- Cost is the stock valuation rate from Bin, not the purchase price on the last invoice and not landed cost.
  - Freight and duty are in it only if they were capitalised into stock.
- Revenue and quantities cover a full year, so recent price moves are averaged in.
  - Recent weeks can differ materially.
- Margins are only as good as inventory valuation: with zero stock on hand there is no Bin valuation and margin is unknown (null), never 100%.
- Thin margins are normal for a chemical trader (often 5 to 15% gross).
  - The danger signs are negative margin, margins that vary widely for the same item, and discounts growing faster than volume.
- India context: invoice values exclude GST.
  - Price lists and quotes must be compared on a pre-tax basis.
  - E-invoice and GST rate on the item do not change net margin but do change the customer's total.

## Reading patterns
- Many `margin_pct` nulls: stock valuation missing.
  - Find out whether stock is zero or Bin rows are missing before judging prices.
- High `discount_total` with few low-margin items: broad list-price leakage rather than one bad deal.
- Floor breaches present and approval queue empty: quotes go below floor without a pricing request.
  - Policy not being followed.
- Approval queue stuck in a pending state with large value: sales waiting on pricing; a speed-to-quote problem.
- Top revenue item has the lowest margin: volume is being bought with price; review the contract.
- Margin high but discount heavy on the same item: list price may be set too high and routinely negotiated down.
- An item group dominating revenue with a thin margin: concentration risk on one commodity and its raw material price.
- Revenue growth red on Executive plus heavy discounts: price cuts are not buying volume.

## Drill down
- Sales Invoice Item joined to Sales Invoice (docstatus 1, is_return 0): item_code, item_group, stock_qty, base_net_amount, price_list_rate, rate, discount_percentage, customer, posting_date.
- Bin: item_code, warehouse, actual_qty, valuation_rate. Item: item_group, stock_uom, last_purchase_rate, valuation_method.
- Quotation and Quotation Item (rate, qty, custom field jkm_floor_price). JKM Sales Pricing Request (workflow_state, total_offer).
- Item Price and Price List for the intended list prices; Purchase Invoice Item for recent buy prices.

## Answer playbook
- "How is pricing performing?": fetch the overview payload.
  - State items below cost (count of negative `margin_pct`), `discount_total`, and floor breach and approval counts.
- "Where do we make and lose money?": `margin_by_item` sorted by margin_pct, best and worst three.
- "How much are we discounting?": `discount_total` and top 3 of `discount_pressure`.
- "Are we following price policy?": `floor_breaches.rows` count and `approval_queue.rows`.
- "Which panel should I open?": route to pricing-margins, pricing-discounts or pricing-governance by the topic.

## Reply shape
Headline: the single most important pricing fact (items below cost, or total discount given, or breaches) with its number. 3-4 bullets: margin finding, discount finding, governance finding, one data caveat. Under 150 words. One action with owner, for example "Sales head to review the three lowest-margin items before the next quotation round."

## Grounding
Call `dashboard_snapshot(dashboard="Pricing", skill="nakhoda/pricing-overview")` once for instructions and topic data. Topics: `get_selling_price_intelligence.margin_by_item`, `get_selling_price_intelligence.discount_total`, `get_selling_price_intelligence.floor_breaches`, `get_selling_price_intelligence.approval_queue`. Use `section` only for a narrower follow-up. Quote INR amounts and percentages as returned, with the 365-day basis. State when a panel is `unavailable` or empty and what that means. Never invent costs, list prices or targets.
